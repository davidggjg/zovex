#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_channel_mirror — גיבוי ערוץ התוכן לערוץ גיבוי, בכמה חשבונות, ואז מעקב חי.

## מה זה עושה
  · עובר על ערוץ המקור מההודעה הראשונה ועד האחרונה ומעביר הכל לערוץ הגיבוי
    (בלי "הועבר מ-", כמו העתקה). כל קריאה מעבירה עד 100 הודעות בבת אחת —
    טלגרם מעתיק את הקבצים אצלו, בלי הורדה ובלי העלאה.
  · כמה חשבונות-משתמש (user_*) מה-pool עובדים במקביל, כל אחד על נתח אחר.
  · קצב: כל חשבון מוגבל ל-N קריאות בדקה. קיבל FloodWait → מחכה בדיוק את הזמן
    שטלגרם ביקש, מאט את עצמו פי 1.5, והנתח חוזר לתור לחשבון אחר.
  · בסיום — מצב חי: כל 30 שניות בודק אם נכנסו הודעות חדשות ומעביר גם אותן.
  · טבלת מיפוי (הודעה במקור → הודעה בגיבוי) נשמרת בדיסק. היא מונעת כפילויות
    אחרי עצירה/הפעלה מחדש, ותשמש להחלפה לערוץ הגיבוי אם המקור ייחסם.
  · ממשיך מאיפה שעצר גם אחרי restart של השרת.

נקודות API (סיסמת אדמין): /mirror/start · /mirror/stop · /mirror/status
פאנל: כרטיס חדש בטאב "ייבוא ממאגר" (fix_channel_mirror_panel.py).

    MAIN_PY=... python3 fix_channel_mirror.py [--check|--revert]
"""
import os, shutil, sys

PATH = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
MARKER = "[mirror]"
ANCHOR = "# ── ניהול ערוצי אחסון (ריבוי ערוצים + גלישה)"

BLOCK = r'''# ── [mirror] גיבוי ערוץ שלם לערוץ גיבוי, בכמה חשבונות, ואז מעקב חי ───────────
MIRROR_STATE_FILE = DATA_DIR / "mirror_state.json"
MIRROR_MAP_FILE = DATA_DIR / "mirror_map.json"        # {"<מקור>": <גיבוי>}
MIRROR_CHUNK = 100                                   # המקסימום של טלגרם לקריאה
MIRROR_LIVE_EVERY = 30.0
_mirror = {"running": False, "phase": "idle", "src": "", "dst": "",
           "per_min": 4, "max_accounts": 0, "live": True,
           "watermark": 1, "top_id": 0, "copied": 0, "skipped": 0,
           "errors": 0, "flood": 0, "rate": 0.0, "eta_sec": -1,
           "msg": "מוכן", "started": 0, "last_ok": 0, "workers": {}}
_mirror_map = {}
_mirror_task = None
_mirror_dirty = {"map": False, "t": 0.0}
_MIRROR_KEEP = ("src", "dst", "per_min", "max_accounts", "live", "watermark",
                "top_id", "copied", "skipped", "errors", "flood", "running")


def _mirror_load():
    global _mirror_map
    try:
        st = json.loads(MIRROR_STATE_FILE.read_text())
        for k in _MIRROR_KEEP:
            if k in st:
                _mirror[k] = st[k]
    except Exception:
        pass
    try:
        _mirror_map = {int(k): int(v) for k, v in
                       json.loads(MIRROR_MAP_FILE.read_text()).items()}
    except Exception:
        _mirror_map = {}


def _mirror_save(force: bool = False):
    now = time.time()
    if not force and now - _mirror_dirty["t"] < 10:
        return
    _mirror_dirty["t"] = now
    try:
        tmp = MIRROR_STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({k: _mirror[k] for k in _MIRROR_KEEP}))
        tmp.replace(MIRROR_STATE_FILE)
        if _mirror_dirty["map"] or force:
            tmp = MIRROR_MAP_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps({str(k): v for k, v in _mirror_map.items()}))
            tmp.replace(MIRROR_MAP_FILE)
            _mirror_dirty["map"] = False
    except Exception as e:
        log.warning("mirror: שמירה נכשלה: %s", e)


_mirror_load()


def _mirror_peer(s):
    s = str(s or "").strip()
    if not s:
        return None
    if s.startswith("https://t.me/") or s.startswith("t.me/"):
        s = s.split("t.me/", 1)[1].split("/", 1)[0]
        if not s.startswith("+"):
            s = "@" + s.lstrip("@")
    try:
        return int(s)
    except ValueError:
        return s


async def _mirror_resolve(client, peer):
    """מוודא שהחשבון מכיר את הערוץ. חשבון in_memory שוכח הכל ב-restart."""
    try:
        return (await client.get_chat(peer)).id
    except Exception:
        pass
    try:
        async for _d in client.get_dialogs():
            pass
    except Exception:
        pass
    return (await client.get_chat(peer)).id


async def _mirror_top(client, src) -> int:
    async for m in client.get_chat_history(src, limit=1):
        return int(m.id)
    return 0


async def _mirror_worker(b, src, dst, queue, inflight, done_chunks, fails):
    """חשבון אחד: לוקח נתח של עד 100 מספרי הודעות, מעביר, ממתין לפי הקצב."""
    name = b["name"]
    c = b["client"]
    w = _mirror["workers"][name]
    base_gap = 60.0 / max(1, int(_mirror["per_min"] or 4))
    gap = base_gap
    while _mirror["running"]:
        try:
            start = queue.popleft()
        except IndexError:
            w["state"] = "ממתין"
            await asyncio.sleep(2)
            if _mirror["phase"] == "done" or (
                    _mirror["phase"] == "catchup" and not inflight and not queue):
                if not _mirror["live"]:
                    return
            continue
        inflight.add(start)
        w["state"] = f"מעביר {start}…"
        t0 = time.time()
        try:
            ids = list(range(start, start + MIRROR_CHUNK))
            msgs = await c.get_messages(src, ids)
            want = [m.id for m in msgs
                    if m and not getattr(m, "empty", False)
                    and not getattr(m, "service", None)
                    and m.id not in _mirror_map]
            _top = int(_mirror["top_id"] or 0)
            _mirror["skipped"] += sum(1 for m in msgs
                                      if m and m.id <= _top and (getattr(m, "empty", False)
                                      or getattr(m, "service", None)))
            if want:
                rids = [c.rnd_id() for _ in want]
                by_rid = dict(zip(rids, want))
                r = await c.invoke(functions.messages.ForwardMessages(
                    to_peer=await c.resolve_peer(dst),
                    from_peer=await c.resolve_peer(src),
                    id=want, random_id=rids, drop_author=True, silent=True))
                got = 0
                for u in getattr(r, "updates", []) or []:
                    if isinstance(u, raw_types.UpdateMessageID) and u.random_id in by_rid:
                        _mirror_map[by_rid[u.random_id]] = u.id
                        got += 1
                _mirror["copied"] += got
                w["copied"] += got
                _mirror_dirty["map"] = True
            done_chunks.add(start)
            w["state"] = "עובד"
            _mirror["last_ok"] = int(time.time())
            gap = max(base_gap, gap * 0.95)
        except FloodWait as e:
            wait = int(getattr(e, "value", 30) or 30) + 2
            _mirror["flood"] += 1
            w["flood"] += 1
            gap = min(gap * 1.5, 120.0)
            queue.appendleft(start)                 # חשבון אחר ייקח את הנתח
            w["state"] = f"טלגרם ביקש להמתין {wait} שנ׳"
            inflight.discard(start)
            await asyncio.sleep(wait)
            continue
        except Exception as e:
            txt = f"{type(e).__name__}: {e}"
            if "FORWARDS_RESTRICTED" in txt or "NOFORWARDS" in txt:
                _mirror.update(running=False, msg="❌ ערוץ המקור מוגן מהעברה — אי אפשר לגבות אותו כך")
                queue.appendleft(start)
                inflight.discard(start)
                return
            if any(x in txt for x in ("WRITE_FORBIDDEN", "ADMIN_REQUIRED",
                                       "CHANNEL_PRIVATE", "USER_BANNED", "PEER_FLOOD",
                                       "AUTH_KEY", "USER_DEACTIVATED")):
                w["state"] = f"⛔ הוצא: {txt[:80]}"
                queue.appendleft(start)
                inflight.discard(start)
                log.warning("mirror: %s הוצא מהעבודה — %s", name, txt)
                return
            _mirror["errors"] += 1
            fails[start] = fails.get(start, 0) + 1
            w["state"] = f"שגיאה: {txt[:80]}"
            log.warning("mirror: %s נתח %s — %s", name, start, txt)
            if fails[start] < 3:
                queue.append(start)
            else:
                done_chunks.add(start)              # מוותרים על הנתח הזה
        finally:
            inflight.discard(start)
        w["gap"] = round(gap, 1)
        await asyncio.sleep(max(0.0, gap - (time.time() - t0)))


async def _mirror_run():
    from collections import deque
    src, dst = _mirror_peer(_mirror["src"]), _mirror_peer(_mirror["dst"])
    accounts = [b for b in _stream_bots if b.get("kind") == "user"]
    if int(_mirror["max_accounts"] or 0) > 0:
        accounts = accounts[:int(_mirror["max_accounts"])]
    if not accounts:
        _mirror.update(running=False, msg="אין חשבונות-משתמש ב-pool")
        return
    _mirror.update(phase="prepare", msg="מכין את החשבונות…", workers={})
    ready = []
    for b in accounts:
        w = {"who": b.get("who", ""), "state": "מתכונן", "copied": 0,
             "flood": 0, "gap": 0}
        _mirror["workers"][b["name"]] = w
        try:
            s_id = await _mirror_resolve(b["client"], src)
            d_id = await _mirror_resolve(b["client"], dst)
            ready.append((b, s_id, d_id))
            w["state"] = "מוכן"
        except Exception as e:
            w["state"] = f"⛔ לא רואה את הערוצים ({type(e).__name__})"
        if not _mirror["running"]:
            return
    if not ready:
        _mirror.update(running=False, phase="idle",
                       msg="אף חשבון לא רואה את שני הערוצים — צריך לצרף אותם לשניהם (ולגיבוי כמנהלים)")
        return
    s_id, d_id = ready[0][1], ready[0][2]
    top = await _mirror_top(ready[0][0]["client"], s_id)
    _mirror["top_id"] = top
    queue, inflight, done_chunks, fails = deque(), set(), set(), {}
    wm = max(1, int(_mirror["watermark"] or 1))
    # נתח אחד אחורה: ייתכן שהיה חלקי (הערוץ גדל מאז). המיפוי מונע כפילויות.
    wm = max(1, wm - MIRROR_CHUNK)
    nxt = wm
    while nxt <= top:
        queue.append(nxt)
        nxt += MIRROR_CHUNK
    _mirror.update(phase="catchup", msg=f"מגבה עם {len(ready)} חשבונות",
                   started=_mirror["started"] or int(time.time()))
    tasks = [asyncio.create_task(_mirror_worker(b, s, d, queue, inflight, done_chunks, fails))
             for b, s, d in ready]
    hist = [(time.time(), _mirror["copied"])]
    last_live = 0.0
    try:
        while _mirror["running"]:
            await asyncio.sleep(3)
            # קו המים: הנתח הראשון שעוד לא הסתיים. ממנו ממשיכים אחרי עצירה.
            while wm in done_chunks:
                done_chunks.discard(wm)
                wm += MIRROR_CHUNK
            _mirror["watermark"] = wm
            now = time.time()
            hist.append((now, _mirror["copied"]))
            hist = [h for h in hist if now - h[0] <= 300] or hist[-1:]
            dt = hist[-1][0] - hist[0][0]
            rate = (hist[-1][1] - hist[0][1]) / dt if dt > 20 else 0.0
            _mirror["rate"] = round(rate * 60, 1)            # הודעות בדקה
            left = max(0, _mirror["top_id"] - wm + 1)
            _mirror["eta_sec"] = int(left / rate) if rate > 0 and left else (0 if not left else -1)
            if not queue and not inflight and _mirror["phase"] == "catchup":
                _mirror["phase"] = "live" if _mirror["live"] else "done"
                _mirror["msg"] = ("✅ הגיבוי הושלם · מעקב חי פעיל" if _mirror["live"]
                                  else "✅ הגיבוי הושלם")
                if not _mirror["live"]:
                    _mirror["running"] = False
                    break
            if not any(not t.done() for t in tasks):
                _mirror.update(running=False, msg="כל החשבונות נעצרו — ראה סטטוס לכל חשבון")
                break
            if _mirror["phase"] == "live" and now - last_live >= MIRROR_LIVE_EVERY:
                last_live = now
                try:
                    old = int(_mirror["top_id"] or 0)
                    top2 = await _mirror_top(ready[0][0]["client"], s_id)
                    if top2 > old:
                        # מהנתח שהכיל את הסוף הקודם (אולי היה חלקי) ועד הסוף החדש
                        n = ((max(old, 1) - 1) // MIRROR_CHUNK) * MIRROR_CHUNK + 1
                        while n <= top2:
                            if n not in queue and n not in inflight:
                                queue.append(n)
                            n += MIRROR_CHUNK
                        _mirror["top_id"] = top2
                except Exception as e:
                    log.warning("mirror: בדיקה חיה נכשלה: %s", e)
            for x in [x for x in done_chunks if x < wm]:
                done_chunks.discard(x)
            _mirror_save()
    finally:
        for t in tasks:
            t.cancel()
        _mirror_save(force=True)


async def _mirror_launch():
    global _mirror_task
    _mirror["running"] = True
    _mirror_save(force=True)

    async def _go():
        try:
            await _mirror_run()
        except Exception as e:
            log.exception("mirror נפל")
            _mirror.update(running=False, msg=f"❌ נפל: {type(e).__name__}: {e}")
            _mirror_save(force=True)
    _mirror_task = asyncio.create_task(_go())


class MirrorStartReq(BaseModel):
    password: str
    src: str = ""
    dst: str
    per_min: int = 4
    max_accounts: int = 0
    live: bool = True
    from_start: bool = False


@api.post("/mirror/start")
async def mirror_start(req: MirrorStartReq, request: Request):
    check_panel_password(request, req.password)
    if _mirror_task is not None and not _mirror_task.done():
        raise HTTPException(status_code=400, detail="הגיבוי כבר רץ")
    src = (req.src or "").strip() or str(STREAM_CHANNEL_ID or "")
    dst = (req.dst or "").strip()
    if not src or not dst:
        raise HTTPException(status_code=400, detail="חסר ערוץ מקור או ערוץ גיבוי")
    if src == dst:
        raise HTTPException(status_code=400, detail="המקור והגיבוי הם אותו ערוץ")
    if req.from_start or src != str(_mirror["src"]) or dst != str(_mirror["dst"]):
        _mirror_map.clear()
        _mirror.update(watermark=1, top_id=0, copied=0, skipped=0, errors=0,
                       flood=0, started=0)
        _mirror_dirty["map"] = True
    _mirror.update(src=src, dst=dst, per_min=max(1, min(30, int(req.per_min or 4))),
                   max_accounts=max(0, int(req.max_accounts or 0)), live=bool(req.live),
                   msg="מתחיל…", phase="prepare")
    await _mirror_launch()
    return {"ok": True}


@api.post("/mirror/stop")
async def mirror_stop(req: PoolPwReq, request: Request):
    check_panel_password(request, req.password)
    _mirror.update(running=False, phase="idle", msg="נעצר ידנית — אפשר להמשיך מאותה נקודה")
    if _mirror_task is not None and not _mirror_task.done():
        _mirror_task.cancel()
    _mirror_save(force=True)
    return {"ok": True}


@api.post("/mirror/status")
async def mirror_status(req: PoolPwReq, request: Request):
    check_panel_password(request, req.password)
    d = dict(_mirror)
    d["mapped"] = len(_mirror_map)
    d["accounts_available"] = sum(1 for b in _stream_bots if b.get("kind") == "user")
    top = int(d.get("top_id") or 0)
    d["percent"] = round(100.0 * min(1.0, (int(d["watermark"]) - 1) / top), 1) if top else 0.0
    d["active"] = _mirror_task is not None and not _mirror_task.done()
    return d


@api.on_event("startup")
async def _mirror_autoresume():
    """אחרי restart: אם הגיבוי רץ — ממשיכים מאותה נקודה, כשהחשבונות עלו."""
    if not _mirror.get("running") or not _mirror.get("dst"):
        return

    async def _wait():
        for _ in range(180):                      # עד 15 דקות לעליית ה-pool
            await asyncio.sleep(5)
            if any(b.get("kind") == "user" for b in _stream_bots):
                await asyncio.sleep(30)           # שיעלו גם השאר
                log.info("mirror: ממשיך גיבוי אחרי הפעלה מחדש")
                await _mirror_launch()
                return
    asyncio.create_task(_wait())


'''


def apply(src):
    if MARKER in src:
        print("✓ כבר מותקן")
        return src
    assert src.count(ANCHOR) == 1, "נקודת העיגון לא נמצאה (ניהול ערוצי אחסון)"
    for need in ("class PoolPwReq", "def check_panel_password", "_stream_bots",
                 "from pyrogram.raw import functions, types as raw_types",
                 "from pyrogram.errors import FloodWait"):
        assert need in src, f"חסר ב-main.py: {need}"
    i = src.index(ANCHOR)
    out = src[:i] + BLOCK + src[i:]
    compile(out, "main.py", "exec")
    return out


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()
    bak = PATH + ".bak_mirror"
    if arg == "--revert":
        if MARKER not in src:
            print("אין מה לשחזר"); return 0
        i = src.index("# ── [mirror]")
        j = src.index(ANCHOR, i)
        open(PATH, "w", encoding="utf-8").write(src[:i] + src[j:])
        print("✓ הוסר"); return 0
    out = apply(src)
    if arg == "--check":
        print("✓ בדיקה עברה — לא נכתב כלום"); return 0
    if MARKER in src:
        return 0
    shutil.copy2(PATH, bak)
    open(PATH, "w", encoding="utf-8").write(out)
    print("✓ הוחל. גיבוי:", bak); return 0


if __name__ == "__main__":
    sys.exit(main())
