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


async def login(db, id):
    tmp = C.SESSIONS / ("login-%d" % id)
    pw = C.SECRET / str(id)
    client = new_client(tmp)
    get = lambda: db.one("SELECT status FROM logins WHERE id=?", id)["status"]
    put = lambda status, info=None: db.x("UPDATE logins SET status=?,info=?,rev=rev+1 WHERE id=?", status, info, id)
    saved, end = False, time.time() + 600
    try:
        await client.connect()
        qr = await client.qr_login()
        me = None
        while me is None:
            if time.time() > end:
                return put("failed", "עבר הזמן, נסה שוב")
            db.x("UPDATE logins SET status='qr',url=?,rev=rev+1 WHERE id=? AND status<>'cancelled'", qr.url, id)
            task = asyncio.ensure_future(qr.wait())
            try:
                while not task.done():
                    await asyncio.wait({task}, timeout=1)
                    if get() == "cancelled":
                        return
                me = task.result()
            except asyncio.TimeoutError:
                await qr.recreate()
            except errors.SessionPasswordNeededError:
                put("password")
                while me is None:
                    if get() == "cancelled":
                        return
                    if time.time() > end:
                        return put("failed", "עבר הזמן, נסה שוב")
                    if not pw.exists():
                        await asyncio.sleep(1)
                        continue
                    text = pw.read_text()
                    pw.unlink()
                    try:
                        me = await client.sign_in(password=text)
                    except errors.PasswordHashInvalidError:
                        put("password", "הסיסמה שגויה, שלח שוב")
            finally:
                task.cancel()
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
    except Exception as e:
        log.exception("login")
        put("failed", "ההתחברות נכשלה (%s)" % type(e).__name__)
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
