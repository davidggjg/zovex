# -*- coding: utf-8 -*-
"""ZOVEX · סרט שצופים בו יורד לדיסק, ומשם מוגש. [movie_cache]

  · הקישור לא משתנה. לכל חתיכה (1MB) השרת בוחר לבד: יש בדיסק → מהדיסק, אין → מטלגרם.
  · מה שמגיע לצופה מטלגרם נכתב לדיסק תוך כדי. הצופה אף פעם לא מחכה לכתיבה.
  · אחרי START_AFTER שניות של צפייה הבוטים מורידים ברקע את ההמשך (ואחריו את ההתחלה),
    רק כשיש מספיק בוטים פנויים, כדי שצופים אחרים לא ייפגעו.
  · כשהמקום נגמר נמחק הסרט שהכי הרבה זמן לא צפו בו. סרט שצופים בו לא נמחק.
  · כל תקלה כאן → None → המסלול הרגיל. כיבוי: הדף ‎/stream/cache‎, או MC=0 ב-‎.env‎.

main.py קורא רק ל-setup(globals()) ול-serve(...).
"""
import asyncio, base64, json, os, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

MB = 1024 * 1024
E = os.environ.get
START_AFTER = float(E("MC_START_AFTER", "90"))      # שניות צפייה לפני הורדה מלאה
START_MB = int(E("MC_START_MB", "15"))              # וגם: כמה MB כבר נצפו (מסנן הצצות)
BG_MAX = int(E("MC_BG_MAX", "2"))                   # כמה סרטים יורדים ברקע במקביל
BG_MBPS = float(E("MC_BG_MBPS", "8"))               # תקרת מהירות לכל הורדה, MB לשנייה
FREE_BOTS = int(E("MC_FREE_BOTS", "12"))            # פחות בוטים פנויים מזה → ההורדה מחכה
MIN_FREE_GB = float(E("MC_MIN_FREE_GB", "6"))       # תמיד נשאר פנוי בדיסק
PROTECT = float(E("MC_PROTECT", "900"))             # סרט שנגעו בו בזמן הזה לא נמחק
MARGIN = 32                                         # ההורדה מתחילה כך לפני הצופה (הוא מושך בעצמו 24)
RUN = 64                                            # גודל מנת הורדה, ב-MB
JOIN = 8                                            # רצף מינימלי בדיסק שבשבילו עוזבים את טלגרם

G = {}
_io = ThreadPoolExecutor(max_workers=6, thread_name_prefix="mcache")
_movies = {}            # (chat, msg) → Movie
_watch = {}             # (chat, msg) → מצב הצפייה
_fills = {}             # (chat, msg) → task
_skip = set()           # נמחקו ידנית בזמן צפייה: לא נשמרים שוב עד שהצפייה נגמרת
_st = {"disk_mb": 0, "tg_mb": 0, "stored_mb": 0, "deleted": 0, "completed": 0, "errors": 0}
_cfg = {"on": E("MC", "1") not in ("0", "false", "no"), "max_gb": float(E("MC_MAX_GB", "12"))}
_x = {"dir": None, "loaded": False, "keeper": None, "writes": 0, "free": (0.0, 0), "pause": 0.0}


class Movie:
    def __init__(self, key, size, name, base, have=None):
        self.key, self.size, self.name, self.base = key, size, name, base
        self.n = (size + MB - 1) // MB
        self.have = have if have is not None else bytearray(self.n)
        self.count = sum(self.have)
        self.last, self.dirty, self.dead = time.time(), False, False
        self.pending = set()

    bin = property(lambda s: s.base + ".bin")
    map = property(lambda s: s.base + ".map")

    def plen(self, i):
        return min(MB, self.size - i * MB)

    def save(self):
        """קודם הנתונים לדיסק ורק אז המפה — שהמפה לא תבטיח חתיכה שלא נכתבה."""
        if self.dead:
            return
        self.dirty = False
        bits = bytes(self.have)
        fd = os.open(self.bin, os.O_RDWR)
        try:
            os.fdatasync(fd)
        finally:
            os.close(fd)
        t = "%s.tmp%d" % (self.map, time.time_ns())
        with open(t, "w", encoding="utf-8") as f:
            json.dump({"key": self.key, "size": self.size, "name": self.name, "last": self.last,
                       "have": base64.b64encode(bits).decode()}, f, ensure_ascii=False)
        if self.dead:
            os.unlink(t)
        else:
            os.replace(t, self.map)


def _log(*a):
    G["log"].info("mcache: " + a[0], *a[1:])


def _run(fn, *a):
    return asyncio.get_running_loop().run_in_executor(_io, fn, *a)


# ── דיסק ────────────────────────────────────────────────────────────────────
def _load():
    if _x["loaded"]:
        return
    _x["loaded"] = True
    try:
        c = json.loads((Path(G["DATA_DIR"]) / "movie_cache.json").read_text())
        if "on" in c and E("MC") is None:
            _cfg["on"] = bool(c["on"])
        _cfg["max_gb"] = float(c.get("max_gb", _cfg["max_gb"]))
    except Exception:
        pass
    for d in (E("MC_DIR", "/var/cache/zovex-movies"), str(Path(G["DATA_DIR"]) / "movie_cache")):
        try:
            os.makedirs(d, mode=0o700, exist_ok=True)
            t = os.path.join(d, ".w")
            open(t, "w").close()
            os.unlink(t)
            _x["dir"] = d
            break
        except OSError:
            continue
    if not _x["dir"]:
        _cfg["on"] = False
        G["log"].warning("mcache: אין תיקייה לכתיבה — כבוי")
        return
    good = set()
    for p in Path(_x["dir"]).glob("*.map"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            m = Movie(tuple(d["key"]), int(d["size"]), d.get("name", ""), str(p)[:-4],
                      bytearray(base64.b64decode(d["have"])))
            if len(m.have) != m.n or m.key in _movies or not os.path.exists(m.bin):
                continue
            m.last = float(d.get("last", 0))
            _movies[m.key] = m
            good.add(m.base)
        except Exception:
            continue
    for p in Path(_x["dir"]).iterdir():             # שאריות מהפעלה שנקטעה
        try:
            if str(p).split(".tmp")[0].rsplit(".", 1)[0] not in good:
                p.unlink()
        except OSError:
            pass


def _save_cfg():
    p = Path(G["DATA_DIR"]) / "movie_cache.json"
    t = str(p) + ".tmp"
    with open(t, "w") as f:
        json.dump(_cfg, f)
    os.replace(t, p)


def _free():
    at, v = _x["free"]
    if time.monotonic() - at > 3:
        s = os.statvfs(_x["dir"])
        v = s.f_bavail * s.f_frsize
        _x["free"] = (time.monotonic(), v)
    return v


def _used():
    return sum(m.count + len(m.pending) for m in _movies.values()) * MB


def _drop(m):
    """מוחק סרט. שם הקובץ ייחודי, ולכן מי שקורא ממנו כרגע פשוט חוזר לטלגרם."""
    m.dead = True
    if _movies.get(m.key) is m:
        del _movies[m.key]
    _st["deleted"] += 1

    def rm():
        for p in (m.bin, m.map):
            try:
                os.unlink(p)
            except OSError:
                pass
        _x["free"] = (0.0, 0)
    _io.submit(rm)


def _busy(key):
    w = _watch.get(key)
    if not w:
        return False
    idle = time.time() - w["last"]
    return idle < min(120, PROTECT) or (w["open"] > 0 and idle < PROTECT)


def _room(key, need=MB):
    """יש מקום ל-need? מפנה סרטים ישנים אם צריך. לעולם לא סרט בצפייה."""
    cap = _cfg["max_gb"] * 1024 * MB
    floor = MIN_FREE_GB * 1024 * MB
    used, free = _used(), _free()
    if used + need <= cap and free - need >= floor:
        return True
    now = time.time()
    for m in sorted(_movies.values(), key=lambda m: m.last):
        if m.key == key or m.key in _fills or _busy(m.key) or now - m.last < PROTECT:
            continue
        got = m.count * MB
        _log("מפנה מקום: %s (%dMB)", m.name, m.count)
        _drop(m)
        used -= got
        free += got
        if used + need <= cap and free - need >= floor:
            return True
    return False


def _movie(key, size, name, create=False):
    m = _movies.get(key)
    if m and m.size != size:                        # הקובץ בהודעה הוחלף
        _drop(m)
        m = None
    if m is None and create and size <= _cfg["max_gb"] * 1024 * MB * 0.6 and _room(key, 64 * MB):
        base = os.path.join(_x["dir"], "%d_%d.%d" % (key[0], key[1], time.time_ns()))
        m = Movie(key, size, name, base)
        os.close(os.open(m.bin, os.O_CREAT | os.O_RDWR | os.O_EXCL, 0o600))
        m.dirty = True                              # המפה נכתבת ברקע
        _movies[key] = m
    return m


def _pread(m, i):
    fd = os.open(m.bin, os.O_RDONLY)
    try:
        d = os.pread(fd, m.plen(i), i * MB)
    finally:
        os.close(fd)
    return d if len(d) == m.plen(i) else None


def _pwrite(m, i, data):
    fd = os.open(m.bin, os.O_WRONLY)                # בלי O_CREAT: סרט שנמחק לא חוזר לחיים
    try:
        v, off = memoryview(data), i * MB
        while v:
            k = os.pwrite(fd, v, off)
            v, off = v[k:], off + k
    finally:
        os.close(fd)


async def _read(m, i):
    try:
        d = await asyncio.wait_for(_run(_pread, m, i), 5)
        if d is not None and not m.dead:
            m.last = time.time()
            return d
    except (OSError, asyncio.TimeoutError):
        pass
    if m.have[i] and not m.dead:                    # חתיכה פגומה או דיסק תקוע — שוכחים אותה
        m.have[i] = 0
        m.count -= 1
        m.dirty = True
    return None


def _store(m, i, data):
    """כותב ברקע ומחזיר מיד. דיסק איטי או מלא → פשוט לא נשמר."""
    if (m is None or m.dead or m.have[i] or i in m.pending or len(data) != m.plen(i)
            or _x["writes"] >= 48 or time.monotonic() < _x["pause"] or not _room(m.key)):
        return None
    m.pending.add(i)
    _x["writes"] += 1

    async def go():
        try:
            await _run(_pwrite, m, i, data)
            if not m.dead and not m.have[i]:
                m.have[i] = 1
                m.count += 1
                m.dirty = True
                _st["stored_mb"] += 1
        except OSError as e:
            if not m.dead:
                _st["errors"] += 1
                _x["pause"] = time.monotonic() + 60
                _log("כתיבה נכשלה (%s) — הפסקה של דקה", e)
        finally:
            m.pending.discard(i)
            _x["writes"] -= 1
    return asyncio.create_task(go())


# ── משיכה מטלגרם ────────────────────────────────────────────────────────────
async def _pieces(key, size, i0, i1):
    """חתיכות שלמות i0..i1 לפי הסדר, דרך מנוע ההזרמה הקיים."""
    fn = G.get("_ra_gen") or G["_channel_range_gen"]
    src = fn(key[0], key[1], i0 * MB, min(size, (i1 + 1) * MB) - 1)
    buf, i = bytearray(), i0
    try:
        async for c in src:
            if not buf and len(c) == min(MB, size - i * MB):
                yield i, bytes(c)
                i += 1
                continue
            buf += c
            while i <= i1 and len(buf) >= min(MB, size - i * MB):
                k = min(MB, size - i * MB)
                yield i, bytes(buf[:k])
                del buf[:k]
                i += 1
    finally:
        await src.aclose()


def _run_on_disk(m, i, last):
    """כדאי לעבור לדיסק ב-i? רק אם יש שם רצף, אחרת קופצים הלוך ושוב."""
    return m is not None and all(m.have[i:min(i + JOIN, last + 1)])


async def _gen(key, size, name, start, end):
    w = _watch.setdefault(key, {"first": time.time(), "last": 0.0, "mb": 0.0, "pos": 0, "open": 0})
    now = time.time()
    if now - w["last"] > 300 and not w["open"]:
        w.update(first=now, mb=0.0)
    w["last"] = now
    w["open"] += 1
    pos, last_i, tg, tg_end, staggered = start, end // MB, None, -1, False
    tail = size - 16 * MB                           # קריאת אינדקס בסוף הקובץ אינה "מיקום הצופה"
    try:
        while pos <= end:
            i = pos // MB
            m = _movies.get(key)
            data = None
            if tg is not None and i > tg_end:       # המנה מטלגרם נגמרה
                await tg.aclose()
                tg = None
            if m and m.have[i] and (tg is None or _run_on_disk(m, i, last_i)):
                data = await _read(m, i)
                if data is not None:
                    _st["disk_mb"] += 1
                    if tg is not None:
                        await tg.aclose()
                        tg = None
            if data is None and tg is None and i < G["EDGE_HEAD"] // MB:
                h = G["_edge_read"](key[0], key[1], "head", G["EDGE_HEAD"])
                if h and len(h) >= (i + 1) * MB:
                    data = h[i * MB:(i + 1) * MB]
            if data is None:
                if tg is None:
                    if not staggered:
                        staggered = True
                        await G["_stagger_new_stream"]()
                    j = i + 1
                    while j <= last_i and not _run_on_disk(m, j, last_i):
                        j += 1
                    tg_end = j - 1
                    tg = _pieces(key, size, i, tg_end)
                try:
                    k, data = await tg.__anext__()
                except StopAsyncIteration:
                    raise G["StreamGap"]("mcache: טלגרם נגמר ב-%d" % i)
                if k != i:
                    raise G["StreamGap"]("mcache: חתיכה %d במקום %d" % (k, i))
                _st["tg_mb"] += 1
                if _cfg["on"] and key not in _skip:
                    m = m if m and not m.dead else _movie(key, size, name, create=True)
                    _store(m, i, data)
            chunk = data[pos - i * MB:min(len(data), end + 1 - i * MB)]
            pos += len(chunk)
            w["last"] = time.time()
            w["mb"] += len(chunk) / MB
            if i * MB < tail or w["pos"] == 0:
                w["pos"] = i
            yield chunk
    finally:
        w["open"] -= 1
        w["last"] = time.time()
        if tg is not None:
            await tg.aclose()


# ── הורדה ברקע ──────────────────────────────────────────────────────────────
def _next_run(m, pos):
    """המנה הבאה שחסרה: קודם קדימה מהצופה, אחר כך מה שלידו, ובסוף ההתחלה."""
    for a, b in ((pos + MARGIN, m.n), (pos, m.n), (0, m.n)):
        i = m.have.find(0, max(0, a), b)
        if i >= 0:
            j = m.have.find(1, i, min(i + RUN, m.n))
            return i, (j if j >= 0 else min(i + RUN, m.n)) - 1
    return None


def _idle_bots():
    now, busy = time.time(), G["_bot_streams"]
    return sum(1 for b in G["_stream_bots"] if b["cooldown_until"] < now and not busy.get(b["name"]))


async def _fill(key, size, name):
    fails = 0
    try:
        while _cfg["on"] and _busy(key) and key not in _skip and fails < 5:
            m = _movie(key, size, name, create=True)
            if m is None or not _room(key, 64 * MB):
                await asyncio.sleep(30)
                continue
            r = _next_run(m, _watch[key]["pos"])
            if r is None:
                await _run(m.save)
                _st["completed"] += 1
                _log("ירד כולו: %s (%dMB)", name, m.count)
                return
            if _idle_bots() < min(FREE_BOTS, len(G["_stream_bots"]) // 2):
                await asyncio.sleep(5)
                continue
            src, t0, k = _pieces(key, size, *r), time.monotonic(), 0
            try:
                async for i, data in src:
                    t = _store(m, i, data)
                    if t is not None:
                        await t
                    k += 1
                    if m.dead or not _cfg["on"] or not _busy(key):
                        break
                    ahead = k / BG_MBPS - (time.monotonic() - t0)
                    if ahead > 0:
                        await asyncio.sleep(ahead)
                fails = 0 if k else fails + 1
                if k and not m.have[r[0]] and not m.dead:       # לא נשמר (דיסק) — לא רצים בלולאה
                    await asyncio.sleep(30)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                fails += 1
                _log("הורדה ברקע נקטעה (%s: %s) — ניסיון %d", type(e).__name__, e, fails)
                await asyncio.sleep(5 * fails)
            finally:
                await src.aclose()
    finally:
        _fills.pop(key, None)


async def _keeper():
    """כל 5 שניות: מתחיל הורדות, שומר מפות, שומר על המקום בדיסק."""
    n = 0
    while True:
        await asyncio.sleep(5)
        n += 1
        try:
            now = time.time()
            _skip.difference_update([k for k in _skip if not _busy(k)])
            if _cfg["on"]:
                for key, w in list(_watch.items()):
                    m = _movies.get(key)
                    if (len(_fills) < BG_MAX and key not in _fills and key not in _skip and _busy(key) and w.get("size")
                            and now - w["first"] >= START_AFTER and w["mb"] >= START_MB
                            and now >= w.get("retry", 0) and not (m and m.count == m.n)
                            and w["size"] <= _cfg["max_gb"] * 1024 * MB * 0.6):
                        w["retry"] = now + 60
                        _log("מתחיל להוריד: %s", w["name"])
                        _fills[key] = asyncio.create_task(_fill(key, w["size"], w["name"]))
            if n % 3 == 0:
                for m in list(_movies.values()):
                    if m.dirty:
                        try:
                            await _run(m.save)
                        except OSError:
                            m.dirty = not m.dead
                _room(None, 0)
                for key in [k for k, w in _watch.items() if not w["open"] and now - w["last"] > 3600]:
                    del _watch[key]
        except Exception as e:
            G["log"].warning("mcache: keeper: %s", e)


# ── חיבור ל-main.py ─────────────────────────────────────────────────────────
async def serve(chat_id, message_id, request):
    """תשובה מוכנה, או None = המסלול הרגיל."""
    try:
        _load()
        if not _cfg["on"] or not _x["dir"]:
            return None
        if _x["keeper"] is None or _x["keeper"].done():
            _x["keeper"] = asyncio.create_task(_keeper())
        meta = await G["stream_meta"](chat_id, message_id)
        if not meta or not meta.get("size"):
            return None
        key, size = (chat_id, message_id), meta["size"]
        rng = request.headers.get("Range")
        start, end = G["parse_range"](rng, size) if rng else (0, size - 1)
        if start > end or start < 0 or size < 32 * MB:
            return None
        m = _movie(key, size, "")
        here = m is not None and all(m.have[start // MB:min(end // MB, start // MB + JOIN) + 1])
        if not here:
            # הצצות וקצוות (אינדקס, תמונה, בדיקת קודק) — המטמון הוותיק מטפל בהן
            if end - start < 4 * MB or G["_edge_region"](start, end, size) is not None:
                return None
            if meta.get("dc"):
                G["_prewarm_dc"](meta["dc"])
        name = meta.get("name") or "file_%d" % message_id
        safe = name.encode("ascii", "ignore").decode("ascii").replace('"', "") or "file_%d" % message_id
        h = {"Accept-Ranges": "bytes", "Content-Length": str(end - start + 1),
             "Content-Disposition": 'inline; filename="%s"; filename*=UTF-8\'\'%s' % (safe, quote(name)),
             **G["CORS_MEDIA"]}
        if rng:
            h["Content-Range"] = "bytes %d-%d/%d" % (start, end, size)
        body = _gen(key, size, name, start, end)
        w = _watch.setdefault(key, {"first": time.time(), "last": 0.0, "mb": 0.0, "pos": 0, "open": 0})
        w["size"], w["name"] = size, name
        return G["StreamingResponse"](body, status_code=206 if rng else 200,
                                      media_type=meta.get("mime") or "application/octet-stream", headers=h)
    except G["HTTPException"]:                      # טווח לא חוקי — המסלול הרגיל יחזיר את השגיאה
        return None
    except Exception as e:
        _st["errors"] += 1
        G["log"].warning("mcache: %s: %s — מסלול רגיל", type(e).__name__, e)
        return None


def _status():
    _load()
    fs = os.statvfs(_x["dir"]) if _x["dir"] else None
    items = [{"id": "%d_%d" % k, "name": m.name, "mb": m.count, "of": m.n, "idle": int(time.time() - m.last),
              "watching": _busy(k), "loading": k in _fills}
             for k, m in sorted(_movies.items(), key=lambda kv: -kv[1].last)]
    return {"on": _cfg["on"], "max_gb": _cfg["max_gb"], "used_gb": round(_used() / MB / 1024, 2),
            "free_gb": round(fs.f_bavail * fs.f_frsize / MB / 1024, 1) if fs else 0,
            "min_free_gb": MIN_FREE_GB, "stats": _st, "movies": items}


PAGE = """<!DOCTYPE html><html lang="he" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta name="robots" content="noindex"><title>סרטים בשרת</title><style>
body{font:16px system-ui;background:#0b0b0f;color:#f0f0f4;max-width:640px;margin:auto;padding:16px}
input,button{font:inherit;padding:10px 14px;border-radius:10px;border:1px solid #333;background:#17171f;color:inherit}
button{cursor:pointer;background:#e91e8c;border:0}button.off{background:#333}.r{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0;align-items:center}
.m{background:#17171f;border-radius:12px;padding:12px;margin:10px 0;overflow-wrap:anywhere}.b{height:6px;background:#333;border-radius:3px;margin:8px 0}
.b i{display:block;height:6px;background:#e91e8c;border-radius:3px}small{color:#9a9aa6}.h{display:flex;gap:10px;align-items:flex-start}.h bdi{flex:1}.x{background:#26262f;padding:8px 12px}.x.y{background:#d32f2f}#e{color:#ff6b6b}</style>
<h2>סרטים ששמורים בשרת</h2><form class="r" id="l"><input id="p" type="password" placeholder="סיסמת הפאנל" autocomplete="current-password"><button>כניסה</button></form>
<div id="e"></div><div id="a" hidden><div class="r"><b id="s"></b><button id="t"></button></div>
<div class="r">מקום לסרטים (GB): <input id="g" type="number" min="1" max="500" style="width:90px"><button id="v">שמור</button><button class="off" id="c">רוקן הכול</button></div>
<p id="u"></p><div id="m"></div></div><script>
let ask='';const $=i=>document.getElementById(i),X=s=>String(s).replace(/[&<>"]/g,c=>'&#'+c.charCodeAt(0)+';');let pw='',d;
async function go(x){try{const r=await fetch('/stream/cache',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({password:pw,...x})});
const j=await r.json();if(!r.ok)throw Error(j.detail||r.status);d=j;$('e').textContent='';show()}catch(e){$('e').textContent='❌ '+e.message;return false}return true}
function show(){$('l').hidden=true;$('l').style.display='none';$('a').hidden=false;$('s').textContent=d.on?'✅ פועל':'⏸ כבוי';$('t').textContent=d.on?'כבה':'הפעל';$('t').className=d.on?'off':'';
if(document.activeElement!==$('g'))$('g').value=d.max_gb;const q=d.stats,t=q.disk_mb+q.tg_mb;
$('u').innerHTML='תפוס <b>'+d.used_gb+'GB</b> מתוך '+d.max_gb+'GB · פנוי בדיסק '+d.free_gb+'GB<br><small>מאז ההפעלה: '+(t?Math.round(100*q.disk_mb/t):0)+'% מהצפייה הוגש מהשרת ('+(q.disk_mb/1024).toFixed(1)+'GB) · נמחקו '+q.deleted+' · תקלות '+q.errors+'</small>';
$('m').innerHTML=d.movies.map(m=>'<div class="m"><div class="h"><bdi>'+X(m.name)+'</bdi><button class="x'+(ask===m.id?' y':'')+'" data-k="'+X(m.id)+'" aria-label="מחק מהשרת">'+(ask===m.id?'למחוק?':'🗑')+'</button></div><div class="b"><i style="width:'+100*m.mb/m.of+'%"></i></div><small>'+Math.floor(100*m.mb/m.of)+'% · '+(m.mb/1024).toFixed(1)+'GB · '+(m.watching?'צופים עכשיו':'לפני '+Math.round(m.idle/60)+' דקות')+(m.loading?' · יורד':'')+'</small></div>').join('')||'<small>עוד אין סרטים שמורים</small>'}
$('l').onsubmit=async e=>{e.preventDefault();pw=$('p').value;if(await go({}))setInterval(()=>document.hidden||go({}),5000)};
$('m').onclick=async e=>{const b=e.target.closest('.x');if(!b)return;const k=b.dataset.k;if(ask!==k){ask=k;show();setTimeout(()=>{if(ask===k){ask='';show()}},4000);return}ask='';b.disabled=true;await go({del:k})};
$('t').onclick=()=>go({on:!d.on});$('v').onclick=()=>go({max_gb:+$('g').value});$('c').onclick=()=>confirm('למחוק את כל הסרטים השמורים? הם יירדו שוב כשיצפו בהם')&&go({clear:true});
</script></html>"""


def setup(g):
    """נקרא פעם אחת בטעינת main.py. לא נוגע בדיסק ולא פותח משימות."""
    global G
    G = g                                           # שמות שמוגדרים בהמשך הקובץ נקראים בזמן אמת
    api, Request, Response = g["api"], g["Request"], g["Response"]

    async def page():
        return Response(PAGE, media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"})

    async def act(request):
        try:
            q = await request.json()
            assert isinstance(q, dict)
        except Exception:
            raise g["HTTPException"](400, "בקשה לא תקינה")
        g["check_panel_password"](request, str(q.get("password") or ""))
        _load()
        if "max_gb" in q:
            try:
                v = float(q["max_gb"])
                assert 1 <= v <= 500
            except Exception:
                raise g["HTTPException"](400, "גודל לא תקין")
            _cfg["max_gb"] = v
        if "on" in q:
            _cfg["on"] = bool(q["on"]) and bool(_x["dir"])
        if q.get("clear"):
            for m in list(_movies.values()):
                _drop(m)
        if "del" in q:                              # סרט אחד; מי שצופה בו ממשיך מטלגרם בלי הפסקה
            for k, m in list(_movies.items()):
                if "%d_%d" % k == str(q["del"]):
                    if _busy(k):
                        _skip.add(k)
                    _log("נמחק מהדף: %s (%dMB)", m.name, m.count)
                    _drop(m)
        if "on" in q or "max_gb" in q:
            _save_cfg()
            if _x["dir"]:
                _room(None, 0)
        return _status()
    act.__annotations__["request"] = Request
    api.add_api_route("/stream/cache", page, methods=["GET"], include_in_schema=False)
    api.add_api_route("/stream/cache", act, methods=["POST"], include_in_schema=False)
