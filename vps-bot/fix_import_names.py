# ZOVEX · [mf_names] זיהוי שמות כמו ב-METFLIX, לייבוא המאגרים ולבוט ההעלאה,
# + הייבוא המהיר ([fast_import]). מחליף את fix_fast_import.py (מותקן או לא).
#   python3 fix_import_names.py [main.py]            # מחיל (גם על admin.html שליד)
#   python3 fix_import_names.py [main.py] --check
#   python3 fix_import_names.py [main.py] --revert
import os, py_compile, shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/main.py"
A = os.path.join(os.path.dirname(os.path.abspath(P)), "admin.html")
TAG = "[mf_names]"
BAK, ABAK = P + ".bak_import_names", A + ".bak_import_names"
FI_START = "# [fast_import] ייבוא מהיר ומדויק ממאגרים."
START, END = "async def _bulk_import_worker(", "class ImportStartReq(BaseModel):"
NEED = ["_recognition_candidates", "parse_episode_info", "_episode_from_caption", "_cap_head", "_auto_category",
        "add_movie_entry", "add_episode_entry", "_custom_slug", "tmdb_credits", "_TRAILER_RE", "_SOURCE_TAGS",
        "_series_alias", "_norm_series", "_norm_title", "clean_name", "tmdb_search", "current_upload_channel",
        "note_uploaded_msg_id", "_upload_lock", "STREAM_CHANNELS", "TMDB_IMG_BACKDROP", "_pick_pool_userbot",
        "from pyrogram.raw import functions, types as raw_types"]
A_OLD = '<input id="imp_rate" type="number" value="10" min="1" max="30">'
A_NEW = '<input id="imp_rate" type="number" value="60" min="1" max="600">'
EDITS = [('async def recognize_media(caption: str, fname: str):\n', 'async def recognize_media(caption: str, fname: str):\n    """[mf_names] זיהוי עם ציון (ראה _mf_recognize); הישן רק אם החדש נכשל."""\n    try:\n        return await _mf_recognize(caption, fname)\n    except Exception as e:\n        log.warning("זיהוי: החדש נכשל (%s) — הישן", e)\n    return await _recognize_media_old(caption, fname)\n\n\nasync def _recognize_media_old(caption: str, fname: str):\n'), ('async def smart_tmdb_search(fname: str):\n', 'async def smart_tmdb_search(fname: str):\n    """[mf_names] כמו recognize_media על שם קובץ בלבד: ההתאמה הבטוחה ראשונה."""\n    try:\n        q, opts, _y, _t = await _mf_recognize("", fname)\n        # כאן (העלאה מדרייב) אין שאלה למנהל: רק התאמה בטוחה, אחרת נשמר בשם הקובץ\n        return q, (opts if opts and opts[0].get("sure") else [])\n    except Exception as e:\n        log.warning("זיהוי: החדש נכשל (%s) — הישן", e)\n    return await _smart_tmdb_search_old(fname)\n\n\nasync def _smart_tmdb_search_old(fname: str):\n'), ('    ep = parse_episode_info(fname) or _episode_from_caption(cap)\n', '    ep = _mf_episode(fname, cap)   # [mf_names] הקורא החדש, הישן כגיבוי בתוכו\n'), ('        ep = parse_episode_info(fname)\n        if ep:\n            add_episode_entry(ep, channel_msg_id, fuid, dest_channel)\n', '        ep = _mf_episode(fname, "")   # [mf_names]\n        if ep:\n            add_episode_entry(ep, channel_msg_id, fuid, dest_channel)\n'), ('    options = await tmdb_search(name)\n', '    options = (await recognize_media("", name))[1] or await tmdb_search(name)   # [mf_names]\n'), ('        label = f"{o[\'title\']} ({o[\'year\'] or \'?\'}) · {\'סדרה\' if o[\'type\']==\'tv\' else \'סרט\'}"\n', '        label = ("✅ " if o.get("sure") else "") + f"{o[\'title\']} ({o[\'year\'] or \'?\'}) · {\'סדרה\' if o[\'type\']==\'tv\' else \'סרט\'}"   # [mf_names]\n')]
BLOCK = r'''# [mf_names] קריאת שמות קבצים, כמו ב-METFLIX (lib/names.js), בפייתון.
#
# שם קובץ (וכיתוב) → שם, שנה, עונה, פרק. מכיר את הצורות שבערוצים בעברית
# ובאנגלית: S01E05, 1x05, "עונה 2 פרק 5", "ע2 פ5", "עונה שנייה פרק 3",
# "Season 1 Episode 2", "פרק 7". מנקה איכות/קודק/מקור, אימוג'ים, קישורים,
# @ו-#, ותגיות מעלים (כאלה שנלמדות לבד מכל השמות: מילה או שתיים שפותחות
# הרבה שמות שונים).
_MF_VIDEO_EXT = re.compile(r"\.(mp4|m4v|webm|mkv|avi|mov|wmv|ts|flv|3gp|mpe?g)$", re.I)
_MF_JUNK = set("""
480p 540p 576p 720p 1080p 1080i 1440p 2160p 4k uhd fhd hd sd hq hdr hdr10 dv sdr 10bit 8bit
hdtv pdtv web webdl web-dl webrip web-rip bluray blu-ray brrip bdrip dvdrip dvd dvdscr hdrip hdcam cam ts tc remux
x264 x265 h264 h265 h.264 h.265 hevc avc xvid divx aac aac2 ac3 eac3 dts ddp dd5 ddp5 atmos mp3 flac truehd
amzn nf netflix dsnp hmax atvp hulu yes hot proper repack extended uncut internal limited complete multi dual subs sub heb hebsub hebrew eng
mp4 mkv avi full movie film final rip
מתורגם מתורגמת תרגום מובנה כתוביות מדובב מדובבת דיבוב בעברית עברית איכות גבוהה מלא מלאה סרט הסרט חדש חדשה להורדה לצפייה צפייה ישירה בלעדי בכורה
""".split())
_MF_HEB_NUM = {"ראשונה": 1, "שנייה": 2, "שניה": 2, "שלישית": 3, "רביעית": 4, "חמישית": 5, "שישית": 6,
               "שביעית": 7, "שמינית": 8, "תשיעית": 9, "עשירית": 10, "אחרונה": 0}
_MF_HN = "ראשונה|שנייה|שניה|שלישית|רביעית|חמישית|שישית|שביעית|שמינית|תשיעית|עשירית"
_MF_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿←-⇿⌀-⏿"
                       "️‍〰〽㊗㊙©®‼⁉™ℹ]")
_MF_A = re.I | re.A     # \b כמו ב-JavaScript: גבול מילה באנגלית בלבד
_MF_MARKS = [
    (re.compile(r"\bS(\d{1,2})\s?[ ._-]?\s?E(\d{1,3})(?:\s?-?\s?E?(\d{1,3}))?\b", _MF_A), lambda m: (int(m[1]), int(m[2]))),
    (re.compile(r"\b(\d{1,2})x(\d{1,3})\b", _MF_A), lambda m: (int(m[1]), int(m[2]))),
    (re.compile(r"(?:^|[\s\-(\[])עונה\s*(\d{1,2})\s*[,\-–:]?\s*(?:פרק|פ'?|ep\.?)\s*(\d{1,3})", re.I), lambda m: (int(m[1]), int(m[2]))),
    (re.compile(r"(?:^|[\s\-(\[])ע['׳]?\s?(\d{1,2})\s*[,\-–:]?\s*פ['׳]?\s?(\d{1,3})(?!\d)"), lambda m: (int(m[1]), int(m[2]))),
    (re.compile(r"(?:^|[\s\-(\[])עונה\s+(" + _MF_HN + r")\s*[,\-–:]?\s*פרק\s*(\d{1,3})"), lambda m: (_MF_HEB_NUM.get(m[1]) or 1, int(m[2]))),
    (re.compile(r"\bSeason\s?(\d{1,2})\s*[,\-–:]?\s*(?:Episode|Ep\.?|E)\s?(\d{1,3})\b", _MF_A), lambda m: (int(m[1]), int(m[2]))),
    (re.compile(r"(?:^|[\s\-(\[])פרק\s*(\d{1,3})(?!\d)"), lambda m: (None, int(m[1]))),
    (re.compile(r"(?:^|[\s\-(\[])פ['׳]?\s?(\d{1,3})(?!\d)(?!\s*(?:ש|דק))"), lambda m: (None, int(m[1]))),
    (re.compile(r"\b(?:Episode|Ep\.?|E)\s?(\d{1,3})\b", _MF_A), lambda m: (None, int(m[1]))),
]
_MF_SEASON_ONLY = [
    (re.compile(r"(?:^|[\s\-(\[])עונה\s*(\d{1,2})(?!\d)"), lambda m: int(m[1])),
    (re.compile(r"(?:^|[\s\-(\[])עונה\s+(" + _MF_HN + r")"), lambda m: _MF_HEB_NUM.get(m[1]) or 1),
    (re.compile(r"(?:^|[\s\-(\[])ע['׳]\s?(\d{1,2})(?!\d)"), lambda m: int(m[1])),
    (re.compile(r"\bSeason\s?(\d{1,2})\b", _MF_A), lambda m: int(m[1])),
    (re.compile(r"\bS(\d{1,2})\b", _MF_A), lambda m: int(m[1])),
]
_MF_YEAR = re.compile(r"(?:^|[\s(\[.\-])((?:19[3-9]|20[0-4])\d)(?=$|[\s)\].\-])")
_MF_QUAL = re.compile(r"\b(?:480p|720p|1080p|2160p|4k|hdtv|web-?dl|webrip|bluray|brrip|dvdrip|x26[45]|h\.?26[45]|hevc)\b", _MF_A)


def _mf_tidy(s) -> str:
    s = str(s or "")
    s = re.sub(r"https?://\S+|t\.me/\S+|www\.\S+", " ", s, flags=re.I)
    s = re.sub(r"@\w+", " ", s)
    s = re.sub(r"#\w+", " ", s)
    s = _MF_EMOJI.sub(" ", s)
    s = re.sub(r"[‎‏‪-‮]", "", s)
    s = re.sub(r"([^\W\d_])[._](?=[^\W_])", r"\1 ", s)
    s = re.sub(r"(\d)[._](?=[^\W\d_])", r"\1 ", s)
    s = re.sub(r"_+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _mf_clean_title(t: str) -> str:
    s = " " + t + " "
    s = re.sub(r"\[[^\]]*\]", " ", s)
    s = re.sub(r"\{[^}]*\}", " ", s)
    s = re.sub(r"\((?![^)]*\b(?:19|20)\d\d\b)[^)]*\)", " ", s)
    s = re.sub(r"[()]", " ", s)
    s = re.sub(r"[|•·~\"“”„«»]+", " ", s)
    s = re.sub(r"\s[-–—:,.]+\s", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    words = [w for w in s.split(" ") if w and w.lower() not in _MF_JUNK]
    return re.sub(r"^[-–—:,.\s]+|[-–—:,.\s]+$", "", " ".join(words)).strip()


def _mf_parse(name, caption="") -> dict:
    """→ {title, year, season, episode, series}. שם גנרי ("video_123.mp4") → השורה הראשונה של הכיתוב."""
    base = _MF_VIDEO_EXT.sub("", str(name or ""))
    generic = (not base) or bool(re.fullmatch(r"(video|video_note|file|voice|audio|media|direct|image|photo)[ _-]?\d*", base, re.I)) \
        or not re.search(r"[^\W\d_]{2}", base)
    cap = [x.strip() for x in str(caption or "").split("\n") if x.strip()]
    if generic and cap:
        base = cap[0]
    text = _mf_tidy(base)
    cap_text = _mf_tidy(" ".join(cap[:3]))
    s = e = None
    at = -1
    for src in (text, cap_text):
        for rx, fn in _MF_MARKS:
            m = rx.search(src)
            if m:
                s, e = fn(m)
                if src == text:
                    at = m.start()
                break
        if e is not None:
            break
    if s is None:
        for src in (text, cap_text):
            for rx, fn in _MF_SEASON_ONLY:
                m = rx.search(src)
                if m:
                    s = fn(m)
                    if src == text and (at < 0 or m.start() < at):
                        at = m.start()
                    break
            if s is not None:
                break
    year, year_at = "", -1
    ys = list(_MF_YEAR.finditer(text))
    if ys:
        year, year_at = ys[-1].group(1), ys[-1].start()
    cut = len(text)
    if at >= 0:
        cut = min(cut, at)
    if year_at > 0:
        cut = min(cut, year_at)
    q = _MF_QUAL.search(text)
    if q and q.start() > 0:
        cut = min(cut, q.start())
    title = _mf_clean_title(text[:cut])
    if not title:
        title = _mf_clean_title(re.sub(r"\b(?:S\d{1,2}E\d{1,3}|\d{1,2}x\d{1,3})\b", " ", text, flags=_MF_A))
    if not title and cap and not generic:
        t2 = _mf_parse("", caption)
        title, year = t2["title"], year or t2["year"]
    series = e is not None or (s is not None and at >= 0)
    return {"title": title, "year": year, "season": (s or 1) if series else None, "episode": e, "series": series}


_MF_STOP = {"the", "a", "an", "of", "la", "le", "el", "de", "die", "der", "and", "my", "star", "harry", "mission"}


def _mf_find_prefixes(titles) -> list:
    """תגיות מעלים: מילה/שתיים שפותחות הרבה שמות (6+) עם המשך שונה (4+)."""
    count = {}
    for t in titles:
        w = _fi_norm(t).split(" ")
        for n in (1, 2):
            if len(w) <= n:
                continue
            pre = " ".join(w[:n])
            c = count.setdefault(pre, [0, set()])
            c[0] += 1
            c[1].add(" ".join(w[n:n + 2]))
    out = [p for p, (n, rest) in count.items()
           if len(rest) >= 4 and n >= 6 and len(p) >= 3 and p.split(" ")[0] not in _MF_STOP]
    return sorted(out, key=len, reverse=True)


_MF_PFX_FILE = DATA_DIR / "name_prefixes.json"
_MF_PFX = {"titles": None, "prefixes": []}


def _mf_pfx_load():
    if _MF_PFX["titles"] is None:
        try:
            d = json.loads(_MF_PFX_FILE.read_text(encoding="utf-8"))
            _MF_PFX["titles"] = list(d.get("titles") or [])[-8000:]
            _MF_PFX["prefixes"] = list(d.get("prefixes") or [])
        except Exception:
            _MF_PFX["titles"], _MF_PFX["prefixes"] = [], []
    return _MF_PFX


def _mf_learn(titles):
    """מוסיף שמות (כפי שנקראו מהקבצים) ומחשב מחדש את תגיות המעלים."""
    P = _mf_pfx_load()
    add = [t for t in titles if t]
    if not add:
        return
    P["titles"] = (P["titles"] + add)[-8000:]
    P["prefixes"] = _mf_find_prefixes(P["titles"])
    try:
        tmp = _MF_PFX_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"titles": P["titles"], "prefixes": P["prefixes"]}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(_MF_PFX_FILE)
    except Exception as e:
        log.warning("שמירת תגיות המעלים נכשלה: %s", e)


def _mf_strip(title: str) -> str:
    """השם בלי תגית מעלה בהתחלה (נלמדת + הרשימה הקבועה _SOURCE_TAGS)."""
    t = _SOURCE_TAGS.sub("", title or "").strip() or (title or "")
    n = _fi_norm(t)
    for pre in _mf_pfx_load()["prefixes"]:
        if n.startswith(pre + " ") and len(n) > len(pre) + 2:
            rest = t.split()[len(pre.split(" ")):]
            if rest:
                return " ".join(rest)
    return t


def _mf_head(cap: str) -> str:
    try:
        return _cap_head(cap or "")
    except Exception:
        return cap or ""


def _mf_candidates(fname: str, cap: str):
    """(parse, מועמדים לחיפוש לפי סדר, שנה). קודם השם שנקרא (בלי תגית ועם),
    ואחריו המועמדים הישנים (שורות הכותרת בכיתוב, ואז שם הקובץ)."""
    p = _mf_parse(fname, _mf_head(cap))
    cands = []
    for c in (_mf_strip(p["title"]), p["title"]):
        if c and c not in cands:
            cands.append(c)
    try:
        old, oy, _t = _recognition_candidates(cap or "", fname or "")
    except Exception:
        old, oy = [], ""
    for c in old:
        if c and c not in cands:
            cands.append(c)
    return p, cands, (p["year"] or oy or "")


_MF_SERIES = {"at": 0.0, "names": set()}


def _mf_known_series() -> set:
    if time.time() - _MF_SERIES["at"] > 60:
        names = set()
        try:
            for e in load_content() + load_new_uploads():
                if e.get("series_name"):
                    names.add(_norm_series(e["series_name"]))
        except Exception:
            pass
        _MF_SERIES.update(at=time.time(), names=names)
    return _MF_SERIES["names"]


def _mf_episode(fname: str, cap: str):
    """פרק? → {series, season, episode} או None. הקורא החדש קודם, הישן כגיבוי.
    אם השם הישן כבר קיים באתר והחדש לא — נשארים עם הישן, כדי שפרק חדש לא ייפתח
    כסדרה נפרדת ליד סדרה שכבר עולה."""
    head = _mf_head(cap)
    new = None
    p = _mf_parse(fname, head)
    if p["series"] and p["episode"] is not None:
        name = _SOURCE_TAGS.sub("", p["title"]).strip()
        name = re.sub(r"[\(\[]?\s*\b(19|20)\d{2}\b\s*[\)\]]?\s*$", "", name).strip(" -–—·.")
        if len(name) >= 2:
            new = {"series": _series_alias(name), "season": p["season"] or 1, "episode": p["episode"]}
    old = None
    try:
        old = parse_episode_info(fname) or _episode_from_caption(cap or "")
    except Exception:
        old = None
    if new and old and _norm_series(new["series"]) != _norm_series(old["series"]):
        known = _mf_known_series()
        if _norm_series(old["series"]) in known and _norm_series(new["series"]) not in known:
            new["series"] = old["series"]
    return new or old


async def _mf_recognize(caption: str, fname: str):
    """(query, options, year, is_trailer) — כמו recognize_media, עם ההתאמה הבטוחה ראשונה.
    ההתאמה (ציון דמיון + שנה, ראה _fi_best) מסומנת sure=True. אחריה שאר
    התוצאות של החיפוש הרגיל, לבחירה ידנית."""
    caption = caption or ""
    is_trailer = bool(_TRAILER_RE.search(caption))
    p, cands, year = _mf_candidates(fname or "", caption)
    try:
        _mf_learn([p["title"]])
    except Exception:
        pass
    kind = "tv" if p["series"] else "movie"
    best, down = (None, False)
    if cands:
        best, down = await _fi_best(kind, cands, year)
        if not best and not down:
            best, down = await _fi_best("movie" if kind == "tv" else "tv", cands, year)
    rest, query = [], (cands[0] if cands else clean_name(fname or ""))
    for q in cands[:3]:
        rest = await tmdb_search(q, year)
        if rest:
            query = q
            break
    if best:
        best = dict(best, sure=True)
        query = cands[0]
        rest = [best] + [o for o in rest if not (o.get("tmdb_id") == best["tmdb_id"] and o.get("type") == best["type"])]
    return query, rest[:6], year, is_trailer


# [fast_import] ייבוא מהיר ומדויק ממאגרים.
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

    _movie_cache: dict = {}

    async def _movie_lookup(cands, year):
        # קבצים של אותו סרט (איכויות שונות) → חיפוש אחד
        key = (_fi_norm(cands[0]), year or "")
        if key not in _movie_cache:
            _movie_cache[key] = asyncio.ensure_future(_movie_lookup1(cands, year))
        try:
            return await _movie_cache[key]
        except Exception as e:
            log.warning("import: חיפוש סרט ב-TMDB נכשל: %s", e)
            return None

    async def _movie_lookup1(cands, year):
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

    async def recognize(it):
        cap, fname, ep = it["cap"], it["fname"], it["ep"]
        try:
            _p, cands, ryear = _mf_candidates(fname, cap)       # [mf_names]
        except Exception:
            cands, ryear = [clean_name(fname)], ""
        it["ryear"] = ryear
        it["cands"] = cands
        if ep:
            extra = [_mf_strip(ep["series"])] + cands
            it["match"] = await _series_lookup(ep["series"], extra, ryear)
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
        # [mf_names] לומדים את תגיות המעלים של המאגר הזה (מילה/שתיים שפותחות
        # הרבה שמות) מ-3000 ההודעות האחרונות — קריאת רשימה בלבד, מהיר.
        _import["msg"] = f"לומד את שמות הקבצים במקור {source}..."
        try:
            _peek = []
            async for _m in client.get_chat_history(source, limit=3000):
                _md = _m.video or _m.document
                if _md:
                    _peek.append(_mf_parse(getattr(_md, "file_name", "") or "", _mf_head(_m.caption or ""))["title"])
            _mf_learn(_peek)
        except Exception as e:
            log.warning("import: לימוד תגיות נכשל: %s", e)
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
                ep = _mf_episode(fname, cap)          # [mf_names]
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
st = FI_START if s.count(FI_START) == 1 else START
if s.count(st) != 1 or s.count(END) != 1 or s.index(st) > s.index(END):
    sys.exit("❌ פונקציית הייבוא לא נמצאה בגרסה הצפויה — לא נגעתי בכלום")
a, b = s.index(st), s.index(END)
new = s[:a] + BLOCK + "\n" + s[b:]
for old, rep in EDITS:
    if new.count(old) != 1:
        sys.exit("❌ לא מצאתי בדיוק פעם אחת: %r — לא נגעתי בכלום" % old.strip()[:70])
    new = new.replace(old, rep, 1)
tmp = P + ".tmp_mf.py"
open(tmp, "w", encoding="utf-8").write(new)
try: py_compile.compile(tmp, doraise=True)
except py_compile.PyCompileError as e: os.remove(tmp); sys.exit(f"❌ לא מתקמפל — לא נגעתי בכלום\n{e}")
shutil.copy2(P, BAK); shutil.copymode(P, tmp); os.replace(tmp, P)
print("✅ זיהוי חדש בייבוא ובבוט ההעלאה + ייבוא מהיר (גיבוי: %s)" % BAK)
if os.path.exists(A):
    h = open(A, encoding="utf-8").read()
    if A_OLD in h:
        shutil.copy2(A, ABAK); open(A, "w", encoding="utf-8").write(h.replace(A_OLD, A_NEW, 1))
        print("✅ פאנל: קבצים לדקה עד 600 (ברירת מחדל 60)")
    elif A_NEW in h: print("✅ פאנל כבר מעודכן")
    else: print("ℹ️ שדה הקצב בפאנל לא בגרסה הצפויה — דילגתי")
