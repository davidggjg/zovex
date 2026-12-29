"""בוט השליטה. רק קורא מצב וכותב בקשות, ולכן לא יכול לעצור העברות בטעות."""
import html
import http.client
import io
import json
import logging
import os
import re
import socket
import threading
import time
import urllib.parse
import uuid

from . import config as C
from .db import DB, clock

log = logging.getLogger("bot")
esc = lambda s: html.escape(str(s))


class Conn(http.client.HTTPSConnection):
    """IPv4 קודם. בשרת עם IPv6 שבור כל פנייה הייתה מחכה עד סוף הזמן לפני שניסתה את הכתובת השנייה."""

    def connect(self):
        err = None
        for a in sorted(socket.getaddrinfo(self.host, self.port, 0, socket.SOCK_STREAM), key=lambda a: a[0] != socket.AF_INET):
            s = None
            try:
                s = socket.socket(*a[:3])
                s.settimeout(5)
                s.connect(a[4])
                self.sock = self._context.wrap_socket(s, server_hostname=self.host)
                self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                return
            except OSError as e:
                err = e
                if s:
                    s.close()
        raise NoConnect(str(err))


class NoConnect(OSError):
    pass


class Api:
    """חיבור פתוח קבוע לכל תהליכון, כדי לא ללחוץ יד מחדש עם טלגרם בכל הודעה."""

    def __init__(self, token):
        u = urllib.parse.urlsplit(C.BOT_API)
        self.host, self.base, self.tls = u.netloc, "%s/bot%s/" % (u.path.rstrip("/"), token), u.scheme == "https"
        self.my = threading.local()
        self.quiet_until = 0      # טלגרם ביקשה להאט: רענוני רקע מדלגים, לחיצות לא

    def post(self, path, body, ctype, timeout):
        for attempt in range(3):
            c, used = getattr(self.my, "c", None), True
            if c is None or time.time() - self.my.t > 50:
                if c:
                    c.close()
                c, used = (Conn if self.tls else http.client.HTTPConnection)(self.host, timeout=5), False
            try:
                if not c.sock:
                    c.connect()
                c.sock.settimeout(timeout)
                c.request("POST", path, body, {"Content-Type": ctype})
                r = c.getresponse()
                d = r.read()
                self.my.c, self.my.t = c, time.time()
                return r.status, d
            except (OSError, http.client.HTTPException) as e:
                c.close()
                self.my.c = None
                # מנסים שוב רק כשבטוח שהבקשה לא טופלה: לא היה חיבור, או שחיבור ישן כבר נסגר
                if attempt == 2 or not (isinstance(e, NoConnect) or used and isinstance(
                        e, (http.client.RemoteDisconnected, ConnectionResetError, BrokenPipeError))):
                    raise

    def __call__(self, method, photo=None, _timeout=12, _bg=False, **kw):
        if _bg and time.time() < self.quiet_until:
            return None
        if photo is None:
            body, ctype = json.dumps(kw).encode(), "application/json"
        else:
            b = uuid.uuid4().hex
            out = b""
            for k, v in kw.items():
                v = v if isinstance(v, str) else json.dumps(v)
                out += ('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (b, k, v)).encode()
            out += ('--%s\r\nContent-Disposition: form-data; name="photo"; filename="qr.png"\r\n'
                    'Content-Type: image/png\r\n\r\n' % b).encode() + photo + ("\r\n--%s--\r\n" % b).encode()
            body, ctype = out, "multipart/form-data; boundary=" + b
        for again in (True, False):
            t = time.time()
            try:
                code, raw = self.post(self.base + method, body, ctype, _timeout)
                d = json.loads(raw)
            except (OSError, ValueError, http.client.HTTPException) as e:
                log.warning("%s: %s אחרי %.1f שניות", method, type(e).__name__, time.time() - t)
                return None
            if d.get("ok"):
                if method != "getUpdates" and time.time() - t > 3:
                    log.warning("%s: איטי, %.1f שניות", method, time.time() - t)
                return d["result"]
            if "not modified" not in d.get("description", ""):
                log.warning("%s: %s", method, d.get("description", code))
            wait = (d.get("parameters") or {}).get("retry_after", 3)
            if code == 429:
                self.quiet_until = time.time() + wait + 5
                if again and not _bg and wait <= 10:
                    time.sleep(wait)
                    continue
            return None


def size(n):
    n = float(n or 0)
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return "%.*f %s" % (0 if u in ("B", "KB") else 1, n, u)
        n /= 1024
    return "%.2f TB" % n


def span(s):
    s = int(max(0, s))
    if s < 60:
        return "%d שניות" % s
    if s < 3600:
        return "%d דקות" % (s // 60)
    if s < 86400:
        return "%d:%02d שעות" % (s // 3600, s % 3600 // 60)
    return "%d ימים ו-%d שעות" % (s // 86400, s % 86400 // 3600)


def bar(p):
    n = int(max(0, min(1, p)) * 12)
    return "▰" * n + "▱" * (12 - n)


def btn(text, data):
    return {"text": text, "callback_data": data}


PHASE = {"prepare": "מתחיל", "verify": "בודק אם כבר עלה", "download": "⬇️ מוריד", "upload": "⬆️ מעלה", "send": "מפרסם בגיבוי"}


def acc_line(a):
    s = a["state"]
    if s == "working":
        t = PHASE.get(a["phase"], "")
        if a["phase"] in ("download", "upload") and a["total"]:
            p = min(1, (a["pos"] or 0) / a["total"])
            t += " %d%% · %s/ש׳\n%s" % (p * 100, size(a["speed"]), bar(p))
        t += "\n📄 %s (%s) · הודעה %s" % (esc((a["file"] or "")[:80]), size(a["total"]), a["msg_id"])
        if a["want"] != "on":
            t += "\nייעצר בסוף הקובץ הזה"
        return t
    if s == "flood":
        return "⏳ טלגרם ביקשה המתנה, ממשיך בעוד %s" % span((a["until"] or 0) - time.time())
    if s == "ready" and a["detail"]:
        return "🟢 מחובר · %s%s" % (esc(a["detail"]), " עד " + clock(a["until"]) if a["until"] else "")
    if s == "snoozed":
        t = "⏱ הפסקה עד %s, ואז ממשיך לבד" % clock(a["until"] or 0)
        return t + ("\n📄 %s באמצע, ימשיך אחרי ההפסקה" % esc(a["file"][:80]) if a["file"] else "")
    return {"connecting": "🔌 מתחבר", "ready": "🟢 מחובר ופנוי", "paused": "⏸ מושהה",
            "loggedout": "🔴 התנתק, צריך לחבר מחדש",
            "noaccess": "⚠️ " + esc(a["detail"] or "") + "\nנבדק שוב כל דקה",
            "disk": "💾 " + esc(a["detail"] or ""),
            "offline": "🌐 תקלת רשת, מנסה שוב"}.get(s, s)


def name(a):
    return "<b>%s</b>%s" % (esc(a["name"]), " ⭐" if a["premium"] else "")


def worker_alive(db):
    return time.time() - float(db.get("heartbeat", 0)) < 30


def remains(db):
    """מה נשאר, בנפרד לפרימיום ולרגילים, וכמה עוד יעלה היום."""
    L = ["", "<b>נשאר לגבות</b>"]
    for big, title in ((True, "⭐ פרימיום (מעל 2GB)"), (False, "📄 רגילים")):
        r = db.one("SELECT COUNT(*) n,COALESCE(SUM(size),0) b FROM files WHERE status IN ('pending','working') AND (size>?)=?",
                   C.LIMIT, int(big))
        if not r["n"]:
            L.append("%s: <b>הכול עלה</b> ✅" % title)
            continue
        L.append("%s: <b>%d</b> קבצים (%s)" % (title, r["n"], size(r["b"])))
        if db.paced:
            done, cap = db.today(big), db.quota(big)
            more = min(r["n"], max(0, cap - done))
            days = -(-r["n"] // db.base(big))
            L.append("     היום עלו %d מתוך %d, %s · %s" % (
                done, cap, "עוד %d היום" % more if more else "ממשיך מחר",
                "עוד כ-%d ימים" % days if days > 1 else "יסתיים תוך יממה"))
    return L


def home(db):
    s, on = db.stats(), db.running
    accs = db.all("SELECT * FROM accounts")
    total = sum(s[k][0] for k in ("pending", "working", "done", "failed"))
    tb = sum(s[k][1] for k in ("pending", "working", "done", "failed"))
    left = s["pending"][1] + s["working"][1]
    speed = sum(a["speed"] or 0 for a in accs if a["state"] == "working")
    busy = sum(a["state"] == "working" for a in accs)
    L = ["<b>%s</b>" % C.NAME, ""]
    if not worker_alive(db):
        L.append("🔴 מנוע הגיבוי לא מגיב. השרת מנסה להפעיל אותו לבד.")
    elif on:
        L.append("🟢 פועל" if accs else "🟡 מופעל, מחכה לחשבון ראשון")
    else:
        L.append("⏸ נעצר, מסיים %d קבצים אחרונים" % busy if busy else "⏸ עצור")
    if total:
        p = s["done"][1] / tb if tb else s["done"][0] / total
        L += ["%s %.*f%%" % (bar(p), 1 if p < .1 else 0, p * 100), "",
              "הושלמו: <b>%d</b> מתוך %d" % (s["done"][0], total),
              "נשארו: %d (%s)" % (s["pending"][0] + s["working"][0], size(left))] + remains(db)
        if db.paced:
            n = db.one("SELECT COUNT(*) n FROM files WHERE status IN ('pending','working') AND size<=?", C.LIMIT)["n"]
            L.append("")
            if n and accs and all(a["premium"] for a in accs):
                L.append("⚠️ הקבצים הרגילים מחכים לחשבון רגיל")
        elif speed:
            # כל קובץ עובר פעמיים: הורדה ואז העלאה
            L += ["", "מהירות: %s/ש׳" % size(speed), "זמן משוער: %s" % span(left * 2 / speed)]
        if s["skipped"][0]:
            L.append("נמחקו מהמקור לפני הגיבוי: %d" % s["skipped"][0])
    if on and accs and not db.get("scanned"):
        L.append("🔎 עדיין סורק את ערוץ המקור, המספרים יגדלו")
    L.append("חשבונות: %d עובדים מתוך %d" % (busy, len(accs)))
    for a in accs:
        if a["state"] == "working" and a["phase"]:
            t = PHASE.get(a["phase"], "")
            if a["phase"] in ("download", "upload") and a["total"]:
                t += " %d%% · %s/ש׳" % (min(1, (a["pos"] or 0) / a["total"]) * 100, size(a["speed"]))
            L += ["", "%s: %s" % (name(a), t), "📄 %s (%s)" % (esc((a["file"] or "")[:60]), size(a["total"]))]
    big = db.one("SELECT COUNT(*) n FROM files WHERE status='pending' AND size>?", C.LIMIT)["n"]
    if big and not any(a["premium"] for a in accs):
        L.append("⚠️ %d קבצים מעל 2GB מחכים לחשבון Premium" % big)
    for a in accs:
        if db.snoozed(a["id"]):
            L.append("⏱ %s בהפסקה עד %s" % (name(a), clock(a["snooze"])))
    prem = [a for a in accs if a["premium"]]
    kb = [[btn("⏹ עצור", "stop") if on else btn("▶️ התחל גיבוי", "go")],
          [btn("📍 איפה כל חשבון", "where"), btn("👥 חשבונות", "accs")],
          [btn("➕ הוסף חשבון", "add"), btn("⚙️ הגדרות", "set")]]
    if db.paced:
        kb.insert(1, [btn("➕ העלה עוד", "ex")])
    if len(prem) == 1:
        kb.insert(1, [btn("⏱ הפסקה זמנית לפרימיום", "snz:%d" % prem[0]["id"])])
    if s["failed"][0]:
        kb.append([btn("⚠️ שגיאות (%d)" % s["failed"][0], "errs")])
    return "\n".join(L), kb


BACK = [btn("‹ חזרה", "home")]


def where(db):
    accs = db.all("SELECT * FROM accounts ORDER BY id")
    L = ["<b>איפה כל חשבון עכשיו</b>"] + ["\n%s\n%s" % (name(a), acc_line(a)) for a in accs[:15]]
    if not accs:
        L.append("\nעדיין אין חשבונות מחוברים.")
    return "\n".join(L), [[btn("🔄 רענון", "where")], BACK]


def accounts(db):
    accs = db.all("SELECT * FROM accounts ORDER BY id")
    have = {a["id"] for a in accs}
    icon = {"working": "🟢", "ready": "🟢", "flood": "⏳", "paused": "⏸", "loggedout": "🔴", "noaccess": "⚠️",
            "snoozed": "⏱"}
    kb = [[btn("%s %s" % (icon.get(a["state"], "🔌"), a["name"]), "acc:%d" % a["id"])] for a in accs]
    L = ["<b>חשבונות</b>", "כל חשבון נוסף מצטרף לעבודה מיד."]
    miss = [i for i in C.MANAGERS if i not in have]
    if miss:
        L += ["", "עוד לא חוברו:"] + ["<code>%d</code>" % i for i in miss]
    return "\n".join(L), kb + [[btn("➕ הוסף חשבון", "add")], BACK]


def account(db, id):
    a = db.one("SELECT * FROM accounts WHERE id=?", id)
    if not a:
        return accounts(db)
    d = db.one("SELECT COUNT(*) n,COALESCE(SUM(size),0) b FROM files WHERE status='done' AND account=?", id)
    t = "%s\n<code>%d</code>\n\n%s\n\nגיבה: %d קבצים (%s)" % (name(a), id, acc_line(a), d["n"], size(d["b"]))
    kb = []
    if db.paced:
        today, cap = db.account_today(a)
        t += "\nהיום: %d%s" % (today, " מתוך %d (מכסה אישית)" % cap if cap else ". אין מכסה אישית")
        c = lambda text, v: btn(text, "cap:%d:%s" % (id, v))
        kb.append([c("מכסה −1", "-1"), c("מכסה +1", "1"), c("בלי מכסה", "0")] if a["day_max"]
                  else [c("קבע מכסה יומית לחשבון", "1")])
    if a["state"] == "noaccess" and C.SOURCE_LINK and C.BACKUP_LINK:
        kb.append([{"text": "ערוץ המקור", "url": C.SOURCE_LINK}, {"text": "ערוץ הגיבוי", "url": C.BACKUP_LINK}])
    if a["state"] == "loggedout":
        kb.append([btn("🔌 חבר מחדש", "add")])
    kb.append([btn("⏱ הפסקה זמנית", "snz:%d" % id)])
    kb.append([btn("⏸ השהה חשבון", "pause:%d" % id) if a["want"] == "on" else btn("▶️ המשך", "resume:%d" % id),
               btn("🗑 הסר", "rm:%d" % id)])
    return t, kb + [[btn("‹ חזרה", "accs")]]


def snooze(db, id):
    a = db.one("SELECT * FROM accounts WHERE id=?", id)
    if not a:
        return accounts(db)
    until = db.snoozed(id)
    b = lambda t, m: btn(t, "snzs:%d:%d" % (id, m))
    kb = [[b("20 דקות", 20), b("30 דקות", 30), b("40 דקות", 40)], [b("שעה", 60), b("שעה וחצי", 90), b("שעתיים", 120)]]
    if until:
        kb.insert(0, [b("▶️ המשך עכשיו", 0)])
    return ("<b>הפסקה זמנית</b> · %s\n\n%s" % (name(a), "⏱ בהפסקה עד <b>%s</b>. אפשר לבחור זמן חדש, מעכשיו." % clock(until)
            if until else "לכמה זמן לעצור? העצירה מיידית, וכשהזמן עובר החשבון ממשיך לבד."),
            kb + [[btn("‹ לחשבון", "acc:%d" % id)], BACK])


def extra(db, kind=""):
    if kind not in ("0", "1"):
        n, b = (db.one("SELECT COUNT(*) n FROM files WHERE status='pending' AND (size>?)=?", C.LIMIT, k)["n"]
                for k in (0, 1))
        return ("<b>העלה עוד</b>\n\nליום רגוע: מוסיף קבצים מעל המכסה של היום, עם הפסקות קצרות יותר.\n"
                "איזה קבצים להוסיף?",
                [[btn("📄 רגילים (מחכים %d)" % n, "ex:0")], [btn("🎬 גדולים, מעל 2GB (מחכים %d)" % b, "ex:1")], BACK])
    big = kind == "1"
    have, left = db.extra(big)
    room = C.EXTRA_MAX[big] - have
    L = ["<b>העלה עוד</b> · %s" % ("גדולים" if big else "רגילים"), "",
         "היום עלו %d מתוך %d." % (db.today(big), db.quota(big))]
    if have:
        L.append("הוספת היום %d, נשארו מהם %d." % (have, left))
    L.append("כמה להוסיף?" if room > 0 else "הגעת למקסימום התוספות להיום (%d), כדי לא להסתכן בחסימה." % C.EXTRA_MAX[big])
    if not db.running:
        L.append("\n⚠️ הגיבוי עצור. הם יעלו אחרי שתלחץ \"התחל גיבוי\".")
    nums = [btn(str(i), "exs:%s:%d" % (kind, i)) for i in range(1, min(10, room) + 1)]
    return "\n".join(L), [r for r in (nums[:5], nums[5:]) if r] + [[btn("‹ סוג אחר", "ex")], BACK]


def errs(db):
    rows = db.all("SELECT * FROM files WHERE status='failed' ORDER BY msg_id LIMIT 15")
    n = db.stats()["failed"][0]
    L = ["<b>קבצים שנכשלו: %d</b>" % n] + ["\n📄 %s · הודעה %d\n%s" % (
        esc((r["name"] or "")[:80]), r["msg_id"], esc(r["error"] or "")) for r in rows]
    return "\n".join(L), ([[btn("🔁 נסה שוב את כולם", "retry")]] if n else []) + [BACK]


def settings(db):
    o, p = db.get("ordered", "0") == "1", db.paced
    pace = ("<b>קצב</b>\n\n" + (
        "רגילים: <b>%d ביום</b>, אחד בכל פעם, החשבונות לפי תור.\nגדולים (מעל 2GB): <b>%d ביום</b>, רק חשבון Premium, "
        "%d ואז הפסקה ארוכה.\nבין קובץ לקובץ יש הפסקה אקראית." % (db.base(False), db.base(True), C.BIG_BATCH) if p else
        "⚠️ <b>בלי הגבלה</b>. כל החשבונות יחד, בלי הפסקות. סיכון גבוה יותר לחסימה.") + "\n\n")
    kb = [[btn("רגילים −5", "lim:small:-5"), btn("רגילים +5", "lim:small:5")],
          [btn("גדולים −1", "lim:big:-1"), btn("גדולים +1", "lim:big:1")]] if p else [[btn("הפעל קצב בטוח", "pace")]]
    return (pace + "<b>סדר הקבצים בגיבוי</b>\n\n" + (
        "עכשיו: <b>לפי הסדר המקורי</b>. חשבון שסיים מחכה לקבצים שלפניו, ולכן איטי יותר." if o else
        "עכשיו: <b>הכי מהיר</b>. כל קובץ עולה ברגע שהוא מוכן, ולכן הסדר יכול להתערבב מעט."),
        kb + [[btn("עבור למהיר" if o else "עבור לסדר המקורי", "order")], BACK])


ADD = ("<b>הוספת חשבון</b>\n\nאיך לחבר?\n\n🔢 <b>מספר וקוד</b>: הכול מהטלפון הזה.\n"
       "📷 <b>QR</b>: צריך מסך שני, כדי לסרוק ממנו.",
       [[btn("🔢 מספר וקוד", "add:num")], [btn("📷 QR", "add:qr")], BACK])
OPEN = "('new','qr','password','phone','code')"
WHERE = {"app": "בצ׳אט Telegram שבתוך החשבון הזה", "sms": "ב-SMS", "call": "בשיחת טלפון", "mail": "במייל של החשבון"}


def phone(text):
    """מספר בפורמט בינלאומי, או None."""
    d = re.sub(r"[^\d+]", "", text)
    if re.fullmatch(r"05\d{8}", d):
        d = "972" + d[1:]
    d = d.lstrip("+")
    d = d[2:] if d.startswith("00") else d
    return "+" + d if re.fullmatch(r"[1-9]\d{6,14}", d) else None


STOP = ("<b>לעצור את הגיבוי?</b>\n\nכל חשבון יסיים את הקובץ הנוכחי ואז ייעצר. אפשר להמשיך בכל רגע מאותה נקודה.",
        [[btn("כן, עצור", "stop2"), btn("לא, להמשיך לעבוד", "home")]])


class Bot:
    def __init__(self, api, db):
        self.api, self.db = api, db
        self.lock = threading.RLock()
        self.live = {}      # chat -> [message_id, screen, until, last_text]
        self.last = {}      # chat -> (מונה, message_id, מסך אחרון שנשלח בלחיצה)
        self.qr = {}        # login id -> [message_id, rev, status, info]
        self.typed = {}     # login id -> ספרות שהוקלדו בכפתורים, רק בזיכרון

    def view(self, scr):
        k, _, a = scr.partition(":")
        fn = {"home": home, "where": where, "accs": accounts, "errs": errs, "set": settings}.get(k)
        if k == "ex":
            return extra(self.db, a)
        return fn(self.db) if fn else (snooze if k == "snz" else account)(self.db, int(a))

    def show(self, chat, mid, scr, page=None):
        text, kb = page or self.view(scr)
        kw = dict(chat_id=chat, text=text, parse_mode="HTML", reply_markup={"inline_keyboard": kb},
                  link_preview_options={"is_disabled": True})
        n = self.last.get(chat, (0,))[0] + 1
        self.last[chat] = (n, mid, kw)
        if mid:
            self.api("editMessageText", message_id=mid, **kw)
        else:
            r = self.api("sendMessage", **kw)
            mid = r and r["message_id"]
            self.last[chat] = (n, mid, kw)
        if mid and page is None:
            self.live[chat] = [mid, scr, time.time() + 600, (text, kb)]
        else:
            self.live.pop(chat, None)

    def update(self, u):
        with self.lock:
            if "callback_query" in u:
                q = u["callback_query"]
                if q["from"]["id"] not in C.MANAGERS or not q.get("message"):
                    return self.api("answerCallbackQuery", callback_query_id=q["id"], text="אין לך גישה")
                quick = q["data"].partition(":")[0] in ("home", "where", "accs", "errs", "set", "acc", "snz", "ex", "stop", "rm")
                if quick:        # רק מעבר מסך: משחררים את הכפתור מיד
                    self.api("answerCallbackQuery", callback_query_id=q["id"])
                note = self.press(q["message"]["chat"]["id"], q["message"]["message_id"], q["data"])
                if not quick:
                    self.api("answerCallbackQuery", callback_query_id=q["id"], text=note or "")
            elif "message" in u:
                m = u["message"]
                if m["chat"]["type"] != "private":
                    return
                chat = m["chat"]["id"]
                if m["from"]["id"] not in C.MANAGERS:
                    return self.api("sendMessage", chat_id=chat, text="זה בוט פרטי.")
                l = self.db.one("SELECT * FROM logins WHERE chat=? AND created>? AND status IN "
                                "('password','phone','code') ORDER BY id DESC", chat, time.time() - 900)
                if l and (m.get("text") or "").startswith("/"):
                    self.db.x("UPDATE logins SET status='cancelled' WHERE chat=? AND status='phone'", chat)
                text = m.get("text") or (m.get("contact") or {}).get("phone_number")
                if l and text and not text.startswith("/"):
                    return self.typed_text(l, chat, m["message_id"], text)
                self.show(chat, None, "home")

    def secret(self, id, text):
        """מעביר ל-worker דרך קובץ שרק המשתמש של השירות קורא. ה-worker מוחק אותו מיד."""
        fd = os.open(C.SECRET / ("%d.new" % id), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.rename(C.SECRET / ("%d.new" % id), C.SECRET / str(id))

    def typed_text(self, l, chat, mid, text):
        say = lambda t, **kw: self.api("sendMessage", chat_id=chat, text=t, **kw)
        if l["status"] == "phone":
            n = phone(text)
            if not n:
                return say("זה לא נראה כמו מספר טלפון. שלח עם קידומת, למשל +972501234567")
            self.secret(l["id"], n)
            self.db.x("UPDATE logins SET status='new' WHERE id=? AND status='phone'", l["id"])
            return say("מבקש קוד מטלגרם...", reply_markup={"remove_keyboard": True})
        self.api("deleteMessage", chat_id=chat, message_id=mid)
        if l["status"] == "password":
            self.secret(l["id"], text)
            return say("הסיסמה התקבלה והודעתך נמחקה. בודק...")
        d = re.sub(r"\D", "", text)
        if len(d) != int(l["info"].split(":")[1]):
            return say("זה לא באורך של הקוד. הקלד בכפתורים, או שלח עם רווח בין הספרות: 1 2 3 4 5")
        self.send_code(l, d)

    def send_code(self, l, code):
        self.typed.pop(l["id"], None)
        self.db.x("UPDATE logins SET status='checking' WHERE id=? AND status='code'", l["id"])
        self.secret(l["id"], code)

    def keypad(self, l):
        where, n, err = l["info"].split(":", 2)
        have, k = len(self.typed.get(l["id"], "")), "dg:%d:" % l["id"]
        rows = [[btn(c, k + c) for c in r] for r in ("123", "456", "789")]
        rows.append([btn("⌫", k + "x"), btn("0", k + "0"), btn("ביטול", "cancel:%d" % l["id"])])
        return ("%sטלגרם שלחה קוד %s.\nהקלד אותו בכפתורים, או שלח עם רווח בין הספרות: 1 2 3 4 5\n\n%s" % (
            "❌ %s.\n\n" % err if err else "", WHERE[where], "● " * have + "○ " * (int(n) - have)),
            {"inline_keyboard": rows})

    def digit(self, chat, mid, id, c):
        l = self.db.one("SELECT * FROM logins WHERE id=? AND chat=? AND status='code'", id, chat)
        if not l:
            return "הקוד כבר לא בתוקף"
        cur = self.typed.get(id, "")
        self.typed[id] = cur = cur[:-1] if c == "x" else cur + c
        text, kb = self.keypad(l)
        if len(cur) >= int(l["info"].split(":")[1]):
            self.send_code(l, cur)
            text, kb = "בודק את הקוד...", {"inline_keyboard": []}
        self.api("editMessageText", chat_id=chat, message_id=mid, text=text, reply_markup=kb)

    def press(self, chat, mid, data):
        db, (k, _, a) = self.db, data.partition(":")
        note = None
        if k in ("home", "where", "accs", "errs", "set", "acc", "snz", "ex"):
            self.show(chat, mid, data)
        elif k == "go":
            db.put("running", 1)
            note = "הגיבוי פועל"
            self.show(chat, mid, "home")
        elif k == "stop":
            self.show(chat, mid, None, STOP)
        elif k == "stop2":
            db.put("running", 0)
            self.show(chat, mid, "home")
        elif k == "retry":
            db.retry_failed()
            note = "חזרו לתור"
            self.show(chat, mid, "home")
        elif k == "lim":
            w, _, d = a.partition(":")
            big = w == "big"
            db.put(w + "_day", max(1, min(20 if big else 80, db.base(big) + int(d))))
            self.show(chat, mid, "set")
        elif k == "pace":
            db.put("paced", 1)
            self.show(chat, mid, "set")
        elif k == "order":
            db.put("ordered", 0 if db.get("ordered", "0") == "1" else 1)
            self.show(chat, mid, "set")
        elif k in ("pause", "resume"):
            db.acc(int(a), want="paused" if k == "pause" else "on")
            self.show(chat, mid, "acc:" + a)
        elif k == "cap":
            id, _, d = a.partition(":")
            r = db.one("SELECT day_max FROM accounts WHERE id=?", int(id))
            if r:
                old = r["day_max"]
                db.acc(int(id), day_max=0 if d == "0" else 10 if not old else max(1, min(40, old + int(d))))
            self.show(chat, mid, "acc:" + id)
        elif k == "exs":
            kind, _, n = a.partition(":")
            n = db.add_extra(int(kind == "1"), min(10, int(n)))
            note = "נוספו %d קבצים להיום" % n if n else "הגעת למקסימום להיום"
            self.show(chat, mid, "ex:" + kind)
        elif k == "snzs":
            id, _, m = a.partition(":")
            m = max(0, min(720, int(m)))
            db.acc(int(id), snooze=time.time() + m * 60 if m else 0)
            note = "הפסקה ל-%d דקות" % m if m else "ממשיך"
            self.show(chat, mid, "snz:" + id)
        elif k == "rm":
            self.show(chat, mid, None, (
                "<b>להסיר את החשבון?</b>\n\nהוא יסיים את הקובץ הנוכחי ויתנתק. שאר החשבונות ממשיכים.",
                [[btn("כן, הסר", "rm2:" + a), btn("ביטול", "acc:" + a)]]))
        elif k == "rm2":
            db.acc(int(a), want="remove")
            note = "החשבון יוסר"
            self.show(chat, mid, "accs")
        elif k == "add" and not a:
            self.show(chat, mid, None, ADD)
        elif k == "add":
            db.x("UPDATE logins SET status='cancelled' WHERE chat=? AND status IN " + OPEN, chat)
            num = a == "num"
            db.x("INSERT INTO logins(chat,created,method,status) VALUES(?,?,?,?)", chat, time.time(),
                 "num" if num else "qr", "phone" if num else "new")
            if num:
                self.api("sendMessage", chat_id=chat, text=(
                    "שלח את מספר הטלפון של החשבון שמוסיפים, למשל +972501234567\n\n"
                    "אם אתה עכשיו בתוך החשבון הזה, אפשר פשוט ללחוץ על הכפתור למטה."),
                    reply_markup={"keyboard": [[{"text": "📱 שלח את המספר שלי", "request_contact": True}]],
                                  "resize_keyboard": True, "one_time_keyboard": True})
            else:
                note = "מכין קוד QR"
        elif k == "dg":
            id, _, c = a.partition(":")
            note = self.digit(chat, mid, int(id), c)
        elif k == "cancel":
            self.typed.pop(int(a), None)
            db.x("UPDATE logins SET status='cancelled' WHERE id=? AND status IN " + OPEN, int(a))
        return note

    def tick(self):
        """עדכון חי של המסך הפתוח, קודי QR והתראות. הנעילה רק לקריאת המצב: בזמן הפנייה לטלגרם לחיצות נענות."""
        with self.lock:
            db = self.db
            for l in db.all("SELECT * FROM logins WHERE created>? AND status<>'new'", time.time() - 1200):
                self.login_step(l)
            events = db.all("SELECT * FROM events ORDER BY id")
            if events:
                db.x("DELETE FROM events WHERE id<=?", events[-1]["id"])
            edits = []
            for chat, v in list(self.live.items()):
                if time.time() > v[2]:
                    del self.live[chat]
                elif v[1] in ("home", "where") or v[1].startswith(("acc:", "snz:", "ex")):
                    page = self.view(v[1])
                    if page != v[3]:
                        edits.append((chat, v, page, self.last.get(chat, (0,))[0]))
        for e in events:
            for m in C.MANAGERS:
                self.api("sendMessage", chat_id=m, text=e["text"])
        for chat, v, page, n in edits:
            if self.last.get(chat, (0,))[0] != n:       # בינתיים נלחץ כפתור, המסך כבר אחר
                continue
            self.api("editMessageText", _bg=True, chat_id=chat, message_id=v[0], text=page[0], parse_mode="HTML",
                     reply_markup={"inline_keyboard": page[1]}, link_preview_options={"is_disabled": True})
            with self.lock:
                now = self.last.get(chat, (0,))
                if now[0] == n:
                    v[3] = page
                elif now[1] == v[0]:                    # נלחץ באמצע הרענון: מוודאים שהמסך שנבחר הוא האחרון
                    self.api("editMessageText", message_id=now[1], **now[2])

    def login_step(self, l):
        if l["status"] in ("phone", "checking"):     # הבוט עצמו כבר ענה
            return
        now = (l["rev"], l["status"], l["info"])
        st = self.qr.setdefault(l["id"], [None, None])
        if st[1] == now:
            return
        if st[1] is None and l["status"] in ("done", "failed", "cancelled") and l["created"] < self.started:
            st[1] = now       # הסתיים לפני שהבוט הופעל
            return
        st[1] = now
        chat = l["chat"]
        if st[0]:
            self.api("deleteMessage", chat_id=chat, message_id=st[0])
            st[0] = None
        r = None
        cancel = {"inline_keyboard": [[btn("ביטול", "cancel:%d" % l["id"])]]}
        if l["status"] == "qr":
            import segno
            buf = io.BytesIO()
            segno.make(l["url"], error="m").save(buf, kind="png", scale=10, border=4)
            r = self.api("sendPhoto", photo=buf.getvalue(), chat_id=str(chat), reply_markup=cancel, caption=(
                "סרוק מהטלפון של החשבון שמוסיפים:\nהגדרות › מכשירים › קישור מכשיר.\n\n"
                "הקוד מתחלף כל חצי דקה. צריך להציג אותו על מסך אחר מהטלפון שסורק."))
        elif l["status"] == "code":
            self.typed.pop(l["id"], None)
            text, kb = self.keypad(l)
            r = self.api("sendMessage", chat_id=chat, text=text, reply_markup=kb)
        elif l["status"] == "password":
            r = self.api("sendMessage", chat_id=chat, reply_markup=cancel, text=(
                (l["info"] + ".\n\n" if l["info"] else "") + "בחשבון מופעל אימות דו-שלבי. שלח כאן את הסיסמה שלו.\n"
                "ההודעה תימחק מיד והסיסמה לא תישמר."))
        elif l["status"] == "done":
            self.api("sendMessage", chat_id=chat, text="✅ %s חובר ומצטרף לעבודה." % l["info"])
            self.show(chat, None, "home")
        elif l["status"] == "failed":
            self.api("sendMessage", chat_id=chat, text="❌ " + (l["info"] or "ההתחברות נכשלה"))
        st[0] = r and r["message_id"]

    def run(self):
        self.started = time.time()
        self.api("deleteWebhook")
        self.api("setMyCommands", commands=[{"command": "start", "description": "לוח השליטה"}])

        def ticker():
            while True:
                try:
                    self.tick()
                except Exception:
                    log.exception("tick")
                time.sleep(5 if not self.db.one(
                    "SELECT 1 FROM logins WHERE created>? AND status IN ('new','qr','password','code','checking')",
                    time.time() - 660) else 1)
        threading.Thread(target=ticker, daemon=True).start()
        offset = 0
        while True:
            ups = self.api("getUpdates", _timeout=60, offset=offset, timeout=50,
                           allowed_updates=["message", "callback_query"])
            if ups is None:
                time.sleep(3)
                continue
            for u in ups:
                offset = u["update_id"] + 1
                t = time.time()
                try:
                    self.update(u)
                except Exception:
                    log.exception("update")
                if time.time() - t > 3:
                    log.warning("לחיצה טופלה לאט, %.1f שניות", time.time() - t)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    C.make_dirs()
    Bot(Api(C.BOT_TOKEN), DB(C.DB_PATH, light=True)).run()
