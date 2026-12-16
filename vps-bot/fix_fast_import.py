# ZOVEX · [fast_import] ייבוא מאגרים מהיר ומדויק.
#   python3 fix_fast_import.py [main.py]            # מחיל (גם על admin.html שליד)
#   python3 fix_fast_import.py [main.py] --check
#   python3 fix_fast_import.py [main.py] --revert
# מחליף את _bulk_import_worker כולו (מ-"async def _bulk_import_worker(" עד
# "class ImportStartReq(BaseModel):"). בפאנל: תקרת "קבצים לדקה" 30 → 600, ברירת מחדל 60.
import os, py_compile, shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/main.py"
A = os.path.join(os.path.dirname(os.path.abspath(P)), "admin.html")
TAG = "[fast_import]"
BAK, ABAK = P + ".bak_fast_import", A + ".bak_fast_import"
START, END = "async def _bulk_import_worker(", "class ImportStartReq(BaseModel):"
NEED = ["_recognition_candidates", "parse_episode_info", "_auto_category", "add_movie_entry", "add_episode_entry",
        "_custom_slug", "tmdb_credits", "_TRAILER_RE", "_norm_series", "_norm_title", "clean_name",
        "current_upload_channel", "note_uploaded_msg_id", "_upload_lock", "STREAM_CHANNELS", "TMDB_IMG_BACKDROP",
        "_pick_pool_userbot", "from pyrogram.raw import functions, types as raw_types"]
A_OLD = '<input id="imp_rate" type="number" value="10" min="1" max="30">'
A_NEW = '<input id="imp_rate" type="number" value="60" min="1" max="600">'
BLOCK = r'''# [fast_import] ייבוא מהיר ומדויק ממאגרים.
#
# קודם: כל קובץ הועתק לבד (copy_message אחד לכל קובץ), חיפוש TMDB אחד אחרי
# השני, ונבחרה תמיד התוצאה הראשונה של search/multi, בלי לבדוק שהשם באמת
# דומה. לכן הייבוא היה איטי, וקובץ שזוהה לא נכון עלה לאתר בקטגוריה לא נכונה.
#
# עכשיו:
#  • סבבים: עד 50 קבצים מזוהים יחד (4 חיפושי TMDB במקביל, עם מטמון), ואז
#    כולם מועברים לערוץ שלנו בבקשה אחת (ForwardMessages עם drop_author,
#    כלומר העתקה בלי "הועבר מ־", בדיוק כמו copy_message).
#  • זיהוי עם ציון: search/movie או search/tv לפי סוג הקובץ, בעברית ובאנגלית,
#    עם ובלי שנה. לכל תוצאה ציון דמיון לשם (עברי/אנגלי/מקורי) + התאמת שנה.
#    מתחת לסף, הקובץ נשאר בהמתנה ולא עולה לאתר עם זיהוי שגוי.
#  • סימון פרק נקרא משורות הכותרת של הכיתוב בלבד (לא מהתקציר, שבו
#    "בפרק הזה" הפך סרט לפרק).
#  • סריקת הערוצים שלנו (מניעת כפילויות) נשמרת בקובץ, ובפעם הבאה נסרקות
#    רק ההודעות החדשות.
_FI_CACHE: dict = {}
_FI_SEM = asyncio.Semaphore(4)
_FI_HTTP = {"c": None}
_FI_SEEN_FILE = DATA_DIR / "import_seen_cache.json"
_FI_FINALS = str.maketrans("ךםןףץ", "כמנפצ")


def _fi_norm(s) -> str:
    s = str(s or "").lower().translate(_FI_FINALS)
    s = re.sub(r"[֑-ׇ]", "", s).replace("&", " and ")
    s = re.sub(r"[\W_]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _fi_similar(a, b) -> float:
    A, B = _fi_norm(a).split(), _fi_norm(b).split()
    if not A or not B:
        return 0.0
    if A == B:
        return 1.0
    sb = set(B)
    common = sum(1 for w in A if w in sb)
    return min(1.0, 2 * common / (len(A) + len(B)) + (0.08 if A[0] == B[0] else 0))


async def _fi_get(path: str, params: dict):
    """GET ל-TMDB. None = לא ענה (מנסים בסבב הבא), {} = לא נמצא."""
    cx = _FI_HTTP["c"]
    if cx is None or cx.is_closed:
        cx = _FI_HTTP["c"] = httpx.AsyncClient(timeout=12, limits=httpx.Limits(max_connections=8))
    for _ in range(3):
        try:
            async with _FI_SEM:
                r = await cx.get("https://api.themoviedb.org/3" + path,
                                 params={"api_key": TMDB_API_KEY, **params})
            if r.status_code == 429:
                await asyncio.sleep(1.5)
                continue
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return {}
            return None
        except Exception:
            await asyncio.sleep(0.8)
    return None


async def _fi_search(kind: str, query: str, year: str = ""):
    """search/movie או search/tv, עברית+אנגלית, בפורמט של tmdb_search. None = TMDB לא עונה."""
    if not TMDB_API_KEY or not query:
        return []
    k = (kind, _fi_norm(query), year or "")
    hit = _FI_CACHE.get(k)
    if hit and time.time() - hit[0] < (30 if hit[1] else 3) * 86400:
        return hit[1]
    yp = ({"year": year} if kind == "movie" else {"first_air_date_year": year}) if year else {}
    he, en = await asyncio.gather(
        _fi_get(f"/search/{kind}", {"query": query, "language": "he", "include_adult": "false", **yp}),
        _fi_get(f"/search/{kind}", {"query": query, "language": "en-US", "include_adult": "false", **yp}))
    if he is None and en is None:
        return None
    enm = {r.get("id"): r for r in ((en or {}).get("results") or [])}
    out, seen = [], set()
    for r in ((he or {}).get("results") or []) + list(enm.values()):
        tid = r.get("id")
        if not tid or tid in seen:
            continue
        seen.add(tid)
        e = enm.get(tid) or {}
        title = r.get("title") or r.get("name") or ""
        orig = r.get("original_title") or r.get("original_name") or ""
        date = r.get("release_date") or r.get("first_air_date") or ""
        out.append({
            "tmdb_id": tid, "type": kind, "title": title, "year": date[:4],
            "poster": (TMDB_IMG + r["poster_path"]) if r.get("poster_path") else "",
            "backdrop": (TMDB_IMG_BACKDROP + r["backdrop_path"]) if r.get("backdrop_path") else "",
            "overview": (r.get("overview") or e.get("overview") or "")[:300],
            "original": orig,
            "genre_ids": r.get("genre_ids") or [],
            "origin": r.get("origin_country") or [],
            "lang": (r.get("original_language") or "").lower(),
            "en_title": e.get("title") or e.get("name") or orig or title,
            "_votes": r.get("vote_count") or 0,
        })
    out = out[:15]
    if len(_FI_CACHE) > 20000:
        _FI_CACHE.clear()
    _FI_CACHE[k] = (time.time(), out)
    return out


async def _fi_best(kind: str, cands: list, year: str = ""):
    """(התאמה או None, TMDB_לא_עונה). מנסה את המועמדים, ואת הראשון גם בלי מילה
    ראשונה/שתיים/אחרונה (תגיות מעלים). סף: 0.74 עם שנה, 0.82 בלי."""
    qs = []
    for i, c in enumerate(cands or []):
        w = str(c).split()
        forms = [(c, False)]
        if i == 0:
            forms += [(" ".join(w[1:]), True), (" ".join(w[2:]), True), (" ".join(w[:-1]), True)]
        for q, short in forms:
            q = q.strip()
            if len(q.replace(" ", "")) >= 2 and not re.fullmatch(r"\d{1,4}", q) and q not in [x[0] for x in qs]:
                qs.append((q, short))
    qs = qs[:7]
    best = None
    for q, short in qs:
        for y in ([year, ""] if year else [""]):
            res = await _fi_search(kind, q, y)
            if res is None:
                return None, True
            for r in res:
                sc = max(_fi_similar(q, r["title"]), _fi_similar(q, r["en_title"]), _fi_similar(q, r["original"]))
                if year and r["year"]:
                    try:
                        d = abs(int(r["year"]) - int(year))
                    except Exception:
                        d = 99
                    if kind == "tv":            # שנה בכיתוב של פרק היא לא תמיד שנת הסדרה
                        sc += 0.1 if d == 0 else 0
                    else:
                        sc += 0.15 if d == 0 else (0.05 if d <= 1 else -0.25)
                sc += min(0.06, len(str(r["_votes"])) * 0.012) if r["_votes"] else 0
                if short:
                    sc -= 0.04
                if best is None or sc > best[0]:
                    best = (sc, r)
            if best and best[0] >= 1.05:
                break
        if best and best[0] >= 1:
            break
    need = 0.74 if year else 0.82
    if best and best[0] >= need:
        m = {k: v for k, v in best[1].items() if not k.startswith("_")}
        return m, False
    return None, False


def _fi_load_seen():
    try:
        d = json.loads(_FI_SEEN_FILE.read_text(encoding="utf-8"))
        return {str(k): int(v) for k, v in (d.get("max") or {}).items()}, set(d.get("fuids") or [])
    except Exception:
        return {}, set()


def _fi_save_seen(maxes: dict, fuids: set):
    try:
        tmp = _FI_SEEN_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"max": maxes, "fuids": sorted(fuids)}), encoding="utf-8")
        tmp.replace(_FI_SEEN_FILE)
    except Exception as e:
        log.warning("import: שמירת מטמון הכפילויות נכשלה: %s", e)


async def _fi_forward(client, source, dest, ids: list) -> list:
    """מעביר כמה הודעות בבקשה אחת, בלי "הועבר מ־". מחזיר את המזהים החדשים לפי הסדר."""
    rids = [random.randint(-(2 ** 63), 2 ** 63 - 1) for _ in ids]
    r = await client.invoke(functions.messages.ForwardMessages(
        from_peer=await client.resolve_peer(source), id=list(ids), random_id=rids,
        to_peer=await client.resolve_peer(dest), drop_author=True, silent=True))
    got = {}
    for u in getattr(r, "updates", None) or []:
        if isinstance(u, raw_types.UpdateMessageID):
            got[u.random_id] = u.id
    return [got.get(x) for x in rids]


async def _bulk_import_worker(sources, per_min: int, limit: int, kinds: str = "all",
                              only_matched: bool = False, unmatched_limit: int = 0):
    """סורק מאגר/מאגרים, מעביר כל וידאו לערוץ שלנו, ומזהה דרך TMDB:
    • זוהה בוודאות → עולה ישירות לאתר עם קטגוריה אוטומטית (לפי ז'אנר/מוצא).
    • לא זוהה → נשאר בהמתנה (new_uploads) לאישור ידני.
    עובד בסבבים (ראה [fast_import] למעלה). per_min = תקרת קבצים לדקה."""
    ub = _pick_pool_userbot()
    if not ub:
        _import.update(running=False, msg="אין userbot ב-pool — הוסף חשבון-משתמש בטאב 'בוטים'")
        return
    client = ub["client"]
    if isinstance(sources, (str, int)):
        sources = [sources]
    sources = [s for s in sources if str(s).strip() != ""]
    _import.update(running=True, source=", ".join(str(s) for s in sources), found=0, imported=0,
                   skipped=0, errors=0, unmatched=0, to_site=0, to_pending=0,
                   msg="מזהה את ערוצי המקור...", started=int(time.time()))
    _import["msg"] = "מסנכרן צ'אטים..."
    try:
        async for _d in client.get_dialogs():
            pass
    except Exception as e:
        log.warning("import: get_dialogs נכשל: %s", e)
    per_min = max(1, int(per_min or 60))
    chunk_size = max(1, min(50, per_min))

    seen_fuid, seen_ep, seen_mov_tmdb, seen_mov_title = set(), set(), set(), set()
    for e in load_content() + load_new_uploads():
        if e.get("file_unique_id"):
            seen_fuid.add(e["file_unique_id"])
        if e.get("series_name") and e.get("episode_number") is not None:
            try:
                seen_ep.add((_norm_series(e["series_name"]), int(e.get("season_number") or 1), int(e["episode_number"])))
            except Exception:
                pass
        elif not e.get("series_name"):
            if e.get("tmdb_id"):
                try:
                    seen_mov_tmdb.add(int(e["tmdb_id"]))
                except Exception:
                    pass
            t = _norm_title(e.get("title") or e.get("en_title") or "")
            if t:
                seen_mov_title.add((t, str(e.get("year") or "")))

    # הערוצים שלנו: רק מה שנוסף מאז הסריקה הקודמת (השאר שמור בקובץ)
    maxes, cached = _fi_load_seen()
    seen_fuid |= cached
    _import["msg"] = "מסנכרן את הערוצים שלנו (מניעת כפילויות)..."
    for ch in STREAM_CHANNELS:
        top = maxes.get(str(ch), 0)
        newtop = top
        try:
            cnt = 0
            async for m in client.get_chat_history(ch):
                if not _import["running"]:
                    break
                if m.id <= top:
                    break
                newtop = max(newtop, m.id)
                md = m.video or m.document or m.audio
                fu = getattr(md, "file_unique_id", "") if md else ""
                if fu:
                    seen_fuid.add(fu)
                    cached.add(fu)
                cnt += 1
                if cnt % 1000 == 0:
                    _import["msg"] = f"מסנכרן את הערוצים שלנו... ({len(seen_fuid)} קבצים ידועים)"
            # נשמר רק אחרי סריקה שלמה (עצירה באמצע הייתה משאירה חור)
            if _import["running"]:
                maxes[str(ch)] = newtop
        except Exception as e:
            log.warning("import: סריקת ערוץ שלנו %s נכשלה: %s", ch, e)
    _fi_save_seen(maxes, cached)
    log.info("import: %d fuid ידועים לפני סריקת המקור", len(seen_fuid))

    _series_cache: dict = {}

    async def _series_lookup(name, extra, year):
        key = _norm_series(name)
        if key not in _series_cache:
            async def run():
                for _try in range(3):
                    m, down = await _fi_best("tv", [name] + [c for c in extra if c != name], year)
                    if not down:
                        break
                    await asyncio.sleep(20)
                if m and m.get("tmdb_id"):
                    try:
                        m["cast"] = await tmdb_credits(m["tmdb_id"], "tv")
                    except Exception:
                        m["cast"] = []
                return m
            _series_cache[key] = asyncio.ensure_future(run())
        try:
            return await _series_cache[key]
        except Exception as e:
            log.warning("import: חיפוש סדרה ב-TMDB נכשל: %s", e)
            return None

    async def _movie_lookup(cands, year):
        for _try in range(3):
            m, down = await _fi_best("movie", cands, year)
            if down:
                await asyncio.sleep(20)
                continue
            if m:
                return m
            m, down = await _fi_best("tv", cands, year)    # מיני-סדרה בקובץ אחד
            if not down:
                return m
            await asyncio.sleep(20)
        return None

    _ep_cap = globals().get("_episode_from_caption")

    async def recognize(it):
        cap, fname, ep = it["cap"], it["fname"], it["ep"]
        try:
            cands, ryear, _t = _recognition_candidates(cap, fname)
        except Exception:
            cands, ryear = [clean_name(fname)], ""
        it["ryear"] = ryear
        it["cands"] = cands
        if ep:
            it["match"] = await _series_lookup(ep["series"], cands, ryear)
        else:
            it["match"] = await _movie_lookup(cands, ryear) if cands else None
        return it

    state = {"done": 0, "window": time.time(), "sent": 0}

    async def process(items, source):
        # 1. זיהוי — כמה במקביל
        await asyncio.gather(*[recognize(it) for it in items])
        # 2. בחירה וכפילויות (לפי הסדר, גם בתוך הסבב)
        chosen = []
        for it in items:
            ep, m = it["ep"], it["match"]
            if ep:
                epkey = (_norm_series(ep["series"]), ep["season"], ep["episode"])
                if epkey in seen_ep:
                    _import["skipped"] += 1
                    continue
            else:
                def _title_seen(nt, y=it["ryear"]):
                    return bool(nt) and ((nt, str(y or "")) in seen_mov_title or (nt, "") in seen_mov_title)
                if any(_title_seen(_norm_title(c)) for c in it["cands"]):
                    _import["skipped"] += 1
                    continue
                if m:
                    if kinds == "movies" and m.get("type") == "tv":
                        _import["skipped"] += 1
                        continue
                    if m.get("tmdb_id") and int(m["tmdb_id"]) in seen_mov_tmdb:
                        _import["skipped"] += 1
                        continue
                    if _title_seen(_norm_title(m.get("title", ""))):
                        _import["skipped"] += 1
                        continue
            if not m:
                if only_matched:
                    _import["skipped"] += 1
                    continue
                if unmatched_limit and _import["unmatched"] >= unmatched_limit:
                    _import["skipped"] += 1
                    continue
            if limit and state["done"] + len(chosen) >= limit:
                break
            if not m:
                _import["unmatched"] += 1
            # מסמנים מיד — כדי שכפיל באותו סבב לא ייכנס פעמיים
            if ep:
                seen_ep.add((_norm_series(ep["series"]), ep["season"], ep["episode"]))
            elif m:
                if m.get("tmdb_id"):
                    try:
                        seen_mov_tmdb.add(int(m["tmdb_id"]))
                    except Exception:
                        pass
                seen_mov_title.add((_norm_title(m.get("title", "")), str(m.get("year") or it["ryear"] or "")))
            else:
                ct = (it["cap"].splitlines()[0].strip() if it["cap"].strip() else "") or clean_name(it["fname"])
                it["cap_title"] = ct
                seen_mov_title.add((_norm_title(ct), str(it["ryear"] or "")))
            if it["fuid"]:
                seen_fuid.add(it["fuid"])
            chosen.append(it)
        if not chosen:
            return
        # 3. העברה לערוץ שלנו — בקשה אחת לכל הסבב
        dest = current_upload_channel()
        new_ids = [None] * len(chosen)
        async with _upload_lock:
            for attempt in range(6):
                try:
                    new_ids = await _fi_forward(client, source, dest, [it["msg"].id for it in chosen])
                    break
                except FloodWait as e:
                    w = int(getattr(e, "value", 30))
                    _import["msg"] = f"טלגרם ביקש להמתין {w}ש — ממתין..."
                    await asyncio.sleep(w + 2)
                except Exception as e:
                    log.warning("import: העברה מרוכזת נכשלה (%s) — עובר להעתקה אחת-אחת", e)
                    for i, it in enumerate(chosen):
                        for _a in range(4):
                            try:
                                c = await client.copy_message(dest, source, it["msg"].id)
                                new_ids[i] = c.id
                                break
                            except FloodWait as e2:
                                await asyncio.sleep(int(getattr(e2, "value", 30)) + 2)
                            except Exception as e2:
                                log.warning("import: copy נכשל: %s", e2)
                                break
                    break
            for nid in new_ids:
                if nid:
                    note_uploaded_msg_id(dest, nid)
        # 4. רישום
        for it, new_id in zip(chosen, new_ids):
            if not new_id:
                _import["errors"] += 1
                continue
            ep, m, fuid = it["ep"], it["match"], it["fuid"]
            try:
                if ep:
                    if m:
                        cat = _auto_category(m)
                        en = m.get("en_title") or m.get("original") or m.get("title")
                        meta = {"poster": m.get("poster", ""), "overview": m.get("overview", ""),
                                "tmdb_id": m.get("tmdb_id", 0), "en_title": en,
                                "backdrop": m.get("backdrop", ""), "cast": m.get("cast") or [],
                                "year": m.get("year", ""),
                                "custom_slug": _custom_slug(en, m.get("title", ""), m.get("tmdb_id"))}
                        add_episode_entry(ep, new_id, fuid, dest, category=cat, meta=meta, to_content=True)
                        _import["to_site"] += 1
                    else:
                        add_episode_entry(ep, new_id, fuid, dest)
                        _import["to_pending"] += 1
                elif m:
                    ch = dict(m)
                    ch["year"] = ch.get("year") or it["ryear"]
                    await add_movie_entry(ch, new_id, fuid, dest, category=_auto_category(ch), to_content=True)
                    _import["to_site"] += 1
                else:
                    _import["to_pending"] += 1
                    await add_movie_entry({"title": it.get("cap_title") or f"קובץ {new_id}",
                                           "year": it["ryear"], "tmdb_id": 0, "type": "movie",
                                           "poster": "", "overview": ""}, new_id, fuid, dest)
                _import["imported"] += 1
                state["done"] += 1
            except Exception as e:
                log.warning("import: הוספה נכשלה: %s", e)
                _import["errors"] += 1
        _import["msg"] = (f"מייבא... {_import['to_site']} עלו לאתר, "
                          f"{_import['to_pending']} בהמתנה, {_import['skipped']} דילוגים")
        # 5. קצב: לא יותר מ-per_min קבצים בדקה
        state["sent"] += len(chosen)
        need = state["sent"] * 60.0 / per_min - (time.time() - state["window"])
        if need > 1:
            _import["msg"] += f" — ממתין {int(need)}ש (תקרה {per_min} לדקה)"
            slept = 0.0
            while slept < need and _import["running"]:
                await asyncio.sleep(1)
                slept += 1
        if time.time() - state["window"] > 60:
            state["window"], state["sent"] = time.time(), 0

    for source in sources:
        if not _import["running"]:
            break
        try:
            await client.get_chat(source)
        except Exception as e:
            log.warning("import: אין גישה למקור %s: %s", source, e)
            _import["msg"] = f"⚠️ דילגתי על מקור {source} (אין גישה — ודא שה-userbot חבר בו)"
            continue
        _import["msg"] = f"סורק מקור {source} ({len(seen_fuid)} קבצים כבר אצלנו)..."
        batch = []
        try:
            async for msg in client.get_chat_history(source):
                if not _import["running"]:
                    _import["msg"] = "נעצר ידנית"
                    break
                if limit and state["done"] >= limit:
                    break
                media = msg.video or msg.document
                if not media:
                    continue
                cap = msg.caption or ""
                fname = getattr(media, "file_name", "") or ""
                if msg.document and fname and not re.search(r'\.(mkv|mp4|avi|mov|webm|m4v|ts)$', fname, re.I):
                    continue
                if _TRAILER_RE.search(cap):
                    _import["skipped"] += 1
                    continue
                _import["found"] += 1
                fuid = getattr(media, "file_unique_id", "") or ""
                if fuid and fuid in seen_fuid:
                    _import["skipped"] += 1
                    continue
                ep = None
                if _ep_cap:
                    try:
                        ep = _ep_cap(cap)
                    except Exception:
                        ep = None
                ep = ep or parse_episode_info(fname)
                if (kinds == "movies" and ep) or (kinds == "series" and not ep):
                    continue
                if ep and (_norm_series(ep["series"]), ep["season"], ep["episode"]) in seen_ep:
                    _import["skipped"] += 1
                    continue
                batch.append({"msg": msg, "cap": cap, "fname": fname, "fuid": fuid, "ep": ep})
                if len(batch) >= chunk_size:
                    await process(batch, source)
                    batch = []
            if batch and _import["running"]:
                await process(batch, source)
        except Exception as e:
            log.exception("bulk import source failed")
            _import["msg"] = f"שגיאה במקור {source}: {e}"
        if limit and state["done"] >= limit:
            _import["msg"] = f"הגיע למגבלה ({limit}) — הרץ שוב להמשך"
            _import["running"] = False
            break
    if _import["running"]:
        _import["msg"] = (f"הסתיים ✅ — {_import['to_site']} עלו לאתר, "
                          f"{_import['to_pending']} נשארו בהמתנה לאישור")
    _import["running"] = False

'''

s = open(P, encoding="utf-8").read()
if "--check" in sys.argv:
    print("מוחל" if TAG in s else "לא מוחל"); sys.exit(0 if TAG in s else 1)
if "--revert" in sys.argv:
    for b, f in ((BAK, P), (ABAK, A)):
        if os.path.exists(b): shutil.copy2(b, f); print("↩️ שוחזר", f)
    sys.exit(0)
if TAG in s: print("✅ כבר מוחל"); sys.exit(0)
miss = [n for n in NEED if n not in s]
if miss: sys.exit("❌ חסר ב-main.py: %s — לא נגעתי בכלום" % ", ".join(miss))
if s.count(START) != 1 or s.count(END) != 1 or s.index(START) > s.index(END):
    sys.exit("❌ פונקציית הייבוא לא נמצאה בגרסה הצפויה — לא נגעתי בכלום")
a, b = s.index(START), s.index(END)
new = s[:a] + BLOCK + "\n" + s[b:]
tmp = P + ".tmp_fi.py"
open(tmp, "w", encoding="utf-8").write(new)
try: py_compile.compile(tmp, doraise=True)
except py_compile.PyCompileError as e: os.remove(tmp); sys.exit(f"❌ לא מתקמפל — לא נגעתי בכלום\n{e}")
shutil.copy2(P, BAK); shutil.copymode(P, tmp); os.replace(tmp, P)
print("✅ הייבוא עודכן (גיבוי: %s)" % BAK)
if os.path.exists(A):
    h = open(A, encoding="utf-8").read()
    if A_OLD in h:
        shutil.copy2(A, ABAK); open(A, "w", encoding="utf-8").write(h.replace(A_OLD, A_NEW, 1))
        print("✅ פאנל: קבצים לדקה עד 600 (ברירת מחדל 60)")
    elif A_NEW in h: print("✅ פאנל כבר מעודכן")
    else: print("ℹ️ שדה הקצב בפאנל לא בגרסה הצפויה — דילגתי (הייבוא עובד גם ככה)")
