# -*- coding: utf-8 -*-
"""הצד של הפאנל בייבוא הנפרד (zvimport). [import2]
כאן רק כותבים בקשה לקובץ ומפעילים שירות נפרד. שום סריקה, זיהוי או העתקה לא רצים בתהליך של האתר."""
import asyncio, json, os, subprocess, sys
from pathlib import Path

UNIT = "zovex-import"
TOOL = os.environ.get("ZV_TOOL", "/opt/zovex-import/zv_import.py")
LIMITS = ["-p", "Nice=15", "-p", "IOSchedulingClass=idle", "-p", "CPUWeight=20", "-p", "MemoryMax=1500M", "-p", "KillSignal=SIGINT", "-p", "TimeoutStopSec=300"]


def install(g):
    api, Request, Body, err = g["api"], g["Request"], g["BaseModel"], g["HTTPException"]
    home, lock = Path(g["DATA_DIR"]).resolve() / "import2", asyncio.Lock()

    class Q(Body):
        password: str
        act: str = "status"
        source: str = ""
        kinds: str = "all"
        limit: int = 0
        off: list = []

    def read(name, default):
        try: return json.loads((home / name).read_text(encoding="utf-8"))
        except (OSError, ValueError): return default

    def unit(): return subprocess.run(["systemctl", "show", "-p", "ActiveState", "--value", UNIT], capture_output=True, text=True, timeout=10).stdout.strip()

    def active(): return unit() in ("active", "activating", "deactivating", "reloading")

    def state():
        plan, u = home / "plan_ui.json", unit()
        return {"on": u in ("active", "activating", "deactivating", "reloading"), "stopping": u == "deactivating", "st": read("status.json", {}), "plan": plan.stat().st_mtime if plan.exists() else 0, "sources": [s["title"] for s in read("sources.json", [])]}

    def write(req, name="request.json"):
        home.mkdir(mode=0o700, parents=True, exist_ok=True); t = home / (name + ".new")
        with open(os.open(t, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as h: json.dump(req, h, ensure_ascii=False)
        os.replace(t, home / name)

    def launch(flag):
        if not os.path.exists(TOOL): raise err(503, "כלי הייבוא לא מותקן בשרת")
        subprocess.run(["systemctl", "reset-failed", UNIT], capture_output=True, timeout=10)
        r = subprocess.run(["systemd-run", f"--unit={UNIT}", "--collect", *LIMITS, sys.executable, "-W", "ignore", TOOL, flag], capture_output=True, text=True, timeout=20)
        if r.returncode: raise err(500, "ההפעלה נכשלה: " + r.stderr.strip()[:160])

    def do(q):
        if q.act == "stop": subprocess.run(["systemctl", "stop", "--no-block", UNIT], timeout=10); return state()
        flag = {"scan": "--scan", "go": "--go", "resume": "--run", "undo": "--undo-now"}.get(q.act)
        if not flag: raise err(400, "פעולה לא מוכרת")
        if active(): raise err(409, "הייבוא כבר עובד. קודם לעצור אותו")
        if q.act == "scan":
            src = q.source.strip()[:200]; m = src.removeprefix("#")
            if src.startswith("#") and m.isdigit():         # בחירה מהרשימה של מאגרים קודמים
                s = read("sources.json", []); src = str(s[int(m)]["src"]) if int(m) < len(s) else ""
            if not src: raise err(400, "חסר מאגר")
            write({"source": src, "kinds": q.kinds})
        if q.act == "go": write({"limit": max(0, q.limit), "off": [str(x)[:40] for x in q.off[:20000]]})
        old = read("status.json", {})                       # שהפאנל לא יראה את המצב הקודם עד שהשירות מתחיל
        write({**old, "phase": {"scan": "scan", "undo": "undo"}.get(q.act, "run"), "state": "עובד", "msg": "מתחיל…", "wait": "", **({"total": 0, "copied": 0, "saved": 0, "gone": 0} if q.act == "go" else {})}, "status.json")
        try: launch(flag)
        except BaseException: write(old, "status.json"); raise
        return state()

    async def act(q, request):
        g["check_panel_password"](request, q.password)
        if q.act == "status": return await asyncio.to_thread(state)
        if q.act == "plan":
            p = home / "plan_ui.json"
            if not p.exists(): raise err(404, "אין בדיקה שמורה")
            return g["Response"](await asyncio.to_thread(p.read_bytes), media_type="application/json", headers={"Cache-Control": "no-store"})
        async with lock: return await asyncio.to_thread(do, q)
    act.__annotations__.update(q=Q, request=Request)
    api.add_api_route("/import/v2", act, methods=["POST"], include_in_schema=False)
