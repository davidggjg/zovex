"""המצב המשותף של שני התהליכים. הבוט רק כותב בקשות, ה-worker מבצע."""
import datetime
import random
import sqlite3
import time
from contextlib import contextmanager

from . import config as C

try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("Asia/Jerusalem")
except Exception:                                # אין נתוני אזורי זמן: היממה לפי שעון השרת
    TZ = None


def day_start():
    return datetime.datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def clock(t):
    d = datetime.datetime.fromtimestamp(t, TZ)
    return d.strftime("%H:%M") if t < day_start() + 86400 else d.strftime("מחר %H:%M")

SCHEMA = """
CREATE TABLE IF NOT EXISTS files(
  msg_id INTEGER PRIMARY KEY, name TEXT, size INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'pending',      -- pending/working/done/failed/skipped
  account INTEGER, attempts INTEGER NOT NULL DEFAULT 0, not_before REAL NOT NULL DEFAULT 0,
  verify_from INTEGER, random_id INTEGER, random_account INTEGER,
  dst_id INTEGER UNIQUE, error TEXT, done_at REAL);
CREATE INDEX IF NOT EXISTS files_q ON files(status, msg_id);
CREATE TABLE IF NOT EXISTS accounts(
  id INTEGER PRIMARY KEY, name TEXT, premium INTEGER NOT NULL DEFAULT 0,
  want TEXT NOT NULL DEFAULT 'on',             -- on/paused/remove
  state TEXT NOT NULL DEFAULT 'connecting', detail TEXT, until REAL,
  msg_id INTEGER, file TEXT, phase TEXT, pos INTEGER, total INTEGER, speed REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS logins(
  id INTEGER PRIMARY KEY AUTOINCREMENT, chat INTEGER, status TEXT NOT NULL DEFAULT 'new',
  url TEXT, rev INTEGER NOT NULL DEFAULT 0, info TEXT, created REAL);
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT);
"""


class DB:
    def __init__(self, path, light=False):
        self.c = sqlite3.connect(str(path), timeout=30, isolation_level=None, check_same_thread=False)
        self.c.row_factory = sqlite3.Row
        self.c.execute("PRAGMA journal_mode=WAL")
        # הבוט לא מחכה לדיסק בכל כתיבה. המנוע כן, כדי שהפסקת חשמל לא תגרום לכפילות
        self.sync = "NORMAL" if light else "FULL"
        self.c.execute("PRAGMA synchronous=" + self.sync)
        self.c.executescript(SCHEMA)
        for table, col, kind in (("accounts", "snooze", "REAL NOT NULL DEFAULT 0"),      # הפסקה זמנית, עד מתי
                                 ("accounts", "day_max", "INTEGER NOT NULL DEFAULT 0"),  # מכסה אישית, 0 = אין
                                 ("logins", "method", "TEXT NOT NULL DEFAULT 'qr'")):    # qr/num
            if col not in [r["name"] for r in self.all("PRAGMA table_info(%s)" % table)]:
                try:
                    self.x("ALTER TABLE %s ADD COLUMN %s %s" % (table, col, kind))
                except sqlite3.OperationalError:     # התהליך השני הוסיף ברגע זה
                    pass

    def x(self, q, *a):
        return self.c.execute(q, a)

    def one(self, q, *a):
        return self.c.execute(q, a).fetchone()

    def all(self, q, *a):
        return self.c.execute(q, a).fetchall()

    @contextmanager
    def tx(self):
        self.c.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.c.execute("ROLLBACK")
            raise
        self.c.execute("COMMIT")

    # הגדרות
    def get(self, k, default=None):
        r = self.one("SELECT v FROM settings WHERE k=?", k)
        return r["v"] if r else default

    def put(self, k, v):
        self.x("INSERT INTO settings VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", k, str(v))

    def soft(self, q, *a):
        """כתיבה שמותר לאבד בהפסקת חשמל (התקדמות, דופק). לא נועלת את הבסיס בזמן שהדיסק עסוק."""
        if self.c.in_transaction or self.sync == "NORMAL":
            return self.x(q, *a)
        self.c.execute("PRAGMA synchronous=NORMAL")
        try:
            return self.x(q, *a)
        finally:
            self.c.execute("PRAGMA synchronous=" + self.sync)

    def beat(self):
        self.soft("INSERT INTO settings VALUES('heartbeat',?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", str(time.time()))

    @property
    def running(self):
        return self.get("running", "0") == "1"

    def event(self, text):
        self.x("INSERT INTO events(text) VALUES(?)", text)

    # תור
    def add_files(self, rows, cursor):
        with self.tx():
            self.c.executemany("INSERT OR IGNORE INTO files(msg_id,name,size) VALUES(?,?,?)", rows)
            self.put("cursor", cursor)

    def recover(self):
        """אחרי הפעלה מחדש: מה שהיה באמצע חוזר לתור. verify_from נשמר, ולכן ייבדק בגיבוי."""
        self.x("UPDATE files SET status='pending',account=NULL,not_before=0 WHERE status='working'")
        self.x("UPDATE accounts SET state='connecting',msg_id=NULL,file=NULL,phase=NULL,speed=0")
        self.x("UPDATE logins SET status='failed',info='השרת הופעל מחדש, נסה שוב' "
               "WHERE status NOT IN ('done','failed','cancelled')")

    # קצב
    @property
    def paced(self):
        return self.get("paced", "1") == "1"

    def base(self, big):
        return int(self.get("big_day", C.BIG_DAY) if big else self.get("small_day", C.SMALL_DAY))

    def extra(self, big):
        """(כמה נוספו היום בכפתור, כמה מהם עוד לא עלו). מתאפס בחצות."""
        day, n, left = (self.get("extra%d" % big) or "0:0:0").split(":")
        return (int(n), int(left)) if int(day) == int(day_start()) else (0, 0)

    def add_extra(self, big, n):
        """מוסיף למכסה של היום ומתחיל מיד. מחזיר כמה נוספו בפועל."""
        with self.tx():
            have, left = self.extra(big)
            n = max(0, min(n, C.EXTRA_MAX[big] - have))
            if n:
                self.put("extra%d" % big, "%d:%d:%d" % (day_start(), have + n, left + n))
                self.put("big_at" if big else "small_at", 0)
        return n

    def quota(self, big):
        return self.base(big) + self.extra(big)[0]

    def today(self, big):
        """כמה הושלמו היום. נספר מהקבצים עצמם, ולכן הפעלה מחדש לא מאפסת."""
        return self.one("SELECT COUNT(*) n FROM files WHERE status='done' AND done_at>=? AND (size>?)=?",
                        day_start(), C.LIMIT, int(big))["n"]

    def blocked(self, account, big):
        """למה החשבון לא לוקח קובץ עכשיו: (הסבר, עד מתי), או None אם מותר."""
        now = time.time()
        # קובץ שמחכה אצל חשבון בהפסקה זמנית לא עוצר את שאר החשבונות
        if self.one("SELECT 1 FROM files f LEFT JOIN accounts a ON a.id=f.account WHERE f.status='working' "
                    "AND (f.size>?)=? AND COALESCE(a.snooze,0)<=? LIMIT 1", C.LIMIT, int(big), now):
            return "מחכה לתור", None
        if self.today(big) >= self.quota(big):
            return "המכסה להיום הושלמה", day_start() + 86400
        until = float(self.get("big_at" if big else "small_at", 0))
        if until > now:
            return "הפסקה", until
        free = {}
        for r in self.all("SELECT * FROM accounts WHERE (state='ready' AND want='on' AND premium=? AND snooze<=?) "
                          "OR id=?", int(big), now, account):
            n, cap = self.account_today(r)
            if not cap or n < cap:
                free[r["id"]] = n / (r["day_max"] or C.SHARE)
        if account not in free:
            return "המכסה של החשבון להיום הושלמה", day_start() + 86400
        # התור: מי שהכי רחוק מהמכסה שלו, ובשוויון לפי הסדר. כך העומס מתפזר על כל היום
        last = int(self.get("turn%d" % big, 0))
        if min(free, key=lambda i: (free[i], i <= last, i)) != account:
            return "מחכה לתור", None
        return None

    def account_today(self, a):
        """(כמה החשבון העלה היום, המכסה האישית שלו או 0). תוספת "העלה עוד" הולכת לחשבון עם המכסה הגדולה."""
        n = self.one("SELECT COUNT(*) n FROM files WHERE status='done' AND account=? AND done_at>=?",
                     a["id"], day_start())["n"]
        cap = a["day_max"]
        if cap and cap == self.one("SELECT MAX(CASE WHEN day_max=0 THEN 1000000 ELSE day_max END) m FROM accounts "
                                   "WHERE premium=?", a["premium"])["m"]:
            cap += self.extra(a["premium"])[0]
        return n, cap

    def big_break(self):
        """הפסקה ארוכה שמאפשרת להגיע למכסה: 10 ביום בערך 5 שעות, 20 ביום בערך שעתיים."""
        fit = 86400 * C.BIG_BATCH / self.base(True) - C.BIG_WORK
        k = min(1, max(3600, fit) / C.BIG_BREAK[1]) if C.BIG_BREAK[1] else 1
        return C.BIG_BREAK[0] * k, C.BIG_BREAK[1] * k

    def rest(self, size, factor=1.0, flood=False):
        """קובץ הסתיים (או נכשל): קובע מתי מותר הבא. נשמר בדיסק, ולכן תקף גם אחרי הפעלה מחדש."""
        big = size > C.LIMIT
        n = self.today(big)
        gap = C.SMALL_GAP if not big else self.big_break() if n and n % C.BIG_BATCH == 0 else C.BIG_GAP
        with self.tx():
            have, left = self.extra(big)
            if left:                              # אם טלגרם ביקשה להאט, חוזרים להפסקות הרגילות
                left = 0 if flood else left - 1
                self.put("extra%d" % big, "%d:%d:%d" % (day_start(), have, left))
                if left:
                    gap = C.EXTRA_GAP
        self.put("big_at" if big else "small_at", time.time() + random.uniform(*gap) * factor)

    def claim(self, account, limit, premium=False):
        """הקובץ הבא לחשבון, או None. במצב None הסיבה ב-self.why."""
        self.why = (None, None)
        with self.tx():
            low = -1
            if self.paced:
                stop = self.blocked(account, premium)
                if stop:
                    self.why = stop
                    return None
                low = C.LIMIT if premium else -1        # Premium נשמר לקבצים הגדולים
            r = self.one("SELECT * FROM files WHERE status='pending' AND not_before<=? AND size<=? AND size>? "
                         "ORDER BY msg_id LIMIT 1", time.time(), limit, low)
            if r:
                self.x("UPDATE files SET status='working',account=? WHERE msg_id=?", account, r["msg_id"])
                self.put("turn%d" % premium, account)
        return r

    def release(self, msg_id, delay=0, error=None, count=False, max_attempts=5):
        self.x("UPDATE files SET attempts=attempts+?, not_before=?, error=?, account=NULL,"
               "status=CASE WHEN attempts+?>=? THEN 'failed' ELSE 'pending' END "
               "WHERE msg_id=? AND status='working'",
               int(count), time.time() + delay, error, int(count), max_attempts if count else 10**9, msg_id)

    def begin_send(self, msg_id, verify_from, random_id, account):
        self.x("UPDATE files SET verify_from=COALESCE(verify_from,?),random_id=?,random_account=? WHERE msg_id=?",
               verify_from, random_id, account, msg_id)

    def not_sent(self, msg_id):
        self.x("UPDATE files SET verify_from=NULL WHERE msg_id=?", msg_id)

    def done(self, msg_id, dst_id):
        with self.tx():
            if dst_id is not None:   # הודעה אחת בגיבוי שייכת לקובץ אחד בלבד
                self.x("UPDATE files SET status='pending',dst_id=NULL,done_at=NULL,not_before=0 "
                       "WHERE dst_id=? AND msg_id<>?", dst_id, msg_id)
            self.x("UPDATE files SET status='done',dst_id=?,error=NULL,verify_from=NULL,done_at=? WHERE msg_id=?",
                   dst_id, time.time(), msg_id)

    def skip(self, msg_id, why):
        self.x("UPDATE files SET status='skipped',error=? WHERE msg_id=?", why, msg_id)

    def retry_failed(self):
        self.x("UPDATE files SET status='pending',attempts=0,not_before=0 WHERE status='failed'")

    def earlier_working(self, msg_id):
        return self.one("SELECT 1 FROM files WHERE status='working' AND msg_id<? LIMIT 1", msg_id) is not None

    def is_dst_taken(self, dst_id):
        return self.one("SELECT 1 FROM files WHERE dst_id=?", dst_id) is not None

    def max_dst(self):
        return self.one("SELECT MAX(dst_id) m FROM files")["m"]

    # חשבונות
    def add_account(self, id, name, premium):
        self.x("INSERT INTO accounts(id,name,premium) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET "
               "name=excluded.name,premium=excluded.premium,want='on',state='connecting',detail=NULL", id, name, int(premium))

    def acc(self, id, **kw):
        run = self.soft if set(kw) <= {"pos", "speed", "phase", "total"} else self.x
        run("UPDATE accounts SET %s WHERE id=?" % ",".join(k + "=?" for k in kw), *kw.values(), id)

    def snoozed(self, id):
        """עד מתי החשבון בהפסקה זמנית, או 0."""
        r = self.one("SELECT snooze FROM accounts WHERE id=?", id)
        return r["snooze"] if r and r["snooze"] > time.time() else 0

    def stats(self):
        s = {k: (0, 0) for k in ("pending", "working", "done", "failed", "skipped")}
        for r in self.all("SELECT status,COUNT(*) n,COALESCE(SUM(size),0) b FROM files GROUP BY status"):
            s[r["status"]] = (r["n"], r["b"])
        return s
