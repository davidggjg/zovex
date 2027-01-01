"""בדיקות ל-zv_calm עם הספרייה האמיתית וחיבור מדומה.  PYTHONPATH=<kurigram> python3 scripts/test_calm.py"""
import asyncio, json, logging, os, sys, tempfile, threading, time, types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1] / "vps-bot"))
logging.basicConfig(level=logging.ERROR)
import zv_calm
from pyrogram.session import session as mod
from pyrogram import raw
S, ST = mod.Session, mod.SessionState
opened, N = [], [0, 0]
def ok(c, name):
    N[0 if c else 1] += 1; print("✓" if c else "✗ נכשל:", name)

class Conn:
    fail = False
    def __init__(self, **k): self.q = asyncio.Queue(); self.dead = False; opened.append(self)
    async def connect(self):
        await asyncio.sleep(0.01)
        if Conn.fail: raise ConnectionError("x")
    async def recv(self): return await self.q.get()
    async def close(self): self.dead = True; self.q.put_nowait(None)
    def drop(self): self.q.put_nowait(None)          # טלגרם סגרה
class Storage:
    async def api_id(self): return 1
slow = {"t": 0}
async def send(self, data, wait_response=True, timeout=15):
    if self.connection.dead: raise OSError("closed")
    if type(data).__name__ != "GetFile": return types.SimpleNamespace(salts=[])
    r = mod.Result(); k = id(r); self.results[k] = r
    asyncio.get_running_loop().call_later(slow["t"], r.event.set)
    await r.event.wait(); self.results.pop(k, None)
    if r.exception: raise r.exception
    return b"data"
S.send = send; S.RETRY_DELAY = 0.05
cl = types.SimpleNamespace(connection_factory=Conn, proxy=None, protocol_factory=None, storage=Storage(), name="t", server_time=time.time(),
    init_connection_params=None, app_version="", device_model="", system_version="", system_lang_code="", lang_pack="", lang_code="",
    connect_handler=None, disconnect_handler=None)
GF = type("GetFile", (), {"QUALNAME": "functions.upload.GetFile"}); FS = type("GetFutureSalts", (), {"QUALNAME": "functions.GetFutureSalts"})
def new(media=True): return S(cl, 4, "1.1.1.1", 443, b"k" * 256, False, is_media=media)
async def media():
    s = new(); await s.start(); await s.invoke(GF())
    n = len(opened); s.connection.drop(); await asyncio.sleep(0.3)
    ok(len(opened) == n and s.state is ST.STOPPED, "חיבור בטל שנסגר לא נפתח מחדש")
    try: await s.invoke(FS()); r = False
    except TimeoutError: r = True
    ok(r and len(opened) == n, "רענון תקופתי לא מעיר חיבור בטל")
    r = await asyncio.gather(*[s.invoke(GF()) for _ in range(8)])
    ok(r == [b"data"] * 8 and len(opened) == n + 1, "8 בקשות יחד פותחות חיבור אחד, וכולן נענות")
    slow["t"] = 0.4; t = asyncio.create_task(s.invoke(GF())); await asyncio.sleep(0.1); n = len(opened); s.connection.drop()
    ok(await asyncio.wait_for(t, 3) == b"data" and len(opened) == n + 1, "נסגר באמצע הורדה: מתחבר מיד ומסיים")
    slow["t"] = 0; s.connection.drop(); await asyncio.sleep(0)      # בקשה בדיוק בזמן הסגירה
    bad = 0
    for i in range(40):
        s.connection.drop()
        for _ in range(i % 7): await asyncio.sleep(0)
        try: bad += await asyncio.wait_for(s.invoke(GF()), 3) != b"data"
        except Exception as e: bad += 1; print(repr(e))
    ok(not bad, "40 סגירות בדיוק ברגע של בקשה: כולן נענו")
    s.connection.drop(); await asyncio.sleep(0.2); await s.stop(); n = len(opened); S.WAIT_TIMEOUT = 0.2
    try: await s.invoke(GF()); r = False
    except TimeoutError: r = True
    S.WAIT_TIMEOUT = 15; await asyncio.sleep(0.1)
    ok(r and len(opened) == n, "חיבור שהוצא לגמלאות לא קם לתחייה")
    s = new(); await s.start(); s.connection.drop(); await asyncio.sleep(0.2); Conn.fail = True
    t = asyncio.create_task(s.invoke(GF())); await asyncio.sleep(0.2); Conn.fail = False
    ok(await asyncio.wait_for(t, 5) == b"data", "הרשת נפלה בפתיחה וחזרה: הבקשה נענית")
    s2 = new(False); await s2.start(); n = len(opened); s2.connection.drop(); await asyncio.sleep(0.3)
    ok(len(opened) == n + 1 and s2.state is ST.STARTED, "חיבור רגיל של בוט מתחבר מיד, כמו קודם")
    await s2.stop(); await s.stop()
    ok(s._zv_busy == 0, "מונה השימוש חוזר לאפס")
async def files(d):
    sys.path.insert(0, "."); disk = {"n": 0}
    def write(p, t): disk["n"] += 1; Path(str(p) + ".tmp").write_text(t); os.replace(str(p) + ".tmp", p)
    def load0(p): return json.loads(Path(p).read_text()) if Path(p).exists() else {}
    def save0(p, x, b=None): write(p, json.dumps(x))
    g = {"load_json": load0, "save_json": save0, "_atomic_write_text": write, "log": logging.getLogger("t"),
         "PROGRESS_FILE": d / "progress.json", "HISTORY_FILE": d / "history.json",
         "api": types.SimpleNamespace(router=types.SimpleNamespace(on_shutdown=[]))}
    P = g["PROGRESS_FILE"]; P.write_text(json.dumps({"old": {"a": 1}})); zv_calm.WRITE_EVERY = 0.2; f = zv_calm.Files(g)
    for i in range(200):
        x = f.load(P); x.setdefault(f"u{i % 5}", {})[f"m{i}"] = i; f.save(P, x, "progress.json")
        if i % 20 == 0: await asyncio.sleep(0.03)
        assert f.load(P)[f"u{i % 5}"][f"m{i}"] == i
    await asyncio.sleep(0.7); r = json.loads(P.read_text())
    ok(r == f.load(P) and sum(map(len, r.values())) == 201 and disk["n"] < 8, f"200 שמירות: הכול בדיסק, {disk['n']} כתיבות")
    P.write_text(json.dumps({"ext": {"z": 9}})); ok(f.load(P) == {"ext": {"z": 9}}, "שינוי מבחוץ מתגלה")
    other = d / "x.json"; f.save(other, {"q": 1}); ok(json.loads(other.read_text()) == {"q": 1}, "קובץ אחר נשמר כמו קודם, מיד")
    P.write_text("{חתוך"); 
    try: f.load(P)
    except Exception: pass
    ok(str(P) not in f.c or f.c[str(P)]["key"] != f.key(P), "קובץ פגום לא נשמר בזיכרון")
    P.write_text("{}"); x = f.load(P); x["last"] = {"m": 1}; f.save(P, x); f.flush_now()
    ok(json.loads(P.read_text()) == {"last": {"m": 1}}, "כיבוי השרת: מה שממתין נכתב"); await asyncio.sleep(0.3)
def stuck():
    time.sleep(1.6)
async def freeze(d):
    zv_calm.FREEZE = 0.5; zv_calm._loop = asyncio.get_running_loop(); p = str(d / "freezes.txt"); zv_calm.watch(p, logging.getLogger("x"))
    await asyncio.sleep(2.5); ok(not os.path.exists(p), "בלי קפיאה לא נרשם כלום"); stuck(); await asyncio.sleep(1.5)
    t = Path(p).read_text() if os.path.exists(p) else ""
    ok("stuck" in t and "time.sleep(1.6)" in t and "קפא" in t, "קפיאה נרשמת עם השורה המדויקת")
    ok(oct(os.stat(p).st_mode)[-3:] == "600", "הקובץ פרטי")
async def main():
    d = Path(tempfile.mkdtemp()); ok(zv_calm.lazy_media(), "הספרייה נתמכת")
    await media(); await files(d); await freeze(d)
asyncio.run(main()); print(f"\n{N[0]} עברו, {N[1]} נכשלו"); sys.exit(N[1] > 0)
