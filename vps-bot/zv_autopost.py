# ZOVEX · העברה אוטומטית: וידאו ששולח מסוים שולח לחשבון שבבריכה עולה לערוץ, עם קישור בסוף הכיתוב.
# עובר רק וידאו מהשולח שהוגדר, שהכיתוב שלו תואם במלואו לתבנית. טקסט וכל שאר ההתכתבות לא נמשכים בכלל:
# הבקשה לטלגרם היא "וידאו וקבצים מהשולח הזה" בלבד. משתמש בחיבור הקיים של הבריכה, בלי session נוסף.
# המזהים, הקישור והתבנית נשמרים רק ב-data/autopost.json. כיבוי: הסימון בפאנל, או data/autopost.off
import asyncio, json, os, re, time
from fastapi import HTTPException, Request
from pydantic import BaseModel
from pyrogram import enums
from pyrogram.errors import BadRequest, FloodWait, Forbidden

EVERY = 60                  # שניות בין בדיקות
WINDOW = 48 * 3600          # וידאו ישן מזה לא נשלח לבד
RETRY = 600                 # אחרי שטלגרם סירב, ניסיון חוזר כל 10 דקות
HISTORY = 40                # כמה הודעות אחרונות קוראים כדי למצוא בהן וידאו
KEEP = 300                  # כמה רשומות נשמרות
FIELDS = ("account", "sender", "sender_user", "channel", "link", "template")

G = None
_cfg = {"on": False, "since": 0, "account": 0, "sender": 0, "sender_user": "", "channel": 0, "link": "", "template": ""}
_items = {}                 # "שולח:הודעה" -> {"s": sent|sending|fail, "t": שעה, "e": שגיאה}
_st = {"checked": 0, "error": "", "wait": 0, "nomatch": 0}
_lock = asyncio.Lock()


class Req(BaseModel):
    password: str
    action: str = "status"
    on: bool = False
    account: str = ""
    sender: str = ""
    sender_user: str = ""
    channel: str = ""
    link: str = ""
    template: str = ""
    id: int = 0


# ── תבנית ──
def _lines(s):
    """שורות בלי תווים נסתרים, רווחים כפולים ושורות ריקות, כדי שהבדל שלא רואים לא יפיל התאמה."""
    s = re.sub("[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufe0e\ufe0f\ufeff]", "", s or "")
    s = re.sub("[\u05be\u2010-\u2015\u2212]", "-", s)
    return [x for x in (" ".join(l.split()) for l in s.splitlines()) if x]


def _regex(template):
    """כל מספר בתבנית מתאים לכל מספר, * מתאים לכל טקסט באותה שורה, וכל השאר חייב להיות זהה."""
    out = []
    for line in _lines(template):
        out.append("".join("[0-9]+" if p[0] in "0123456789" else "[^\n]*" if p == "*" else re.escape(p)
                           for p in re.findall(r"[0-9]+|\*|[^0-9*]+", line)))
    return re.compile("\n".join(out))


def matches(template, link, caption):
    if not _lines(template):
        return True                     # בלי תבנית: כל וידאו מהשולח עובר
    got = [l for l in _lines(caption) if l != link]
    return bool(_regex(template).fullmatch("\n".join(got)))


def with_link(caption, link):
    if link in caption.split():
        return caption
    return caption + "\n\n" + link if caption.strip() else link


# ── קבצים ──
def _path(name):
    return G["DATA_DIR"] / name


def _write(name, data):
    p = _path(name)
    tmp = p.with_name(p.name + ".tmp")
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, p)


def _load():
    for name, into in (("autopost.json", _cfg), ("autopost_state.json", _items)):
        p = _path(name)
        if p.exists():
            into.update(json.loads(p.read_text(encoding="utf-8")))


def _mark(key, s, e=""):
    _items[key] = {"s": s, "t": int(time.time()), "e": e}
    for k in sorted(_items, key=lambda k: _items[k]["t"])[:-KEEP]:
        del _items[k]
    _write("autopost_state.json", _items)


# ── טלגרם ──
def _accounts():
    return [b for b in G["_stream_bots"] if b.get("kind") == "user"]


async def _client():
    for b in _accounts():
        if not b.get("uid"):                        # הזהות לא נקראה בעלייה
            try:
                b["uid"] = int((await asyncio.wait_for(b["client"].get_me(), 15)).id)
            except Exception:
                continue
        if b["uid"] == _cfg["account"]:
            return b["client"]
    raise RuntimeError("החשבון לא מחובר לבריכה כרגע (אחרי הפעלה מחדש זה לוקח כמה דקות)")


_synced = False


async def _peers(c):
    """מוודא שהחשבון מכיר את השולח ואת הערוץ. אם לא — סורק פעם אחת את רשימת הצ'אטים
    (כמו שאר הקוד עושה ל-userbot אחרי restart) ומנסה שוב."""
    global _synced
    try:
        await _resolve_both(c)
        return
    except RuntimeError:
        if _synced:
            raise
    async for _ in c.get_dialogs(limit=500):
        pass
    _synced = True
    await _resolve_both(c)


async def _resolve_both(c):
    """מזהים לפי מספר; שם המשתמש הוא רק דרך למצוא את השולח."""
    try:
        await c.resolve_peer(_cfg["sender"])
    except (FloodWait, OSError):
        raise
    except Exception:
        peer = None
        if _cfg["sender_user"]:
            try:
                peer = await c.resolve_peer(_cfg["sender_user"])
            except BadRequest:
                pass
        if getattr(peer, "user_id", None) != _cfg["sender"]:
            raise RuntimeError("החשבון לא מוצא את השולח. לבדוק את המזהה ואת שם המשתמש שלו")
    try:
        await c.resolve_peer(_cfg["channel"])
    except (FloodWait, OSError):
        raise
    except Exception:
        raise RuntimeError("החשבון לא מוצא את הערוץ. הוא חייב להיות מנהל בו עם הרשאה לפרסם")


async def _videos(c):
    """וידאו שהשולח שלח לחשבון, מהחדש לישן. קוראים את היסטוריית הצ'אט ומסננים וידאו;
    טקסט וכל השאר לא נשלחים. messages.Search נזנח כי הוא מחזיר INPUT_FILTER_INVALID
    על חלק מהצ'אטים הפרטיים. בצ'אט פרטי כל הודעה נכנסת היא מהשולח ממילא."""
    out = []
    async for m in c.get_chat_history(_cfg["sender"], limit=HISTORY):
        if m.outgoing:
            continue
        if m.video or (m.document and str(m.document.mime_type or "").startswith("video/")):
            out.append(m)
    return out


def _key(m):
    return "%d:%d" % (_cfg["sender"], m.id)


def _ok(m):
    return matches(_cfg["template"], _cfg["link"], str(m.caption or ""))


async def _send(m):
    """נרשם לפני השליחה: אם השרת נופל באמצע, עדיף שיוצג "לא ברור" מאשר שהפרק יעלה פעמיים."""
    key = _key(m)
    _mark(key, "sending")
    try:
        r = await m.copy(_cfg["channel"], caption=with_link(str(m.caption), _cfg["link"]),
                         parse_mode=enums.ParseMode.DISABLED, caption_entities=m.caption_entities)
    except (BadRequest, Forbidden, FloodWait) as e:  # טלגרם סירב, בטוח שלא נשלח
        _mark(key, "fail", _err(e))
        raise
    _mark(key, "sent")
    G["log"].info("autopost: הודעה %s עלתה לערוץ (%s)", m.id, getattr(r, "id", "?"))


def _err(e):
    return str(e) if isinstance(e, RuntimeError) else ("%s: %s" % (type(e).__name__, e))[:200]


async def _tick():
    async with _lock:
        c = await _client()
        await _peers(c)
        now, nomatch, err = time.time(), 0, ""
        for m in reversed(await _videos(c)):        # מהישן לחדש, כדי שפרקים יעלו לפי הסדר
            t = m.date.timestamp()
            if t < max(_cfg["since"], now - WINDOW):
                continue
            it = _items.get(_key(m))
            if it and (it["s"] != "fail" or now - it["t"] < RETRY):
                err = err or it["e"]
                continue
            if not _ok(m):
                nomatch += 1
                continue
            if not _active():                       # כובה באמצע
                break
            try:
                await _send(m)
            except FloodWait:
                raise
            except Exception as e:
                err = _err(e)
                G["log"].warning("autopost: הודעה %s לא עלתה: %s", m.id, err)
            await asyncio.sleep(3)
        _st.update(checked=int(time.time()), nomatch=nomatch, error=err)


def _active():
    return _cfg["on"] and not _path("autopost.off").exists()


async def _loop():
    while True:
        await asyncio.sleep(EVERY)
        if not _active() or time.time() < _st["wait"]:
            continue
        try:
            await asyncio.wait_for(_tick(), 300)
        except FloodWait as e:
            _st.update(wait=time.time() + int(e.value) + 5, error="טלגרם ביקש להמתין %s שניות" % e.value)
        except Exception as e:
            if _st["error"] != _err(e):             # אותה שגיאה לא נרשמת כל דקה
                G["log"].warning("autopost: %s", _err(e))
            _st["error"] = _err(e)


# ── פאנל ──
def _parse(req):
    def num(v, what):
        try:
            return int(v.strip())
        except ValueError:
            raise HTTPException(400, what + " חייב להיות מספר")
    n = {"account": num(req.account, "החשבון"), "sender": num(req.sender, "מזהה השולח"),
         "channel": num(req.channel, "מזהה הערוץ"), "sender_user": req.sender_user.strip().lstrip("@"),
         "link": req.link.strip(), "template": req.template.strip()}
    if n["sender"] <= 0 or n["sender"] == n["account"]:
        raise HTTPException(400, "השולח חייב להיות משתמש אחר, עם מזהה חיובי")
    if not str(n["channel"]).startswith("-100"):
        raise HTTPException(400, "מזהה ערוץ מתחיל ב-‎-100")
    if not re.fullmatch(r"https://\S+", n["link"]):
        raise HTTPException(400, "הקישור חייב להתחיל ב-https:// ובלי רווחים")
    if n["template"] and len(re.findall(r"[^\W\d_]", n["template"])) < 8:
        raise HTTPException(400, "או להשאיר את התבנית ריקה (כל וידאו מהשולח יעבור), או להדביק כיתוב מלא לדוגמה")
    return n


def _status():
    return {"cfg": _cfg, "off_file": _path("autopost.off").exists(), "state": _st,
            "accounts": [{"uid": b.get("uid", 0), "who": b.get("who", "")} for b in _accounts()],
            "preview": with_link(_cfg["template"], _cfg["link"]) if _cfg["template"] else "",
            "items": [dict(v, id=k.split(":")[1]) for k, v in
                      sorted(_items.items(), key=lambda x: -x[1]["t"])[:10]]}


async def _panel(req: Req, request: Request):
    G["check_panel_password"](request, req.password)
    if req.action == "save":
        n = _parse(req)
        async with _lock:
            moved = any(n[k] != _cfg[k] for k in ("account", "sender", "channel"))
            if req.on and (moved or not _cfg["on"]):
                n["since"] = int(time.time())       # מתחילים מעכשיו, לא שולחים ישנים
            _write("autopost.json", {**_cfg, **n, "on": req.on})
            _cfg.update(n, on=req.on)
            _st.update(error="", nomatch=0)
    elif req.action in ("recent", "send"):
        if not _cfg["sender"]:
            raise HTTPException(400, "קודם לשמור הגדרות")
        try:
            async with _lock:
                c = await _client()
                await _peers(c)                     # מסנכרן צ'אטים לבד אם צריך
                vids = await _videos(c)
                if req.action == "send":
                    m = next((x for x in vids if x.id == req.id), None)
                    if not m:
                        raise RuntimeError("הווידאו לא נמצא")
                    await _send(m)         # אישור ידני: המנהל הוא השער, לא התבנית
        except Exception as e:
            raise HTTPException(400, _err(e))
        # כיתוב מוצג רק אם הוא תואם. מה שלא תואם נשאר פרטי
        return {**_status(), "recent": [{"id": m.id, "t": int(m.date.timestamp()), "ok": _ok(m),
                "text": str(m.caption or ""), "s": _items.get(_key(m), {}).get("s", "")}
                for m in vids[:12]]}
    elif req.action != "status":
        raise HTTPException(400, "פעולה לא מוכרת")
    return _status()


def setup(g):                       # g = globals() של main.py
    global G
    G = g
    _load()
    tasks = []

    async def start():
        tasks.append(asyncio.create_task(_loop()))

    async def stop():
        for t in tasks:
            t.cancel()

    g["api"].add_api_route("/panel/autopost", _panel, methods=["POST"], include_in_schema=False)
    g["api"].on_event("startup")(start)
    g["api"].on_event("shutdown")(stop)
    g["log"].info("autopost: נטען (%s)", "פעיל" if _active() else "כבוי")
