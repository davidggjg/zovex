# -*- coding: utf-8 -*-
"""
zv_calm — מוריד מהשרת עבודה מיותרת, ותופס את שורת הקוד אם הוא קופא. נטען מסוף main.py (fix_calm.py).

נמדד ב-1.1.2027: 32,000 סגירות של חיבורי מדיה בשעתיים. רובם חיבורים בטלים: טלגרם סוגרת אחרי ~4 שניות,
הספרייה פותחת מיד מחדש, וחוזר חלילה. ועוד ~19% מזמן המעבד הלך על קריאה וכתיבה של קובצי הצפייה.

  1. חיבור מדיה שנסגר כשאף אחד לא משתמש בו נשאר סגור, ונפתח ברגע שמישהו צריך אותו.
     חיבור שבאמצע הורדה מתחבר מחדש מיד, בדיוק כמו קודם. חיבורים רגילים של הבוטים לא משתנים.
  2. מיקום צפייה / היסטוריה / מועדפים נשמרים בזיכרון ונכתבים לדיסק ברקע, פעם ב-2 שניות.
  3. אם השרת קופא מעל 8 שניות, המקום בקוד נרשם ב-DATA_DIR/freezes.txt.

כיבוי: ZV_CALM=0 (הכול), או ZV_CALM_LAZY / ZV_CALM_JSON / ZV_CALM_WATCH = 0.
"""
import asyncio
import atexit
import json
import os
import sys
import threading
import time
import traceback

WRITE_EVERY = 2.0
FREEZE = float(os.environ.get("ZV_CALM_FREEZE", "8"))
STATS = {"idle_closed": 0, "woken": 0, "restarts": 0, "writes": 0, "saves": 0, "freezes": 0}
_loop = None


def _on(name):
    return os.environ.get("ZV_CALM", "1") != "0" and os.environ.get(name, "1") != "0"


# ── 1. חיבורי מדיה נפתחים רק כשצריך ──
def lazy_media():
    from pyrogram.session import session as mod
    S = mod.Session
    if getattr(S, "_zv_calm", False):
        return True
    ST = mod.SessionState
    for need in ("_stop", "restart", "invoke", "start"):
        if not hasattr(S, need):
            return False
    restart0, invoke0 = S.restart, S.invoke

    async def restart(self):
        STATS["restarts"] += 1
        if self.is_media and not getattr(self, "_zv_busy", 0):
            async with self.restart_lock:
                if not getattr(self, "_zv_busy", 0):
                    if self.stored_msg_ids:
                        self.recent_msg_ids = self.stored_msg_ids[:30]
                    await self._stop()
                    STATS["idle_closed"] += 1
                    return                  # מי שהגיע בזמן הסגירה מחכה לנעילה ופותח בעצמו
        return await restart0(self)

    async def invoke(self, query, *a, **kw):
        global _loop
        if _loop is None:
            _loop = asyncio.get_running_loop()
        if not self.is_media:
            return await invoke0(self, query, *a, **kw)
        # רענון תקופתי לא סיבה לפתוח חיבור בטל: בפתיחה מחדש זה מתעדכן לבד
        if type(query).__name__ == "GetFutureSalts" and self._state is ST.STOPPED:
            raise TimeoutError("idle media session")
        self._zv_busy = getattr(self, "_zv_busy", 0) + 1
        try:
            if not self.is_started.is_set() and not self._must_stay_stopped:
                async with self.restart_lock:
                    if self._state is ST.STOPPED and not self._must_stay_stopped:
                        STATS["woken"] += 1
                        await self.start()
                        if self._must_stay_stopped:     # נעצר בזמן שנפתח — כמו בספרייה
                            await self._stop()
            return await invoke0(self, query, *a, **kw)
        finally:
            self._zv_busy -= 1

    S.restart, S.invoke, S._zv_calm = restart, invoke, True
    return True


# ── 2. קובצי צפייה בזיכרון ──
class Files:
    def __init__(self, g):
        self.load0, self.save0, self.write, self.log = g["load_json"], g["save_json"], g["_atomic_write_text"], g["log"]
        self.backup = g.get("backup_to_dataset") if g.get("_hf_api") else None
        self.paths = {str(g[k]) for k in ("PROGRESS_FILE", "HISTORY_FILE", "FAVORITES_FILE") if k in g}
        self.c, self.task, self.lock = {}, None, threading.Lock()
        # uvicorn מסיים בסיגנל ולא מגיע ל-atexit, ולכן גם בסגירת השרת עצמו
        g["api"].router.on_shutdown.append(self.flush_now)
        atexit.register(self.flush_now)

    @staticmethod
    def key(p):
        try:
            s = os.stat(p)
            return s.st_mtime_ns, s.st_size
        except OSError:
            return None

    def load(self, path):
        p = str(path)
        if p not in self.paths:
            return self.load0(path)
        e, k = self.c.get(p), self.key(p)
        if e and (e["dirty"] or e["key"] == k):
            return e["data"]
        d = self.load0(path)
        if k and isinstance(d, dict) and (d or k[1] < 5):      # קובץ שלא נקרא כמו שצריך לא נשמר בזיכרון
            self.c[p] = {"data": d, "key": k, "dirty": False, "name": None, "path": path}
        return d

    def save(self, path, data, backup_name=None):
        p = str(path)
        if p not in self.paths:
            return self.save0(path, data, backup_name)
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            self.c.pop(p, None)
            return self.save0(path, data, None)
        STATS["saves"] += 1
        self.c[p] = {"data": data, "key": None, "dirty": True, "name": backup_name, "path": path}
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(self._flush())

    async def _flush(self):
        while any(e["dirty"] for e in self.c.values()):
            await asyncio.sleep(WRITE_EVERY)
            for p, e in list(self.c.items()):
                if not e["dirty"]:
                    continue
                text = json.dumps(e["data"], ensure_ascii=False)
                try:
                    # נשאר "ממתין" עד סוף הכתיבה, כדי שקריאה באמצע לא תחזור לקובץ הישן
                    e["key"] = await asyncio.to_thread(self._put, e["path"], text)
                    e["dirty"] = False      # שמירה שהגיעה בינתיים היא רשומה חדשה, וממתינה בעצמה
                    STATS["writes"] += 1
                    if self.backup and e["name"]:
                        asyncio.create_task(asyncio.to_thread(self.backup, e["name"], e["path"]))
                except Exception as ex:
                    self.log.warning("zv_calm: כתיבת %s נכשלה: %s", os.path.basename(p), ex)

    def _put(self, path, text):
        with self.lock:
            self.write(path, text)
            return self.key(str(path))

    def flush_now(self):
        for p, e in list(self.c.items()):
            if e["dirty"]:
                try:
                    self._put(e["path"], json.dumps(e["data"], ensure_ascii=False))
                    e["dirty"] = False
                except Exception:
                    pass


# ── 3. תופס קפיאות ──
def _stacks(main_id):
    fr, out = sys._current_frames(), []
    for t in sorted(threading.enumerate(), key=lambda t: t.ident != main_id):
        f = fr.get(t.ident)
        if f is None or t is threading.current_thread():
            continue
        st = traceback.extract_stack(f)
        if t.ident != main_id and os.path.basename(st[-1].filename) in ("threading.py", "thread.py", "queue.py", "selectors.py"):
            continue
        out.append(("● לולאה ראשית" if t.ident == main_id else "○ " + t.name) + "\n" + "\n".join(
            f"   {os.path.basename(s.filename)}:{s.lineno} {s.name} · {(s.line or '')[:90]}" for s in st[-14:]))
    return "\n".join(out)


def watch(path, log):
    beat = [time.monotonic(), None]

    def tick():
        beat[0], beat[1] = time.monotonic(), threading.get_ident()

    def run():
        while True:
            time.sleep(1)
            if _loop is None:
                continue
            if _loop.is_closed():
                return
            sent = time.monotonic()
            _loop.call_soon_threadsafe(tick)
            shots = []
            while beat[0] < sent:
                time.sleep(0.25)
                d = time.monotonic() - sent
                if d >= FREEZE * (len(shots) + 1) and len(shots) < 4 and beat[1]:
                    shots.append(f"אחרי {d:.0f} שניות:\n{_stacks(beat[1])}")
                if _loop.is_closed():
                    return
            if shots:
                STATS["freezes"] += 1
                d = beat[0] - sent
                try:
                    if os.path.exists(path) and os.path.getsize(path) > 300_000:
                        os.replace(path, path + ".old")
                    with open(os.open(path, os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o600), "a", encoding="utf-8") as f:
                        f.write(f"\n═══ {time.strftime('%d/%m %H:%M:%S')} · קפא {d:.0f} שניות\n" + "\n".join(shots) + "\n")
                except OSError:
                    pass
                log.warning("zv_calm: השרת קפא %.0f שניות, נרשם ב-%s", d, os.path.basename(path))

    threading.Thread(target=run, daemon=True, name="zv_calm").start()


def install(g):
    log, done = g["log"], []
    if _on("ZV_CALM_LAZY") and lazy_media():
        done.append("חיבורים")
    if _on("ZV_CALM_JSON"):
        f = Files(g)
        g["load_json"], g["save_json"] = f.load, f.save
        done.append("קבצים")
    if _on("ZV_CALM_WATCH"):
        watch(str(g["DATA_DIR"] / "freezes.txt"), log)
        done.append("קפיאות")

    @g["api"].get("/debug/calm")
    async def _calm():
        return STATS
    log.info("zv_calm פעיל: %s", ", ".join(done) or "כבוי")
