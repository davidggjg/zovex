# -*- coding: utf-8 -*-
"""
zv_search_index — רשימת הקבצים השמורה של בוט החיפוש.

במקום לשאול את טלגרם ערוץ-ערוץ בכל חיפוש, עוברים על כל הקבוצות פעם אחת ברקע,
שומרים שם/עונה/פרק/איכות של כל קובץ וידאו, והחיפוש רץ על הרשימה הזו.

  • בנייה: 100 קבצים בבקשה, מהחדש לישן. נשמר אחרי כל בקשה, אז restart ממשיך מאותו מקום.
  • עדכון: כל 45 דק' קוראים את רשימת הצ'אטים, ומביאים רק מה שחדש בקבוצות שהשתנו.
  • עדינות: בקשה אחת בשנייה לחשבון, 2.5 בשנייה לכל החשבונות יחד; FloodWait מכובד;
    כשמישהו מחפש, הבנייה מפנה את הדרך.
  • שום קובץ לא יורד לשרת. נשמרים רק שמות.

הקובץ: DATA_DIR/search_index.db (הרשאה 600, לא ב-git). כיבוי מלא: SB_INDEX=0.
"""
import asyncio
import json
import os
import re
import shutil
import sqlite3
import threading
import time

GAP = float(os.environ.get("SB_IDX_GAP", "1.0"))           # בין בקשות, לכל חשבון
GAP_ALL = float(os.environ.get("SB_IDX_GAP_ALL", "0.4"))   # בין בקשות, לכל החשבונות יחד
REFRESH = float(os.environ.get("SB_IDX_REFRESH", "2700"))  # כל כמה זמן בודקים מה השתנה
MIN_FREE = float(os.environ.get("SB_IDX_MIN_FREE", "3")) * 1e9
RETRY = 60                                                 # קבוצה שנכשלה: ניסיון חוזר, 3 פעמים
MAX_ROWS = 30000
TURN = 10                                                  # עמודים ברצף לפני שעוברים לקבוצה אחרת
DUB, BARE, PROT = 1, 2, 4

_SQL = """
CREATE TABLE IF NOT EXISTS f(id INTEGER PRIMARY KEY AUTOINCREMENT, chat INT, msg INT, uid TEXT, t TEXT,
  s INT, e INT, e2 INT, q INT, size INT, year INT, fl INT, UNIQUE(chat, msg));
CREATE VIRTUAL TABLE IF NOT EXISTS x USING fts5(t, content='', tokenize='unicode61 remove_diacritics 0');
CREATE VIRTUAL TABLE IF NOT EXISTS v USING fts5vocab(x, 'row');
CREATE TABLE IF NOT EXISTS c(id INTEGER PRIMARY KEY, acct INT, top INT, off TEXT, n INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS m(k TEXT PRIMARY KEY, v TEXT);
"""


def _near(a, b, k):
    """מרחק עריכה ≤ k (כולל החלפת שתי אותיות סמוכות)."""
    if abs(len(a) - len(b)) > k:
        return False
    p2, p = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        r = [i]
        for j, cb in enumerate(b, 1):
            d = min(p[j] + 1, r[-1] + 1, p[j - 1] + (ca != cb))
            if p2 and i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                d = min(d, p2[j - 2] + 1)
            r.append(d)
        if min(r) > k:
            return False
        p2, p = p, r
    return p[-1] <= k


class Store:
    """הקובץ עצמו. כל הפעולות סינכרוניות, ונקראות מ-thread."""

    def __init__(self, path):
        self.path = str(path)
        if not os.path.exists(self.path):
            os.close(os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600))
        self.w, self.wl = self._open(), threading.Lock()
        with self.wl:
            self.w.executescript("PRAGMA journal_mode=WAL;" + _SQL)
        self.r, self.rl = self._open(), threading.Lock()    # חיפוש לא מחכה לכתיבה

    def _open(self):
        c = sqlite3.connect(self.path, timeout=20, check_same_thread=False)
        c.execute("PRAGMA synchronous=NORMAL")
        c.execute("PRAGMA cache_size=-16000")
        return c

    def close(self):
        for c, k in ((self.w, self.wl), (self.r, self.rl)):
            with k:
                c.close()

    # · כתיבה
    def put(self, hits, state=None):
        with self.wl, self.w:
            for h in hits:
                # שם ארוך מ-80 תווים הוא תקציר, לא שם
                ts = [t for t in h["titles"] if len(t) <= 80] or [t[:80] for t in h["titles"][:1]]
                t = "\n".join(ts)
                row = (h["uid"], t, h["s"], h["e"], h["e2"], h["q"], h["size"], h["year"],
                       DUB * h["dub"] + BARE * h["bare"] + PROT * h["prot"])
                old = self.w.execute("SELECT id,uid,t,s,e,e2,q,size,year,fl FROM f WHERE chat=? AND msg=?",
                                     (h["chat"], h["msg"])).fetchone()
                if old and old[1:] == row:
                    continue
                if old:
                    self.w.execute("DELETE FROM f WHERE id=?", (old[0],))
                i = self.w.execute("INSERT INTO f(chat,msg,uid,t,s,e,e2,q,size,year,fl) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                                   (h["chat"], h["msg"]) + row).lastrowid
                self.w.execute("INSERT INTO x(rowid,t) VALUES(?,?)", (i, t))
            if state:
                cid, st = state
                self.w.execute("INSERT OR REPLACE INTO c(id,acct,top,off,n) VALUES(?,?,?,?,?)",
                               (cid, st["acct"], st["top"], json.dumps(st["off"]), st["n"]))

    def drop(self, keys):
        with self.wl, self.w:
            self.w.executemany("DELETE FROM f WHERE chat=? AND msg=?", keys)

    def forget(self, cid):
        with self.wl, self.w:
            self.w.execute("DELETE FROM f WHERE chat=?", (cid,))
            self.w.execute("DELETE FROM c WHERE id=?", (cid,))

    def meta(self, k, v=None):
        if v is None:
            with self.rl:
                r = self.r.execute("SELECT v FROM m WHERE k=?", (k,)).fetchone()
            return r[0] if r else ""
        with self.wl, self.w:
            self.w.execute("INSERT OR REPLACE INTO m VALUES(?,?)", (k, str(v)))

    # · קריאה
    def states(self):
        with self.rl:
            return {r[0]: {"acct": r[1], "top": r[2], "off": json.loads(r[3]), "n": r[4]}
                    for r in self.r.execute("SELECT id,acct,top,off,n FROM c")}

    def count(self):
        with self.rl:
            n = self.r.execute("SELECT count(*) FROM f").fetchone()[0]
        return n, sum(os.path.getsize(self.path + e) for e in ("", "-wal") if os.path.exists(self.path + e))

    _COL = "f.chat,f.msg,f.uid,f.t,f.s,f.e,f.e2,f.q,f.size,f.year,f.fl"

    @staticmethod
    def _hit(r):
        return {"chat": r[0], "msg": r[1], "uid": r[2], "titles": r[3].split("\n") if r[3] else [],
                "s": r[4], "e": r[5], "e2": r[6], "q": r[7], "size": r[8], "year": r[9],
                "dub": bool(r[10] & DUB), "bare": bool(r[10] & BARE), "prot": bool(r[10] & PROT)}

    def _match(self, expr, limit=MAX_ROWS):
        return [self._hit(r) for r in self.r.execute(
            f"SELECT {self._COL} FROM x JOIN f ON f.id=x.rowid WHERE x MATCH ? ORDER BY x.rowid DESC LIMIT ?",
            (expr, limit))]

    def find(self, names, home=()):
        """כל מי שהשם מופיע אצלו ברצף, ובנוסף כל מה שיש בקבוצות home."""
        with self.rl:
            out = {(h["chat"], h["msg"]): h for h in
                   self._match(" OR ".join('"' + n + '"' for n in names if n))} if any(names) else {}
            for cid in home:
                for r in self.r.execute(f"SELECT {self._COL} FROM f WHERE chat=? ORDER BY msg DESC LIMIT 6000", (cid,)):
                    out.setdefault((r[0], r[1]), self._hit(r))
        return out

    def similar(self, name):
        """{שם דומה: [קבצים]} — לשגיאות כתיב. רק להצעה, לא נשלח לבד."""
        words = name.split()[:6]
        with self.rl:
            ors = []
            for w in words:
                k = 0 if len(w) < 3 else 1 if len(w) < 8 else 2
                alt = {w}
                if k:
                    starts = {w[0], "ה"} | ({w[1]} if w[0] == "ה" else set())
                    for s in starts:
                        for (t,) in self.r.execute("SELECT term FROM v WHERE term>=? AND term<?", (s, chr(ord(s) + 1))):
                            if t != w and (_near(w, t, k) or t == "ה" + w or w == "ה" + t):
                                alt.add(t)
                ors.append((w, alt))
            hits = self._match(" AND ".join("(" + " OR ".join(f'"{t}"' for t in sorted(a)[:60]) + ")" for _, a in ors), 8000)
        out = {}
        for h in hits:
            for t in h["titles"]:
                tw = t.split()
                if len(tw) <= len(words) + 1 and all(any(x in a for x in tw) for _, a in ors):
                    out.setdefault(t, []).append(h)
                    break
        return out


class Index:
    """הסורק ברקע."""

    def __init__(self, core, Z):
        self.core, self.Z, self.log = core, Z, core.log
        path = core.ns["DATA_DIR"] / "search_index.db"
        try:
            self.db = Store(path)
        except sqlite3.DatabaseError as ex:
            if type(ex) is not sqlite3.DatabaseError:       # נעול / אין תמיכה — לא פגום
                raise
            self.log.warning("search_index: הקובץ פגום (%s), בונה מחדש", ex)
            os.replace(path, str(path) + ".bad")
            for e in ("-wal", "-shm"):
                if os.path.exists(str(path) + e):
                    os.remove(str(path) + e)
            self.db = Store(path)
        self.st = self.db.states()
        self.paused = self.db.meta("paused") == "1"
        self.fg = 0                                         # חיפושים שרצים עכשיו
        self.busy, self.turns, self.err = set(), {}, {}     # קבוצה → …
        self.cool, self.gap = {}, {}                        # חשבון → עד מתי (FloodWait / הפסקה רגילה)
        self.last, self.fresh, self.low = 0.0, 0.0, False
        self.tasks, self.main = {}, None
        self.cnt, self.cnt_t = (0, 0), 0.0

    def start(self):
        self.main = asyncio.create_task(self._run())

    async def close(self):
        ts = [t for t in [self.main, *self.tasks.values()] if t]
        for t in ts:
            t.cancel()
        await asyncio.gather(*ts, return_exceptions=True)
        await asyncio.to_thread(self.db.close)

    async def pause(self, on):
        self.paused = on
        await asyncio.to_thread(self.db.meta, "paused", "1" if on else "0")

    # · מצב
    def finished(self, cid):
        s = self.st.get(cid)
        return bool(s) and all(o < 0 for o in s["off"])

    def dead(self, cid):
        return self.err.get(cid, (0, 0))[0] >= 3            # אין גישה — לא מעכב את "הושלם"

    def progress(self):
        """(כמה קבוצות מוכנות, מתוך כמה)."""
        c = [k for k in self.core.chats if not self.dead(k)]
        return sum(self.finished(k) for k in c), len(c)

    @property
    def complete(self):
        a, b = self.progress()
        return b > 0 and a == b

    def percent(self):
        a, b = self.progress()
        return 0 if not b else 100 if a == b else min(99, a * 100 // b)

    async def status(self):
        if time.time() - self.cnt_t > 20:
            self.cnt, self.cnt_t = await asyncio.to_thread(self.db.count), time.time()
        a, b = self.progress()
        out = [f"📚 רשימת הקבצים: {self.cnt[0]:,} קבצים ({self.cnt[1] / 1e6:.0f}MB)"]
        if not b:
            out.append("מחכה לרשימת הקבוצות של החשבונות")
        elif a < b:
            out.append(f"בבנייה: {self.percent()}% ({a} מתוך {b} קבוצות)")
        else:
            out.append(f"מלאה: {b} קבוצות. עדכון אחרון: {self.Z.ago(self.fresh)}")
        if self.paused:
            out.append("⏸ מושהית")
        if self.low:
            out.append("⚠️ נעצרה: כמעט אין מקום בדיסק")
        w = [v - time.time() for v in self.cool.values() if v > time.time()]
        if w:
            out.append(f"טלגרם ביקש מ-{len(w)} חשבונות להמתין, עד {int(max(w) // 60) + 1} דק׳")
        return "\n".join(out)

    # · סריקה
    async def _run(self):
        core = self.core
        while len(core.accounts()) < core.expected() and time.time() - core.t0 < self.Z.READY_MAX or not core.accounts():
            await asyncio.sleep(3)
        while True:
            try:
                await core.load_chats(force=core.chats_t > 0)
                self.fresh = time.time()
                self.low = shutil.disk_usage(self.db.path).free < MIN_FREE
            except Exception as ex:
                self.log.warning("search_index: %s: %s", type(ex).__name__, ex)
            end = time.time() + REFRESH
            while time.time() < end:
                for b in core.accounts():
                    t = self.tasks.get(b["name"])
                    if t is None or t.done():
                        self.tasks[b["name"]] = asyncio.create_task(self._worker(b["name"]))
                await asyncio.sleep(5)

    def _todo(self, name, now):
        """הקבוצה הבאה לחשבון הזה, או None."""
        best = None
        uid = self.core.uid_of(name)
        for cid, c in self.core.chats.items():
            if name not in c["accts"] or cid in self.busy or self.err.get(cid, (0, 0))[1] > now:
                continue
            s = self.st.get(cid)
            if s and c["basic"] and s["acct"] != uid and self.core.name_of(s["acct"]):
                continue                                    # בקבוצה קטנה מספרי ההודעות שונים בכל חשבון
            fin = self.finished(cid)
            if fin and c.get("top", 0) <= s["top"]:
                continue
            k = (not fin, c["prot"], c["basic"], self.turns.get(cid, 0), len(c["accts"]))
            if best is None or k < best[0]:
                best = (k, cid)
        return best and best[1]

    async def _worker(self, name):
        while True:
            now = time.time()
            b = next((x for x in self.core.accounts() if x["name"] == name), None)
            if b is None:
                return
            cid = None if self.paused or self.low or self.cool.get(name, 0) > now else self._todo(name, now)
            if cid is None:
                await asyncio.sleep(3)
                continue
            await self.crawl(b, cid, TURN)

    async def crawl(self, b, cid, pages, fg=False):
        """מתקדם בקבוצה אחת. מחזיר אם הצליח."""
        if cid in self.busy:
            return False
        self.busy.add(cid)
        name = b["name"]
        try:
            await self._crawl(b, cid, pages, fg)
            self.err.pop(cid, None)
            return True
        except self.core.FloodWait as ex:
            v = int(getattr(ex, "value", 60) or 60) + 2
            self.cool[name] = time.time() + v
            self.log.info("search_index: %s — טלגרם ביקש להמתין %ds", name, v)
        except (sqlite3.Error, OSError) as ex:              # דיסק/קובץ/רשת — לא אשמת הקבוצה
            self.log.warning("search_index: %s", ex)
            self.cool[name] = time.time() + 60
        except Exception as ex:
            n = self.err.get(cid, (0, 0))[0] + 1
            self.err[cid] = (n, time.time() + (RETRY if n < 3 else 6 * 3600))
            self.log.info("search_index: קבוצה %s דרך %s: %s", cid, name, ex)
        finally:
            self.busy.discard(cid)
        return False

    async def _crawl(self, b, cid, pages, fg):
        c = self.core.chats.get(cid)
        if not c:
            return
        cl, name = b["client"], b["name"]
        self.turns[cid] = self.turns.get(cid, 0) + 1
        s = self.st.get(cid)
        if s and c["basic"] and s["acct"] != self.core.uid_of(name):
            await asyncio.to_thread(self.db.forget, cid)    # החשבון שסרק כבר לא מחובר
            s = self.st.pop(cid, None) and None
        if s is None:
            top = c.get("top", 0)
            if not top:
                async for m in cl.get_chat_history(cid, limit=1):
                    top = m.id
            s = {"acct": int(await self.core._uid(b) or 0), "top": top, "off": [0, 0], "n": 0}
        if not self.finished(cid) or cid not in self.st:
            for i in (0, 1):                                # וידאו, ואז קבצים (mkv וכו')
                while s["off"][i] >= 0:
                    if pages <= 0:
                        return
                    ms = await self._page(cl, name, cid, i, fg, offset_id=s["off"][i])
                    pages -= 1
                    ids = [m.id for m in ms if not s["off"][i] or m.id < s["off"][i]]
                    new = {**s, "off": list(s["off"])}
                    new["off"][i] = min(ids) if ids and len(ms) >= 100 else -1   # הספרייה מחזירה פחות מ-100 רק בסוף
                    new["n"] = s["n"] + await self._save(cid, name, c, ms, new)
                    s = self.st[cid] = new
            return
        goal, off, top = c.get("top", 0), 0, s["top"]
        for i in (0, 1):                                    # רק מה שחדש
            off = 0
            while True:
                ms = await self._page(cl, name, cid, i, fg, offset_id=off, min_id=top)
                ids = [m.id for m in ms if m.id > top and (not off or m.id < off)]
                s = {**s, "n": s["n"] + await self._save(cid, name, c, ms, None)}
                if not ids or len(ms) < 100:
                    break
                off = min(ids)
        s["top"] = max(goal, top)
        await self._save(cid, name, c, [], s)
        self.st[cid] = s

    async def _page(self, cl, name, cid, i, fg, **kw):
        from pyrogram import enums
        while not fg:
            now = time.time()
            at = max(self.last + GAP_ALL, self.gap.get(name, 0))
            if not self.fg and now >= at:
                break
            await asyncio.sleep(0.5 if self.fg else at - now)
        self.last, self.gap[name] = time.time(), time.time() + GAP
        f = (enums.MessagesFilter.VIDEO, enums.MessagesFilter.DOCUMENT)[i]
        out = []

        async def go():
            async for m in cl.search_messages(cid, query="", filter=f, limit=100, **kw):
                out.append(m)
        await asyncio.wait_for(go(), 120)                   # kurigram ממתין בעצמו עד 60 שניות
        self.gap[name] = time.time() + GAP
        return out

    async def _save(self, cid, name, c, ms, state):
        def work():
            hits = self.hits(ms, cid, c)
            self.db.put(hits, (cid, state) if state else None)
            return len(hits)
        return await asyncio.to_thread(work)

    def hits(self, ms, cid, c):
        out = []
        for m in ms:
            h = self.Z.make_hit(self.core.parser, m, cid, None, c["title"])
            if h:
                h["prot"] = bool(getattr(m, "has_protected_content", False))
                out.append(h)
        return out

    # · חיפוש
    async def search(self, names, chats):
        """קבצים מהרשימה, רק מקבוצות שמותר (chats), עם החשבון הנכון. מחזיר {(chat,msg): hit}."""
        norm = self.Z.norm
        home = {k for k, c in chats.items() if any(f" {t} " in f" {norm(c['title'])} " for t in names)}
        got = await asyncio.to_thread(self.db.find, names, home)
        return {k: h for k, h in got.items() if self.adopt(h, chats, k[0] in home)}

    def adopt(self, h, chats, home=False):
        c = chats.get(h["chat"])
        if c is None:
            return False
        a = None
        if c["basic"]:
            a = self.core.name_of((self.st.get(h["chat"]) or {}).get("acct"))
            if a is None:
                return False
        h.update(acct=a, ct=c["title"], home=home, prot=h["prot"] or c["prot"])
        return True

    async def similar(self, names, chats):
        out = {}
        for n in names[:3]:
            for t, hs in (await asyncio.to_thread(self.db.similar, n)).items():
                hs = [h for h in hs if self.adopt(h, chats)]
                if hs:
                    out[t] = hs
        return out
