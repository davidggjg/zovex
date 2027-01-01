#!/usr/bin/env python3
# ZOVEX · ייבוא ממאגר, בתהליך נפרד מהאתר. אין כאן שום שינוי ב-main.py ואין הפעלה מחדש.
#   zvimport          בוחרים מאגר, רואים מה יש, בוחרים כמה להביא, מאשרים. ההעתקה רצה ברקע
#   zvimport --status מה המצב   --stop עוצר (אפשר להמשיך אחר כך)   --undo מוריד מהאתר את הייבוא האחרון
# מהפאנל: zv_import_api.py כותב request.json ומפעיל כאן --scan / --go / --run / --undo-now, והמצב חוזר ב-status.json.
#
# איך זה בטוח לאתר: סריקה, זיהוי והעתקה כאן, בעדיפות נמוכה. השרת מקבל רק בקשת שמירה אחת לכל עד 200 קבצים,
# ורק כשהוא עונה מהר. עולה לאתר רק זיהוי ודאי: שם זהה ב-TMDB, וגם שנה, אורך או מבנה העונות שמתאימים.
# מה שלא ודאי לא מועתק, ונכתב לדוח. מאגר שחוסם העברות: לא נוגעים בו. המתנה שטלגרם מבקש: מחכים.
import asyncio, json, os, random, re, signal, subprocess, sys, threading, time, urllib.error, urllib.request as ur
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from types import SimpleNamespace as NS
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import fix_names_en as F
import zv_cats as Z
import zv_search_bot as B

E = os.environ.get
CHUNK, SAVE_AT, SAVE_SEC = 50, 200, 600
PER_MIN = int(E("ZV_PER_MIN", "50"))                        # קבצים לדקה
SLOW = float(E("ZV_SLOW", "3"))                             # /ping איטי מזה = מחכים
UNIT = "zovex-import"
IMG = "https://image.tmdb.org/t/p/"
LIVE = "שידורים חיים"
text = lambda v: str(v or "").strip()
num = lambda v: int(v) if re.fullmatch(r"\d+", text(v)) else None
def say(*a):
    print(*a, flush=True)
    if a: status(msg=" ".join(map(str, a)).strip())


# ── קבצים של הכלי ──
def home():
    d = os.path.join(F.data_dir(), "import2"); os.makedirs(d, mode=0o700, exist_ok=True); return d

def load(name, default):
    try: return json.load(open(os.path.join(home(), name), encoding="utf-8"))
    except (OSError, ValueError): return default

def save(name, data):
    p = os.path.join(home(), name); t = f"{p}.tmp{os.getpid()}"
    with open(os.open(t, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as h:
        json.dump(data, h, ensure_ascii=False); h.flush(); os.fsync(h.fileno())
    os.replace(t, p)

def journal(rows):
    if not rows: return
    with open(os.open(os.path.join(home(), "done.jsonl"), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a", encoding="utf-8") as h:
        h.write("".join(json.dumps(r) + "\n" for r in rows)); h.flush(); os.fsync(h.fileno())

def copied():
    """קובץ → (ערוץ, הודעה) אצלנו. כל מה שהכלי הזה אי פעם העתיק."""
    out = {}
    try:
        for l in open(os.path.join(home(), "done.jsonl"), encoding="utf-8"):
            try: u, ch, m = json.loads(l); out[u] = (ch, m)
            except ValueError: pass
    except OSError: pass
    return out


# ── טלגרם ──
class Gone(Exception): pass

class Tg:
    """חשבון אחד מהבריכה, בחיבור נפרד. קורא היסטוריה ומעתיק, בלי עדכונים ובלי הורדות."""
    def __init__(self, client, name): self.c, self.name = client, name

    async def call(self, fn, *a, **k):
        from pyrogram.errors import FloodWait
        while True:
            try: return await fn(*a, **k)
            except FloodWait as e:
                w = int(getattr(e, "value", 0) or 30) + 2
                status(wait=f"טלגרם ביקש להמתין {w // 60 + 1} דק׳"); say(f"  טלגרם ביקש להמתין {w} שניות, מחכה…")
                await nap(w); status(wait="")
                if HALT: raise Gone

    async def chat(self, ref): return await self.call(self.c.get_chat, ref)

    async def dialogs(self, want):
        """חשבון בזיכרון לא מכיר ערוצים לפי מספר עד שראה אותם ברשימת הצ'אטים."""
        want = set(want)
        async for d in self.c.get_dialogs():
            want.discard(getattr(d.chat, "id", 0))
            if not want: break
        return want

    async def posts(self, ch):
        from pyrogram.enums import ChatMemberStatus as S
        try: m = await self.call(self.c.get_chat_member, ch, "me")
        except Exception: return False
        return m.status == S.OWNER or (m.status == S.ADMINISTRATOR and bool(getattr(m.privileges, "can_post_messages", False)))

    async def history(self, ch, below=0):
        """מהחדש לישן. ניתוק באמצע: ממשיכים מאותה הודעה."""
        fails = n = 0
        while True:
            try:
                async for m in self.c.get_chat_history(ch, offset_id=below):
                    below, fails, n = m.id, 0, n + 1
                    if HALT and n > 300: raise Gone         # עצירה באמצע סריקה ארוכה, לא באמצע בדיקה קצרה
                    yield m
                return
            except Exception as e:
                w = int(getattr(e, "value", 0) or 0)
                fails += not w
                if fails > 5 or not (w or isinstance(e, (OSError, asyncio.TimeoutError, ConnectionError))): raise
                say(f"  מחכה {w or 10} שניות ({type(e).__name__})…"); await asyncio.sleep((w or 10) + 1)

    async def forward(self, src, dst, ids):
        from pyrogram.raw import functions, types
        rid = [random.randint(-2 ** 63, 2 ** 63 - 1) for _ in ids]
        r = await self.call(lambda: self._fwd(functions, src, dst, ids, rid))
        got = {u.random_id: u.id for u in getattr(r, "updates", None) or [] if isinstance(u, types.UpdateMessageID)}
        return [got.get(x) for x in rid]

    async def _fwd(self, functions, src, dst, ids, rid):
        return await self.c.invoke(functions.messages.ForwardMessages(from_peer=await self.c.resolve_peer(src), id=list(ids), random_id=rid,
                                   to_peer=await self.c.resolve_peer(dst), drop_author=True, silent=True), retries=1, timeout=90)

    async def close(self):
        try: await asyncio.wait_for(self.c.stop(), 10)
        except Exception: pass

def accounts():
    f = os.path.join(os.path.dirname(F.data_dir()), "stream_bots.txt")
    if not os.path.exists(f): f = F.DIR + "/stream_bots.txt"
    try: rows = [l.strip() for l in open(f)]
    except OSError: rows = []
    return [t for t in rows if len(t) >= 80 and not re.match(r"^\d{5,}:", t)]

async def connect(src, dests):
    """(חשבון, צ'אט המקור, הערוצים שהוא יכול להעלות אליהם): הראשון שחבר במאגר וגם מנהל אצלנו."""
    from pyrogram import Client
    toks, seen = accounts(), False
    if not toks: F.die("אין חשבון בבריכה. מוסיפים בפאנל, בטאב הבוטים")
    for i, t in enumerate(toks, 1):
        c = Client(f"zvimport{i}", api_id=int(F.setting("API_ID")), api_hash=F.setting("API_HASH"), session_string=t, in_memory=True, no_updates=True, sleep_threshold=60)
        try: await asyncio.wait_for(c.start(), 60)
        except Exception as e: say(f"  חשבון {i} לא התחבר ({type(e).__name__}), מנסה את הבא"); continue
        tg = Tg(c, f"חשבון {i}")
        try:
            await tg.dialogs([*dests, *([src] if isinstance(src, int) else [])])
            chat = await tg.chat(src)
            if not getattr(chat, "id", None): raise Gone
        except Exception: await tg.close(); continue
        seen = True
        can = [d for d in dests if await tg.posts(d)]
        if can: return tg, chat, can
        await tg.close()
    F.die("יש חשבון שרואה את המאגר, אבל הוא לא מנהל עם הרשאת פרסום בערוץ שלנו" if seen else "אף חשבון בבריכה לא חבר במאגר הזה. צריך לצרף אליו אחד מהחשבונות")

def our_channels():
    out = [num(F.setting("STREAM_CHANNEL_ID").lstrip("-"))]; out = [-out[0]] if out[0] else []
    try: out += [int(l) for l in open(os.path.join(os.path.dirname(F.data_dir()), "stream_channels.txt")) if re.fullmatch(r"\s*-?\d+\s*", l)]
    except OSError: pass
    return list(dict.fromkeys(out)) or F.die("לא מצאתי את ערוץ האחסון בהגדרות")

async def sync_ours(tg, chans):
    """אילו קבצים כבר אצלנו. נסרק רק מה שנוסף מאז הפעם הקודמת. מחזיר גם איפה נמצא כל קובץ חדש."""
    st = load("ours.json", None)
    if st is None:
        try: o = json.load(open(F.data_dir() + "/import_seen_cache.json", encoding="utf-8")); st = {"max": o.get("max") or {}, "fuids": o.get("fuids") or []}
        except (OSError, ValueError): st = {"max": {}, "fuids": []}
    known, where = set(st["fuids"]), {}
    for ch in chans:
        top = new = int(st["max"].get(str(ch), 0)); n = 0
        try:
            async for m in tg.history(ch):
                if m.id <= top: break
                new = max(new, m.id); n += 1
                u = text(getattr(B.media_of(m), "file_unique_id", ""))
                if u: known.add(u); where[u] = (ch, m.id)
                if n % 5000 == 0: say(f"  {n} הודעות בערוץ שלנו…")
        except Exception as e:
            if top: F.die(f"לא הצלחתי לבדוק מה כבר אצלנו ({type(e).__name__}). לנסות שוב בעוד כמה דקות")
            say(f"  ⚠️ לא הצלחתי לקרוא את אחד הערוצים שלנו ({type(e).__name__})"); continue
        st["max"][str(ch)] = new                            # רק אחרי סריקה שלמה, כדי שלא יישאר חור
    journal([[u, *at] for u, at in where.items()])          # קודם המקום, כדי שקובץ שהועתק בריצה שנקטעה לא יועתק שוב
    st["fuids"] = sorted(known); save("ours.json", st)
    return known, where

async def scan(tg, chat):
    """כל הסרטונים במאגר. נשמר בקובץ: בפעם הבאה נסרק רק החדש, וסריקה שנקטעה ממשיכה."""
    name = f"scan_{abs(chat.id)}.json"; st = load(name, {"top": 0, "low": 0, "done": False, "v": []}); n = [0]
    def row(m):
        md = B.media_of(m)
        return None if md is None else [m.id, text(getattr(md, "file_unique_id", "")), text(getattr(md, "file_name", "")), text(getattr(m, "caption", ""))[:600],
                int(getattr(md, "height", 0) or 0), int(getattr(md, "duration", 0) or 0), int(getattr(md, "file_size", 0) or 0)]
    def tick():
        n[0] += 1
        if n[0] % 2000 == 0: say(f"  נסרקו {n[0]} הודעות…")
    if st["top"]:
        fresh, top = [], st["top"]
        async for m in tg.history(chat.id):
            if m.id <= st["top"]: break
            top = max(top, m.id); r = row(m); fresh += [r] if r else []; tick()
        st["v"] = fresh + st["v"]; st["top"] = top; save(name, st)
    if not st["done"]:
        async for m in tg.history(chat.id, st["low"]):
            st["top"] = max(st["top"], m.id); st["low"] = m.id; r = row(m); st["v"] += [r] if r else []; tick()
            if n[0] % 4000 == 0: save(name, st)
        st["done"] = True; save(name, st)
    return st["v"]


# ── TMDB ──
CACHE, LOCK = {}, threading.Lock()
def cached(k, fn):
    k = json.dumps(k, ensure_ascii=False); v = CACHE.get(k)
    if v and time.time() - v[0] < 7 * 86400: return v[1]
    r = fn()
    with LOCK: CACHE[k] = [time.time(), r]
    return r

def search(kind, name):
    def run():
        hit = {}
        for lang in ("he", "en-US"):
            for r in F.tmdb(f"/search/{kind}", query=name, language=lang, include_adult="false").get("results", [])[:20]:
                h = hit.setdefault(r["id"], {"id": r["id"], "y": F.year_of(r), "v": r.get("vote_count") or 0, "t": []})
                h["t"] = sorted({*h["t"], *(F.norm(t) for t in F.titles(r))})
                if r.get("adult"): h["bad"] = 1
        return [h for h in hit.values() if not h.get("bad")]
    return cached(["s", kind, name], run)

def full(kind, tid):
    def run():
        d = F.tmdb(f"/{kind}/{tid}", language="he", append_to_response="translations,alternative_titles,keywords,credits," + ("content_ratings" if kind == "tv" else "release_dates"))
        if not d or d.get("adult"): return None
        tr = [(t.get("iso_639_1"), t.get("data") or {}) for t in (d.get("translations") or {}).get("translations", [])]
        nm = lambda x: x.get("title") or x.get("name") or ""
        al = d.get("alternative_titles") or {}; al = [(a.get("iso_3166_1"), a.get("title") or "") for a in al.get("titles") or al.get("results") or []]
        he = [nm(d)] + [nm(x) for l, x in tr if l == "he"] + [t for c, t in al if c == "IL"]
        en = [nm(x) for l, x in tr if l == "en"] + [d.get("original_title") or d.get("original_name") or "", nm(d)] + [t for c, t in al if c in ("US", "GB")]
        over = text(d.get("overview")) or next((text(x.get("overview")) for l, x in tr if l == "en" and x.get("overview")), "")
        cast = sorted((d.get("credits") or {}).get("cast") or [], key=lambda c: c.get("order", 999))
        return {"id": d["id"], "kind": kind, "y": F.year_of(d), "last": num(text(d.get("last_air_date"))[:4]) or 0, "v": d.get("vote_count") or 0,
                "he": next((t for t in he if F.HEB.search(t)), ""), "en": next((t for t in en if t and F.latin(t)), ""), "any": nm(d),
                "names": sorted({F.norm(t) for t in F.titles(d) + [nm(x) for _, x in tr] + [t for _, t in al] if t}),
                "run": d.get("runtime") or 0, "seasons": {str(s["season_number"]): s.get("episode_count") or 0 for s in d.get("seasons") or []},
                "poster": d.get("poster_path") or "", "back": d.get("backdrop_path") or "", "over": over[:300],
                "cast": [{"name": c["name"].strip(), "photo": IMG + "w185" + c["profile_path"] if c.get("profile_path") else ""} for c in cast[:10] if text(c.get("name"))],
                "f": Z.features(d, kind)}
    return cached(["f", kind, int(tid)], run)

def fits(d, eps):
    """כמה מהפרקים קיימים לפי TMDB. מספור רציף לאורך כל העונות גם נחשב."""
    s = {int(k): v for k, v in d["seasons"].items()}
    if not eps or not any(s.values()): return None
    total = sum(v for k, v in s.items() if k)
    ok = sum(1 for a, b in eps if b <= s.get(a, 0) + (3 if a == max(s) else 0) or (a == 1 and b <= total))
    return ok / len(eps)

def identify(kind, names, year, dur, eps):
    """(פרטים, סיבה). סיבה ריקה = ודאי. names: [(שם, האם הורדה ממנו תגית של מעלה)]."""
    pool, why = None, "לא נמצא ב-TMDB"
    for name, cut in names[:6]:
        n = F.norm(name)
        if len(n) < 2 or n.isdigit() and not year: continue
        res = search(kind, name)
        c = [r for r in res if n in r["t"]] or [r for r in sorted(res, key=lambda r: -r["v"])[:3] if n in ((full(kind, r["id"]) or {}).get("names") or [])]
        if pool is not None: c = [r for r in c if r["id"] in pool]
        if not c: continue
        pool = {r["id"] for r in c} if pool is None else pool & {r["id"] for r in c}
        if kind == "movie":
            if year:
                near = [r for r in c if r["y"] == year] or [r for r in c if r["y"] and abs(r["y"] - year) <= 1]
                if not near: why = "השם נמצא, אבל השנה שונה"; continue
                c = near
            ds = [d for d in (full(kind, r["id"]) for r in sorted(c, key=lambda r: -r["v"])[:8]) if d]
            off = lambda d: abs(dur / 60 - d["run"]) / d["run"] if dur and d["run"] else None
            good = [d for d in ds if off(d) is not None and off(d) <= max(0.06, 4 / d["run"])]
            if len(good) == 1: return good[0], ""
            if len(ds) == 1 and len(c) == 1:
                o = off(ds[0])
                if o is not None and o > (0.35 if year and not cut else 0.15): why = "האורך לא מתאים לסרט הזה"; continue
                if (year and not cut) or (ds[0]["v"] >= 50 and not cut): return ds[0], ""
                why = "אין שנה או אורך שמאשרים"; continue
            why = "כמה סרטים עם אותו שם"
        else:
            ds = [d for d in (full(kind, r["id"]) for r in sorted(c, key=lambda r: -r["v"])[:8]) if d]
            if year: ds = [d for d in ds if d["y"] and d["y"] - 1 <= year <= max(d["last"], d["y"]) + 1] or ds
            good = [d for d in ds if (fits(d, eps) or 0) >= 0.85]
            if len(good) > 1 and year: good = [d for d in good if d["y"] == year] or good
            if len(good) == 1: return good[0], ""
            why = "כמה סדרות עם אותו שם" if len(good) > 1 or len(ds) > 1 else "מספרי הפרקים לא מתאימים לסדרה הזאת"
    return None, why


# ── תכנון ──
def tags(firsts):
    """תגיות של מעלים: מילה או שתיים שפותחות הרבה שמות שונים במאגר הזה."""
    c = {}
    for t in set(firsts):
        w = t.split()
        for n in (1, 2):
            if len(w) > n: c.setdefault(" ".join(w[:n]), set()).add(" ".join(w[n:n + 2]))
    need = max(25, len(set(firsts)) * 0.03)
    return sorted((p for p, r in c.items() if len(r) >= need and p not in ("the", "a", "an", "של", "את", "לא", "אני")), key=len, reverse=True)

def group(rows, known, kinds):
    """קבצים → סרטים וסדרות לפי השם שבקובץ."""
    parser, hits, skip = B.Parser(), [], Counter()
    for mid, uid, fn, cap, h, dur, size in rows:
        old = bool(uid) and uid in known
        if old: skip["כבר אצלנו"] += 1
        x = B.make_hit(parser, NS(id=mid, video=None, caption=cap, document=NS(file_name=fn, mime_type="video/x", file_unique_id=uid, height=h, file_size=size)), 0, None, "")
        if old and (x is None or x["e"] is None): continue   # פרק שכבר אצלנו נשאר רק כעדות לאיזו סדרה זו
        if x is None: skip["טריילרים"] += 1; continue
        if (dur and dur < 180) or (size and size < 8 << 20): skip["קצרים מדי"] += not old; continue
        x["dur"], x["old"], x["avi"] = dur, old, fn.lower().endswith((".avi", ".wmv", ".rmvb", ".flv"))
        lines = [l for l in cap.split("\n") if l.strip()][:2]
        x["names"] = list(dict.fromkeys(parser.titles(fn) + [t for l in lines for t in parser.titles(l)]))[:6]
        if kinds == ("movie" if x["e"] is not None else "tv"): continue
        hits.append(x)
    tg = tags([h["names"][0] for h in hits if h["names"]]); units = {}
    for h in hits:
        if not h["names"]: skip["בלי שם"] += not h["old"]; continue
        full_names, out = h["names"], []
        for n in full_names:
            out.append((n, False)); p = next((p for p in tg if n.startswith(p + " ")), None)
            if p: out.append((n[len(p) + 1:], True))
        out.sort(key=lambda x: x[1]); tv = h["e"] is not None
        u = units.setdefault(("tv", full_names[0]) if tv else ("movie", full_names[0], h["year"]), {"kind": "tv" if tv else "movie", "names": out, "year": h["year"], "hits": []})
        if tv and u["year"] != h["year"]: u["year"] = None
        u["hits"].append(h)
    return [u for u in units.values() if not all(h["old"] for h in u["hits"])], +skip

class Site:
    """מה כבר יש באתר."""
    def __init__(self, cat, pending):
        self.cats = Z.Cats(e.get("category") for e in cat); self.slugs, self.fuids = set(), set()
        self.movies, self.titles, self.series = set(), set(), {}
        for e in cat + pending:
            if e.get("file_unique_id"): self.fuids.add(e["file_unique_id"])
            self.slugs |= {text(s).lower() for s in [e.get("custom_slug"), *(e.get("old_slugs") or [])] if s}
            if e.get("is_live") or e.get("category") == LIVE: continue
            n = text(e.get("series_name"))
            if n: self.series.setdefault(n, []).append(e); continue
            if num(e.get("tmdb_id")): self.movies.add(int(e["tmdb_id"]))
            for t in (e.get("title"), e.get("en_title")):
                for w in F.wanted(text(t)) if text(t) else (): self.titles.add((F.norm(w), text(e.get("year"))[:4]))
        self.by_id, self.by_name, self.names = {}, {}, {F.norm(n) for n in self.series}
        for n, v in self.series.items():
            for w in F.wanted(n): self.by_name.setdefault(F.norm(w), []).append(n)
            tid = Counter(int(e["tmdb_id"]) for e in v if num(e.get("tmdb_id"))).most_common(1)
            if tid and tid[0][0]: self.by_id.setdefault(tid[0][0], []).append(n)

    def have_movie(self, d):
        return d["id"] in self.movies or any((F.norm(t), y) in self.titles for t in (d["he"], d["en"], d["any"]) if t for y in (str(d["y"]), ""))

    def have_series(self, d):
        """(שם הסדרה באתר או None, הפרקים שכבר יש)"""
        names = list(self.by_id.get(d["id"], []))
        for t in (d["he"], d["en"], d["any"]):              # סדרה באתר בלי מזהה TMDB, או עם מזהה שגוי: לפי שם ושנה
            for n in self.by_name.get(F.norm(t), []) if t else ():
                ys = {text(e.get("year"))[:4] for e in self.series[n]} - {""}
                if n not in names and (not ys or str(d["y"]) in ys): names.append(n)
        eps = set()
        for n in names:
            for e in self.series[n]:
                a, b = num(e.get("season_number")) or 1, num(e.get("episode_number"))
                if b is not None: eps |= {(a, x) for x in range(b, max(b, num(e.get("episode_number_end")) or b) + 1)}
        names.sort(key=lambda n: (bool(F.DUB.search(n)), -len(self.series[n])))
        return (names[0] if names else None), eps

    def slug(self, d):
        b = F.slugify(d["en"]) or f"{d['kind']}-{d['id']}"
        s = next(x for x in (b, f"{b}-{d['y'] or d['id']}", f"{b}-{d['id']}", f"{b}-{d['kind']}-{d['id']}") if x.lower() not in self.slugs and x not in F.RESERVED and len(x) > 1)
        self.slugs.add(s.lower()); return s

def best(vs, dub): return max(vs, key=lambda h: (h["dub"] == dub, not h["avi"], B._qrank(h["q"]), h["size"]))

def plan(units, site, progress=say):
    """→ [{d, files:[{msg,uid,s,e,e2}], ...}] מה שודאי וחדש, מהחדש לישן; ומה שלא ודאי."""
    done, t0, out, unsure, have = [0], time.time(), {}, [], 0
    def work(u):
        h = u["hits"]; eps = {(x["s"] or 1, x["e"]) for x in h} if u["kind"] == "tv" else None
        try: r = identify(u["kind"], u["names"], u["year"], max(x["dur"] for x in h) if u["kind"] == "movie" else 0, eps)
        except F.Stop: r = (None, "TMDB לא ענה")
        with LOCK:
            done[0] += 1
            if done[0] % 200 == 0: progress(f"  זוהו {done[0]} מתוך {len(units)} · נשארו בערך {max(1, round((time.time() - t0) / done[0] * (len(units) - done[0]) / 60))} דק׳")
        return u, *r
    with ThreadPoolExecutor(10) as ex: res = list(ex.map(work, units))
    if sum(w == "TMDB לא ענה" for _, _, w in res) > max(5, len(res) / 5): F.die("TMDB לא עונה כמו שצריך. לא נגעתי בכלום, לנסות שוב מאוחר יותר")
    for u, d, why in res:
        u["hits"] = [h for h in u["hits"] if not h["old"]]
        if u["kind"] == "movie" and not why and d["run"]:  # חלק, קטע או קובץ אחר עם אותו שם לא נבחר כסרט
            u["hits"] = [h for h in u["hits"] if not h["dur"] or abs(h["dur"] / 60 - d["run"]) / d["run"] <= 0.35]
        if why: unsure.append((u["names"][0][0], u["year"], len(u["hits"]), why)); continue
        out.setdefault((u["kind"], d["id"]), {"d": d, "hits": []})["hits"] += u["hits"]
    items = []
    for (kind, _), g in out.items():
        d, hs = g["d"], g["hits"]; kids = Z.for_kids(d["f"]); n = len(hs)
        if kind == "movie":
            if site.have_movie(d): have += n; continue
            files = [(None, None, None, best(hs, kids))]; name = None
        else:
            name, eps = site.have_series(d); by = {}; cnt = {int(k): v for k, v in d["seasons"].items() if int(k)}
            far = any((h["s"] or 1) == 1 and h["e"] > cnt.get(1, 0) + 3 for h in hs)     # מספור רציף, לא לפי עונות
            odd = hs if far and len({a for a, _ in eps}) > 1 else [h for h in hs if h["s"] is None] if len(cnt) > 1 and not far else []
            if odd:
                unsure.append((d["he"] or d["any"], d["y"], len(odd), "הפרקים ממוספרים ברצף, ובאתר לפי עונות" if far else "לא כתוב מאיזו עונה הפרקים")); hs = [h for h in hs if h not in odd]
                if not hs: continue
            for h in hs: by.setdefault((1 if h["s"] is None else h["s"], h["e"]), []).append(h)
            c = Counter(x for v in by.values() for x in {h["dub"] for h in v}); dub = c[True] > c[False] if c[True] != c[False] else kids
            files = []
            for k in sorted(by):
                if k in eps: have += len(by[k]); continue
                v = [h for h in by[k] if h["e2"] == h["e"]] or by[k]; h = best(v, dub)
                files.append((*k, h["e2"] if h["e2"] != h["e"] else None, h)); eps |= {(k[0], x) for x in range(k[1], h["e2"] + 1)}
            if not files: continue
        items.append({"d": d, "site": name, "new": max(h["msg"] for h in hs), "files": [{"msg": h["msg"], "uid": h["uid"], "s": s, "e": e, "e2": e2} for s, e, e2, h in files]})
    return sorted(items, key=lambda i: -i["new"]), unsure, have

def choose(items, limit):
    """עד limit קבצים, וכל סדרה שלמה או בכלל לא. רק אם שום דבר לא נכנס: ההתחלה של הראשונה."""
    if not limit: return items, 0
    out, left = [], limit
    for i in items:
        if len(i["files"]) <= left: out.append(i); left -= len(i["files"])
    if not out and items: out = [{**items[0], "files": items[0]["files"][:limit]}]
    return out, len(items) - len(out)

def rows_of(i, site, files):
    """הרשומות לקטלוג, באותו מבנה של הייבוא הקודם. files: [(קובץ, ערוץ, הודעה)]"""
    d, now = i["d"], datetime.now(timezone.utc).replace(tzinfo=None).isoformat(); m = i.get("meta")
    if not m:
        m = {"title": d["he"] or d["en"] or d["any"], "category": (site.cats.fit(d["f"]) or ["סדרות" if d["kind"] == "tv" else "סרטים"])[0], "year": str(d["y"] or ""), "tmdb_id": d["id"],
             "en_title": d["en"], "thumbnail_url": IMG + "w500" + d["poster"] if d["poster"] else "", "backdrop_url": IMG + "w780" + d["back"] if d["back"] else "", "description": d["over"], "cast": d["cast"]}
        old = site.series.get(i["site"]) if i["site"] else None
        if old:                                            # פרקים חסרים לסדרה שכבר באתר: אותו שם, קטגוריה, תמונה וכתובת
            for k in ("category", "custom_slug", "year", "en_title", "thumbnail_url", "backdrop_url", "description"):
                v = Counter(e[k] for e in old if isinstance(e.get(k), (str, int)) and text(e[k])).most_common(1)
                if v: m[k] = v[0][0]
            m["title"] = i["site"]
        elif d["kind"] == "tv":                            # האתר מקבץ פרקים לפי השם: סדרה אחרת עם אותו שם מקבלת שנה
            if F.norm(m["title"]) in site.names: m["title"] += f" ({d['y'] or d['id']})"
            site.names.add(F.norm(m["title"]))
        m.setdefault("custom_slug", None); m["custom_slug"] = m["custom_slug"] or site.slug(d); i["meta"] = m
    out = []
    for f, ch, mid in files:
        r = {"id": f"{F.slugify(d['en']) or d['kind']}-{d['id']}-" + (f"s{f['s']}e{f['e']}-" if d["kind"] == "tv" else "") + str(mid), **m, "type": "telegram", "media_kind": d["kind"],
             "video_url": f"%BASE%/stream/{ch}/{mid}", "channel_id": ch, "channel_msg_id": mid, "file_unique_id": f["uid"], "added_at": now, "created_date": now + "Z"}
        if d["kind"] == "tv":
            r.update(series_name=m["title"], season_number=f["s"], episode_number=f["e"], episode_title="")
            if f["e2"]: r["episode_number_end"] = f["e2"]
        out.append(r)
    return out


# ── העתקה (ברקע) ──
def status(**k):
    if not RUNNING: return
    ST.update(k, at=time.time()); save("status.json", ST)
RUNNING, ST, HALT = False, {}, []

def ping():
    t = time.time()
    try: ur.build_opener(ur.ProxyHandler({})).open(F.API + "/ping", timeout=15).read(); return time.time() - t
    except OSError: return 99

async def calm():
    """ממשיכים רק כשהאתר עונה מהר, פעמיים ברצף."""
    good = 0
    while not HALT:
        good = good + 1 if await asyncio.to_thread(ping) < SLOW else 0
        if good >= 2: status(wait=""); return
        if not good: status(wait="האתר עמוס, מחכה שיירגע"); await nap(20)

async def nap(s):
    end = time.time() + s
    while time.time() < end and not HALT: await asyncio.sleep(min(1, max(0, end - time.time())))

def post(**b):
    r = ur.Request(F.API + "/content/mutate", json.dumps({"password": F.setting("PANEL_PASSWORD"), **b}).encode(), {"Content-Type": "application/json"})
    return json.load(ur.build_opener(ur.ProxyHandler({})).open(r, timeout=240))

async def put(rows):
    """שומר באתר ומוודא בקובץ עצמו. המזהים קבועים, ולכן שמירה חוזרת לא מכפילה."""
    ids = {r["id"] for r in rows}
    for n in range(20):
        try:
            await asyncio.to_thread(lambda: post(upsert=rows))
            if ids <= {text(e.get("id")) for e in F.catalog()}: return True
        except urllib.error.HTTPError as e:
            if e.code in (401, 403): say("❌ השרת דחה את סיסמת הפאנל"); return False
            say(f"  השמירה נכשלה ({e.code}), מנסה שוב")
        except OSError as e: say(f"  השרת לא ענה לשמירה ({type(e).__name__}), מנסה שוב")
        status(wait="השמירה באתר לא הצליחה, מנסה שוב"); await asyncio.sleep(float(E("ZV_RETRY", "30")))
    return False

async def run():
    """מבצע את run.json. אפשר להפסיק בכל רגע ולהריץ שוב: מה שהועתק לא יועתק פעמיים."""
    global RUNNING
    job = load("run.json", None)
    if not job or job.get("over"): say("אין ייבוא לביצוע"); return
    RUNNING = True; chans = our_channels(); flat = [(n, f) for n, i in enumerate(job["items"]) for f in i["files"]]
    ST.clear(); ST.update(phase="run", msg="", undo=len(job["ids"]), total=len(flat), copied=0, saved=len(job["saved"]), gone=0, started=time.time(), state="עובד", title=job["title"], wait="")
    status(); await calm()
    if HALT: status(state="נעצר"); return
    tg, chat, can = await connect(job["src"], chans)
    try:
        site = Site(F.catalog(), []); saved, here = set(job["saved"]), copied()
        for i in job["items"]:                              # הכתובת שנקבעה בריצה שנקטעה שייכת לאותו פריט
            if i.get("meta"): site.slugs.add(text(i["meta"]["custom_slug"]).lower())
        _, where = await sync_ours(tg, chans)
        todo, ready = [], []
        def has(f): return here.get(f["uid"]) or where.get(f["uid"])
        for n, f in flat:
            if f["uid"] in saved: continue
            if has(f): ready.append((n, f, *has(f)))
            elif f["uid"] not in job["gone"]: todo.append((n, f))
        full_at, last = int(F.setting("CHANNEL_MAX_MESSAGES") or 950000), time.time()
        async def dest():
            for ch in can:
                async for m in tg.history(ch):
                    if m.id < full_at: return ch
                    break
                else: return ch
            F.die("כל ערוצי האחסון מלאים")
        async def flush(force=False):
            nonlocal last, ready
            while ready and (force or len(ready) >= SAVE_AT or time.time() - last > SAVE_SEC):
                part, ready = ready[:SAVE_AT], ready[SAVE_AT:]; rows = []
                for n in dict.fromkeys(p[0] for p in part): rows += rows_of(job["items"][n], site, [(f, c, m) for k, f, c, m in part if k == n])
                save("run.json", job); await calm() if not HALT else None
                if not await put(rows): F.die("לא הצלחתי לשמור באתר. מה שהועתק נשמר, ואפשר להמשיך אחר כך")
                saved.update(p[1]["uid"] for p in part); job["saved"] = sorted(saved); job["ids"] += [r["id"] for r in rows]; save("run.json", job)
                last = time.time(); status(saved=len(saved), undo=len(job["ids"]), wait="")
        status(copied=len(ready) + len(saved), gone=len(job["gone"])); to, tries = await dest() if todo else 0, 0
        while todo and not HALT:
            await flush(); await calm()
            if HALT: break
            part, t = todo[:CHUNK], time.time()
            try: ids = await tg.forward(chat.id, to, [f["msg"] for _, f in part]); tries = 0
            except Gone: break
            except Exception as e:
                name = type(e).__name__; tries += 1
                if "Restricted" in name or "Forwards" in name: F.die("המאגר הזה חוסם העברות, ולכן אי אפשר להביא ממנו")
                if "Admin" in name or "Forbidden" in name or tries > 6: F.die(f"ההעתקה נכשלה ({name}). אפשר להמשיך אחר כך")
                say(f"  העתקה נכשלה ({name}), בודק מה עבר ומנסה שוב"); await nap(10 * tries)
                where.update((await sync_ours(tg, chans))[1]); ids = None    # אולי עבר והתשובה הלכה לאיבוד
                if "MessageIdInvalid" in name or "MessageIdsEmpty" in name: ids = [None] * len(part)
            left, new = [], []
            for k, (n, f) in enumerate(part):
                at = (to, ids[k]) if ids and ids[k] else where.get(f["uid"])
                if at: new.append([f["uid"], *at]); here[f["uid"]] = at; ready.append((n, f, *at))
                elif ids is None: left.append((n, f))
                else: job["gone"].append(f["uid"])          # נמחק מהמאגר בינתיים
            journal(new); todo = left + todo[CHUNK:]; status(copied=len(ready) + len(saved), gone=len(job["gone"]))
            if ids and max(x or 0 for x in ids) >= full_at: to = await dest()
            if todo: await nap(len(part) * 60 / PER_MIN - (time.time() - t))
        await flush(True)
        if job["gone"]:
            no, lost = load("gone.json", {}), set(job["gone"]); k = str(chat.id)
            no[k] = sorted({*no.get(k, []), *(f["msg"] for _, f in flat if f["uid"] in lost)}); save("gone.json", no)
        if not todo: job["over"] = time.time(); save("run.json", job)
        status(state="נגמר" if not todo else "נעצר", wait=""); say(f"{ST['state']}: {ST['saved']} עלו לאתר, {ST['gone']} כבר לא היו במאגר")
    finally: await tg.close()

def start():
    """מפעיל את ההעתקה כשירות זמני, נפרד מהאתר ומוגבל במעבד ובזיכרון."""
    if E("ZV_FG"): return main_run()
    subprocess.run(["systemctl", "reset-failed", UNIT], capture_output=True)
    env = [f"--setenv={k}={v}" for k, v in os.environ.items() if k.startswith("ZV_")]
    r = subprocess.run(["systemd-run", f"--unit={UNIT}", "--collect", "-p", "Nice=15", "-p", "IOSchedulingClass=idle", "-p", "CPUWeight=20", "-p", "MemoryMax=1500M",
                        "-p", "KillSignal=SIGINT", "-p", "TimeoutStopSec=300", *env, sys.executable, "-W", "ignore", os.path.abspath(__file__), "--run"], capture_output=True, text=True)
    if r.returncode: F.die("לא הצלחתי להפעיל ברקע: " + r.stderr.strip()[:200])
    say("\n🟢 רץ ברקע. אפשר לסגור את הטרמינל.\nמה המצב: zvimport --status\nלעצור: zvimport --stop\nלהוריד מהאתר: zvimport --undo")

def active(): return subprocess.run(["systemctl", "show", "-p", "ActiveState", "--value", UNIT], capture_output=True, text=True).stdout.strip() in ("active", "activating", "deactivating", "reloading")

def main_run():
    global RUNNING
    signal.signal(signal.SIGINT, lambda *a: HALT.append(1)); signal.signal(signal.SIGTERM, lambda *a: HALT.append(1))
    try: asyncio.run(run())
    except Gone: RUNNING = True; status(state="נעצר", wait="")
    except SystemExit as e: RUNNING = True; status(state="נעצר", wait=text(e.code)); say(e.code)
    except Exception as e: RUNNING = True; status(state="נעצר", wait=f"תקלה: {type(e).__name__}: {e}"[:200]); raise

def show():
    s, on = load("status.json", None), active()
    if not s or s.get("phase") != "run": say((s or {}).get("msg") or "עוד לא היה ייבוא"); return
    st = "🟢 עובד" if on else "✅ נגמר" if s["state"] == "נגמר" else "⏸ נעצר באמצע. להמשיך: zvimport"
    say(f"{st}\nמאגר: {s['title']}\nהועתקו: {s['copied']} מתוך {s['total']} · עלו לאתר: {s['saved']}" + (f" · כבר לא במאגר: {s['gone']}" if s["gone"] else ""))
    if s["wait"]: say("⏳ " + s["wait"])
    if on and s["copied"] < s["total"]: say(f"נשארו לפחות {max(1, round((s['total'] - s['copied'] - s['gone']) / PER_MIN))} דק׳")

def undo(sure=False):
    job = load("run.json", None)
    if not sure and active(): F.die("הייבוא רץ עכשיו. קודם --stop")
    if not job or not job["ids"]: F.die("אין מה להוריד")
    have = {text(e.get("id")) for e in F.catalog()}; ids = [i for i in job["ids"] if i in have]
    if not sure and not F.ask(f"להוריד מהאתר {len(ids)} פריטים מהייבוא האחרון ({job['title']})? הקבצים נשארים בערוץ שלנו"): say("לא שיניתי כלום"); return
    if ids: post(delete_ids=ids)
    save("undone.json", sorted({*load("undone.json", []), *job["saved"]})); job.update(ids=[], saved=[], over=time.time(), undone=True); save("run.json", job)
    status(phase="undo", state="נגמר", undo=0, left=0); say(f"✅ ירדו {len(ids)} פריטים")


# ── תפריט ──
def parse_src(s):
    s = text(s)
    m = re.search(r"t\.me/c/(\d+)", s)
    if m: return int("-100" + m[1])
    if re.fullmatch(r"-?\d{5,}", s): return int(s) if s.startswith("-") else int("-100" + s)
    if re.search(r"t\.me/(?:\+|joinchat/)", s): return s
    m = re.fullmatch(r"(?:https?://)?(?:t\.me/|@)?([A-Za-z]\w{3,})/?(?:\d+)?", s)
    return m[1] if m else None

def prompt(q):
    try: return input(q).strip()
    except EOFError: F.die("צריך להריץ בטרמינל. לא שיניתי כלום")

def tmdb_key():
    try: extra = json.load(open(F.data_dir() + "/tmdb_keys.json"))
    except (OSError, ValueError): extra = []
    for F.KEY in [k for k in dict.fromkeys([F.setting("TMDB_API_KEY"), *extra]) if k]:
        try: F.tmdb("/configuration"); return
        except F.Stop: pass
    F.die("TMDB לא עונה, או שאין מפתח בשרת. לא שיניתי כלום")

async def gather_src(src):
    tg, chat, _ = await connect(src, our_channels())
    try:
        if getattr(chat, "has_protected_content", False): F.die("המאגר הזה חוסם העברות, ולכן אי אפשר להביא ממנו")
        say(f"📦 {chat.title}\nבודק מה כבר אצלנו…"); known, _ = await sync_ours(tg, our_channels())
        say("סורק את המאגר… (בפעם הראשונה כמה דקות, אחר כך רק מה שחדש)"); return chat, known, await scan(tg, chat)
    finally: await tg.close()

def freed(site):
    """הועתקו לערוץ שלנו אבל לא באתר: ייבוא שבוטל, או שנקטע לפני השמירה. מותר להביא אותם, בלי להעתיק שוב."""
    job = load("run.json", None) or {"items": [], "saved": [], "gone": []}
    left = set() if job.get("over") else {f["uid"] for i in job["items"] for f in i["files"]} - set(job["saved"]) - set(job["gone"])
    return (set(load("undone.json", [])) | left) - site.fuids

def site_now():
    try: pend = json.load(open(F.data_dir() + "/new_uploads.json", encoding="utf-8"))
    except (OSError, ValueError): pend = []
    return Site(F.catalog(), pend)

def prepare(src, kinds):
    """סורק ומזהה. שומר plan.json (מה שיועתק) ו-plan_ui.json (מה שהפאנל מציג), ומחזיר את התוכנית."""
    tmdb_key(); chat, known, rows = asyncio.run(gather_src(src)); src = src if isinstance(src, str) and not src.startswith("http") else chat.id
    save("sources.json", [{"src": src, "title": chat.title}] + [b for b in load("sources.json", []) if b["src"] != src][:14])
    site = site_now(); known = (known | site.fuids) - freed(site)
    lost = set(load("gone.json", {}).get(str(chat.id), [])); rows = [r for r in rows if r[0] not in lost]
    units, skip = group(rows, known, kinds)
    say(f"{len(rows)} סרטונים במאגר. מזהה {len(units)} שמות מול TMDB…"); CACHE.update(load("tmdb.json", {}))
    try: items, unsure, have = plan(units, site)
    finally: save("tmdb.json", {k: v for k, v in CACHE.items() if time.time() - v[0] < 7 * 86400})
    for i in items:
        old = [text(e.get("category")) for e in site.series.get(i["site"] or "", [])]
        i["cat"] = Counter(old).most_common(1)[0][0] if old else (site.cats.fit(i["d"]["f"]) or ["סדרות" if i["d"]["kind"] == "tv" else "סרטים"])[0]
        i["id"], i["name"] = f"{i['d']['kind']}-{i['d']['id']}", i["site"] or i["d"]["he"] or i["d"]["en"] or i["d"]["any"]
    P = {"src": src, "title": chat.title, "at": time.time(), "all": len(rows), "have": skip.pop("כבר אצלנו", 0) + have, "skip": dict(skip), "items": items,
         "unsure": sorted([list(u) for u in unsure], key=lambda x: -x[2])}
    save("plan.json", P)
    save("plan_ui.json", {**P, "unsure": P["unsure"][:500], "unsure_n": sum(u[2] for u in unsure), "src": "", "items": [[i["id"], i["name"], i["d"]["y"], len(i["files"]), i["cat"], bool(i["site"]), i["d"]["poster"]] for i in items]})
    return P

def commit(P, chosen):
    """מה שנבחר הופך לעבודה. מה שעלה לאתר מאז הבדיקה יורד ממנה."""
    site, out = site_now(), []
    for i in chosen:
        if i["d"]["kind"] == "movie":
            if site.have_movie(i["d"]): continue
            fs = i["files"]
        else:
            n, eps = site.have_series(i["d"]); i["site"] = n; fs = [f for f in i["files"] if (f["s"], f["e"]) not in eps]
        fs = [f for f in fs if f["uid"] not in site.fuids]
        if fs: out.append({"d": i["d"], "site": i["site"], "files": fs})
    save("undone.json", sorted(freed(site)))
    save("run.json", {"src": P["src"], "title": P["title"], "items": out, "saved": [], "gone": [], "ids": [], "at": time.time()})
    return sum(len(i["files"]) for i in out)

def scan_now():
    """הבדיקה של הפאנל. אין מה לקלקל באמצע: הכול נשמר בקבצים שלמים, ולכן עצירה היא מיידית."""
    global RUNNING
    RUNNING = True; q = load("request.json", {}); ST.update(phase="scan", state="עובד", wait="", msg="מתחבר לטלגרם…", undo=load("status.json", {}).get("undo", 0)); status()
    for s in (signal.SIGINT, signal.SIGTERM): signal.signal(s, lambda *a: (status(state="נעצר", msg="הבדיקה נעצרה. בפעם הבאה היא תמשיך מאותו מקום"), os._exit(0)))
    src = parse_src(q.get("source"))
    if not src: F.die("לא הבנתי את שם המאגר")
    P = prepare(src, q.get("kinds") if q.get("kinds") in ("movie", "tv") else "all")
    status(state="מוכן", msg=f"נמצאו {len(P['items'])} סרטים וסדרות חדשים")

def go_now():
    q, P = load("request.json", {}), load("plan.json", None)
    if not P: F.die("צריך קודם לבדוק מה יש במאגר")
    off = set(q.get("off") or []); chosen, _ = choose([i for i in P["items"] if i["id"] not in off], int(q.get("limit") or 0))
    if not commit(P, chosen): F.die("אין מה להביא: הכול כבר באתר")
    for f in ("plan.json", "plan_ui.json"): os.remove(os.path.join(home(), f))
    main_run()

def main(argv):
    if active(): say("הייבוא כבר רץ:"); return show()
    F.setting("PANEL_PASSWORD") or F.die("לא מצאתי את סיסמת הפאנל בהגדרות השרת")
    job = load("run.json", None)
    if job and not job.get("over"):
        left = sum(len(i["files"]) for i in job["items"]) - len(job["saved"]) - len(job["gone"])
        if prompt(f"יש ייבוא שלא נגמר מ«{job['title']}», נשארו {left} קבצים. [Enter = להמשיך אותו / n = להתחיל חדש] ").lower() != "n": return start()
    book = load("sources.json", []); a = argv[0] if argv else ""
    if not a:
        for n, b in enumerate(book, 1): say(f"  {n}. {b['title']}")
        a = prompt("מאיזה מאגר? (@שם, קישור, או -100…" + (", או מספר מהרשימה" if book else "") + "): ")
    src = book[int(a) - 1]["src"] if a.isdigit() and 1 <= int(a) <= len(book) else parse_src(a)
    if not src: F.die("לא הבנתי את שם המאגר")
    k = prompt("מה להביא? 1 = הכול · 2 = רק סרטים · 3 = רק סדרות [Enter = הכול] "); P = prepare(src, {"2": "movie", "3": "tv"}.get(k, "all"))
    items, unsure, rep = P["items"], P["unsure"], os.path.join(home(), "report.txt")
    def report(chosen):
        with open(os.open(rep, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as h:
            ids = {i["id"] for i in chosen}
            for head, v in (("יעלו לאתר", [i for i in items if i["id"] in ids]), ("זוהו, ולא בייבוא הזה", [i for i in items if i["id"] not in ids])):
                h.write(f"── {head} ({len(v)}) ──\n" + "".join(f"{i['name']} ({i['d']['y'] or '?'})" + (f" · {len(i['files'])} פרקים" if i["d"]["kind"] == "tv" else "") + f" → {i['cat']}" + (" · משלים סדרה קיימת" if i["site"] else "") + "\n" for i in v) + "\n")
            h.write(f"── לא ודאי, לא מועתק ({len(unsure)}) ──\n" + "".join(f"{n} ({y or '?'}) · {c} קבצים · {w}\n" for n, y, c, w in unsure))
    total = sum(len(i["files"]) for i in items); mv = [i for i in items if i["d"]["kind"] == "movie"]; tv = [i for i in items if i["d"]["kind"] == "tv"]
    say(f"\n🎬 סרטים חדשים: {len(mv)}\n📺 סדרות: {len(tv)} ({sum(len(i['files']) for i in tv)} פרקים, {sum(bool(i['site']) for i in tv)} מהן משלימות סדרה שכבר באתר)")
    say(f"כבר יש לנו: {P['have']} · לא ודאי, לא אגע: {sum(u[2] for u in unsure)}" + "".join(f" · {k}: {v}" for k, v in P["skip"].items()))
    report(items)
    if not items: say(f"אין מה להביא. הדוח: less {rep}"); return
    while True:
        a = prompt(f"\nכמה קבצים להביא? [מספר / Enter = הכול, {total}] ")
        if a and not (a.isdigit() and int(a)): say("צריך מספר"); continue
        chosen, left = choose(items, int(a) if a else 0); report(chosen); n = sum(len(i["files"]) for i in chosen)
        say(f"\nיעלו {n} קבצים: {sum(i['d']['kind'] == 'movie' for i in chosen)} סרטים ו-{sum(i['d']['kind'] == 'tv' for i in chosen)} סדרות" + (f" · {left} יישארו לפעם הבאה" if left else ""))
        for c, k in Counter(i["cat"] for i in chosen).most_common(): say(f"  {k} → {c}")
        say("לדוגמה: " + " · ".join(f"{i['name']} ({i['d']['y']})" for i in chosen[:8]))
        say(f"הרשימה המלאה: less {rep}\nזמן: בערך {max(1, round(n / PER_MIN))} דק׳, אם טלגרם לא יבקש להמתין. האתר ממשיך לעבוד")
        a = prompt("להתחיל? [y = כן / m = לבחור מספר אחר / Enter = לא] ").lower()
        if a == "m": continue
        if a not in ("y", "כן"): say("לא שיניתי כלום"); return
        break
    if commit(P, chosen): start()
    else: say("אין מה להביא: הכול כבר באתר")

def service(fn):
    """מריץ פעולה של הפאנל. כל עצירה נכתבת למצב, כדי שהפאנל יראה למה."""
    global RUNNING
    RUNNING = True; ST.update({**load("status.json", {}), "state": "עובד", "wait": "", "msg": ""}); status()
    try: fn()
    except SystemExit as e:
        if text(e.code) not in ("", "0"): status(state="נעצר", msg=text(e.code)); say(e.code)
    except Exception as e: status(state="נעצר", msg=f"תקלה: {type(e).__name__}: {e}"[:200]); raise

if __name__ == "__main__":
    a = sys.argv[1:]
    try:
        if "--run" in a: main_run()
        elif "--scan" in a: service(scan_now)
        elif "--go" in a: service(go_now)
        elif "--undo-now" in a: service(lambda: undo(True))
        elif "--status" in a: show()
        elif "--stop" in a: say("⏹ עוצר אחרי שמירת מה שהועתק…") or subprocess.run(["systemctl", "stop", UNIT]); show()
        elif "--undo" in a: undo()
        else: os.nice(10); main([x for x in a if not x.startswith("--")])
    except KeyboardInterrupt: say("\nנעצר. הסריקה שמורה, ובפעם הבאה תמשיך מאותו מקום")
