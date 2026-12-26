"""התהליך שמוריד ומעלה. עצמאי לגמרי מבוט השליטה."""
import asyncio
import fcntl
import logging
import signal
import time

from telethon import errors

from . import config as C
from .db import DB
from .engine import Runner, scanner
from .tg import Account, new_client

log = logging.getLogger("worker")


def save_session(tmp, id):
    """מעביר התחברות שהושלמה למקום הקבוע."""
    for ext in (".session", ".session-journal"):
        (C.SESSIONS / ("%d%s" % (id, ext))).unlink(missing_ok=True)
    tmp.with_name(tmp.name + ".session").rename(C.SESSIONS / ("%d.session" % id))


class Stop(Exception):
    """ההתחברות בוטלה או נכשלה, עם הסבר למשתמש (או None אם בוטלה)."""


CODE_ERRORS = {
    "PhoneNumberInvalidError": "המספר לא תקין. צריך קידומת, למשל +972501234567",
    "PhoneNumberUnoccupiedError": "אין חשבון טלגרם על המספר הזה",
    "PhoneNumberBannedError": "טלגרם חסמה את המספר הזה",
    "PhoneCodeExpiredError": "הקוד כבר לא בתוקף. לחץ שוב על הוסף חשבון",
    "PhoneNumberFloodError": "יותר מדי ניסיונות עם המספר הזה. נסה מחר",
    "PhonePasswordFloodError": "יותר מדי ניסיונות עם המספר הזה. נסה מחר",
}


async def login(db, id):
    tmp = C.SESSIONS / ("login-%d" % id)
    pw = C.SECRET / str(id)
    client = new_client(tmp)
    get = lambda: db.one("SELECT status FROM logins WHERE id=?", id)["status"]
    put = lambda status, info=None: db.x("UPDATE logins SET status=?,info=?,rev=rev+1 WHERE id=?"
                                         " AND status<>'cancelled'", status, info, id)
    saved, end = False, time.time() + 600

    def check():
        if get() == "cancelled":
            raise Stop(None)
        if time.time() > end:
            raise Stop("עבר הזמן, נסה שוב")

    async def answer():
        """מה שהמשתמש הקליד בבוט: מספר, קוד או סיסמה. נמחק מהדיסק מיד."""
        while not pw.exists():
            check()
            await asyncio.sleep(.5)
        text = pw.read_text()
        pw.unlink()
        return text

    async def password():
        put("password")
        while True:
            try:
                return await client.sign_in(password=await answer())
            except errors.PasswordHashInvalidError:
                put("password", "הסיסמה שגויה, שלח שוב")

    async def by_qr():
        qr = await client.qr_login()
        while True:
            check()
            db.x("UPDATE logins SET status='qr',url=?,rev=rev+1 WHERE id=? AND status<>'cancelled'", qr.url, id)
            task = asyncio.ensure_future(qr.wait())
            try:
                while not task.done():
                    await asyncio.wait({task}, timeout=1)
                    check()
                return task.result()
            except asyncio.TimeoutError:
                await qr.recreate()
            except errors.SessionPasswordNeededError:
                return await password()
            finally:
                task.cancel()

    async def by_number():
        phone = await answer()
        sent = await client.send_code_request(phone)
        kind = type(sent.type).__name__
        where = {"SentCodeTypeApp": "app", "SentCodeTypeSms": "sms", "SentCodeTypeFirebaseSms": "sms",
                 "SentCodeTypeCall": "call", "SentCodeTypeEmailCode": "mail", "SentCodeTypeFragmentSms": "sms"}.get(kind)
        if not where:
            raise Stop("טלגרם ביקשה אימות שהבוט לא תומך בו למספר הזה. נסה עם QR")
        info = "%s:%d" % (where, getattr(sent.type, "length", 5) or 5)
        put("code", info + ":")
        for left in (2, 1, 0):
            try:
                return await client.sign_in(phone, await answer(), phone_code_hash=sent.phone_code_hash)
            except errors.PhoneCodeInvalidError:
                if not left:
                    raise Stop("הקוד שגוי שלוש פעמים. חכה כמה דקות ונסה שוב")
                put("code", info + ":הקוד שגוי, נסה שוב")
            except errors.SessionPasswordNeededError:
                return await password()

    try:
        await client.connect()
        await (by_number() if db.one("SELECT method FROM logins WHERE id=?", id)["method"] == "num" else by_qr())
        me = await client.get_me()
        old = db.one("SELECT state FROM accounts WHERE id=?", me.id)
        if old and old["state"] != "loggedout":
            await client.log_out()
            return put("failed", "החשבון הזה כבר מחובר")
        await client.disconnect()
        save_session(tmp, me.id)
        saved = True
        name = " ".join(filter(None, [me.first_name, me.last_name])) or str(me.id)
        db.add_account(me.id, name, me.premium)
        put("done", name)
    except asyncio.CancelledError:
        raise
    except Stop as e:
        if e.args[0]:
            put("failed", e.args[0])
    except errors.FloodWaitError as e:
        put("failed", "טלגרם ביקשה לחכות %d דקות לפני ניסיון נוסף עם החשבון הזה" % (e.seconds // 60 + 1))
    except Exception as e:
        name = type(e).__name__
        if name not in CODE_ERRORS:
            log.exception("login")
        put("failed", CODE_ERRORS.get(name, "ההתחברות נכשלה (%s)" % name))
    finally:
        pw.unlink(missing_ok=True)
        if client.is_connected():
            await client.disconnect()
        if not saved:
            for f in C.SESSIONS.glob(tmp.name + ".session*"):
                f.unlink()


async def main():
    C.make_dirs()
    lock = open(C.DATA / "worker.lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)     # לעולם לא שני עותקים במקביל
    for f in C.TMP.iterdir():
        f.unlink()
    for f in list(C.SESSIONS.glob("login-*")) + list(C.SECRET.iterdir()):
        f.unlink()
    db = DB(C.DB_PATH)
    db.recover()
    stop = asyncio.Event()
    for s in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(s, stop.set)
    runners, tasks, logins = {}, {}, {}
    scan = asyncio.ensure_future(scanner(db, runners))
    while not stop.is_set():
        db.put("heartbeat", time.time())
        for id, t in list(tasks.items()):
            if t.done():
                if not t.cancelled() and t.exception():
                    log.error("runner %s", id, exc_info=t.exception())
                del tasks[id], runners[id]
        for a in db.all("SELECT id FROM accounts WHERE state<>'loggedout' OR want='remove'"):
            if a["id"] not in tasks:
                r = runners[a["id"]] = Runner(db, a["id"], Account(a["id"]))
                tasks[a["id"]] = asyncio.ensure_future(r.run())
        for l in db.all("SELECT id FROM logins WHERE status='new'"):
            if l["id"] not in logins:
                logins[l["id"]] = asyncio.ensure_future(login(db, l["id"]))
        logins = {k: t for k, t in logins.items() if not t.done()}
        try:
            await asyncio.wait_for(stop.wait(), 2)
        except asyncio.TimeoutError:
            pass
    every = [scan, *tasks.values(), *logins.values()]
    for t in every:
        t.cancel()
    await asyncio.gather(*every, return_exceptions=True)
    for r in runners.values():
        await r.tg.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    logging.getLogger("telethon").setLevel(logging.WARNING)
    asyncio.run(main())
