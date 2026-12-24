# -*- coding: utf-8 -*-
"""
zv_search_bot — בוט חיפוש אישי. רק הבעלים (מזהה אחד) יכול להשתמש בו.

כותבים לבוט שם של סדרה/סרט ←
  1. כל החשבונות המחוברים (pool, kind=user) סורקים את *כל* הקבוצות והערוצים
     שהם חברים בהם (כולל ארכיון), לא רק את המאגרים שהוגדרו בגיבוי. כל קבוצה
     נסרקת פעם אחת, והעבודה מתחלקת בין החשבונות.
  2. התאמה מדויקת לשם; כפילויות יורדות; לכל פרק נבחרת הגרסה הטובה.
  3. השליחה לפי הסדר: עונה 1 פרק 1, 2, 3 … עונה 2 …
     חשבון מעביר את הקובץ לבוט, והבוט שולח אותו לבעלים. שום דבר לא יורד לשרת.

גבולות: המתנה שטלגרם מבקש (FloodWait) מכובדת; קבוצה שחסמה העברות — מדלגים
ומחפשים את אותו פרק במקום אחר. ההתקדמות נשמרת: אחרי restart ממשיכים מאותו פרק.

הגדרות (לא ב-git): DATA_DIR/search_bot.json  {"token": "...", "owner": 123}
"""
import asyncio
import json
import os
import re
import time
import unicodedata
from collections import Counter

VEXT = (".mkv", ".mp4", ".m4v", ".avi", ".mov", ".wmv", ".flv", ".webm", ".ts", ".m2ts", ".mts",
        ".mpg", ".mpeg", ".vob", ".3gp", ".ogv", ".divx", ".xvid", ".rm", ".rmvb", ".asf", ".f4v")
CHATS_TTL = 6 * 3600
SCAN_GAP = float(os.environ.get("SB_SCAN_GAP", "0.7"))     # בין בקשות חיפוש, לכל חשבון
FWD_GAP = float(os.environ.get("SB_FWD_GAP", "12"))        # בין העברות, לכל חשבון
SEND_GAP = float(os.environ.get("SB_SEND_GAP", "1.2"))     # בין הודעות של הבוט לבעלים
BATCH = 10
MAX_PER_CHAT = 3000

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

    def titles(self, text):
        out = []
        for seg in re.split(r"[\n|•/]+", str(text or ""))[:14]:
            if not seg.strip():
                continue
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
            for x in [n] + _runs(n):
                if x and x not in out:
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


# ── הבוט ─────────────────────────────────────────────────────────────────────
class SearchBot:
    def __init__(self, ns, cfg):
        self.ns, self.log = ns, ns["log"]
        self.token, self.owner = cfg["token"], int(cfg["owner"])
        self.state_file = ns["DATA_DIR"] / "search_bot_state.json"
        self.FloodWait = ns["FloodWait"]
        self.parser = Parser(ns.get("clean_name"))
        self.bot = None
        self.uname = ""
        self.chats, self.chats_t = {}, 0.0
        self.wait = {}                                  # uid קובץ → Future
        self.cool = {}                                  # חשבון → עד מתי להמתין
        self.last_fwd = {}
        self.queue = asyncio.Queue()
        self.stop = False
        self.busy = ""
        self.picks = {}
        self.job = None
        self.task = None

    # · חשבונות וקבוצות
    def accounts(self):
        return [b for b in self.ns["_stream_bots"] if b.get("kind") == "user"]

    async def _uid(self, b):
        if not b.get("uid"):
            try:
                b["uid"] = int((await b["client"].get_me()).id)
            except Exception:
                return 0
        return int(b["uid"])

    async def load_chats(self, say=None):
        names = {b["name"] for b in self.accounts()}
        have = {n for c in self.chats.values() for n in c["accts"]}
        if self.chats and time.time() - self.chats_t < CHATS_TTL and names <= have:
            return
        if say:
            await say("📋 טוען את רשימת הקבוצות של כל החשבונות…")
        out = {}

        async def one(b):
            for arch in (False, True):
                try:
                    async for d in b["client"].get_dialogs(from_archive=arch):
                        c = d.chat
                        if not c or int(c.id) >= 0:
                            continue                    # צ'אטים פרטיים לא נסרקים
                        e = out.setdefault(int(c.id), {
                            "title": str(c.title or c.id), "accts": [],
                            "prot": bool(getattr(c, "has_protected_content", False)),
                            "basic": int(c.id) > -1000000000000})
                        if b["name"] not in e["accts"]:
                            e["accts"].append(b["name"])
                except Exception as ex:
                    self.log.warning("search_bot: קבוצות של %s (ארכיון=%s): %s", b["name"], arch, ex)
        await asyncio.gather(*(one(b) for b in self.accounts()))
        self.chats, self.chats_t = out, time.time()

    # · סריקה
    async def scan(self, q, say):
        await self.load_chats(say)
        accts = {b["name"]: b for b in self.accounts()}
        todo = {}
        for cid, c in self.chats.items():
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
                return await self.bot.send_message(self.owner, text, reply_markup=kb)
            except self.FloodWait as ex:
                await asyncio.sleep(int(ex.value) + 1)
        return None

    def _kb(self, rows):
        K, B = self.ns["InlineKeyboardMarkup"], self.ns["InlineKeyboardButton"]
        return K([[B(t, callback_data=d) for t, d in r] for r in rows])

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
    def save(self):
        try:
            tmp = self.state_file.with_suffix(".tmp")
            tmp.write_text(json.dumps({"job": self.job}, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.state_file)
        except Exception as ex:
            self.log.warning("search_bot: שמירה נכשלה: %s", ex)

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
                                   int(by[x].get("uid") or 0) == self.owner, self.last_fwd.get(x, 0)))
        return by[n], max(0, self.cool.get(n, 0) - now)

    async def _relay(self, b, chat, cands):
        """חשבון מעביר לבוט. מחזיר {uid: הודעה בבוט / True אם כבר הגיע לבעלים}."""
        F, T = self.ns["functions"], self.ns["raw_types"]
        cl, me = b["client"], await self._uid(b)
        gap = self.last_fwd.get(b["name"], 0) + FWD_GAP - time.time()
        if gap > 0:
            await asyncio.sleep(gap)
        self.last_fwd[b["name"]] = time.time()
        rids = [cl.rnd_id() for _ in cands]
        direct = me == self.owner                       # החשבון של הבעלים: ההעברה עצמה כבר אצלו
        loop = asyncio.get_running_loop()
        if not direct:
            for c in cands:
                self.wait[(me, c["uid"])] = loop.create_future()
        try:
            r = await cl.invoke(F.messages.ForwardMessages(
                from_peer=await cl.resolve_peer(chat), to_peer=await cl.resolve_peer(self.uname),
                id=[c["msg"] for c in cands], random_id=rids, drop_author=True, silent=True))
            ok = {u.random_id for u in (getattr(r, "updates", None) or []) if isinstance(u, T.UpdateMessageID)}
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
                await m.copy(self.owner, **kw)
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
            for x in batch:                             # הבוט שולח לבעלים, אחד-אחד, לפי הסדר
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
                        self.log.warning("search_bot: שליחה לבעלים: %s", ex)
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

    async def handle_query(self, text):
        q = parse_query(text)
        if len(q["title"]) < 2:
            await self.send("כתוב שם של סדרה או סרט (לפחות 2 אותיות).")
            return
        if not self.accounts():
            await self.send("אין כרגע חשבונות מחוברים. נסה שוב בעוד דקה.")
            return
        say = self.sayer()
        hits, total, missed = await self.scan(q, say)
        if self.stop:
            await say("⏹ החיפוש נעצר", final=True)
            return
        ser, mov, near = organize(hits, q)
        await say(f"🔎 «{q['raw']}» — סרקתי {total - missed} מתוך {total} קבוצות", final=True)
        foot = f"\n\n⚠️ {missed} קבוצות לא נסרקו (הגבלה של טלגרם או אין גישה)" if missed else ""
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

    # · אירועים
    async def on_message(self, client, m):
        uid = int(getattr(getattr(m, "from_user", None), "id", 0) or 0)
        md = media_of(m)
        if md is not None:
            f = self.wait.get((uid, str(getattr(md, "file_unique_id", "") or "")))
            if f is not None and not f.done():
                f.set_result(m)
            return
        if uid != self.owner:
            return                                      # זר — הבוט לא עונה בכלל
        text = str(getattr(m, "text", "") or "").strip()
        if not text:
            return
        if text.startswith("/start") or text == "/help":
            await self.send("כתוב לי שם של סדרה או סרט ואני אחפש בכל הקבוצות של כל החשבונות.\n\n"
                            "אפשר גם:\n• פאודה עונה 2\n• פאודה עונה 2 פרק 3-10\n• פאודה 720\n• שם מדובב\n• פאודה / Fauda — שני שמות ביחד, כדי למצוא גם קבצים באנגלית\n\n"
                            "/stop — עוצר את מה שרץ עכשיו\n/groups — כמה קבוצות אני רואה")
        elif text == "/stop":
            await self.do_stop()
        elif text == "/groups":
            self.chats_t = 0
            await self.load_chats()
            per = Counter(n for c in self.chats.values() for n in c["accts"])
            who = {b["name"]: b.get("who") or b["name"] for b in self.accounts()}
            await self.send(f"אני רואה {len(self.chats)} קבוצות וערוצים:\n"
                            + "\n".join(f"• {who[n]}: {per.get(n, 0)}" for n in who))
        else:
            if self.busy:
                await self.send(f"⏳ עדיין עובד על: {self.busy}\n«{text}» נכנס לתור.")
            self.queue.put_nowait(("q", text))

    async def do_stop(self):
        while not self.queue.empty():
            self.queue.get_nowait()
        if self.busy:
            self.stop = True
            await self.send("⏹ עוצר…")
        else:
            await self.send("לא רץ כלום כרגע.")

    async def on_button(self, client, cq):
        if int(getattr(cq.from_user, "id", 0) or 0) != self.owner:
            return
        try:
            await cq.answer()
        except Exception:
            pass
        d = str(cq.data or "")
        if d == "stop":
            await self.do_stop()
        elif d.startswith("p:"):
            _, sid, i = d.split(":")
            fs = self.picks.get(sid)
            if fs and int(i) < len(fs):
                self.queue.put_nowait(("f", fs[int(i)]))
            else:
                await self.send("הבחירה הזו כבר ישנה. כתוב את השם שוב.")

    async def loop(self):
        for _ in range(60):                             # החשבונות עולים אחד-אחד אחרי restart
            if self.accounts():
                break
            await asyncio.sleep(5)
        if self.job:
            await asyncio.sleep(60)
            self.busy = self.job["name"]
            await self.send(f"🔄 השרת הופעל מחדש. ממשיך את {self.busy} מאיפה שעצרתי ({self.job['pos']}/{len(self.job['items'])}).")
            await self._guard(self.run_job())
        while True:
            kind, x = await self.queue.get()
            self.busy = x if kind == "q" else "הבחירה שלך"
            await self._guard(self.handle_query(x) if kind == "q" else x())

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
                await self.send(f"❌ משהו השתבש: {type(ex).__name__}: {str(ex)[:200]}")
            except Exception:
                pass
        finally:
            self.stop, self.busy = False, ""

    async def start(self):
        try:
            self.job = json.loads(self.state_file.read_text(encoding="utf-8")).get("job")
        except Exception:
            self.job = None
        ns = self.ns
        self.bot = ns["Client"]("search_bot", api_id=ns["API_ID"], api_hash=ns["API_HASH"],
                                bot_token=self.token, in_memory=False, workdir=str(ns["DATA_DIR"]))
        fl = ns["filters"]
        self.bot.add_handler(ns["MessageHandler"](self.on_message, fl.private & fl.incoming))
        self.bot.add_handler(ns["CallbackQueryHandler"](self.on_button))
        await self.bot.start()
        self.uname = (await self.bot.get_me()).username
        self.log.info("✅ search_bot: @%s עלה", self.uname)
        self.task = asyncio.create_task(self.loop())

    async def close(self):
        if self.task:
            self.task.cancel()
        if self.job:
            self.save()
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
