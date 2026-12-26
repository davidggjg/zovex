"""התור, החלוקה בין החשבונות וההתאוששות. לא תלוי ב-Telethon."""
import asyncio
import logging
import secrets
import shutil
import time

from . import config as C
from .errors import Flood, LoggedOut, Net, NoAccess, NoSpace, Paused, Rejected, Removed

log = logging.getLogger("engine")


class Runner:
    """חשבון אחד: לוקח קובץ, מוריד, מעלה, רושם, וחוזר חלילה."""

    def __init__(self, db, id, tg, tick=1.0):
        self.db, self.id, self.tg, self.tick = db, id, tg, tick
        self.ready = False
        self.limit, self.premium = C.LIMIT, False
        self._t = self._b = 0

    def state(self, state, detail=None, until=None, **kw):
        self.db.acc(self.id, state=state, detail=detail, until=until, **kw)

    def idle(self, state, detail=None, until=None):
        self.state(state, detail, until, msg_id=None, file=None, phase=None, pos=None, total=None, speed=0)

    async def flood(self, seconds):
        until = time.time() + seconds + 1
        self.idle("flood", None, until)
        while time.time() < until and self.want() != "remove":
            await asyncio.sleep(min(self.tick, max(0.01, until - time.time())))

    def want(self):
        r = self.db.one("SELECT want FROM accounts WHERE id=?", self.id)
        return r["want"] if r else "remove"

    def meter(self, phase, total):
        st = {"pos": 0, "t": time.time(), "b": 0, "speed": 0.0}
        self.db.acc(self.id, phase=phase, pos=0, total=total, speed=0)

        def progress(n):
            st["pos"] += n
            now = time.time()
            if now - st["t"] >= 2 * self.tick:
                cur = (st["pos"] - st["b"]) / (now - st["t"])
                st["speed"] = cur if not st["speed"] else st["speed"] * .6 + cur * .4
                st["t"], st["b"] = now, st["pos"]
                self.db.acc(self.id, pos=st["pos"], speed=st["speed"])

        async def gate():
            """לפני כל חלק. הורדה מחכה וממשיכה מאותה נקודה. העלאה נעצרת, כי טלגרם לא שומרת חלקים לאורך זמן."""
            if phase == "upload":
                if st["pos"] < total * .9 and self.db.snoozed(self.id):
                    raise Paused()
            else:
                await self.hold()
        progress.gate = gate
        return progress

    async def hold(self):
        """הפסקה זמנית באמצע קובץ. הקובץ נשאר בדיסק עד שהזמן עובר."""
        until = self.db.snoozed(self.id)
        if not until:
            return
        while until:
            if self.want() == "remove":
                raise Removed()
            self.state("snoozed", None, until, speed=0)
            await asyncio.sleep(self.tick)
            until = self.db.snoozed(self.id)
        self.state("working")

    async def run(self):
        while True:
            want = self.want()
            if want == "remove":
                self.ready = False
                await self.tg.close(logout=True)
                self.db.x("DELETE FROM accounts WHERE id=?", self.id)
                for f in C.SESSIONS.glob("%d.session*" % self.id):
                    f.unlink()
                return
            try:
                if not self.ready:
                    self.state("connecting")
                    name, premium = await self.tg.connect()
                    self.limit, self.premium = (C.LIMIT_PREMIUM if premium else C.LIMIT), bool(premium)
                    self.db.acc(self.id, name=name, premium=int(premium))
                    await self.tg.check_access()
                    self.ready = True
                    self.idle("ready")
                if want == "paused" or not self.db.running:
                    self.idle("paused" if want == "paused" else "ready")
                    await asyncio.sleep(self.tick)
                    continue
                until = self.db.snoozed(self.id)
                if until:
                    self.idle("snoozed", None, until)
                    await asyncio.sleep(self.tick)
                    continue
                row = self.db.claim(self.id, self.limit, self.premium)
                if row is None:
                    self.idle("ready", *self.db.why)
                    await asyncio.sleep(self.tick)
                    continue
                await self.handle(row)
            except LoggedOut as e:
                self.ready = False
                await self.tg.close()
                self.idle("loggedout", str(e))
                name = self.db.one("SELECT name FROM accounts WHERE id=?", self.id)["name"]
                self.db.event("⚠️ החשבון %s התנתק. שאר החשבונות ממשיכים. אפשר לחבר אותו שוב מהבוט." % name)
                while self.want() != "remove" and self.db.one(
                        "SELECT state FROM accounts WHERE id=?", self.id)["state"] == "loggedout":
                    await asyncio.sleep(self.tick)
                if self.want() != "remove":
                    return          # חובר מחדש: ה-worker יפתח Runner חדש
            except NoAccess as e:
                self.ready = False
                self.idle("noaccess", str(e))
                await self.nap(60)
            except Flood as e:
                await self.flood(e.seconds)
            except Net as e:
                self.ready = False
                self.idle("offline", str(e))
                await self.nap(10)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.exception("account %s", self.id)
                self.ready = False
                self.idle("offline", type(e).__name__)
                await self.nap(30)

    async def nap(self, ticks):
        for _ in range(ticks):
            if self.want() == "remove":
                return
            await asyncio.sleep(self.tick)

    async def handle(self, row):
        """כל יציאה מכאן משאירה את הקובץ במצב ברור: הושלם, חזר לתור או נכשל."""
        id = row["msg_id"]
        self.state("working", msg_id=id, file=row["name"], phase="prepare", pos=None, total=row["size"])
        try:
            await self.transfer(row)
            self.db.rest(row["size"], self.tick)
        except Rejected as e:
            self.db.rest(row["size"], self.tick)
            self.db.release(id, 60 * self.tick, str(e), count=True, max_attempts=C.MAX_ATTEMPTS)
        except NoSpace:
            self.db.release(id, 60 * self.tick, "אין מקום בדיסק")
            self.idle("disk", "אין מספיק מקום פנוי בשרת")
            await self.nap(15)
        except (Flood, LoggedOut, NoAccess, Net) as e:
            if isinstance(e, Flood):             # לא מעבירים את העומס מיד לחשבון הבא
                self.db.rest(row["size"], self.tick, flood=True)
            # אם התשובה לשליחה אבדה, נותנים לטלגרם זמן לסיים לפני שבודקים בגיבוי
            maybe = self.db.one("SELECT verify_from v FROM files WHERE msg_id=?", id)["v"] is not None
            self.db.release(id, 30 * self.tick if maybe else 0, str(e))
            raise
        except Removed:
            self.db.release(id)
        except asyncio.CancelledError:
            self.db.release(id)
            raise
        except Exception as e:
            log.exception("file %s", id)
            self.db.rest(row["size"], self.tick)
            self.db.release(id, 60 * self.tick, "%s" % type(e).__name__, count=True, max_attempts=C.MAX_ATTEMPTS)

    async def transfer(self, row):
        id, tg, db = row["msg_id"], self.tg, self.db
        m = await tg.fetch(id)
        if row["verify_from"] is not None:       # אולי כבר עלה לפני תקלה
            db.acc(self.id, phase="verify")
            if m is not None:
                found = await tg.find_copy(m, row["verify_from"], db.is_dst_taken)
                if found:
                    db.done(id, found)
                    return
        if m is None:
            db.skip(id, "נמחק מערוץ המקור")
            return
        if shutil.disk_usage(C.TMP).free - row["size"] < C.DISK_RESERVE:
            raise NoSpace()
        path = C.TMP / ("%d.part" % id)
        try:
            await tg.download(m, path, self.meter("download", row["size"]))
            while True:
                await self.hold()
                try:
                    handle = await tg.upload(path, row["name"], self.meter("upload", row["size"]))
                    break
                except Paused:
                    pass
            path.unlink()
            media = await tg.build_media(m, handle)
        finally:
            path.unlink(missing_ok=True)
        db.acc(self.id, phase="send", speed=0)
        while db.get("ordered", "0") == "1" and db.earlier_working(id):
            await asyncio.sleep(self.tick)
        rid = row["random_id"] if row["random_id"] and row["random_account"] == self.id else secrets.randbits(63)
        after = db.max_dst()
        if after is None:
            after = await tg.last_backup_id()
        db.begin_send(id, after, rid, self.id)
        while True:
            try:
                dst = await tg.send(m, media, rid)
                break
            except Flood as e:                   # הקובץ כבר למעלה, ממתינים ולא מעלים שוב
                if e.seconds > 900:
                    db.not_sent(id)
                    raise
                self.state("flood", None, time.time() + e.seconds)
                await asyncio.sleep(e.seconds * self.tick + self.tick)
                self.state("working")
            except (Rejected, NoAccess, LoggedOut):
                db.not_sent(id)
                raise
        if dst is None:
            dst = await tg.find_copy(m, db.one("SELECT verify_from v FROM files WHERE msg_id=?", id)["v"],
                                     db.is_dst_taken)
        db.done(id, dst)


async def scanner(db, runners, tick=1.0):
    """סורק את ערוץ המקור עם חשבון פנוי כלשהו, וממשיך לקלוט קבצים חדשים."""
    while True:
        r = next((r for r in runners.values() if r.ready), None)
        if not db.running or r is None:
            await asyncio.sleep(tick)
            continue
        try:
            async for rows, last in r.tg.scan(int(db.get("cursor", 0))):
                db.add_files(rows, last)
            db.put("scanned", 1)
            wait = C.SCAN_EVERY
        except Flood as e:
            wait = e.seconds + 1
        except (LoggedOut, NoAccess, Net) as e:
            log.warning("scan: %s", e)
            wait = 10
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("scan")
            wait = 30
        s = db.stats()
        n = s["done"][0]
        if db.get("scanned") and n and not s["pending"][0] and not s["working"][0] and db.get("announced") != str(n):
            db.put("announced", n)
            db.event("✅ הכול מגובה: %d קבצים.%s\nקבצים חדשים בערוץ המקור יגובו אוטומטית." % (
                n, " %d נכשלו, ראה שגיאות." % s["failed"][0] if s["failed"][0] else ""))
        await asyncio.sleep(wait * tick)
