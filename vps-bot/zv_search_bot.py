# -*- coding: utf-8 -*-
"""
zv_search_bot — בוט חיפוש אישי. הבעלים, ומי שהוא אישר בתפריט המנהל (/admin).

כותבים לבוט שם של סדרה/סרט ←
  1. מחפשים ברשימת הקבצים השמורה (zv_search_index) של *כל* הקבוצות והערוצים שכל
     החשבונות המחוברים (pool, kind=user) חברים בהם, כולל ארכיון, וביחד איתה
     בחיפוש הכללי של טלגרם, שמביא גם מה שעלה הרגע. לוקח שניות.
     ‎/full — הסריקה הישנה, קבוצה-קבוצה. בלי הרשימה (SB_INDEX=0) זו הדרך היחידה.
  2. התאמה מדויקת לשם; כפילויות יורדות; לכל פרק נבחרת הגרסה הטובה.
  3. השליחה לפי הסדר: עונה 1 פרק 1, 2, 3 … עונה 2 …
     חשבון מעביר את הקובץ לבוט, והבוט שולח אותו למי שביקש. שום דבר לא יורד לשרת.
     ההעברה נמחקת מיד מהצ'אט של החשבון המעביר, כדי שבעל החשבון לא יראה חיפושים של אחרים.

גבולות: המתנה שטלגרם מבקש (FloodWait) מכובדת; קבוצה שחסמה העברות — מדלגים
ומחפשים את אותו פרק במקום אחר. ההתקדמות נשמרת: אחרי restart ממשיכים מאותו פרק.

כל משתמש הוא Session נפרד (תור, עצירה והתקדמות משלו), והכל נשלח רק אליו.
החיפוש רץ אחד-אחד, וההעברות מתחלפות בין המשתמשים, כדי לא להעמיס על החשבונות.

הגדרות (לא ב-git): DATA_DIR/search_bot.json  {"token": "...", "owner": 123}
משתמשים:           DATA_DIR/search_bot_users.json
"""
import asyncio
import functools
import json
import os
import re
import sqlite3
import time
import unicodedata
from collections import Counter, defaultdict

VEXT = (".mkv", ".mp4", ".m4v", ".avi", ".mov", ".wmv", ".flv", ".webm", ".ts", ".m2ts", ".mts",
        ".mpg", ".mpeg", ".vob", ".3gp", ".ogv", ".divx", ".xvid", ".rm", ".rmvb", ".asf", ".f4v")
CHATS_TTL = 6 * 3600
LIVE_WAIT = float(os.environ.get("SB_LIVE_WAIT", "4"))     # כמה לחכות לחיפוש הכללי כשהרשימה מלאה
BUILD_WAIT = float(os.environ.get("SB_BUILD_WAIT", "12"))  # וכשהיא עוד בבנייה
CHECK_WAIT = float(os.environ.get("SB_CHECK_WAIT", "6"))   # בדיקה שהקבצים עוד קיימים, לפני שליחה
SCAN_GAP = float(os.environ.get("SB_SCAN_GAP", "0.7"))     # בין בקשות חיפוש, לכל חשבון
FWD_GAP = float(os.environ.get("SB_FWD_GAP", "12"))        # בין העברות, לכל חשבון
SEND_GAP = float(os.environ.get("SB_SEND_GAP", "1.2"))     # בין הודעות של הבוט לבעלים
BATCH = 10
MAX_PER_CHAT = 3000
READY_MAX = float(os.environ.get("SB_READY_MAX", "480"))   # כמה לחכות לחשבונות אחרי restart
MAX_PENDING = 50                                           # בקשות אישור פתוחות
GUEST_QUEUE = 3                                            # חיפושים בתור, למשתמש שאינו הבעלים
PAGE = 8
HELP = ("כתוב לי שם של סדרה או סרט ואני אחפש ואשלח לך לפי הסדר.\n\n"
        "אפשר גם:\n• פאודה עונה 2\n• פאודה עונה 2 פרק 3-10\n• פאודה 720\n• שם מדובב\n"
        "• פאודה / Fauda — שני שמות ביחד, כדי למצוא גם קבצים באנגלית\n\n"
        "/stop — עוצר את מה שרץ עכשיו\n/status — מה הבוט עושה עכשיו\n"
        "/full ואז השם — חיפוש יסודי ואיטי, קבוצה-קבוצה")

# ── זיהוי שם / עונה / פרק ────────────────────────────────────────────────────
_ORD = {"ראשונה": 1, "שניה": 2, "שנייה": 2, "שלישית": 3, "רביעית": 4, "חמישית": 5, "שישית": 6,
        "שביעית": 7, "שמינית": 8, "תשיעית": 9, "עשירית": 10}
_NOHE = r"(?<![א-ת])"
_SE = [
    re.compile(r"(?<![a-z0-9])s(?:eason)?\s*0*(\d{1,2})[\s\-·,]*e(?:p(?:isode)?)?\s*0*(\d{1,4})", re.I),
    re.compile(r"(?<![\dx])(\d{1,2})x0*(\d{1,3})(?![\dx])", re.I),
    re.compile(_NOHE + r"ע(?:ונה)?\s*0*(\d{1,2})[^\dא-ת]{0,8}פ(?:רק(?:ים)?)?\s*0*(\d{1,4})"),
]
_ES = re.compile(_NOHE + r"פ(?:רק)?\s*0*(\d{1,4})[^\dא-ת]{0,8}ע(?:ונה)?\s*0*(\d{1,2})(?!\d)")
_E = re.compile(_NOHE + r"פ(?:רק(?:ים)?)?\s*0*(\d{1,4})(?!\d)|(?<![a-z])ep(?:isode)?\s*0*(\d{1,4})(?!\d)", re.I)
_S = re.compile(_NOHE + r"ע(?:ונה)?\s*0*(\d{1,2})(?!\d)|(?<![a-z])s(?:eason)?\s*0*(\d{1,2})(?!\d)", re.I)
_YEAR = re.compile(r"(?<!\d)(19[3-9]\d|20[0-4]\d)(?!\d)")
_EXTRA = re.compile(r"טריילר|קדימון|(?<![a-z])(?:trailer|teaser|promo)(?![a-z])", re.I)
_NOISE = re.compile(
    _NOHE + r"(?:הסדרה|סדרה|הסרט|סרט|מדובב(?:ת)?|מתורגמ?ת?|מתורגם|דיבוב|תרגום|מובנה|כתוביות|לעברית|"
    r"בעברית|עברית|איכות|המלאה|המלא|מלאה|מלא|לצפייה|לצפיה|ישירה|להורדה|שם|חדש)(?![א-ת])")
_BIDI = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")


def _pre(s):
    s = _BIDI.sub("", str(s or ""))
    s = re.sub(r"\.(?:mkv|mp4|m4v|avi|mov|wmv|flv|webm|ts|mpe?g|3gp|vob)\b", " ", s, flags=re.I)
    s = s.replace("_", " ").replace("–", "-").replace("—", "-").replace("־", "-")
    s = re.sub(r"['\"׳״’`]", "", s)
    s = re.sub(r"\.", " ", s)
    return re.sub(r"(?<![א-ת])עונה\s+(" + "|".join(_ORD) + r")(?![א-ת])",
                  lambda m: f"עונה {_ORD[m.group(1)]}", s)


def norm(s):
    s = unicodedata.normalize("NFKD", _pre(s)).lower()
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^0-9a-zא-ת]+", " ", s)).strip()


def _no_year(n):
    w = [t for t in n.split() if not re.fullmatch(r"19[3-9]\d|20[0-4]\d", t)]
    return " ".join(w) or n


def find_ep(text):
    """(עונה או None, פרק, פרק-אחרון, תחילת הסימון) או None."""
    t = _pre(text)
    m = None
    for rx in _SE:
        m = rx.search(t)
        if m:
            s, e, a, b = int(m[1]), int(m[2]), m.start(), m.end()
            break
    if not m:
        m = _ES.search(t)
        if m:
            s, e, a, b = int(m[2]), int(m[1]), m.start(), m.start()
    if not m:
        m = _E.search(t)
        if not m:
            return None
        e, a, b = int(m[1] or m[2]), m.start(), m.end()
        ms = _S.search(t)
        s = int(ms[1] or ms[2]) if ms else None
        if ms:
            a = min(a, ms.start())
    last = e
    m2 = re.match(r"\s*[-+&]\s*(?:e|פ(?:רק)?)?\s*0*(\d{1,4})(?!\d)", t[b:], re.I) if b > a else None
    if m2 and int(m2[1]) == e + 1:
        last = e + 1
    return s, e, last, a


def _runs(n):
    """מפצל שם דו-לשוני: 'פאודה 2 fauda 2' → ['פאודה 2', 'fauda 2']."""
    out, cur, kind = [], [], None
    for t in n.split():
        k = "h" if re.search(r"[א-ת]", t) else "l" if re.search(r"[a-z]", t) else None
        if k and kind and k != kind:
            out.append(" ".join(cur)); cur = []
        kind = k or kind
        cur.append(t)
    if cur:
        out.append(" ".join(cur))
    return out if len(out) > 1 else []


class Parser:
    def __init__(self, clean=None):
        self.clean = clean or (lambda s: s)
        self._seg = functools.lru_cache(8192)(self._title)  # אותן שורות חוזרות באלפי קבצים

    def _title(self, seg):
        t = _pre(seg)
        ep = find_ep(seg)
        if ep:
            t = t[:ep[3]]
        t = re.sub(r"\[[^\]]*\]", " ", t)
        try:
            c = self.clean(t) or ""
        except Exception:
            c = t
        n = norm(_NOISE.sub(" ", c))
        n = _no_year(re.sub(r"(?<!\S)(?:\d{3,4}p|4k|fhd|uhd|hd|hevc|x26[45]|web dl|webrip|bluray)(?!\S)", " ", n))
        n = re.sub(r"\s+", " ", n).strip()
        return [x for x in [n] + _runs(n) if x]

    def titles(self, text):
        out = []
        for seg in re.split(r"[\n|•/]+", str(text or ""))[:14]:
            for x in self._seg(seg) if seg.strip() else ():
                if x not in out:
                    out.append(x)
        return out

    @staticmethod
    def exact(titles, q):
        for t in titles:
            if t == q:
                return True
            # תגית מקור קצרה לפני השם, למשל "ז מ"
            if t.endswith(" " + q):
                pre = t[:-len(q)].split()
                if len(pre) <= 3 and all(len(w) <= 2 and w.isalpha() for w in pre):
                    return True
        return False


def quality(text, height=0):
    m = re.search(r"(?<!\d)(2160|1440|1080|720|576|540|480|360|240)\s*p?(?!\d)", str(text or ""), re.I)
    if m:
        return int(m[1])
    if re.search(r"(?<![a-z])4k(?![a-z])", str(text or ""), re.I):
        return 2160
    for h in (2160, 1080, 720, 480, 360):
        if height and height >= h * 0.72:
            return h
    return 0


def _qrank(q, want=0):
    if want and q == want:
        return 100
    return {1080: 9, 720: 8, 1440: 7, 2160: 6, 0: 5, 576: 4, 540: 4, 480: 3, 360: 2, 240: 1}.get(q, 0)


def parse_query(text):
    """'פאודה עונה 2 פרק 3-10 720' → שם, עונה, טווח פרקים, איכות, שנה, דיבוב.
    'פאודה / Fauda עונה 2' → שני שמות לאותו דבר."""
    parts = [x.strip() for x in re.split(r"\s*[/|\n]\s*", str(text)) if x.strip()]
    qs = [_parse_one(x) for x in parts[:4]] or [_parse_one("")]
    r = qs[0]
    for x in qs[1:]:
        for k in ("season", "ep", "quality", "dub", "year"):
            r[k] = r[k] if r[k] not in (None, 0) else x[k]
    r["alts"] = list(dict.fromkeys(x["title"] for x in qs if x["title"]))
    r["find"] = list(dict.fromkeys(f for x in qs for f in x["find"] if f))
    return r


def _parse_one(text):
    t = _pre(text).strip()
    r = {"season": None, "ep": None, "quality": 0, "dub": None, "year": None}
    m = re.search(r"(?<!\d)(2160|1080|720|480|360)p?(?!\d)\s*$", t, re.I)
    if m and t[:m.start()].strip():
        r["quality"] = int(m[1]); t = t[:m.start()]
    if re.search(r"(?<![א-ת])מדובב(?:ת)?(?![א-ת])", t):
        r["dub"] = True
    elif re.search(r"(?<![א-ת])(?:מתורגמת|מתורגם|כתוביות|תרגום)(?![א-ת])", t):
        r["dub"] = False
    t2 = re.sub(r"(?<![א-ת])(?:מדובבת|מדובב|מתורגמת|מתורגם|כתוביות|תרגום)(?![א-ת])", " ", t)
    t = t2 if t2.strip() else t
    ep = find_ep(t)
    if ep and ep[3] > 0:
        r["season"] = ep[0]
        m = _E.search(t) or _SE[0].search(t)
        tail = t[m.start():] if m else t[ep[3]:]
        nums = re.search(r"(\d{1,4})\s*(?:-|עד(?:\s*פרק)?)\s*(\d{1,4})", tail)
        r["ep"] = (int(nums[1]), int(nums[2])) if nums and int(nums[2]) >= int(nums[1]) else (ep[1], ep[2])
        t = t[:ep[3]]
    else:
        m = _S.search(t)
        if m and m.start() > 0:
            r["season"] = int(m[1] or m[2]); t = t[:m.start()]
    y = _YEAR.search(t)
    if y and (t[:y.start()] + t[y.end():]).strip():
        r["year"] = int(y[1]); t = t[:y.start()] + " " + t[y.end():]
    r["raw"] = re.sub(r"\s+", " ", re.sub(r"[()\[\]]", " ", t)).strip(" -,")
    r["title"] = norm(r["raw"])
    # לחיפוש בטלגרם: גם הכתיב המקורי עם גרשיים (תאג"ד), כי שם החיפוש הוא לפי מילים
    left, orig = r["raw"].split(), []
    for w in _BIDI.sub("", str(text)).split():
        p = _pre(w).strip(" ()[]-,")
        if p and p in left:
            left.remove(p); orig.append(w.strip("()[],"))
    r["find"] = [r["raw"]] + ([" ".join(orig)] if orig and not left and " ".join(orig) != r["raw"] else [])
    return r


def ranges(nums):
    out, nums = [], sorted(set(nums))
    i = 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(str(nums[i]) if i == j else f"{nums[i]}–{nums[j]}")
        i = j + 1
    return ", ".join(out)


def media_of(m):
    """המדיה אם זו הודעת וידאו (גם mkv/avi שנשלח כקובץ), אחרת None."""
    v = getattr(m, "video", None)
    if v:
        return v
    d = getattr(m, "document", None)
    if not d:
        return None
    mt = str(getattr(d, "mime_type", "") or "").lower()
    if mt.startswith("video/") or "matroska" in mt or mt == "application/vnd.rn-realmedia":
        return d
    return d if str(getattr(d, "file_name", "") or "").lower().endswith(VEXT) else None


def make_hit(parser, m, chat, basic_acct, chat_title):
    md = media_of(m)
    if md is None:
        return None
    fn = str(getattr(md, "file_name", "") or "")
    cap = str(getattr(m, "caption", "") or "")
    both = fn + "\n" + cap
    if _EXTRA.search(both):
        return None
    ep = None
    for t in [fn] + cap.split("\n")[:8] + [cap]:
        ep = find_ep(t) if t else None
        if ep:
            if ep[0] is None:                          # הפרק במקום אחד והעונה באחר
                ms = _S.search(_pre(both))
                ep = (int(ms[1] or ms[2]) if ms else None,) + ep[1:]
            break
    y = _YEAR.search(both)
    return {"chat": chat, "msg": m.id, "acct": basic_acct, "ct": chat_title,
            "uid": str(getattr(md, "file_unique_id", "") or f"{chat}:{m.id}"),
            "titles": parser.titles(fn) + parser.titles(cap),
            "s": ep[0] if ep else None, "e": ep[1] if ep else None, "e2": ep[2] if ep else None,
            "q": quality(both, int(getattr(md, "height", 0) or 0)),
            "size": int(getattr(md, "file_size", 0) or 0),
            "dub": bool(re.search(r"(?<![א-ת])מדובב|hebdub", both, re.I)),
            "year": int(y[1]) if y else None, "bare": not (parser.titles(fn) or parser.titles(cap))}


def organize(hits, q):
    """מחלק לתוצאות מדויקות (סדרה / סרטים לפי שנה) ולשמות דומים."""
    names = [_no_year(x) for x in q.get("alts") or [q["title"]]]
    ser, mov, near = [], [], {}
    for h in hits:
        ok = any(Parser.exact(h["titles"], t) for t in names)
        if not ok and h.get("home") and h["e"] is not None:
            # ערוץ שכולו הסדרה הזו: "פרק 5" בלי שם, או שם הפרק בלבד
            ok = h["bare"] or not any(len(x) > 1 for x in h["titles"])
        if ok:
            (ser if h["e"] is not None else mov).append(h)
            continue
        c = [x for x in h["titles"] if any(f" {t} " in f" {x} " for t in names)]
        if c:
            k = min(c, key=len)
            if len(k) <= 70:
                near.setdefault(k, []).append(h)
    if q.get("year"):
        mov = [h for h in mov if h["year"] in (q["year"], None)]
    return ser, mov, near


def _cands(vs, want_q, dub):
    vs = sorted(vs, key=lambda h: (h["dub"] == dub, not h.get("prot"), _qrank(h["q"], want_q), h["size"]), reverse=True)
    out, seen = [], set()
    for h in vs:                                       # אותו קובץ בכמה קבוצות = חלופות
        k = (h["chat"], h["msg"])
        if k in seen or h.get("prot"):
            continue
        seen.add(k)
        out.append({"chat": h["chat"], "msg": h["msg"], "acct": h["acct"], "uid": h["uid"]})
    return out[:8]


def plan_series(ser, q, name):
    if q["season"] is not None:
        ser = [h for h in ser if (h["s"] or 1) == q["season"]]
    if q["ep"]:
        ser = [h for h in ser if q["ep"][0] <= h["e"] <= q["ep"][1]]
    eps = {}
    for h in ser:
        eps.setdefault((1 if h["s"] is None else h["s"], h["e"]), []).append(h)
    # קובץ כפול (1-2) מיותר אם שני הפרקים קיימים בנפרד
    dub = q["dub"]
    if dub is None:
        n = Counter()
        for vs in eps.values():
            for d in {h["dub"] for h in vs}:
                n[d] += 1
        dub = n[True] > n[False]
    items, covered, blocked = [], set(), []
    for k in sorted(eps):
        if k in covered:
            continue
        vs = eps[k]
        single = [h for h in vs if h["e2"] == h["e"]]
        if single:
            vs = single
        c = _cands(vs, q["quality"], dub)
        last = max(h["e2"] for h in vs)
        covered.update({k, (k[0], last)})
        if not c:
            blocked.append(k)
            continue
        e = str(k[1]) if last == k[1] else f"{k[1]}-{last}"
        items.append({"label": f"{name} · עונה {k[0]} · פרק {e}", "s": k[0], "c": c})
    return items, covered, blocked


def series_summary(covered):
    by = {}
    for s, e in covered:
        by.setdefault(s, []).append(e)
    out = []
    for s in sorted(by):
        miss = [e for e in range(1, max(by[s])) if e not in by[s]]
        out.append(f"עונה {s}: פרקים {ranges(by[s])}" + (f"  (לא מצאתי: {ranges(miss)})" if miss else ""))
    return "\n".join(out)


def ago(t):
    m = int((time.time() - (t or 0)) // 60)
    return "עכשיו" if m < 2 else f"לפני {m} דק׳" if m < 90 else f"לפני {m // 60} שעות" if m < 2880 else f"לפני {m // 1440} ימים"


# ── משתמש אחד ────────────────────────────────────────────────────────────────
class Session:
    """מה ששייך למשתמש אחד. כל השאר (חשבונות, קבוצות, הבוט) משותף ונלקח מ-core."""

    def __init__(self, core, uid, job=None):
        self.core, self.uid, self.job = core, int(uid), job
        self.queue = asyncio.Queue()
        self.stop, self.busy, self.picks, self.task = False, "", {}, None

    def __getattr__(self, k):                           # רק למה שלא מוגדר כאן
        if k == "core":
            raise AttributeError(k)
        return getattr(self.core, k)

    @property
    def is_owner(self):
        return self.uid == self.core.owner

    # · סריקה
    async def scan(self, q, say, full=False):
        """חיפוש אחד בכל פעם, גם כשכמה משתמשים כותבים ביחד."""
        got = asyncio.ensure_future(self.scan_lock.acquire())
        try:
            while not got.done():
                await asyncio.wait([got], timeout=3)
                if self.stop and not got.done():
                    return [], 0, 0
                if not got.done():
                    await say("⏳ רץ עכשיו חיפוש אחר. החיפוש שלך הבא בתור.", stop=True)
            if full or not self.index:
                return await self._scan(q, say)
            try:
                return await self._quick(q, say)
            except sqlite3.Error as ex:                 # הרשימה נפגעה — עדיין עונים, בדרך הישנה
                self.log.warning("search_bot: רשימת הקבצים: %s", ex)
                return await self._scan(q, say)
        finally:
            if got.done() and not got.cancelled():
                self.scan_lock.release()
            else:
                got.cancel()

    async def _quick(self, q, say):
        """מהרשימה השמורה + החיפוש הכללי של טלגרם, במקביל."""
        ix = self.index
        ix.fg += 1                                      # הבנייה ברקע מפנה את הדרך
        live = []
        try:
            await self.load_chats(say)
            chats = {k: c for k, c in self.chats.items() if self.is_owner or not c["basic"]}
            names, whole, hits = [_no_year(x) for x in q["alts"]], ix.complete, {}
            live = [asyncio.create_task(self._global(b, q, chats, hits)) for b in self.accounts()]
            if not whole:                               # ערוץ שכולו הסדרה הזו ועוד לא נסרק — עכשיו
                accts = {b["name"]: b for b in self.accounts()}
                home = [k for k, c in chats.items() if not ix.finished(k)
                        and any(f" {t} " in f" {norm(c['title'])} " for t in names)][:12]
                for i, k in enumerate(home):
                    ns = [n for n in chats[k]["accts"] if n in accts]
                    if ns:
                        live.append(asyncio.create_task(ix.crawl(accts[ns[i % len(ns)]], k, 30, fg=True)))
            end = time.time() + (LIVE_WAIT if whole else BUILD_WAIT)
            while live and time.time() < end and not self.stop and any(not t.done() for t in live):
                await asyncio.wait(live, timeout=max(0.05, min(1, end - time.time())))
                await say(f"🔎 מחפש «{q['raw']}»… נמצאו עד עכשיו {len(hits)}", stop=True)
            found = await ix.search(names, chats)       # אחרי ה-home, כדי לכלול גם אותו
            for k, h in hits.items():
                found.setdefault(k, h)
            return list(found.values()), len(chats), 0
        finally:
            ix.fg -= 1
            for t in live:
                t.cancel()

    async def _global(self, b, q, chats, hits):
        from pyrogram import enums

        async def one(query, f):
            async for m in b["client"].search_global(query, filter=f, limit=1000):
                c = chats.get(int(m.chat.id)) if m.chat else None
                if c is None:
                    continue
                h = make_hit(self.parser, m, int(m.chat.id), b["name"] if c["basic"] else None, c["title"])
                if h:
                    h["prot"] = c["prot"] or bool(getattr(m, "has_protected_content", False))
                    hits.setdefault((h["chat"], h["msg"]), h)
        got = await asyncio.gather(*(one(x, f) for x in q["find"] for f in (
            enums.MessagesFilter.VIDEO, enums.MessagesFilter.DOCUMENT)), return_exceptions=True)
        for ex in got:
            if isinstance(ex, Exception):
                self.log.info("search_bot: חיפוש כללי דרך %s: %s: %s", b["name"], type(ex).__name__, ex)

    async def verify(self, items):
        """לפני שליחה: הקובץ שנבחר עוד קיים? מה שנמחק יורד, והפרק עובר לעותק הבא. מוגבל בזמן."""
        accts = {b["name"]: b for b in self.accounts()}
        ok, end = set(), time.time() + CHECK_WAIT

        async def ask(b, chat, cs):
            try:
                ms = await b["client"].get_messages(chat, [c["msg"] for c in cs], replies=0)
            except Exception as ex:                     # לא הצלחנו לבדוק — משאירים, השליחה תחליט
                self.log.info("search_bot: בדיקת קבצים ב-%s: %s", chat, ex)
                return [], cs
            live = {m.id: str(getattr(media_of(m), "file_unique_id", "") or "") for m in ms or [] if media_of(m)}
            bad = [c for c in cs if live.get(c["msg"]) not in (c["uid"], f"{chat}:{c['msg']}")
                   and not (c["msg"] in live and not live[c["msg"]])]
            return bad, cs
        while time.time() < end and not self.stop:
            by = defaultdict(list)
            for it in items:
                if it["c"] and (it["c"][0]["chat"], it["c"][0]["msg"]) not in ok:
                    by[it["c"][0]["chat"]].append(it["c"][0])
            jobs, use = [], Counter()
            for chat, cs in by.items():
                c = self.chats.get(chat) or {"accts": []}
                ns = [n for n in ([cs[0]["acct"]] if cs[0]["acct"] else c["accts"]) if n in accts]
                if not ns:
                    ok.update((c["chat"], c["msg"]) for c in cs)
                    continue
                n = min(ns, key=lambda x: use[x])
                use[n] += 1
                jobs += [asyncio.create_task(ask(accts[n], chat, cs[i:i + 100])) for i in range(0, len(cs), 100)]
            if not jobs:
                return
            done, late = await asyncio.wait(jobs, timeout=max(0.1, end - time.time()))
            for t in late:
                t.cancel()
            gone = set()
            for t in done:
                bad, cs = t.result()
                gone.update((c["chat"], c["msg"]) for c in bad)
                ok.update((c["chat"], c["msg"]) for c in cs)
            if gone:
                self.log.info("search_bot: %d קבצים כבר לא קיימים, עוברים לעותק הבא", len(gone))
                await asyncio.to_thread(self.index.db.drop, list(gone))
                for it in items:
                    it["c"] = [c for c in it["c"] if (c["chat"], c["msg"]) not in gone]

    async def _scan(self, q, say):
        await self.load_chats(say)
        accts = {b["name"]: b for b in self.accounts()}
        todo = {}
        for cid, c in self.chats.items():
            if c["basic"] and not self.is_owner:
                continue                                # קבוצות פרטיות קטנות (משפחה, חברים) — רק לבעלים
            todo[cid] = [n for n in c["accts"] if n in accts]
        todo = {k: v for k, v in todo.items() if v}
        total, done, failed, hits = len(todo), [0], [], {}
        names = [_no_year(x) for x in q["alts"]]
        from pyrogram import enums
        filters_ = (enums.MessagesFilter.VIDEO, enums.MessagesFilter.DOCUMENT)
        active = set(accts)

        def add(cid, m, home):
            c = self.chats[cid]
            h = make_hit(self.parser, m, cid, c["accts"][0] if c["basic"] else None, c["title"])
            if h:
                h["prot"] = c["prot"] or bool(getattr(m, "has_protected_content", False))
                h["home"] = home
                hits.setdefault((cid, m.id), h)

        async def worker(name):
            cl = accts[name]["client"]
            while not self.stop:
                # קודם קבוצות שרק החשבון הזה רואה, אחר כך המשותפות
                mine = [k for k, v in todo.items() if name in v]
                if not mine:
                    return
                cid = min(mine, key=lambda k: len(todo[k]))
                who = todo.pop(cid)
                ct = f" {norm(self.chats[cid]['title'])} "
                home = any(f" {t} " in ct for t in names)
                try:
                    for f in filters_:
                        for query in (q["find"] + [""] if home else q["find"]):
                            n = 0
                            async for m in cl.search_messages(cid, query=query, filter=f, limit=MAX_PER_CHAT):
                                add(cid, m, home)
                                n += 1
                                if n % 100 == 0:
                                    await asyncio.sleep(SCAN_GAP)
                                    if self.stop:
                                        return
                            await asyncio.sleep(SCAN_GAP)
                    done[0] += 1
                except self.FloodWait as ex:
                    v = int(getattr(ex, "value", 60) or 60) + 1
                    self.log.info("search_bot: %s — טלגרם ביקש להמתין %ds בחיפוש", name, v)
                    todo[cid] = who
                    if v > 300:                         # החשבון יוצא; אחרים ממשיכים במה שהם רואים
                        active.discard(name)
                        return
                    await asyncio.sleep(v)
                except Exception as ex:
                    self.log.info("search_bot: קבוצה %s דרך %s: %s", cid, name, ex)
                    rest = [n for n in who if n != name and n in active]
                    if rest and not self.chats[cid]["basic"]:
                        todo[cid] = rest
                    else:
                        failed.append(cid)

        tasks = [asyncio.create_task(worker(n)) for n in accts]
        try:
            while any(not x.done() for x in tasks):
                await asyncio.wait(tasks, timeout=4)
                await say(f"🔎 מחפש «{q['raw']}» — {done[0]}/{total} קבוצות, {len(accts)} חשבונות\n"
                          f"נמצאו עד עכשיו {len(hits)} קבצים", stop=True)
        finally:
            for x in tasks:
                x.cancel()
        return list(hits.values()), total, len(failed) + len(todo)

    # · הודעות
    async def send(self, text, kb=None):
        for _ in range(4):
            try:
                return await self.bot.send_message(self.uid, text, reply_markup=kb)
            except self.FloodWait as ex:
                await asyncio.sleep(int(ex.value) + 1)
        return None

    def sayer(self):
        st = {"m": None, "t": 0.0, "x": ""}

        async def say(text, stop=False, final=False):
            if text == st["x"] or (st["m"] and not final and time.time() - st["t"] < 3.5):
                return
            kb = self._kb([[("⏹ עצור", "stop")]]) if stop else None
            try:
                if st["m"] is None:
                    st["m"] = await self.send(text, kb)
                else:
                    await st["m"].edit_text(text, reply_markup=kb)
                st.update(t=time.time(), x=text)
            except self.FloodWait as ex:
                st["t"] = time.time() + int(ex.value)
            except Exception:
                pass
        return say

    # · שליחה
    def _pick_acct(self, cand):
        c = self.chats.get(cand["chat"])
        if not c:
            return None, 0
        now = time.time()
        by = {b["name"]: b for b in self.accounts()}
        ns = [n for n in ([cand["acct"]] if cand["acct"] else c["accts"]) if n in by]
        if not ns:
            return None, 0
        n = min(ns, key=lambda x: (self.cool.get(x, 0) > now, self.cool.get(x, 0) if self.cool.get(x, 0) > now else 0,
                                   int(by[x].get("uid") or 0) == self.uid,
                                   self.last_fwd.get(x, 0) + FWD_GAP > now,      # פנוי עכשיו — לא מאטים
                                   self.allowed(int(by[x].get("uid") or 0)),     # ומביניהם: לא חשבון של משתמש אחר
                                   self.last_fwd.get(x, 0)))
        return by[n], max(0, self.cool.get(n, 0) - now)

    async def _relay(self, b, chat, cands):
        """חשבון מעביר לבוט. מחזיר {uid: הודעה בבוט / True אם כבר הגיע למשתמש}."""
        async with self.relay_lock[b["name"]]:          # כל חשבון מעביר למשתמש אחד בכל רגע
            return await self._relay1(b, chat, cands)

    async def _relay1(self, b, chat, cands):
        F, T = self.ns["functions"], self.ns["raw_types"]
        cl, me = b["client"], await self._uid(b)
        gap = self.last_fwd.get(b["name"], 0) + FWD_GAP - time.time()
        if gap > 0:
            await asyncio.sleep(gap)
        self.last_fwd[b["name"]] = time.time()
        rids = [cl.rnd_id() for _ in cands]
        direct = me == self.uid                         # החשבון של המשתמש עצמו: ההעברה כבר אצלו
        loop = asyncio.get_running_loop()
        if not direct:
            for c in cands:
                self.wait[(me, c["uid"])] = loop.create_future()
        try:
            r = await cl.invoke(F.messages.ForwardMessages(
                from_peer=await cl.resolve_peer(chat), to_peer=await cl.resolve_peer(self.uname),
                id=[c["msg"] for c in cands], random_id=rids, drop_author=True, silent=True))
            ok = {u.random_id: u.id for u in (getattr(r, "updates", None) or []) if isinstance(u, T.UpdateMessageID)}
            if ok and not direct:
                self.core.hide(b, list(ok.values()))
            sent = [c for c, x in zip(cands, rids) if x in ok]
            if direct:
                return {c["uid"]: True for c in sent}
            out = {}
            end = time.time() + 60
            for c in sent:
                try:
                    out[c["uid"]] = await asyncio.wait_for(asyncio.shield(self.wait[(me, c["uid"])]),
                                                           max(0.1, end - time.time()))
                except asyncio.TimeoutError:
                    pass
            return out
        finally:
            for c in cands:
                self.wait.pop((me, c["uid"]), None)

    async def _deliver(self, m, label):
        cap = str(getattr(m, "caption", "") or "")
        kw = {} if cap.strip() else {"caption": label}  # התיאור המקורי נשאר; אם אין — שם+עונה+פרק
        for _ in range(6):
            try:
                await m.copy(self.uid, **kw)
                break
            except self.FloodWait as ex:
                await asyncio.sleep(int(ex.value) + 1)
        else:
            raise RuntimeError("הבוט לא הצליח לשלוח")
        try:
            await m.delete()                            # מנקה את עותק הביניים
        except Exception:
            pass

    async def run_job(self):
        j = self.job
        await self.load_chats()
        say = self.sayer()
        n = len(j["items"])
        while j["pos"] < n and not self.stop:
            it = j["items"][j["pos"]]
            if it.get("s") is not None and it["s"] != j.get("season"):
                await self.send(f"📺 {j['name']} — עונה {it['s']}")
                j["season"] = it["s"]
            # עד BATCH פרקים רצופים מאותה קבוצה — בקשה אחת לטלגרם במקום עשר
            batch = []
            for x in j["items"][j["pos"]:j["pos"] + BATCH]:
                if not x["c"] or (batch and (x["c"][0]["chat"] != batch[0]["c"][0]["chat"]
                                             or x.get("s") != it.get("s"))):
                    break
                batch.append(x)
            if not batch:
                j["failed"].append(it["label"])
                j["pos"] += 1
                self.save()
                continue
            b, wait = self._pick_acct(batch[0]["c"][0])
            if b is None:
                for x in batch:
                    x["c"].pop(0)
                continue
            if wait > 0:
                # אם אותו פרק קיים בקבוצה אחרת שיש לה חשבון פנוי — לוקחים משם
                alt = next((k for k, c in enumerate(it["c"]) if (lambda r: r[0] and r[1] == 0)(self._pick_acct(c))), None)
                if alt:
                    it["c"].insert(0, it["c"].pop(alt))
                    continue
                await say(f"⏳ טלגרם ביקש להמתין עוד {int(wait // 60) + 1} דק׳. ממשיך לבד. ({j['pos']}/{n})", stop=True)
                await asyncio.sleep(min(wait, 10))
                continue
            await say(f"📤 שולח {j['name']} — {j['pos']}/{n}", stop=True)
            chat = batch[0]["c"][0]["chat"]
            try:
                got = await self._relay(b, chat, [x["c"][0] for x in batch])
            except self.FloodWait as ex:
                self.cool[b["name"]] = time.time() + int(getattr(ex, "value", 60) or 60) + 2
                self.log.info("search_bot: %s — FloodWait %ss בהעברה", b["name"], ex.value)
                continue
            except Exception as ex:
                txt = f"{type(ex).__name__}: {ex}"
                self.log.warning("search_bot: העברה מ-%s דרך %s: %s", chat, b["name"], txt)
                if "PEER_FLOOD" in txt or "AUTH_KEY" in txt or "DEACTIVATED" in txt:
                    self.cool[b["name"]] = time.time() + 6 * 3600
                    continue
                if "NOFORWARDS" in txt.upper() or "FORWARDS_RESTRICTED" in txt.upper():
                    for x in j["items"][j["pos"]:]:     # קבוצה חסומה להעברה — רק ממקורות אחרים
                        x["c"] = [c for c in x["c"] if c["chat"] != chat]
                else:
                    for x in batch:
                        x["c"].pop(0)
                continue
            for x in batch:                             # הבוט שולח למשתמש, אחד-אחד, לפי הסדר
                if self.stop:
                    break
                m = got.get(x["c"][0]["uid"])
                if m is None:
                    x["c"].pop(0)                       # לא הגיע — הסיבוב הבא ינסה מקור אחר לאותו פרק
                    break
                if m is not True:
                    try:
                        await self._deliver(m, x["label"])
                    except Exception as ex:
                        self.log.warning("search_bot: שליחה ל-%s: %s", self.uid, ex)
                        if re.search(r"BLOCKED|DEACTIVATED|PEER_ID_INVALID", str(ex), re.I):
                            raise                       # המשתמש חסם את הבוט — אין טעם להמשיך
                        x["c"].pop(0)
                        break
                    await asyncio.sleep(SEND_GAP)
                j["pos"] += 1
                j["sent"] += 1
                self.save()
        end = "⏹ נעצר" if self.stop else "✅ סיימתי"
        txt = f"{end}: {j['name']} — נשלחו {j['sent']} מתוך {n}"
        if j["failed"]:
            txt += "\n\nלא הצלחתי לשלוח (נחסם להעברה או נמחק):\n" + "\n".join("• " + x for x in j["failed"][:40])
        self.job = None
        self.save()
        await self.send(txt)

    async def start_items(self, name, items):
        if self.index:
            try:
                await self.verify(items)
            except Exception as ex:                     # הבדיקה היא תוספת; השליחה לא תלויה בה
                self.log.warning("search_bot: בדיקה לפני שליחה: %s: %s", type(ex).__name__, ex)
        self.job = {"name": name, "items": items, "pos": 0, "sent": 0, "failed": [], "season": None}
        self.save()
        await self.run_job()

    async def go_series(self, ser, q, foot):
        items, cov, blocked = plan_series(ser, q, q["raw"])
        if not items:
            await self.send("מצאתי את הסדרה, אבל אין פרקים שאפשר לשלוח"
                            + (" (הקבוצות חסמו העברה)." if blocked else " בעונה/בפרקים שביקשת."))
            return
        txt = f"📺 {q['raw']} — {len(items)} קבצים\n\n{series_summary(cov)}"
        if blocked:
            txt += "\n\n🔒 קיימים רק בקבוצות שחסמו העברה: " + ", ".join(f"ע{s}פ{e}" for s, e in blocked[:30])
        await self.send(txt + foot + "\n\nמתחיל לשלוח לפי הסדר.")
        await self.start_items(q["raw"], items)

    async def go_movie(self, mov, q, foot, year=None):
        dub = q["dub"] if q["dub"] is not None else (sum(h["dub"] for h in mov) * 2 > len(mov))
        c = _cands(mov, q["quality"], dub)
        name = q["raw"] + (f" ({year})" if year else "")
        if not c:
            await self.send(f"מצאתי את {name}, אבל רק בקבוצות שחסמו העברה.")
            return
        await self.send(f"🎬 {name}{foot}\n\nשולח את הגרסה הכי טובה שמצאתי.")
        await self.start_items(name, [{"label": name, "s": None, "c": c}])

    async def handle_query(self, text, full=False):
        full, t0 = full or not self.index, time.time()
        q = parse_query(text)
        if len(q["title"]) < 2:
            await self.send("כתוב שם של סדרה או סרט (לפחות 2 אותיות).")
            return
        say = self.sayer()
        await say(f"🔎 קיבלתי: «{q['raw']}». מתחיל…", stop=True)
        off = await self.ready(say, lambda: self.stop)
        if self.stop:
            await say("⏹ החיפוש נעצר", final=True)
            return
        if not self.accounts():
            await self.send("אין כרגע חשבונות מחוברים. נסה שוב בעוד דקה.")
            return
        hits, total, missed = await self.scan(q, say, full)
        if self.stop:
            await say("⏹ החיפוש נעצר", final=True)
            return
        ser, mov, near = organize(hits, q)
        part = not full and not self.index.complete
        await say(f"🔎 «{q['raw']}» — " + (f"סרקתי {total - missed} מתוך {total} קבוצות" if full else
                  f"חיפשתי ב-{total} קבוצות תוך {max(1, round(time.time() - t0))} שנ׳"), final=True)
        foot = f"\n\n⚠️ {missed} קבוצות לא נסרקו (הגבלה של טלגרם או אין גישה)" if missed else ""
        if off:
            foot += f"\n\n⚠️ {off} חשבונות לא מחוברים כרגע, אז לא חיפשתי בקבוצות שרק הם רואים"
        if part:
            foot += (f"\n\n⏳ רשימת הקבצים עוד בבנייה ({self.index.percent()}%), אז אולי חסר משהו.\n"
                     f"לחיפוש יסודי ואיטי: /full {text.strip()[:80]}")
        if q["season"] is not None or q["ep"]:
            mov = []
        opts = []
        if ser:
            opts.append((f"📺 הסדרה ({len({(h['s'] or 1, h['e']) for h in ser})} פרקים)", lambda: self.go_series(ser, q, foot)))
        if mov:
            years = sorted({h["year"] for h in mov if h["year"]})
            if len(years) <= 1:
                opts.append(("🎬 הסרט", lambda: self.go_movie(mov, q, foot, years[0] if years else None)))
            else:
                for y in years[:12]:
                    ms = [h for h in mov if h["year"] == y]
                    opts.append((f"🎬 הסרט ({y})", lambda ms=ms, y=y: self.go_movie(ms, q, foot, y)))
        if len(opts) == 1:
            await opts[0][1]()
            return
        head = "מצאתי כמה דברים בשם הזה. מה לשלוח?"
        if not opts:
            if not near and self.index:                 # שגיאת כתיב — מציעים, לא שולחים לבד
                near = await self.index.similar([_no_year(x) for x in q["alts"]], {
                    k: c for k, c in self.chats.items() if self.is_owner or not c["basic"]})
            if not near:
                await self.send(f"לא מצאתי «{q['raw']}» באף קבוצה.{foot}\n\nנסה עם השם באנגלית: {q['raw']} / English name")
                return
            head = f"לא מצאתי בדיוק «{q['raw']}», אבל יש דומים. מה לשלוח?{foot}"
            for k, hs in sorted(near.items(), key=lambda x: -len(x[1]))[:10]:
                q2 = {**q, "title": k, "raw": k, "alts": [k]}
                s2, m2 = [h for h in hs if h["e"] is not None], [h for h in hs if h["e"] is None]
                if s2:
                    opts.append((f"📺 {k[:40]} ({len(s2)})", lambda s2=s2, q2=q2: self.go_series(s2, q2, "")))
                elif m2:
                    opts.append((f"🎬 {k[:44]}", lambda m2=m2, q2=q2: self.go_movie(m2, q2, "")))
        sid = str(int(time.time() * 1000) % 10 ** 9)
        self.picks = {sid: [f for _, f in opts]}
        await self.send(head, self._kb([[(t, f"p:{sid}:{i}")] for i, (t, _) in enumerate(opts)]))

    # · התור
    async def ask(self, text, full=False):
        if self.queue.qsize() >= GUEST_QUEUE and not self.is_owner:
            await self.send("יש לך כבר כמה חיפושים בתור. חכה שיסתיימו, או שלח /stop.")
            return
        self.core.touch(self.uid)
        if self.busy:
            await self.send(f"⏳ עדיין עובד על: {self.busy}\n«{text}» נכנס לתור.")
        self.queue.put_nowait(("full" if full else "q", text))

    async def do_stop(self):
        while not self.queue.empty():
            self.queue.get_nowait()
        if self.busy:
            self.stop = True
            await self.send("⏹ עוצר…")
        else:
            await self.send("לא רץ כלום כרגע.")

    async def pick(self, d):
        _, sid, i = d.split(":")
        fs = self.picks.get(sid)
        if fs and int(i) < len(fs):
            self.queue.put_nowait(("f", fs[int(i)]))
        else:
            await self.send("הבחירה הזו כבר ישנה. כתוב את השם שוב.")

    async def loop(self):
        if self.job:
            self.busy = self.job["name"]
            await self._guard(self._resume())
        while True:
            kind, x = await self.queue.get()
            self.busy = "הבחירה שלך" if kind == "f" else x
            await self._guard(x() if kind == "f" else self.handle_query(x, kind == "full"))

    async def _resume(self):
        await self.send(f"🔄 השרת הופעל מחדש. ממשיך את {self.busy} מאיפה שעצרתי "
                        f"({self.job['pos']}/{len(self.job['items'])}).")
        await self.ready(self.sayer(), lambda: self.stop)
        await self.run_job()

    async def _guard(self, co):
        try:
            await co
        except asyncio.CancelledError:
            raise
        except Exception as ex:
            self.log.exception("search_bot")
            self.job = None
            self.save()
            try:
                await self.send(f"❌ משהו השתבש: {type(ex).__name__}: {str(ex)[:200]}" if self.is_owner
                                else "❌ משהו השתבש. נסה שוב בעוד כמה דקות.")
            except Exception:
                pass
        finally:
            self.stop, self.busy = False, ""


# ── הבוט ─────────────────────────────────────────────────────────────────────
class SearchBot:
    def __init__(self, ns, cfg):
        self.ns, self.log = ns, ns["log"]
        self.token, self.owner = cfg["token"], int(cfg["owner"])
        self.state_file = ns["DATA_DIR"] / "search_bot_state.json"
        self.users_file = ns["DATA_DIR"] / "search_bot_users.json"
        self.FloodWait = ns["FloodWait"]
        self.parser = Parser(ns.get("clean_name"))
        self.bot = None
        self.uname = ""
        self.t0 = time.time()
        self.chats, self.chats_t, self.chats_of = {}, 0.0, set()
        self.wait = {}                                  # (חשבון, uid קובץ) → Future
        self.cool = {}                                  # חשבון → עד מתי להמתין
        self.last_fwd = {}
        self.scan_lock, self.load_lock = asyncio.Lock(), asyncio.Lock()
        self.relay_lock = defaultdict(asyncio.Lock)
        self.sessions = {}
        self.hiding = set()
        self.adding = False                             # המנהל לחץ "הוסף משתמש"
        self.users, self.open = {}, True
        self.load_users()
        self.index = None
        if os.environ.get("SB_INDEX", "1") != "0":
            try:                                        # בלי הרשימה הבוט עובד כמו קודם, קבוצה-קבוצה
                import sys
                import zv_search_index
                self.index = zv_search_index.Index(self, sys.modules[__name__])
            except Exception as ex:
                self.log.warning("search_bot: רשימת הקבצים לא נטענה: %s: %s", type(ex).__name__, ex)

    # · קבצים
    def _write(self, path, data):
        try:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        except Exception as ex:
            self.log.warning("search_bot: שמירה נכשלה: %s", ex)

    def save(self):
        self._write(self.state_file, {"jobs": {str(u): x.job for u, x in self.sessions.items() if x.job}})

    def load_jobs(self):
        try:
            d = json.loads(self.state_file.read_text(encoding="utf-8"))
        except Exception:
            return {}
        jobs = {int(k): v for k, v in (d.get("jobs") or {}).items() if v}
        if d.get("job"):                                # הפורמט של הגרסה הקודמת (בעלים בלבד)
            jobs.setdefault(self.owner, d["job"])
        return jobs

    def load_users(self):
        try:
            d = json.loads(self.users_file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except Exception as ex:                         # קובץ פגום: אף אחד לא נכנס, ולא דורסים אותו
            self.log.warning("search_bot: %s לא נקרא: %s", self.users_file.name, ex)
            try:
                os.replace(self.users_file, self.users_file.with_suffix(".bad"))
            except OSError:
                pass
            return
        self.users = {int(k): v for k, v in (d.get("users") or {}).items()}
        self.open = bool(d.get("open", True))

    def save_users(self):
        self._write(self.users_file, {"open": self.open, "users": {str(k): v for k, v in self.users.items()}})

    # · הרשאות
    def allowed(self, uid):
        return uid == self.owner or (self.users.get(uid) or {}).get("st") == "ok"

    def by(self, st):
        return sorted((u for u, v in self.users.items() if v.get("st") == st),
                      key=lambda u: -(self.users[u].get("t") or 0))

    def label(self, uid):
        v = self.users.get(uid) or {}
        return (v.get("name") or v.get("un") or str(uid))[:40]

    def touch(self, uid):
        v = self.users.get(uid)
        if v:
            v["n"], v["last"] = int(v.get("n") or 0) + 1, int(time.time())
            self.save_users()

    def session(self, uid, job=None):
        x = self.sessions.get(uid)
        if x is None:
            x = self.sessions[uid] = Session(self, uid, job)
            x.task = asyncio.create_task(x.loop())
        return x

    def drop(self, uid):
        """הרשאה בוטלה: עוצרים מיד גם מה שכבר רץ."""
        x = self.sessions.pop(uid, None)
        if x and x.task:
            x.task.cancel()
        self.save()

    def _kb(self, rows):
        K, B = self.ns["InlineKeyboardMarkup"], self.ns["InlineKeyboardButton"]
        return K([[B(t, callback_data=d) for t, d in r] for r in rows])

    async def tell(self, uid, text, kb=None):
        """הודעה שאסור לה להפיל כלום. מחזיר אם הגיעה."""
        for _ in range(3):
            try:
                await self.bot.send_message(uid, text, reply_markup=kb)
                return True
            except self.FloodWait as ex:
                await asyncio.sleep(int(ex.value) + 1)
            except Exception as ex:
                self.log.info("search_bot: הודעה ל-%s לא נשלחה: %s", uid, ex)
                return False
        return False

    def hide(self, b, ids):
        """ההעברה עוברת בצ'אט של החשבון עם הבוט. אם זה חשבון של מישהו אחר, הוא היה רואה אצלו
        קבצים שלא הוא ביקש. לכן מוחקים מיד מהצד שלו בלבד; העותק של הבוט נשאר, וממנו הוא שולח."""
        async def go():
            for _ in range(4):
                try:
                    await b["client"].invoke(self.ns["functions"].messages.DeleteMessages(id=ids, revoke=False))
                    return
                except self.FloodWait as ex:
                    await asyncio.sleep(int(getattr(ex, "value", 5) or 5) + 1)
                except Exception as ex:
                    self.log.warning("search_bot: ניקוי הצ'אט של %s: %s: %s", b["name"], type(ex).__name__, ex)
                    await asyncio.sleep(2)
        t = asyncio.create_task(go())                   # משימה נפרדת: גם /stop באמצע לא משאיר קבצים
        self.hiding.add(t)
        t.add_done_callback(self.hiding.discard)

    async def stranger(self, u):
        """מי שלא אושר: בקשה אחת למנהל, ומכאן שקט."""
        uid = int(u.id)
        v = self.users.get(uid)
        if v and v.get("st") == "no":
            return
        if v and v.get("st") == "wait":
            if time.time() - (v.get("told") or 0) > 3600:
                v["told"] = int(time.time())
                await self.tell(uid, "⏳ הבקשה שלך עדיין מחכה לאישור המנהל.")
            return
        if not self.open or len(self.by("wait")) >= MAX_PENDING:
            return
        name = " ".join(x for x in (getattr(u, "first_name", ""), getattr(u, "last_name", "")) if x)
        name = re.sub(r"\s+", " ", _BIDI.sub("", name)).strip()[:60]
        now = int(time.time())
        self.users[uid] = {"st": "wait", "name": name, "un": getattr(u, "username", None) or "", "t": now, "told": now}
        self.save_users()
        await self.tell(uid, "הבוט הזה פרטי. שלחתי בקשה למנהל, ואודיע לך כשתאושר.")
        await self.tell(self.owner, "🔔 בקשה חדשה להשתמש בבוט\n\n" + self.card(uid),
                        self._kb([[("✅ אשר", f"a:ok:{uid}"), ("🚫 חסום", f"a:no:{uid}")]]))

    # · תפריט מנהל
    ST = {"ok": "✅ מאושר", "wait": "⏳ ממתין לאישור", "no": "🚫 חסום"}

    def card(self, uid):
        v = self.users.get(uid) or {}
        out = [f"שם: {v.get('name') or '—'}"]
        if v.get("un"):
            out.append(f"משתמש: @{v['un']}")
        out += [f"מזהה: {uid}", f"מצב: {self.ST.get(v.get('st'), 'לא ברשימה')}"]
        if v.get("n"):
            out.append(f"חיפושים: {v['n']} · אחרון: {ago(v.get('last'))}")
        return "\n".join(out)

    def screen(self, d):
        """מחזיר (טקסט, כפתורים) למסך. d הוא מה שאחרי 'a:'."""
        p = d.split(":")
        if p[0] == "list":
            st, pg = p[1], int(p[2])
            us = self.by(st)
            pg = max(0, min(pg, (len(us) - 1) // PAGE))
            rows = [[(f"👤 {self.label(u)}", f"a:u:{u}")] for u in us[pg * PAGE:(pg + 1) * PAGE]]
            nav = ([("▶️ הקודמים", f"a:list:{st}:{pg - 1}")] if pg else []) + \
                  ([("הבאים ◀️", f"a:list:{st}:{pg + 1}")] if (pg + 1) * PAGE < len(us) else [])
            head = {"ok": "👥 משתמשים מאושרים", "wait": "⏳ ממתינים לאישור", "no": "🚫 חסומים"}[st]
            return f"{head} ({len(us)})" + ("" if us else "\n\nאין כאן אף אחד."), \
                rows + ([nav] if nav else []) + [[("↩️ חזרה", "a:home")]]
        if p[0] == "u":
            uid = int(p[1])
            st = (self.users.get(uid) or {}).get("st")
            rows = []
            if st != "ok":
                rows.append([("✅ אשר", f"a:ok:{uid}")])
            if st:
                rows.append([("🗑 הסר מהרשימה", f"a:del:{uid}")])
            if st != "no":
                rows.append([("🚫 חסום", f"a:no:{uid}")])
            return "👤 משתמש\n\n" + self.card(uid), rows + [[("↩️ חזרה", f"a:list:{st}:0" if st else "a:home")]]
        if p[0] == "add":
            return ("➕ הוספת משתמש\n\nשלח לי עכשיו את המזהה שלו (מספר) או את ה-@שם שלו.\n"
                    "אם אין לך — בקש ממנו לשלוח /start לבוט, ותקבל בקשה לאישור."), [[("✖️ ביטול", "a:home")]]
        if p[0] == "status":
            ix = self.index
            return self.status(), [[("🔄 רענן", "a:status")]] + (
                [[("▶️ המשך את בניית הרשימה" if ix.paused else "⏸ השהה את בניית הרשימה", "a:idx")]] if ix else []) + [
                [("↩️ חזרה", "a:home")]]
        n = {k: len(self.by(k)) for k in self.ST}
        return (f"👑 תפריט מנהל\n\nמאושרים: {n['ok']} · ממתינים: {n['wait']} · חסומים: {n['no']}\n"
                + ("🔓 אנשים חדשים יכולים לבקש אישור" if self.open else "🔒 סגור לבקשות חדשות")), [
            [(f"⏳ ממתינים לאישור ({n['wait']})", "a:list:wait:0")],
            [(f"👥 מאושרים ({n['ok']})", "a:list:ok:0"), (f"🚫 חסומים ({n['no']})", "a:list:no:0")],
            [("➕ הוסף משתמש", "a:add")],
            [("🔒 סגור בקשות חדשות" if self.open else "🔓 פתח בקשות חדשות", "a:open")],
            [("📊 מצב הבוט", "a:status")]]

    async def admin(self, d, msg):
        p, note = d.split(":"), ""
        self.adding = p[0] == "add"
        if p[0] == "open":
            self.open = not self.open
            self.save_users()
            d = "home"
        elif p[0] in ("ok", "no", "del"):
            uid = int(p[1])
            if uid == self.owner:
                return
            note = await self.set_user(uid, p[0])
            d = f"u:{uid}" if uid in self.users else "home"
        elif p[0] == "idx" and self.index:
            await self.index.pause(not self.index.paused)
            d = "status"
        text, rows = self.screen(d)
        text += note
        if d == "status" and self.index:
            text += "\n\n" + await self.index.status()
        try:
            await msg.edit_text(text, reply_markup=self._kb(rows))
        except self.FloodWait as ex:
            self.log.info("search_bot: תפריט, FloodWait %s", ex.value)
        except Exception as ex:
            if "NOT_MODIFIED" not in str(ex):
                await self.tell(self.owner, text, self._kb(rows))

    async def set_user(self, uid, st):
        v = self.users.get(uid) or {"name": "", "un": ""}
        was = v.get("st")
        if st == "del":
            self.users.pop(uid, None)
        else:
            self.users[uid] = {**v, "st": st, "t": int(time.time())}
        self.save_users()
        if st != "ok":
            self.drop(uid)
            return ""
        if was != "ok" and not await self.tell(uid, "✅ המנהל אישר אותך.\n\n" + HELP):
            return "\n\n⚠️ לא הצלחתי לשלוח לו הודעה. שיפתח את הבוט וילחץ /start — הוא כבר מאושר."
        return ""

    async def add_text(self, text):
        self.adding = False
        back = self._kb([[("➕ נסה שוב", "a:add"), ("↩️ תפריט", "a:home")]])
        uid, name, un = 0, "", ""
        if re.fullmatch(r"\d{5,15}", text):
            uid = int(text)
        elif re.fullmatch(r"(?:https?://t\.me/|@)[A-Za-z]\w{3,31}", text):
            un = re.split(r"[/@]", text)[-1]
        else:
            await self.tell(self.owner, "זה לא מזהה ולא @שם. לא הוספתי אף אחד.", back)
            return
        try:
            u = await self.bot.get_users(uid or un)
            if getattr(u, "is_bot", False):
                await self.tell(self.owner, "זה בוט, לא משתמש. לא הוספתי.", back)
                return
            uid, un = int(u.id), getattr(u, "username", None) or ""
            name = " ".join(x for x in (getattr(u, "first_name", ""), getattr(u, "last_name", "")) if x)[:60]
        except Exception as ex:
            self.log.info("search_bot: get_users %s: %s", text, ex)
            if not uid:
                await self.tell(self.owner, "לא מצאתי משתמש כזה בטלגרם. נסה עם המזהה (מספר).", back)
                return
        if uid == self.owner:
            await self.tell(self.owner, "זה אתה 🙂 אתה כבר המנהל.", back)
            return
        v = self.users.setdefault(uid, {"name": "", "un": ""})
        v["name"], v["un"] = name or v.get("name", ""), un or v.get("un", "")
        note = await self.set_user(uid, "ok")
        text, rows = self.screen(f"u:{uid}")
        await self.tell(self.owner, text + note, self._kb(rows))

    def expected(self):
        """כמה חשבונות משתמש אמורים להיות מחוברים."""
        try:
            f = self.ns["STREAM_BOTS_FILE"]
            return sum(1 for t in f.read_text().splitlines() if t.strip() and not self.ns["_is_bot_token"](t))
        except Exception:
            return 0

    def status(self):
        n, exp = len(self.accounts()), self.expected()
        out = ["📊 הבוט פועל", "", f"חשבונות מחוברים: {n} מתוך {max(n, exp)}"]
        if n < exp and time.time() - self.t0 < READY_MAX:
            out.append("השרת עלה לא מזמן, השאר עדיין מתחברים.")
        out.append(f"קבוצות וערוצים: {len(self.chats)}" if self.chats else "רשימת הקבוצות תיטען בחיפוש הראשון")
        run = [x for x in self.sessions.values() if x.busy]
        out += ["", "רץ עכשיו:" if run else "כרגע לא רץ כלום."]
        for x in run:
            pos = f" ({x.job['pos']}/{len(x.job['items'])})" if x.job else ""
            out.append(f"• {'אתה' if x.is_owner else self.label(x.uid)}: {x.busy[:60]}{pos}")
        return "\n".join(out)

    # · חשבונות וקבוצות
    def accounts(self):
        return [b for b in self.ns["_stream_bots"] if b.get("kind") == "user"]

    def uid_of(self, name):
        return next((int(b.get("uid") or 0) for b in self.accounts() if b["name"] == name), 0)

    def name_of(self, uid):
        return next((b["name"] for b in self.accounts() if uid and int(b.get("uid") or 0) == uid), None)

    async def _uid(self, b):
        if not b.get("uid"):
            try:
                b["uid"] = int((await b["client"].get_me()).id)
            except Exception:
                return 0
        return int(b["uid"])

    async def ready(self, say, stopped):
        """אחרי restart החשבונות עולים אחד-אחד. מחכים לכולם ואומרים את זה.
        מחזיר כמה חשבונות חסרים."""
        while True:
            n, exp = len(self.accounts()), self.expected()
            if n >= exp or stopped() or time.time() - self.t0 > READY_MAX:
                return max(0, exp - n)
            await say(f"⏳ השרת עלה לא מזמן והחשבונות עדיין מתחברים: {n} מתוך {exp}.\nאתחיל לבד כשכולם יהיו מחוברים.", stop=True)
            await asyncio.sleep(3)

    def _have_chats(self):
        return bool(self.chats and time.time() - self.chats_t < CHATS_TTL
                    and {b["name"] for b in self.accounts()} <= self.chats_of)

    async def load_chats(self, say=None, force=False):
        if not force and self._have_chats():            # גם באמצע רענון ברקע — לא מחכים
            return
        async with self.load_lock:
            names = {b["name"] for b in self.accounts()}
            if not force and self._have_chats():
                return
            out, bad = {}, set()

            async def one(b):
                await self._uid(b)
                for arch in (False, True):
                    for _ in range(3):
                        try:
                            async for d in b["client"].get_dialogs(from_archive=arch):
                                c = d.chat
                                if not c or int(c.id) >= 0:
                                    continue            # צ'אטים פרטיים לא נסרקים
                                e = out.setdefault(int(c.id), {
                                    "title": str(c.title or c.id), "accts": [],
                                    "prot": bool(getattr(c, "has_protected_content", False)),
                                    "basic": int(c.id) > -1000000000000, "top": 0})
                                tm = getattr(d, "top_message", None)
                                if not e["basic"] or not e["accts"]:
                                    e["top"] = max(e["top"], int(getattr(tm, "id", 0) or 0))
                                if b["name"] not in e["accts"]:
                                    e["accts"].append(b["name"])
                            break
                        except self.FloodWait as ex:
                            v = int(getattr(ex, "value", 60) or 60) + 1
                            self.log.info("search_bot: קבוצות של %s — המתנה %ds", b["name"], v)
                            if v > 180:
                                bad.add(b["name"])
                                break
                            await asyncio.sleep(v)
                        except Exception as ex:
                            self.log.warning("search_bot: קבוצות של %s (ארכיון=%s): %s", b["name"], arch, ex)
                            bad.add(b["name"])
                            break
            job = asyncio.gather(*(one(b) for b in self.accounts()))
            try:
                while not job.done():
                    await asyncio.wait([job], timeout=4)
                    if say and not job.done():
                        await say(f"📋 טוען את רשימת הקבוצות של כל החשבונות… {len(out)} עד עכשיו", stop=True)
            finally:
                job.cancel()
            for cid, c in self.chats.items():           # חשבון שהקריאה שלו נכשלה — נשאר מה שידענו
                for n in c["accts"]:
                    if n in bad and n in names:
                        e = out.setdefault(cid, {**c, "accts": []})
                        if n not in e["accts"]:
                            e["accts"].append(n)
            self.chats, self.chats_t, self.chats_of = out, time.time(), names

    # · אירועים
    async def on_message(self, client, m):
        u = getattr(m, "from_user", None)
        uid = int(getattr(u, "id", 0) or 0)
        md = media_of(m)
        if md is not None:
            f = self.wait.get((uid, str(getattr(md, "file_unique_id", "") or "")))
            if f is not None and not f.done():
                f.set_result(m)
            return
        text = str(getattr(m, "text", "") or "").strip()
        if not uid or not text:
            return
        if not self.allowed(uid):
            if not getattr(u, "is_bot", False):
                await self.stranger(u)
            return
        own = uid == self.owner
        cmd = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""
        if own and self.adding and not cmd:
            await self.add_text(text)
            return
        if own:
            self.adding = False
        if cmd in ("/start", "/help"):
            await self.tell(uid, HELP + ("\n/groups — כמה קבוצות אני רואה\n/admin — תפריט מנהל" if own else ""),
                            self._kb([[("👑 תפריט מנהל", "a:home")]]) if own else None)
        elif cmd == "/admin" and own:
            text, rows = self.screen("home")
            await self.tell(uid, text, self._kb(rows))
        elif cmd == "/status":
            x = self.sessions.get(uid)
            extra = "\n\n" + await self.index.status() if own and self.index else ""
            await self.tell(uid, self.status() + extra if own else
                            f"הבוט פועל. עובד עכשיו על: {x.busy}" if x and x.busy else "הבוט פועל. כתוב שם של סדרה או סרט.")
        elif cmd == "/stop":
            await self.session(uid).do_stop()
        elif cmd == "/full":
            name = text.partition(" ")[2].strip()
            if name:
                await self.session(uid).ask(name, full=True)
            else:
                await self.tell(uid, "כתוב את השם אחרי הפקודה, למשל: /full פאודה")
        elif cmd == "/groups" and own:
            await self.tell(uid, "רגע, סופר את הקבוצות…")
            await self.load_chats(force=True)
            per = Counter(n for c in self.chats.values() for n in c["accts"])
            who = {b["name"]: b.get("who") or b["name"] for b in self.accounts()}
            await self.tell(uid, f"אני רואה {len(self.chats)} קבוצות וערוצים:\n"
                            + "\n".join(f"• {who[n]}: {per.get(n, 0)}" for n in who))
        elif cmd:
            await self.tell(uid, "אין פקודה כזו. /help")
        else:
            await self.session(uid).ask(text)

    async def on_button(self, client, cq):
        uid = int(getattr(cq.from_user, "id", 0) or 0)
        if not self.allowed(uid):
            return
        try:
            await cq.answer()
        except Exception:
            pass
        d = str(cq.data or "")
        if d.startswith("a:"):
            if uid == self.owner:
                await self.admin(d[2:], cq.message)
        elif d == "stop":
            await self.session(uid).do_stop()
        elif d.startswith("p:"):
            await self.session(uid).pick(d)

    async def _commands(self):
        """כפתור ה'תפריט' של טלגרם. רק נוחות — אם נכשל, ממשיכים."""
        try:
            from pyrogram.types import BotCommand as C, BotCommandScopeChat, BotCommandScopeDefault
            base = [C("start", "איך משתמשים"), C("stop", "עצור את מה שרץ"), C("status", "מה הבוט עושה עכשיו"),
                    C("full", "חיפוש יסודי ואיטי: /full ואז השם")]
            await self.bot.set_bot_commands(base, scope=BotCommandScopeDefault())
            await self.bot.set_bot_commands([C("admin", "תפריט מנהל")] + base + [C("groups", "כמה קבוצות אני רואה")],
                                            scope=BotCommandScopeChat(chat_id=self.owner))
        except Exception as ex:
            self.log.info("search_bot: תפריט הפקודות לא נקבע: %s", ex)

    async def start(self):
        ns = self.ns
        jobs = self.load_jobs()
        self.bot = ns["Client"]("search_bot", api_id=ns["API_ID"], api_hash=ns["API_HASH"],
                                bot_token=self.token, in_memory=False, workdir=str(ns["DATA_DIR"]))
        try:                                            # שמות של אנשים וסדרות הם טקסט, לא עיצוב
            from pyrogram.enums import ParseMode
            self.bot.set_parse_mode(ParseMode.DISABLED)
        except Exception as ex:
            self.log.info("search_bot: parse_mode: %s", ex)
        fl = ns["filters"]
        self.bot.add_handler(ns["MessageHandler"](self.on_message, fl.private & fl.incoming))
        self.bot.add_handler(ns["CallbackQueryHandler"](self.on_button))
        await self.bot.start()
        self.uname = (await self.bot.get_me()).username
        self.log.info("✅ search_bot: @%s עלה (%d מאושרים)", self.uname, len(self.by("ok")))
        for uid, job in jobs.items():
            if self.allowed(uid):
                self.session(uid, job)
        if self.index:
            self.index.start()
        await self._commands()

    async def close(self):
        self.save()
        for x in self.sessions.values():
            if x.task:
                x.task.cancel()
        if self.index:
            try:
                await asyncio.wait_for(self.index.close(), 4)
            except Exception as ex:
                self.log.info("search_bot: סגירת הרשימה: %s", ex)
        if self.bot:
            await self.bot.stop()


def attach(ns):
    api, log = ns["api"], ns["log"]
    cfg_file = ns["DATA_DIR"] / "search_bot.json"
    box = {}

    async def _up():
        try:
            cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
            sb = box["sb"] = SearchBot(ns, cfg)
            await sb.start()
        except FileNotFoundError:
            log.info("search_bot: אין %s — הבוט כבוי", cfg_file)
        except Exception as ex:                          # תקלה בבוט לעולם לא מפילה את השרת
            log.warning("search_bot לא עלה: %s: %s", type(ex).__name__, ex)

    async def _start():
        box["t"] = asyncio.create_task(_up())

    async def _stop():
        if box.get("sb"):
            try:
                await asyncio.wait_for(box["sb"].close(), 8)
            except Exception:
                pass
    api.on_event("startup")(_start)
    api.on_event("shutdown")(_stop)
