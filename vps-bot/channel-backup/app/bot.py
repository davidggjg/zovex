"""בוט השליטה. רק קורא מצב וכותב בקשות, ולכן לא יכול לעצור העברות בטעות."""
import html
import io
import json
import logging
import os
import threading
import time
import urllib.error
import urllib.request
import uuid

from . import config as C
from .db import DB, clock

log = logging.getLogger("bot")
esc = lambda s: html.escape(str(s))


class Api:
    def __init__(self, token):
        self.base = "%s/bot%s/" % (C.BOT_API, token)

    def __call__(self, method, photo=None, _timeout=30, **kw):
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
        req = urllib.request.Request(self.base + method, body, {"Content-Type": ctype})
        try:
            with urllib.request.urlopen(req, timeout=_timeout) as r:
                return json.load(r)["result"]
        except urllib.error.HTTPError as e:
            try:
                d = json.load(e)
            except ValueError:
                d = {}
            if "not modified" not in d.get("description", ""):
                log.warning("%s: %s", method, d.get("description", e.code))
            if e.code in (409, 429):
                time.sleep(min(30, d.get("parameters", {}).get("retry_after", 3)))
            return None
        except (OSError, ValueError) as e:
            log.warning("%s: %s", method, type(e).__name__)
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
        L += ["%s %d%%" % (bar(p), p * 100), "",
              "הושלמו: <b>%d</b> מתוך %d" % (s["done"][0], total),
              "נשארו: %d (%s)" % (s["pending"][0] + s["working"][0], size(left))]
        if db.paced:
            n, big_n = (db.one("SELECT COUNT(*) n FROM files WHERE status IN ('pending','working') AND (size>?)=?",
                               C.LIMIT, b)["n"] for b in (0, 1))
            L += ["", "היום: רגילים <b>%d/%d</b> · גדולים <b>%d/%d</b>" % (
                db.today(False), db.quota(False), db.today(True), db.quota(True))]
            days = max(-(-n // db.quota(False)), -(-big_n // db.quota(True)))
            if days:
                L.append("בקצב הזה יסתיים בעוד כ-%d ימים" % days if days > 1 else "בקצב הזה יסתיים תוך יממה")
            if n and accs and all(a["premium"] for a in accs):
                L.append("⚠️ הקבצים הרגילים מחכים לחשבון רגיל")
        elif speed:
            # כל קובץ עובר פעמיים: הורדה ואז העלאה
            L += ["מהירות: %s/ש׳" % size(speed), "זמן משוער: %s" % span(left * 2 / speed)]
        if s["skipped"][0]:
            L.append("נמחקו מהמקור לפני הגיבוי: %d" % s["skipped"][0])
    if on and accs and not db.get("scanned"):
        L.append("🔎 עדיין סורק את ערוץ המקור, המספרים יגדלו")
    L.append("חשבונות: %d עובדים מתוך %d" % (busy, len(accs)))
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
        "%d ואז הפסקה ארוכה.\nבין קובץ לקובץ יש הפסקה אקראית." % (db.quota(False), db.quota(True), C.BIG_BATCH) if p else
        "⚠️ <b>בלי הגבלה</b>. כל החשבונות יחד, בלי הפסקות. סיכון גבוה יותר לחסימה.") + "\n\n")
    kb = [[btn("רגילים −5", "lim:small:-5"), btn("רגילים +5", "lim:small:5")],
          [btn("גדולים −1", "lim:big:-1"), btn("גדולים +1", "lim:big:1")]] if p else [[btn("הפעל קצב בטוח", "pace")]]
    return (pace + "<b>סדר הקבצים בגיבוי</b>\n\n" + (
        "עכשיו: <b>לפי הסדר המקורי</b>. חשבון שסיים מחכה לקבצים שלפניו, ולכן איטי יותר." if o else
        "עכשיו: <b>הכי מהיר</b>. כל קובץ עולה ברגע שהוא מוכן, ולכן הסדר יכול להתערבב מעט."),
        kb + [[btn("עבור למהיר" if o else "עבור לסדר המקורי", "order")], BACK])


STOP = ("<b>לעצור את הגיבוי?</b>\n\nכל חשבון יסיים את הקובץ הנוכחי ואז ייעצר. אפשר להמשיך בכל רגע מאותה נקודה.",
        [[btn("כן, עצור", "stop2"), btn("לא, להמשיך לעבוד", "home")]])


class Bot:
    def __init__(self, api, db):
        self.api, self.db = api, db
        self.lock = threading.RLock()
        self.live = {}      # chat -> [message_id, screen, until, last_text]
        self.qr = {}        # login id -> [message_id, rev, status, info]

    def view(self, scr):
        k, _, a = scr.partition(":")
        fn = {"home": home, "where": where, "accs": accounts, "errs": errs, "set": settings}.get(k)
        return fn(self.db) if fn else (snooze if k == "snz" else account)(self.db, int(a))

    def show(self, chat, mid, scr, page=None):
        text, kb = page or self.view(scr)
        kw = dict(chat_id=chat, text=text, parse_mode="HTML", reply_markup={"inline_keyboard": kb},
                  link_preview_options={"is_disabled": True})
        if mid:
            self.api("editMessageText", message_id=mid, **kw)
        else:
            r = self.api("sendMessage", **kw)
            mid = r and r["message_id"]
        if mid and page is None:
            self.live[chat] = [mid, scr, time.time() + 900, (text, kb)]
        else:
            self.live.pop(chat, None)

    def update(self, u):
        with self.lock:
            if "callback_query" in u:
                q = u["callback_query"]
                if q["from"]["id"] not in C.MANAGERS or not q.get("message"):
                    return self.api("answerCallbackQuery", callback_query_id=q["id"], text="אין לך גישה")
                note = self.press(q["message"]["chat"]["id"], q["message"]["message_id"], q["data"])
                self.api("answerCallbackQuery", callback_query_id=q["id"], text=note or "")
            elif "message" in u:
                m = u["message"]
                if m["chat"]["type"] != "private":
                    return
                chat = m["chat"]["id"]
                if m["from"]["id"] not in C.MANAGERS:
                    return self.api("sendMessage", chat_id=chat, text="זה בוט פרטי.")
                l = self.db.one("SELECT id FROM logins WHERE chat=? AND status='password' ORDER BY id DESC", chat)
                if l and m.get("text") and not m["text"].startswith("/"):
                    fd = os.open(C.SECRET / ("%d.new" % l["id"]), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                    with os.fdopen(fd, "w") as f:
                        f.write(m["text"])
                    os.rename(C.SECRET / ("%d.new" % l["id"]), C.SECRET / str(l["id"]))
                    self.api("deleteMessage", chat_id=chat, message_id=m["message_id"])
                    self.api("sendMessage", chat_id=chat, text="הסיסמה התקבלה והודעתך נמחקה. בודק...")
                    return
                self.show(chat, None, "home")

    def press(self, chat, mid, data):
        db, (k, _, a) = self.db, data.partition(":")
        note = None
        if k in ("home", "where", "accs", "errs", "set", "acc", "snz"):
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
            db.put(w + "_day", max(1, min(20 if big else 80, db.quota(big) + int(d))))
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
        elif k == "add":
            db.x("UPDATE logins SET status='cancelled' WHERE chat=? AND status IN ('new','qr','password')", chat)
            db.x("INSERT INTO logins(chat,created) VALUES(?,?)", chat, time.time())
            note = "מכין קוד QR"
        elif k == "cancel":
            db.x("UPDATE logins SET status='cancelled' WHERE id=? AND status IN ('new','qr','password')", int(a))
        return note

    def tick(self):
        """עדכון חי של המסך הפתוח, קודי QR והתראות."""
        with self.lock:
            db = self.db
            for l in db.all("SELECT * FROM logins WHERE created>? AND status<>'new'", time.time() - 1200):
                self.login_step(l)
            for e in db.all("SELECT * FROM events ORDER BY id"):
                for m in C.MANAGERS:
                    self.api("sendMessage", chat_id=m, text=e["text"])
                db.x("DELETE FROM events WHERE id=?", e["id"])
            for chat, v in list(self.live.items()):
                if time.time() > v[2]:
                    del self.live[chat]
                elif v[1] in ("home", "where") or v[1].startswith(("acc:", "snz:")):
                    page = self.view(v[1])
                    if page != v[3]:
                        self.show(chat, v[0], v[1])
                        if chat in self.live:
                            self.live[chat][2] = v[2]

    def login_step(self, l):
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
                time.sleep(4 if not self.db.one(
                    "SELECT 1 FROM logins WHERE status IN ('new','qr','password')") else 1)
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
                try:
                    self.update(u)
                except Exception:
                    log.exception("update")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    C.make_dirs()
    Bot(Api(C.BOT_TOKEN), DB(C.DB_PATH)).run()
