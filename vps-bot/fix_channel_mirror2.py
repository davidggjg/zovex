#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_channel_mirror2 — גיבוי/ייבוא מהרבה מקורות להרבה יעדים, בכל החשבונות, ואז חי.

שדרוג של fix_channel_mirror (מחליף אותו; ההתקדמות הקיימת נשמרת ועוברת למשימה 1).

  · משימה = מקור → יעד. אפשר הרבה משימות: הערוץ הגדול → גיבוי, ועשרות
    קבוצות/ערוצים → מאגר. כל ההודעות (טקסט, תמונות, וידאו, קבצים), לא רק וידאו.
  · כל חשבונות-המשתמש עובדים יחד. כל חשבון עובד רק על משימות שהוא רואה בהן
    גם את המקור וגם את היעד. קבוצה רגילה (לא סופר-קבוצה) — חשבון אחד בלבד,
    כי שם מספרי ההודעות שונים מחשבון לחשבון.
  · העברה = עד 100 הודעות, בלי "הועבר מ-". קצב לכל חשבון; FloodWait → מחכים
    בדיוק את הזמן שטלגרם ביקש, החשבון מאט את עצמו, והנתח עובר לחשבון אחר.
  · בסיום — מעקב חי: כל דקה בודק בכל מקור אם נכנסו הודעות חדשות.
  · מיפוי מקור→יעד לכל משימה בדיסק: בלי כפילויות, ממשיך אחרי restart.
  · שם משתמש (‎@name‎ / קישור t.me) מתורגם למספר פעם אחת בהוספה, בחשבון אחד —
    חיפוש שמות מוגבל מאוד בטלגרם, ולכן לא חוזרים עליו בכל חשבון.
  · לא מצטרף לקבוצות לבד ולא עוקף ערוץ מוגן מהעברה — משימה כזו מסומנת ונעצרת.

API (סיסמת אדמין): /mirror/add · /mirror/remove · /mirror/start · /mirror/stop · /mirror/status

    MAIN_PY=... python3 fix_channel_mirror2.py [--check|--revert]
"""
import os, shutil, sys

PATH = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
MARKER = "[mirror2.2]"
OLD_HEAD = "# ── [mirror2] "
V1_HEAD = "# ── [mirror] "
ANCHOR = "# ── ניהול ערוצי אחסון (ריבוי ערוצים + גלישה)"

BLOCK = r'''# ── [mirror2] גיבוי/ייבוא: הרבה מקורות → יעדים, בכל החשבונות, ואז מעקב חי ──
# [mirror2.1] רק וידאו (עם התיאור) כברירת מחדל · שמירה גם בכיבוי השרת
# [mirror2.2] וידאו לפי סיומת (mkv/avi…) · סריקה חוזרת חד-פעמית של מה שפוספס
MIRROR_STATE_FILE = DATA_DIR / "mirror_state.json"
MIRROR_CHUNK = 100                                   # המקסימום של טלגרם לקריאה
MIRROR_LIVE_EVERY = 60.0
_mirror = {"running": False, "phase": "idle", "per_min": 3, "max_accounts": 0,
           "live": True, "only_video": True, "copied": 0, "skipped": 0, "errors": 0, "flood": 0,
           "rate": 0.0, "eta_sec": -1, "msg": "מוכן", "started": 0, "last_ok": 0,
           "workers": {}, "pairs": []}
_mirror_maps = {}                                     # pid → {src_id: dst_id}
_mirror_task = None
_mirror_dirty = {"maps": set(), "t": 0.0}
_MIRROR_KEEP = ("per_min", "max_accounts", "live", "only_video", "filter_ver", "copied", "skipped",
                "errors", "flood", "running", "pairs")
_PAIR_KEEP = ("id", "src", "dst", "src_id", "dst_id", "src_title", "dst_title",
              "watermark", "top_id", "copied", "basic")


def _mirror_map_file(pid):
    return DATA_DIR / f"mirror_map_{pid}.json"


def _mirror_load():
    try:
        st = json.loads(MIRROR_STATE_FILE.read_text())
    except Exception:
        st = {}
    for k in _MIRROR_KEEP:
        if k in st:
            _mirror[k] = st[k]
    # מעבר מגרסה 1 (מקור/יעד יחידים) — ההתקדמות לא הולכת לאיבוד
    if "pairs" not in st and st.get("dst"):
        _mirror["pairs"] = [{"id": "p1", "src": str(st.get("src") or ""),
                             "dst": str(st.get("dst")), "src_id": 0, "dst_id": 0,
                             "src_title": "", "dst_title": "",
                             "watermark": int(st.get("watermark") or 1),
                             "top_id": int(st.get("top_id") or 0),
                             "copied": int(st.get("copied") or 0), "basic": False}]
        old = DATA_DIR / "mirror_map.json"
        if old.exists() and not _mirror_map_file("p1").exists():
            try:
                old.replace(_mirror_map_file("p1"))
            except Exception:
                pass
    # [mirror2.2] הסינון הקודם פספס mkv/avi שנשלחו כקובץ — סורקים פעם אחת מההתחלה.
    # המיפוי נשמר, ולכן מה שכבר עבר לא יועבר שוב; רק מה שפוספס.
    if int(_mirror.get("filter_ver") or 0) < 2:
        for p in _mirror["pairs"]:
            p["watermark"] = 1
        _mirror["filter_ver"] = 2
    for p in _mirror["pairs"]:
        p.setdefault("status", "")
        try:
            _mirror_maps[p["id"]] = {int(k): int(v) for k, v in
                                     json.loads(_mirror_map_file(p["id"]).read_text()).items()}
        except Exception:
            _mirror_maps[p["id"]] = {}


def _mirror_save(force: bool = False):
    now = time.time()
    if not force and now - _mirror_dirty["t"] < 10:
        return
    _mirror_dirty["t"] = now
    try:
        st = {k: _mirror[k] for k in _MIRROR_KEEP if k != "pairs"}
        st["pairs"] = [{k: p.get(k) for k in _PAIR_KEEP} for p in _mirror["pairs"]]
        tmp = MIRROR_STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, ensure_ascii=False))
        tmp.replace(MIRROR_STATE_FILE)
        for pid in list(_mirror_dirty["maps"]):
            m = _mirror_maps.get(pid)
            if m is None:
                continue
            f = _mirror_map_file(pid)
            tmp = f.with_suffix(".tmp")
            tmp.write_text(json.dumps({str(k): v for k, v in m.items()}))
            tmp.replace(f)
        _mirror_dirty["maps"].clear()
    except Exception as e:
        log.warning("mirror: שמירה נכשלה: %s", e)


_mirror_load()


def _mirror_peer(s):
    s = str(s or "").strip()
    if not s:
        return None
    if "t.me/" in s:
        s = s.split("t.me/", 1)[1].split("/", 1)[0].split("?", 1)[0]
        if s in ("c", "joinchat") or s.startswith("+"):
            return None                        # קישור הזמנה/פרטי — צריך מספר
        s = "@" + s.lstrip("@")
    try:
        return int(s)
    except ValueError:
        return s if s.startswith("@") else "@" + s


def _mirror_accounts():
    acc = [b for b in _stream_bots if b.get("kind") == "user"]
    n = int(_mirror.get("max_accounts") or 0)
    return acc[:n] if n > 0 else acc


_MIRROR_VEXT = (".mkv", ".mp4", ".m4v", ".avi", ".mov", ".wmv", ".flv", ".webm", ".ts",
                 ".m2ts", ".mts", ".mpg", ".mpeg", ".vob", ".3gp", ".ogv", ".divx", ".xvid",
                 ".rm", ".rmvb", ".asf", ".f4v")


def _mirror_is_video(m) -> bool:
    """וידאו, כולל קובץ וידאו שנשלח כקובץ (mkv/avi/…). התיאור עובר איתו.
    [mirror2.2] טלגרם מסמן הרבה קבצי mkv/avi כ-application/octet-stream או
    application/x-matroska — ולכן גם לפי סיומת השם, לא רק לפי סוג."""
    if getattr(m, "video", None):
        return True
    d = getattr(m, "document", None)
    if not d:
        return False
    mt = str(getattr(d, "mime_type", "") or "").lower()
    if mt.startswith("video/") or "matroska" in mt or mt in ("application/x-msvideo", "application/vnd.rn-realmedia"):
        return True
    return str(getattr(d, "file_name", "") or "").lower().endswith(_MIRROR_VEXT)


async def _mirror_top(client, chat_id) -> int:
    async for m in client.get_chat_history(chat_id, limit=1):
        return int(m.id)
    return 0


async def _mirror_worker(b, access, queue, inflight, done, fails):
    """חשבון אחד: לוקח נתח (משימה, התחלה) שהוא רואה, מעביר, ממתין לפי הקצב."""
    name, c = b["name"], b["client"]
    w = _mirror["workers"][name]
    base_gap = 60.0 / max(1, int(_mirror["per_min"] or 3))
    gap = base_gap
    while _mirror["running"]:
        item = None
        for k, it in enumerate(queue):
            if it[0] in access:
                item = it
                del queue[k]
                break
        if item is None:
            w["state"] = "ממתין"
            await asyncio.sleep(2)
            continue
        pid, start = item
        p = next((x for x in _mirror["pairs"] if x["id"] == pid), None)
        if p is None:
            continue
        src, dst = access[pid]
        mp = _mirror_maps.setdefault(pid, {})
        inflight.add(item)
        w["state"] = f"{(p.get('src_title') or p['src'])[:24]} · {start}…"
        t0 = time.time()
        want = None
        try:
            msgs = await c.get_messages(src, list(range(start, start + MIRROR_CHUNK)))
            top = int(p.get("top_id") or 0)
            _ov = bool(_mirror.get("only_video", True))
            real = [m for m in msgs if m and not getattr(m, "empty", False)
                    and not getattr(m, "service", None)]
            want = [m.id for m in real if m.id not in mp and (not _ov or _mirror_is_video(m))]
            _mirror["skipped"] += sum(1 for m in msgs if m and m.id <= top) - sum(
                1 for m in real if not _ov or _mirror_is_video(m))
            if want:
                rids = [c.rnd_id() for _ in want]
                by_rid = dict(zip(rids, want))
                r = await c.invoke(functions.messages.ForwardMessages(
                    to_peer=await c.resolve_peer(dst), from_peer=await c.resolve_peer(src),
                    id=want, random_id=rids, drop_author=True, silent=True))
                got = 0
                for u in getattr(r, "updates", []) or []:
                    if isinstance(u, raw_types.UpdateMessageID) and u.random_id in by_rid:
                        mp[by_rid[u.random_id]] = u.id
                        got += 1
                _mirror["copied"] += got
                p["copied"] = int(p.get("copied") or 0) + got
                w["copied"] += got
                _mirror_dirty["maps"].add(pid)
            done.add(item)
            w["state"] = "עובד"
            _mirror["last_ok"] = int(time.time())
            gap = max(base_gap, gap * 0.95)
        except FloodWait as e:
            wait = int(getattr(e, "value", 30) or 30) + 2
            _mirror["flood"] += 1
            w["flood"] += 1
            gap = min(gap * 1.5, 120.0)
            queue.appendleft(item)                  # חשבון אחר ייקח את הנתח
            inflight.discard(item)
            w["state"] = f"טלגרם ביקש להמתין {wait} שנ׳"
            await asyncio.sleep(wait)
            continue
        except Exception as e:
            txt = f"{type(e).__name__}: {e}"
            inflight.discard(item)
            if "FORWARDS_RESTRICTED" in txt or "NOFORWARDS" in txt:
                p["status"] = "⛔ המקור מוגן מהעברה — דולג"
                p["blocked"] = True
                for it in [x for x in queue if x[0] == pid]:
                    queue.remove(it)
                continue
            if any(x in txt for x in ("WRITE_FORBIDDEN", "ADMIN_REQUIRED", "CHANNEL_PRIVATE",
                                       "USER_BANNED", "CHAT_SEND")):
                access.pop(pid, None)               # לחשבון הזה אין גישה למשימה
                queue.appendleft(item)
                w["state"] = f"אין הרשאה ב{(p.get('dst_title') or p['dst'])[:20]}"
                log.warning("mirror: %s בלי גישה למשימה %s — %s", name, pid, txt)
                continue
            if any(x in txt for x in ("PEER_FLOOD", "AUTH_KEY", "USER_DEACTIVATED", "SESSION_REVOKED")):
                queue.appendleft(item)
                w["state"] = f"⛔ הוצא: {txt[:70]}"
                log.warning("mirror: %s הוצא מהעבודה — %s", name, txt)
                return
            _mirror["errors"] += 1
            fails[item] = fails.get(item, 0) + 1
            w["state"] = f"שגיאה: {txt[:70]}"
            log.warning("mirror: %s %s/%s — %s", name, pid, start, txt)
            if fails[item] < 3:
                queue.append(item)
            else:
                done.add(item)                      # מוותרים על הנתח הזה
        finally:
            inflight.discard(item)
        w["gap"] = round(gap, 1)
        if want == [] and not fails.get(item):
            await asyncio.sleep(2.0)                # [mirror2.2] רק קריאה, בלי העברה — לא צריך לחכות לקצב
            continue
        await asyncio.sleep(max(0.0, gap - (time.time() - t0)))


def _mirror_enqueue(queue, inflight, pid, frm, to):
    n = frm
    while n <= to:
        it = (pid, n)
        if it not in queue and it not in inflight:
            queue.append(it)
        n += MIRROR_CHUNK


async def _mirror_run():
    from collections import deque
    accounts = _mirror_accounts()
    if not accounts:
        _mirror.update(running=False, phase="idle", msg="אין חשבונות-משתמש ב-pool")
        return
    # משימה מגרסה 1 שאין לה מספרים — מתרגמים עכשיו (גם כשממשיכים אחרי restart)
    for p in _mirror["pairs"]:
        if not p.get("src_id") or not p.get("dst_id"):
            for b in accounts:
                try:
                    s = await b["client"].get_chat(_mirror_peer(p["src"] or STREAM_CHANNEL_ID))
                    d = await b["client"].get_chat(_mirror_peer(p["dst"]))
                    p.update(src_id=s.id, dst_id=d.id, src_title=(s.title or str(s.id))[:60],
                             dst_title=(d.title or str(d.id))[:60])
                    break
                except Exception:
                    await asyncio.sleep(0.3)
    pairs = [p for p in _mirror["pairs"] if p.get("src_id") and p.get("dst_id")]
    if not pairs:
        _mirror.update(running=False, phase="idle", msg="אין משימות — הוסף מקור ויעד")
        return
    _mirror.update(phase="prepare", msg="בודק אילו חשבונות רואים כל מקור ויעד…", workers={})
    access = {b["name"]: {} for b in accounts}
    for b in accounts:
        _mirror["workers"][b["name"]] = {"who": b.get("who", ""), "state": "טוען צ'אטים",
                                         "copied": 0, "flood": 0, "gap": 0, "tasks": 0}
        try:
            async for _d in b["client"].get_dialogs():
                pass
        except Exception as e:
            log.warning("mirror: get_dialogs של %s נכשל: %s", b["name"], e)
        if not _mirror["running"]:
            return
    for p in pairs:
        p.pop("blocked", None)
        ok = 0
        for b in accounts:
            if p.get("basic") and ok:
                break                               # קבוצה רגילה — חשבון אחד בלבד
            try:
                await b["client"].get_chat(p["src_id"])
                await b["client"].get_chat(p["dst_id"])
                access[b["name"]][p["id"]] = (p["src_id"], p["dst_id"])
                ok += 1
            except FloodWait as e:
                await asyncio.sleep(int(getattr(e, "value", 5) or 5) + 1)
            except Exception:
                pass
            await asyncio.sleep(0.3)
        if not ok:
            p["status"] = "⛔ אף חשבון לא חבר במקור או לא מנהל ביעד"
            continue
        p["accounts"] = ok
        holder = next(b for b in accounts if p["id"] in access[b["name"]])
        try:
            p["top_id"] = await _mirror_top(holder["client"], p["src_id"])
        except Exception as e:
            p["status"] = f"⛔ לא הצלחתי לקרוא את המקור ({type(e).__name__})"
            for a in access.values():
                a.pop(p["id"], None)
            continue
        p["status"] = f"בתור · {ok} חשבונות"
        if not _mirror["running"]:
            return
    for b in accounts:
        _mirror["workers"][b["name"]]["tasks"] = len(access[b["name"]])
        if not access[b["name"]]:
            _mirror["workers"][b["name"]]["state"] = "⛔ לא רואה אף משימה"
    queue, inflight, done, fails = deque(), set(), set(), {}
    live_pairs = [p for p in pairs if any(p["id"] in a for a in access.values())]
    for p in live_pairs:
        # נתח אחד אחורה: ייתכן שהיה חלקי. המיפוי מונע כפילויות.
        p["watermark"] = max(1, int(p.get("watermark") or 1) - MIRROR_CHUNK)
        _mirror_enqueue(queue, inflight, p["id"], p["watermark"], int(p["top_id"]))
    act = [b for b in accounts if access[b["name"]]]
    if not act:
        _mirror.update(running=False, phase="idle", msg="אף חשבון לא רואה אף משימה")
        return
    _mirror.update(phase="catchup", msg=f"מעביר עם {len(act)} חשבונות",
                   started=_mirror["started"] or int(time.time()))
    tasks = [asyncio.create_task(_mirror_worker(b, access[b["name"]], queue, inflight, done, fails))
             for b in act]
    hist = [(time.time(), _mirror["copied"])]
    last_live = time.time()
    try:
        while _mirror["running"]:
            await asyncio.sleep(3)
            now = time.time()
            left = 0
            for p in live_pairs:
                wm = int(p["watermark"])
                while (p["id"], wm) in done:
                    done.discard((p["id"], wm))
                    wm += MIRROR_CHUNK
                p["watermark"] = wm
                top = int(p.get("top_id") or 0)
                if p.get("blocked"):
                    continue
                left += max(0, top - wm + 1)
                busy = any(it[0] == p["id"] for it in list(queue) + list(inflight))
                p["status"] = (("✅ הושלם" + (" · חי" if _mirror["live"] else ""))
                               if not busy else f"מעביר · {p.get('accounts', 0)} חשבונות")
            # נתחים של משימה שאף חשבון כבר לא רואה — לא יסתיימו לעולם
            _alive = set().union(*[set(a) for a in access.values()]) if access else set()
            for it in [x for x in queue if x[0] not in _alive]:
                queue.remove(it)
            hist.append((now, _mirror["copied"]))
            hist = [h for h in hist if now - h[0] <= 300] or hist[-1:]
            dt = hist[-1][0] - hist[0][0]
            rate = (hist[-1][1] - hist[0][1]) / dt if dt > 20 else 0.0
            _mirror["rate"] = round(rate * 60, 1)
            _mirror["eta_sec"] = int(left / rate) if rate > 0 and left else (0 if not left else -1)
            if not queue and not inflight and _mirror["phase"] == "catchup":
                _mirror["phase"] = "live" if _mirror["live"] else "done"
                _mirror["msg"] = "✅ הכל הועבר · מעקב חי פעיל" if _mirror["live"] else "✅ הכל הועבר"
                if not _mirror["live"]:
                    _mirror["running"] = False
                    break
            if not any(not t.done() for t in tasks):
                _mirror.update(running=False, phase="idle", msg="כל החשבונות נעצרו — ראה מצב לכל חשבון")
                break
            if _mirror["live"] and now - last_live >= MIRROR_LIVE_EVERY:
                last_live = now
                for p in live_pairs:
                    if p.get("blocked") or not _mirror["running"]:
                        continue
                    holder = next((b for b in act if p["id"] in access[b["name"]]), None)
                    if holder is None:
                        continue
                    try:
                        old = int(p.get("top_id") or 0)
                        top2 = await _mirror_top(holder["client"], p["src_id"])
                        if top2 > old:
                            frm = ((max(old, 1) - 1) // MIRROR_CHUNK) * MIRROR_CHUNK + 1
                            _mirror_enqueue(queue, inflight, p["id"], max(frm, 1), top2)
                            p["top_id"] = top2
                            if _mirror["phase"] in ("live", "done"):
                                _mirror["phase"] = "catchup"
                                _mirror["msg"] = "מעביר הודעות חדשות"
                    except FloodWait as e:
                        await asyncio.sleep(int(getattr(e, "value", 5) or 5) + 1)
                    except Exception as e:
                        log.warning("mirror: בדיקה חיה %s נכשלה: %s", p["id"], e)
                    await asyncio.sleep(0.5)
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
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.exception("mirror נפל")
            _mirror.update(running=False, phase="idle", msg=f"❌ נפל: {type(e).__name__}: {e}")
            _mirror_save(force=True)
    _mirror_task = asyncio.create_task(_go())


async def _mirror_halt():
    _mirror["running"] = False
    t = _mirror_task
    if t is not None and not t.done():
        t.cancel()
        try:
            await asyncio.wait_for(t, timeout=10)
        except BaseException:
            pass


async def _mirror_restart_if_running():
    if _mirror_task is not None and not _mirror_task.done():
        await _mirror_halt()
        await _mirror_launch()


class MirrorAddReq(BaseModel):
    password: str
    dst: str
    sources: list = []


class MirrorRemoveReq(BaseModel):
    password: str
    pid: str


class MirrorStartReq(BaseModel):
    password: str
    per_min: int = 3
    max_accounts: int = 0
    live: bool = True
    only_video: bool = True


@api.post("/mirror/add")
async def mirror_add(req: MirrorAddReq, request: Request):
    """מוסיף משימות (מקור → יעד). שמות מתורגמים למספר פעם אחת, בחשבון אחד."""
    check_panel_password(request, req.password)
    acc = _mirror_accounts()
    if not acc:
        raise HTTPException(status_code=400, detail="אין חשבונות-משתמש ב-pool")
    srcs = [str(s).strip() for s in (req.sources or []) if str(s).strip()]
    if not srcs:
        srcs = [str(STREAM_CHANNEL_ID or "")]
    srcs = srcs[:300]

    async def _resolve(text):
        peer = _mirror_peer(text)
        if peer is None:
            return None, "קישור הזמנה פרטי — צריך את המספר (-100…)"
        last = "לא נמצא"
        for b in acc:
            try:
                ch = await b["client"].get_chat(peer)
                return ch, ""
            except FloodWait as e:
                last = f"טלגרם ביקש להמתין {getattr(e, 'value', '?')} שנ׳ — נסה שוב אחר כך"
                break
            except Exception as e:
                last = "לא נמצא, או שאף חשבון לא חבר בו"
            await asyncio.sleep(0.3)
        return None, last

    d, why = await _resolve(req.dst)
    if d is None:
        raise HTTPException(status_code=400, detail=f"היעד: {why}")
    added, bad = 0, []
    have = {(int(p.get("src_id") or 0), int(p.get("dst_id") or 0)) for p in _mirror["pairs"]}
    for text in srcs:
        s, why = await _resolve(text)
        if s is None:
            bad.append(f"{text}: {why}")
            continue
        if s.id == d.id or (s.id, d.id) in have:
            bad.append(f"{text}: כבר קיים או זהה ליעד")
            continue
        pid = f"p{int(time.time() * 1000)}{added}"
        _mirror["pairs"].append({
            "id": pid, "src": text, "dst": req.dst.strip(), "src_id": s.id, "dst_id": d.id,
            "src_title": (s.title or s.username or str(s.id))[:60],
            "dst_title": (d.title or d.username or str(d.id))[:60],
            "watermark": 1, "top_id": 0, "copied": 0,
            "basic": str(getattr(s, "type", "")).endswith(".GROUP"), "status": "חדש"})
        _mirror_maps[pid] = {}
        have.add((s.id, d.id))
        added += 1
        await asyncio.sleep(0.5)
    _mirror_save(force=True)
    if added:
        await _mirror_restart_if_running()
    return {"ok": True, "added": added, "bad": bad}


@api.post("/mirror/remove")
async def mirror_remove(req: MirrorRemoveReq, request: Request):
    check_panel_password(request, req.password)
    before = len(_mirror["pairs"])
    _mirror["pairs"] = [p for p in _mirror["pairs"] if p["id"] != req.pid]
    if len(_mirror["pairs"]) == before:
        raise HTTPException(status_code=404, detail="אין משימה כזו")
    _mirror_maps.pop(req.pid, None)
    _mirror_save(force=True)
    await _mirror_restart_if_running()
    return {"ok": True}


@api.post("/mirror/start")
async def mirror_start(req: MirrorStartReq, request: Request):
    check_panel_password(request, req.password)
    await _mirror_halt()
    _mirror.update(per_min=max(1, min(10, int(req.per_min or 3))),
                   max_accounts=max(0, int(req.max_accounts or 0)), live=bool(req.live),
                   only_video=bool(req.only_video), msg="מתחיל…", phase="prepare")
    await _mirror_launch()
    return {"ok": True}


@api.post("/mirror/stop")
async def mirror_stop(req: PoolPwReq, request: Request):
    check_panel_password(request, req.password)
    await _mirror_halt()
    _mirror.update(phase="idle", msg="נעצר ידנית — אפשר להמשיך מאותה נקודה")
    _mirror_save(force=True)
    return {"ok": True}


@api.post("/mirror/status")
async def mirror_status(req: PoolPwReq, request: Request):
    check_panel_password(request, req.password)
    d = {k: v for k, v in _mirror.items() if k != "pairs"}
    d["accounts_available"] = sum(1 for b in _stream_bots if b.get("kind") == "user")
    d["active"] = _mirror_task is not None and not _mirror_task.done()
    tot_top = tot_done = 0
    d["pairs"] = []
    for p in _mirror["pairs"]:
        top = int(p.get("top_id") or 0)
        wm = min(int(p.get("watermark") or 1) - 1, top)
        tot_top += top
        tot_done += max(0, wm)
        d["pairs"].append({"id": p["id"], "src": p.get("src_title") or p["src"],
                           "dst": p.get("dst_title") or p["dst"], "copied": p.get("copied", 0),
                           "top_id": top, "percent": round(100.0 * max(0, wm) / top, 1) if top else 0.0,
                           "status": p.get("status", "")})
    d["percent"] = round(100.0 * tot_done / tot_top, 1) if tot_top else 0.0
    return d


@api.on_event("shutdown")
async def _mirror_on_shutdown():
    """[mirror2.1] כיבוי/restart: עוצרים את החשבונות (בלי לסמן "נעצר", כדי שימשיך
    אחרי העלייה) ושומרים הכל — ממשיכים בדיוק מאותה נקודה, בלי כפילויות."""
    t = _mirror_task
    if t is not None and not t.done():
        t.cancel()
        try:
            await asyncio.wait_for(t, timeout=5)
        except BaseException:
            pass
    _mirror_save(force=True)


@api.on_event("startup")
async def _mirror_autoresume():
    """אחרי restart: אם רץ — ממשיכים מאותה נקודה, כשהחשבונות עלו."""
    if not _mirror.get("running") or not _mirror.get("pairs"):
        return

    async def _wait():
        for _ in range(180):                      # עד 15 דקות לעליית ה-pool
            await asyncio.sleep(5)
            if any(b.get("kind") == "user" for b in _stream_bots):
                await asyncio.sleep(30)
                log.info("mirror: ממשיך אחרי הפעלה מחדש")
                await _mirror_launch()
                return
    asyncio.create_task(_wait())


'''


def block_end(src, i):
    """סוף בלוק: נקודת העיגון או תחילת בלוק אחר (archive/mirror) — מה שבא קודם.
    כך הסרה/החלפה של בלוק אחד לא מוחקת בלוק של תיקון אחר שיושב אחריו."""
    ends = [src.index(ANCHOR, i)]
    j = src.find("\n# ── [", i + 1)
    if j != -1:
        ends.append(j + 1)
    return min(ends)


def strip_v1(src):
    if V1_HEAD not in src:
        return src
    i = src.index(V1_HEAD)
    return src[:i] + src[block_end(src, i):]


def apply(src):
    if MARKER in src:
        print("✓ כבר מותקן")
        return src
    out = strip_v1(src)
    if OLD_HEAD in out:                       # גרסה 2.0 מותקנת — מחליפים אותה
        i = out.index(OLD_HEAD)
        out = out[:i] + out[block_end(out, i):]
    assert out.count(ANCHOR) == 1, "נקודת העיגון לא נמצאה (ניהול ערוצי אחסון)"
    for need in ("class PoolPwReq", "def check_panel_password", "_stream_bots",
                 "from pyrogram.raw import functions, types as raw_types",
                 "from pyrogram.errors import FloodWait"):
        assert need in out, f"חסר ב-main.py: {need}"
    i = out.index(ANCHOR)
    out = out[:i] + BLOCK + out[i:]
    compile(out, "main.py", "exec")
    return out


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()
    bak = PATH + ".bak_mirror2"
    if arg == "--revert":
        if MARKER not in src:
            print("אין מה לשחזר"); return 0
        assert os.path.exists(bak), "אין גיבוי"
        shutil.copy2(bak, PATH); print("✓ שוחזר מהגיבוי"); return 0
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
