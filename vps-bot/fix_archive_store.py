#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_archive_store — העלאת סרטונים נבחרים (תוכן AI שלך) ל-archive.org, ניגון דרך הקישור שלנו.

## איך זה עובד
  · בפאנל מחפשים סרט/פרק, מסמנים ולוחצים "העלה לארכיון".
  · השרת מוריד את הקובץ מטלגרם (דרך ‎/stream‎ המקומי, כל בריכת הבוטים), מעלה
    אותו ל-archive.org בממשק ה-S3 שלהם, ומוודא שהקובץ זמין להורדה.
  · מאותו רגע ‎/stream/<chat>/<msg>‎ של הפריט מושך מ-archive.org במקום מטלגרם.
    הקישור שהאתר והאפליקציה רואים **לא משתנה** — אותו קישור חתום שלנו, וכתובת
    archive.org לא מופיעה בשום מקום אצל הצופה. המשך צפייה, קפיצות (Range)
    והורדת כתוביות — כמו קודם, כי מבחינת הנגן זה אותו קישור.
  · archive.org לא עונה / קובץ חסר → נופלים אוטומטית לטלגרם, בלי שהצופה ירגיש.
  · המפתחות של archive.org נשמרים רק בשרת (DATA_DIR/archive_keys.json, 600),
    מוזנים מהפאנל ולעולם לא מוחזרים אליו.
  · "כבה" בפאנל מחזיר את הפריט לטלגרם (לא מוחק מ-archive.org).

API (סיסמת אדמין): /archive/keys · /archive/search · /archive/upload · /archive/status · /archive/off

    MAIN_PY=... python3 fix_archive_store.py [--check|--revert]
"""
import os, shutil, sys

PATH = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
MARKER = "[archive_store.5]"
OLD_MARKER = "[archive_store]"
ANCHOR = "# ── ניהול ערוצי אחסון (ריבוי ערוצים + גלישה)"
HOOK_OLD = ("    if chat_id < 0 and _stream_bots:\n"
            "        return await stream_from_channel(chat_id, message_id, request)\n")
HOOK_NEW = ("    _ar = _archive_lookup(chat_id, message_id)   # [archive_store]\n"
            "    if _ar:\n"
            "        _arr = await _archive_serve(_ar, request)\n"
            "        if _arr is not None:\n"
            "            return _arr\n" + HOOK_OLD)
STREAM_HEAD = "async def stream(chat_id: int, message_id: int, request: Request,"

BLOCK = r'''# ── [archive_store] סרטונים נבחרים ב-archive.org, מוגשים דרך הקישור שלנו ──────
# [archive_store.3] לפי IA Europe (ia-multipart, 2026): ETag=md5, אימות md5, d1/d2, ניגון במקביל
ARCHIVE_FILE = DATA_DIR / "archive_store.json"
ARCHIVE_KEYS_FILE = DATA_DIR / "archive_keys.json"
ARCHIVE_TMP = Path(os.environ.get("ARCHIVE_TMP", str(DATA_DIR / "archive_tmp")))
ARCHIVE_S3 = "https://s3.us.archive.org"
ARCHIVE_DL = "https://archive.org/download"
ARCHIVE_META = "https://archive.org/metadata"
ARCHIVE_NODE = "https://{}"
_archive = {"items": {}}           # "chat:msg" → {id,title,identifier,file,url,status,…}
_archive_q = None
_archive_worker_task = None
_archive_client = None


def _archive_load():
    try:
        _archive["items"] = json.loads(ARCHIVE_FILE.read_text(encoding="utf-8")).get("items", {})
    except Exception:
        _archive["items"] = {}
    for it in _archive["items"].values():          # עבודה שנקטעה ב-restart
        if it.get("status") in ("ממתין", "מוריד", "מעלה", "בודק זמינות"):
            it["status"] = "ממתין"                     # ממשיך לבד אחרי העלייה


def _archive_save():
    try:
        tmp = ARCHIVE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"items": _archive["items"]}, ensure_ascii=False))
        tmp.replace(ARCHIVE_FILE)
    except Exception as e:
        log.warning("archive: שמירה נכשלה: %s", e)


_archive_load()


def _archive_keys():
    try:
        k = json.loads(ARCHIVE_KEYS_FILE.read_text())
        if k.get("access") and k.get("secret"):
            return k["access"], k["secret"]
    except Exception:
        pass
    return None


def _archive_lookup(chat_id, message_id):
    it = _archive["items"].get(f"{chat_id}:{message_id}")
    return it if it and it.get("status") == "פעיל" and it.get("size") and (
        it.get("routes") or it.get("url")) else None


def _archive_http():
    global _archive_client
    if _archive_client is None:
        _archive_client = httpx.AsyncClient(
            follow_redirects=True, headers={"User-Agent": "zovex-archive/1.0"},
            timeout=httpx.Timeout(20.0, read=60.0),
            limits=httpx.Limits(max_connections=300, max_keepalive_connections=50))
    return _archive_client


ARCHIVE_PART = int(os.environ.get("ARCHIVE_PART_MB", "64")) << 20
ARCHIVE_PAR = int(os.environ.get("ARCHIVE_PAR", "4"))          # 4 חלקים במקביל (נמדד 1.7× מחיבור אחד)
ARCHIVE_PLAY_CHUNK = 2 << 20
ARCHIVE_PLAY_PAR = int(os.environ.get("ARCHIVE_PLAY_PAR", "4"))
_ar_rate = {}                                                   # שרת אחסון → B/s (ממוצע נע)


def _ar_pick(routes, exclude=()):
    """[archive_store.3] השרת המהיר מבין d1/d2 (עם בדיקה של השני מדי פעם).
    archive.org/download מפנה לפעמים דווקא לשרת האיטי — נמדד ע"י IA Europe."""
    c = [r for r in routes if r not in exclude] or list(routes)
    unk = [r for r in c if r not in _ar_rate]
    if unk:
        return unk[0]
    if len(c) > 1 and int(time.time() * 10) % 8 == 0:
        return min(c, key=lambda r: _ar_rate.get(r, 0))
    return max(c, key=lambda r: _ar_rate.get(r, 0))


def _ar_observe(route, nbytes, secs):
    v = nbytes / max(secs, 1e-3)
    old = _ar_rate.get(route)
    _ar_rate[route] = v if old is None else 0.7 * old + 0.3 * v


async def _ar_fetch(it, start, end):
    """טווח אחד מ-archive.org, עם מעבר לשרת השני בכשל."""
    c = _archive_http()
    tried = []
    routes = it.get("routes") or [it["url"]]
    for _ in range(4):
        r = _ar_pick(routes, tried)
        t0 = time.time()
        try:
            rr = await c.get(r, headers={"Range": f"bytes={start}-{end}"},
                             timeout=httpx.Timeout(15.0, read=30.0))
            if rr.status_code == 206 and len(rr.content) == end - start + 1:
                _ar_observe(r, len(rr.content), time.time() - t0)
                return rr.content
        except Exception:
            pass
        _ar_rate[r] = (_ar_rate.get(r) or 0) * 0.5
        tried.append(r)
        if len(tried) >= len(routes):
            tried = []
    raise RuntimeError("archive.org לא החזיר את הטווח")


async def _archive_serve(it, request):
    """[archive_store.3] מגיש מ-archive.org דרך הקישור שלנו. חיבור בודד שם הוא
    0.4–1.5MB/s, כמו קצב של סרט — ולכן כמה טווחים במקביל, מהשרת המהיר מבין השניים,
    ומוסרים לנגן לפי הסדר. כשל לפני תחילת התשובה → None, ונופלים לטלגרם."""
    size = int(it.get("size") or 0)
    if not size:
        return None
    rng = request.headers.get("Range")
    try:
        start, end = parse_range(rng, size) if rng else (0, size - 1)
    except Exception:
        return None
    if start > end:
        return None
    first_end = min(start + ARCHIVE_PLAY_CHUNK - 1, end)
    try:
        first = await _ar_fetch(it, start, first_end)
    except Exception as e:
        log.warning("archive: %s לא ענה (%s) — טלגרם", it.get("identifier"), e)
        return None

    async def body():
        from collections import deque
        pend = deque()
        nxt = first_end + 1
        try:
            yield first
            while nxt <= end or pend:
                while nxt <= end and len(pend) < ARCHIVE_PLAY_PAR:
                    e2 = min(nxt + ARCHIVE_PLAY_CHUNK - 1, end)
                    pend.append(asyncio.ensure_future(_ar_fetch(it, nxt, e2)))
                    nxt = e2 + 1
                yield await pend.popleft()
        finally:
            for t in pend:
                t.cancel()
    headers = {"Accept-Ranges": "bytes", "Content-Length": str(end - start + 1), **CORS_MEDIA}
    if rng:
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    return StreamingResponse(body(), status_code=206 if rng else 200, headers=headers,
                             media_type=it.get("mime") or "video/mp4")


def _archive_item_ref(e):
    """(chat, msg) של פריט תוכן."""
    msg = e.get("channel_msg_id")
    chat = e.get("channel_id") or STREAM_CHANNEL_ID
    if not msg:
        m = re.search(r"/stream/(-?\d+)/(\d+)", str(e.get("video_url") or ""))
        if not m:
            return None
        chat, msg = int(m.group(1)), int(m.group(2))
    try:
        return int(chat), int(msg)
    except Exception:
        return None


def _archive_title(e):
    if e.get("series_name"):
        return f"{e['series_name']} ע{e.get('season_number') or 1} פ{e.get('episode_number') or '?'}"
    return str(e.get("title") or e.get("id") or "")


def _archive_ident(e, chat, msg):
    base = re.sub(r"[^a-z0-9]+", "-", str(e.get("id") or "").lower()).strip("-")[:60] or "item"
    h = hashlib.sha1(f"{chat}/{msg}".encode()).hexdigest()[:8]
    return f"zovex-ai-{base}-{h}"


async def _ar_retry(fn, what, tries=6, it=None):
    """כמו iamp.py של IA Europe: עד 6 ניסיונות, המתנה 15/30/45… עד 300 שנ׳.
    [archive_store.4] 503 = archive.org עמוס (rationing גלובלי, נמדד: 11170/11999
    משימות בתור) — זה חולף, ולכן ממתינים עד ~3 שעות במקום לוותר אחרי 5 דקות."""
    last = None
    i = busy = 0
    while i < tries:
        try:
            r = await fn()
            if it is not None:
                it["error"] = ""
            return r
        except Exception as e:
            last = e
            txt = " ".join(str(e).split())
            if "appears to be spam" in txt:       # [archive_store.5] חסימת ספאם — לא מנסים שוב
                if it is not None:
                    it["error"] = ""
                raise RuntimeError("archive.org סימן את ההעלאה כספאם — לא מנסים שוב "
                                   "(ניסיונות חוזרים עלולים לחסום את החשבון)") from None
            if " 503" in f" {txt}" and busy < 25:
                busy += 1
                wait = min(600, 60 * busy)
                if it is not None:
                    it["error"] = f"archive.org עמוס — מנסה שוב בעוד {wait // 60} דק׳ (ניסיון {busy})"
                log.warning("archive: %s — archive.org עמוס (503), עוד %ds (%d)", what, wait, busy)
                await asyncio.sleep(wait)
                continue
            i += 1
            log.warning("archive: %s — %s (ניסיון %d/%d)", what, txt[:300], i, tries)
            await asyncio.sleep(min(300, 15 * i))
    raise RuntimeError(f"{what}: {last}")


def _ar_read(path, off, ln):
    with open(path, "rb") as f:
        f.seek(off)
        return f.read(ln)


async def _archive_upload_file(c, keys, it, tmpf, size, fname, meta):
    """[archive_store.3] העלאה לפי מה ש-IA Europe בדקו מול s3.us.archive.org (2026):
      · קובץ עד חלק אחד → PUT אחד עם Content-MD5.
      · אחרת multipart: חלק לא מחזיר ETag — ה-ETag הוא md5 של החלק, ובסיום
        הוא חייב להופיע במירכאות. החלקים נשמרים ביומן — restart ממשיך מאותו חלק.
      · x-archive-queue-derive:0 גם בבקשת הסיום (אחרת IA מריץ derive)."""
    import base64
    base = f"{ARCHIVE_S3}/{it['identifier']}/{fname}"
    auth = {"authorization": f"LOW {keys[0]}:{keys[1]}"}
    t0 = time.time()
    if size <= ARCHIVE_PART:
        blob = await asyncio.get_running_loop().run_in_executor(None, _ar_read, tmpf, 0, size)

        async def put():
            r = await c.put(base, content=blob, timeout=httpx.Timeout(60.0, read=300.0, write=900.0),
                            headers={**auth, **meta, "Content-Type": it["mime"], "Content-Length": str(size),
                                     "Content-MD5": base64.b64encode(hashlib.md5(blob).digest()).decode()})
            if r.status_code not in (200, 201):
                raise RuntimeError(f"PUT {r.status_code}: {' '.join(r.text.split())[:300]}")
        await _ar_retry(put, "העלאה", it=it)
        it["progress"] = 100
        return
    mp = it.get("mp") or {}
    if mp.get("size") != size or not mp.get("uid"):
        async def init():
            r = await c.post(base + "?uploads", headers={**auth, **meta},
                             timeout=httpx.Timeout(60.0, read=180.0))
            m = re.search(r"<UploadId>([^<]+)</UploadId>", r.text or "")
            if r.status_code not in (200, 201) or not m:
                raise RuntimeError(f"initiate {r.status_code}: {' '.join((r.text or '').split())[:300]}")
            return m.group(1)
        mp = {"uid": await _ar_retry(init, "פתיחת העלאה", it=it), "size": size, "parts": {}}
        it["mp"] = mp
        _archive_save()
    q_uid = quote(mp["uid"], safe="")
    n = (size + ARCHIVE_PART - 1) // ARCHIVE_PART
    sem = asyncio.Semaphore(max(1, ARCHIVE_PAR))
    sent0 = sum(min(ARCHIVE_PART, size - (int(p) - 1) * ARCHIVE_PART) for p in mp["parts"])
    done = {"b": sent0}
    live = {}                                   # [archive_store.4] בייטים שיצאו בחלקים פתוחים

    def _show():
        b = done["b"] + sum(live.values())
        it["progress"] = int(b * 100 / size)
        it["speed"] = round((b - sent0) / max(time.time() - t0, 1) / 1048576, 2)

    async def one(pn):
        async with sem:
            off = (pn - 1) * ARCHIVE_PART
            ln = min(ARCHIVE_PART, size - off)
            blob = await asyncio.get_running_loop().run_in_executor(None, _ar_read, tmpf, off, ln)
            md5 = hashlib.md5(blob)

            async def feed():
                live[pn] = 0
                for k in range(0, ln, 1 << 20):
                    ch = blob[k:k + (1 << 20)]
                    live[pn] += len(ch)
                    _show()
                    yield ch

            async def put():
                r = await c.put(f"{base}?partNumber={pn}&uploadId={q_uid}", content=feed(),
                                timeout=httpx.Timeout(60.0, read=180.0, write=900.0),
                                headers={**auth, "Content-Length": str(ln),
                                         "Content-MD5": base64.b64encode(md5.digest()).decode()})
                if r.status_code not in (200, 201):
                    raise RuntimeError(f"חלק {pn}: {r.status_code} {' '.join(r.text.split())[:200]}")
            await _ar_retry(put, f"חלק {pn}/{n}", it=it)
            mp["parts"][str(pn)] = md5.hexdigest()
            live.pop(pn, None)
            done["b"] += ln
            _show()
            _archive_save()

    await asyncio.gather(*(one(pn) for pn in range(1, n + 1) if str(pn) not in mp["parts"]))
    xml = "<CompleteMultipartUpload>" + "".join(
        f'<Part><PartNumber>{pn}</PartNumber><ETag>"{mp["parts"][str(pn)]}"</ETag></Part>'
        for pn in range(1, n + 1)) + "</CompleteMultipartUpload>"

    async def complete():
        r = await c.post(f"{base}?uploadId={q_uid}", content=xml.encode(),
                         timeout=httpx.Timeout(60.0, read=1800.0),
                         headers={**auth, "x-archive-queue-derive": "0", "Content-Type": "application/xml"})
        if r.status_code in (200, 201) and "<Error>" not in (r.text or ""):
            return
        if "NoSuchUpload" in (r.text or ""):
            return                     # סיום שכבר עבר בניסיון קודם — האימות למטה יכריע
        raise RuntimeError(f"סיום {r.status_code}: {(r.text or '')[:150]}")
    await _ar_retry(complete, "סיום העלאה", it=it)
    it.pop("mp", None)


async def _archive_verify(c, it, fname, size, md5):
    """[archive_store.3] לא "הכתובת החזירה 200": אחרי העלאה archive.org מגיש
    דף ביניים קטן לדקה-שתיים. מאמתים מול רשימת הקבצים של הפריט — גודל ו-md5 —
    ולוקחים משם את שני שרתי האחסון (d1/d2) לניגון."""
    for _ in range(360):                              # עד ~3 שעות
        try:
            r = await c.get(f"{ARCHIVE_META}/{it['identifier']}",
                            timeout=httpx.Timeout(30.0, read=60.0))
            d = r.json() if r.status_code == 200 else {}
            f = next((x for x in d.get("files", []) if x.get("name") == fname), None)
            if f and int(f.get("size") or 0) == size and (not f.get("md5") or f["md5"] == md5):
                routes = [ARCHIVE_NODE.format(nd) + f"{d['dir']}/{fname}" for nd in (d.get("d1"), d.get("d2"))
                          if nd and d.get("dir")]
                routes = list(dict.fromkeys(routes)) + [f"{ARCHIVE_DL}/{it['identifier']}/{fname}"]
                it["routes"] = routes
                await _ar_fetch(it, size - 2, size - 1)   # השרת באמת מגיש את הסוף
                return True
            if f and f.get("md5") and f["md5"] != md5 and int(f.get("size") or 0) == size:
                raise RuntimeError("ה-md5 בארכיון שונה מהקובץ שלנו")
        except RuntimeError:
            raise
        except Exception:
            pass
        await asyncio.sleep(30)
    return False


async def _archive_job(key):
    it = _archive["items"][key]
    keys = _archive_keys()
    if not keys:
        it.update(status="❌ חסרים מפתחות archive.org"); _archive_save(); return
    chat, msg = (int(x) for x in key.split(":"))
    ARCHIVE_TMP.mkdir(parents=True, exist_ok=True)
    tmpf = ARCHIVE_TMP / f"{chat}_{msg}.part"
    for old in ARCHIVE_TMP.glob("*.part"):            # שאריות של עבודות אחרות
        if old != tmpf:
            try:
                old.unlink()
            except Exception:
                pass
    ok = False
    try:
        # 1. הורדה מטלגרם דרך /stream המקומי (כל בריכת הבוטים), md5 תוך כדי
        it.update(status="מוריד", progress=0, error="")
        _archive_save()
        q = ""
        if SIGN_SECRET:
            iexp = int(time.time()) + SIGN_TTL
            q = f"?exp={iexp}&sig={_stream_sig(str(chat), str(msg), iexp)}"
        c = _archive_http()
        md5 = hashlib.md5()
        async with c.stream("GET", f"http://127.0.0.1:{PORT}/stream/{chat}/{msg}{q}",
                            timeout=httpx.Timeout(60.0, read=300.0)) as r:
            if r.status_code != 200:
                raise RuntimeError(f"הורדה מטלגרם החזירה {r.status_code}")
            size = int(r.headers.get("Content-Length") or 0)
            it["mime"] = (r.headers.get("Content-Type") or "video/mp4").split(";")[0]
            if size and tmpf.exists() and tmpf.stat().st_size == size and it.get("md5"):
                got = size                            # כבר הורד בניסיון קודם
            else:
                import shutil as _sh
                if size and _sh.disk_usage(str(ARCHIVE_TMP)).free < size * 1.2 + 2e9:
                    raise RuntimeError("אין מספיק מקום בדיסק")
                it.pop("mp", None)                    # קובץ חדש → העלאה חדשה
                got = 0
                t0 = time.time()
                with open(tmpf, "wb") as f:
                    async for ch in r.aiter_bytes(1 << 20):
                        f.write(ch)
                        md5.update(ch)
                        got += len(ch)
                        if size:
                            it["progress"] = int(got * 100 / size)
                            it["speed"] = round(got / max(time.time() - t0, 1) / 1048576, 2)
                if size and got != size:
                    raise RuntimeError(f"הורדה חלקית ({got}/{size})")
                it["md5"] = md5.hexdigest()
        size = got
        ext = {"video/mp4": "mp4", "video/x-matroska": "mkv", "video/webm": "webm",
               "video/quicktime": "mov"}.get(it["mime"], "mp4")
        fname = f"video.{ext}"
        # 2. העלאה
        it.update(status="מעלה", progress=it.get("progress") if it.get("mp") else 0,
                  size=size, file=fname, speed=0)
        _archive_save()
        title = it.get("title") or it["identifier"]
        meta = {
            "x-archive-auto-make-bucket": "1",
            "x-archive-meta-mediatype": "movies",
            "x-archive-meta-collection": "opensource_movies",
            "x-archive-meta-title": "uri(" + quote(title) + ")",
            "x-archive-meta-description": "uri(" + quote("AI-generated video") + ")",
            "x-archive-meta-subject": "AI-generated",
            "x-archive-size-hint": str(size),
            "x-archive-queue-derive": "0",
        }
        await _archive_upload_file(c, keys, it, tmpf, size, fname, meta)
        # 3. אימות (גודל + md5 מול הארכיון) ומעבר
        it.update(status="בודק זמינות", progress=100)
        _archive_save()
        if await _archive_verify(c, it, fname, size, it["md5"]):
            it.update(status="פעיל", t=int(time.time()), url=it["routes"][-1])
            log.info("archive: %s פעיל (%d MB)", it["identifier"], size >> 20)
            ok = True
        else:
            it["status"] = "❌ הקובץ לא נהיה זמין — נסה שוב מאוחר יותר"
    except asyncio.CancelledError:
        it["status"] = "ממתין"                            # restart — ימשיך מאותה נקודה
        raise
    except Exception as e:
        it.update(status="❌ שגיאה", error=f"{type(e).__name__}: {e}"[:300])
        log.warning("archive: %s נכשל — %s", key, e)
    finally:
        if ok:
            try:
                tmpf.unlink()
            except Exception:
                pass
        _archive_save()


async def _archive_worker():
    """אחד בכל פעם: קבצים גדולים, דיסק מוגבל."""
    while True:
        key = await _archive_q.get()
        try:
            await _archive_job(key)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("archive worker")


def _archive_enqueue(key):
    global _archive_q, _archive_worker_task
    if _archive_q is None:
        _archive_q = asyncio.Queue()
    if _archive_worker_task is None or _archive_worker_task.done():
        _archive_worker_task = asyncio.create_task(_archive_worker())
    _archive_q.put_nowait(key)


@api.on_event("startup")
async def _archive_autoresume():
    """[archive_store.3] אחרי restart: עבודות שנקטעו ממשיכות לבד (מאותו חלק)."""
    keys = [k for k, v in _archive["items"].items() if v.get("status") == "ממתין"]
    if not keys:
        return

    async def _go():
        await asyncio.sleep(90)                  # שבריכת הבוטים תעלה (להורדה מטלגרם)
        for k in keys:
            _archive_enqueue(k)
    asyncio.create_task(_go())


@api.on_event("shutdown")
async def _archive_on_shutdown():
    t = _archive_worker_task
    if t is not None and not t.done():
        t.cancel()
        try:
            await asyncio.wait_for(t, timeout=5)
        except BaseException:
            pass
    _archive_save()


class ArchiveKeysReq(BaseModel):
    password: str
    access: str
    secret: str


class ArchiveSearchReq(BaseModel):
    password: str
    q: str = ""


class ArchiveIdsReq(BaseModel):
    password: str
    ids: list = []


class ArchiveOffReq(BaseModel):
    password: str
    key: str


@api.post("/archive/keys")
async def archive_keys(req: ArchiveKeysReq, request: Request):
    check_panel_password(request, req.password)
    a, s = req.access.strip(), req.secret.strip()
    if not a or not s:
        raise HTTPException(status_code=400, detail="חסר מפתח")
    ARCHIVE_KEYS_FILE.write_text(json.dumps({"access": a, "secret": s}))
    try:
        os.chmod(ARCHIVE_KEYS_FILE, 0o600)
    except Exception:
        pass
    return {"ok": True}


@api.post("/archive/search")
async def archive_search(req: ArchiveSearchReq, request: Request):
    check_panel_password(request, req.password)
    q = req.q.strip().lower()
    if len(q) < 2:
        return {"items": []}
    out = []
    for e in load_content():
        hay = " ".join(str(e.get(k) or "") for k in ("title", "series_name", "original_title", "id")).lower()
        if q not in hay:
            continue
        ref = _archive_item_ref(e)
        if not ref:
            continue
        a = _archive["items"].get(f"{ref[0]}:{ref[1]}") or {}
        out.append({"id": e.get("id"), "title": _archive_title(e), "status": a.get("status", "")})
        if len(out) >= 150:
            break
    out.sort(key=lambda x: x["title"])
    return {"items": out}


@api.post("/archive/upload")
async def archive_upload(req: ArchiveIdsReq, request: Request):
    check_panel_password(request, req.password)
    if not _archive_keys():
        raise HTTPException(status_code=400, detail="קודם הזן את מפתחות archive.org")
    want = {str(x) for x in (req.ids or [])}
    n = 0
    for e in load_content():
        if str(e.get("id")) not in want:
            continue
        ref = _archive_item_ref(e)
        if not ref:
            continue
        key = f"{ref[0]}:{ref[1]}"
        cur = _archive["items"].get(key) or {}
        if cur.get("status") in ("ממתין", "מוריד", "מעלה", "בודק זמינות", "פעיל"):
            continue
        keep = {k: cur[k] for k in ("mp", "md5", "mime") if k in cur}   # המשך מאותו חלק
        _archive["items"][key] = {"id": e.get("id"), "title": _archive_title(e),
                                  "identifier": cur.get("identifier") or _archive_ident(e, *ref),
                                  "status": "ממתין", "progress": 0, **keep}
        _archive_enqueue(key)
        n += 1
    _archive_save()
    return {"ok": True, "queued": n}


@api.post("/archive/status")
async def archive_status(req: PoolPwReq, request: Request):
    check_panel_password(request, req.password)
    items = [{"key": k, **{x: v.get(x) for x in ("title", "status", "progress", "error", "identifier", "size", "speed")}}
             for k, v in _archive["items"].items()]
    items.sort(key=lambda x: (x["status"] != "פעיל", x["title"] or ""))
    return {"keys": bool(_archive_keys()), "items": items}


@api.post("/archive/off")
async def archive_off(req: ArchiveOffReq, request: Request):
    """מחזיר פריט לטלגרם (לא מוחק מ-archive.org)."""
    check_panel_password(request, req.password)
    it = _archive["items"].get(req.key)
    if not it:
        raise HTTPException(status_code=404, detail="לא נמצא")
    if it.get("status") in ("מוריד", "מעלה"):
        raise HTTPException(status_code=400, detail="באמצע העלאה — נסה אחרי שתסתיים")
    _archive["items"].pop(req.key, None)
    _archive_save()
    return {"ok": True}


'''


def func_span(src, header):
    s = src.index(header)
    import re
    m = re.compile(r"\n(?=(?:@api\.|async def |def |class )\S)").search(src, s + len(header))
    return s, (m.start() if m else len(src))


def block_end(src, i):
    """סוף בלוק: נקודת העיגון או תחילת בלוק אחר (archive/mirror) — מה שבא קודם.
    כך הסרה/החלפה של בלוק אחד לא מוחקת בלוק של תיקון אחר שיושב אחריו."""
    ends = [src.index(ANCHOR, i)]
    j = src.find("\n# ── [", i + 1)
    if j != -1:
        ends.append(j + 1)
    return min(ends)


def apply(src):
    if MARKER in src:
        print("✓ כבר מותקן")
        return src
    if "# ── [archive_store]" in src:          # גרסה קודמת מותקנת: מחליפים רק את הבלוק
        i = src.index("# ── [archive_store]")
        out = src[:i] + BLOCK + src[block_end(src, i):]
        compile(out, "main.py", "exec")
        return out
    if HOOK_NEW in src:                       # החיבור קיים אבל הבלוק נמחק (תיקון אחר דרס) — משחזרים
        assert src.count(ANCHOR) == 1, "נקודת העיגון לא נמצאה (ניהול ערוצי אחסון)"
        i = src.index(ANCHOR)
        out = src[:i] + BLOCK + src[i:]
        compile(out, "main.py", "exec")
        return out
    assert src.count(ANCHOR) == 1, "נקודת העיגון לא נמצאה (ניהול ערוצי אחסון)"
    for need in ("class PoolPwReq", "def check_panel_password", "def load_content",
                 "def _stream_sig", "SIGN_TTL", "CORS_MEDIA", "import httpx"):
        assert need in src, f"חסר ב-main.py: {need}"
    s, e = func_span(src, STREAM_HEAD)
    body = src[s:e]
    assert body.count(HOOK_OLD) == 1, "המסלול /stream שונה — לא נוגעים"
    out = src[:s] + body.replace(HOOK_OLD, HOOK_NEW) + src[e:]
    i = out.index(ANCHOR)
    out = out[:i] + BLOCK + out[i:]
    compile(out, "main.py", "exec")
    return out


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()
    bak = PATH + ".bak_archive"
    if arg == "--revert":
        if OLD_MARKER not in src:
            print("אין מה לשחזר"); return 0
        out = src.replace(HOOK_NEW, HOOK_OLD)
        if "# ── [archive_store]" in out:
            i = out.index("# ── [archive_store]")
            out = out[:i] + out[block_end(out, i):]
        open(PATH, "w", encoding="utf-8").write(out)
        print("✓ הוסר"); return 0
    out = apply(src)
    if arg == "--check":
        print("✓ בדיקה עברה — לא נכתב כלום"); return 0
    if MARKER in src:
        return 0
    shutil.copy2(PATH, bak)
    open(PATH, "w", encoding="utf-8").write(out)
    print("✓ הוחל. גיבוי:", bak); return 0


if __name__ == "__main__":
    sys.exit(main())
