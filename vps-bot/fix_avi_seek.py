#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZOVEX · AVI (ו-FLV/WMV/MPG) בצפייה — המרה בזמן צפייה עם קפיצה לכל מקום.

לפני: AVI עבר ב-/vt — המרה "חיה" מההתחלה בלבד. אי אפשר לקפוץ קדימה,
המשך-צפייה מתחיל מ-0, ורק 2 צופים בו-זמנית.

עכשיו: ‎/va/<chat>/<msg>/index.m3u8‎ — פלייליסט VOD מלא (כל אורך הסרט
ידוע מראש, מקטעים של 6 שניות). כשהנגן מבקש מקטע שעוד לא קיים, ffmpeg
מתחיל *מאותה נקודה* (‎-ss‎) ומייצר משם. זו השיטה של Jellyfin/Plex.
כלום לא עולה לטלגרם ולא נשמר — הקובץ נשאר בטלגרם, ההמרה רק בקישור.
  · ffmpeg שרץ רחוק לפני הצופה מושהה (SIGSTOP) — לא שורף מעבד ודיסק.
  · צופה שעזב → ffmpeg נסגר והמקטעים נמחקים (אחרי 2 דק׳).
  · ‎/vodinfo‎ מחזיר ‎/va‎ ל-AVI — האתר והאפליקציה מקבלים את זה לבד.
  · אם משהו נכשל — ‎/vt‎ הישן נשאר כמו שהוא.

  python3 fix_avi_seek.py [--check|--revert]      (MAIN_PY=/opt/zovex-bot/main.py)
"""
import os
import shutil
import sys

PATH = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
MARKER = "[avi_va.1]"
HEAD = "# ── [avi_va] "
ANCHOR = '@api.get("/vodinfo/{chat_id}/{message_id}")'
HOOK_OLD = ('        _route = "vt"\n'
            '        if _cont in ("matroska", "webm"):\n')
HOOK_NEW = ('        _route = "vt"\n'
            '        if _cont in _VA_CONTAINERS:   # [avi_va] קפיצה לכל מקום\n'
            '            _vad = await _va_duration(chat_id, message_id)\n'
            '            if _vad:\n'
            '                _route, _dur = "va", _vad\n'
            '        if _cont in ("matroska", "webm"):\n')

BLOCK = r'''# ── [avi_va] AVI/FLV/WMV/MPG: המרה בזמן צפייה עם קפיצה לכל מקום ─────────────
# [avi_va.1] פלייליסט VOD מלא; ffmpeg מתחיל מהנקודה שהנגן מבקש (-ss).
_VA_CONTAINERS = ("avi", "flv", "asf", "mpeg-ps")
_VA_SEG = 6
_VA_MAX = int(os.environ.get("VA_MAX_CONCURRENT", "3"))
_VA_IDLE = int(os.environ.get("VA_IDLE_SEC", "150"))
_VA_AHEAD = int(os.environ.get("VA_AHEAD_SEGS", "40"))     # 4 דק׳ קדימה, ואז השהיה
_VA_DIR = Path(os.environ.get("VA_DIR", "/tmp/zovex-va"))
_va: dict = {}
_va_dur: dict = {}
_va_glock = asyncio.Lock()
_va_reaper_task = None


async def _va_duration(chat: int, msg: int):
    key = (int(chat), int(msg))
    if key in _va_dur:
        return _va_dur[key]
    d = None
    try:
        p = await asyncio.create_subprocess_exec(
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=nw=1:nk=1", _vf_local_url(chat, msg),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        out, _ = await asyncio.wait_for(p.communicate(), timeout=60)
        v = float((out.decode().split() or ["0"])[0])
        d = v if v > 5 else None
    except Exception as e:
        log.info("va: אין אורך ל-%s/%s (%s) — נשאר /vt", chat, msg, e)
    if d:
        _va_dur[key] = d
    return d


def _va_alive(ent) -> bool:
    p = ent.get("proc")
    return p is not None and p.returncode is None


def _va_signal(ent, sig):
    try:
        if _va_alive(ent):
            os.kill(ent["proc"].pid, sig)
    except Exception:
        pass


def _va_scan(ent):
    """אילו מקטעים הושלמו — לפי הפלייליסט ש-ffmpeg כותב רק אחרי שמקטע נסגר."""
    try:
        txt = (ent["dir"] / "run.m3u8").read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return
    for ln in txt.splitlines():
        if ln.startswith("s") and ln.endswith(".ts"):
            try:
                ent["have"].add(int(ln[1:-3]))
            except ValueError:
                pass
    while ent["hi"] + 1 in ent["have"]:
        ent["hi"] += 1


async def _va_kill(ent):
    import signal as _sg
    if _va_alive(ent):
        _va_signal(ent, _sg.SIGCONT)
        try:
            ent["proc"].kill()
            await asyncio.wait_for(ent["proc"].wait(), timeout=5)
        except Exception:
            pass
    _va_scan(ent)
    for f in ent["dir"].glob("s*.ts*"):              # חצאי מקטעים של הריצה שנעצרה
        try:
            n = int(f.name[1:].split(".")[0])
        except ValueError:
            n = -1
        if n not in ent["have"] or not f.name.endswith(".ts"):
            try:
                f.unlink()
            except Exception:
                pass


async def _va_spawn(ent, chat: int, msg: int, k: int):
    await _va_kill(ent)
    ss = k * _VA_SEG
    args = [
        "nice", "-n", "10",
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
        "-reconnect", "1", "-reconnect_streamed", "1",
        "-reconnect_on_network_error", "1", "-reconnect_delay_max", "10",
        "-ss", str(ss), "-i", _vf_local_url(chat, msg),
        "-map", "0:v:0", "-map", "0:a:0?",
        "-c:v", "libx264", "-preset", "veryfast", "-profile:v", "main",
        "-pix_fmt", "yuv420p", "-vf", "scale=min(1280\\,iw):-2",
        "-force_key_frames", f"expr:gte(t,n_forced*{_VA_SEG})", "-sc_threshold", "0",
        "-c:a", "aac", "-ac", "2", "-b:a", "128k",
        "-output_ts_offset", str(ss),
        "-f", "hls", "-hls_time", str(_VA_SEG), "-hls_list_size", "0",
        "-hls_playlist_type", "event", "-hls_segment_type", "mpegts",
        "-hls_flags", "temp_file", "-start_number", str(k),
        "-hls_segment_filename", str(ent["dir"] / "s%d.ts"),
        str(ent["dir"] / "run.m3u8"),
    ]
    try:
        (ent["dir"] / "run.m3u8").unlink()
    except Exception:
        pass
    ent["proc"] = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    ent.update(start=k, hi=k - 1, paused=False)
    log.info("va: %s מתחיל ממקטע %d (%ds)", ent["key"], k, ss)


async def _va_reaper():
    import signal as _sg
    while True:
        await asyncio.sleep(3)
        now = time.time()
        for key, ent in list(_va.items()):
            if now - ent["last"] > _VA_IDLE:
                await _va_kill(ent)
                shutil.rmtree(ent["dir"], ignore_errors=True)
                _va.pop(key, None)
                log.info("va: נסגר %s (אין צופה)", key)
                continue
            if not _va_alive(ent):
                continue
            _va_scan(ent)
            ahead = ent["hi"] - ent["want"]
            if not ent["paused"] and ahead > _VA_AHEAD:
                _va_signal(ent, _sg.SIGSTOP)
                ent["paused"] = True
            elif ent["paused"] and ahead < _VA_AHEAD // 2:
                _va_signal(ent, _sg.SIGCONT)
                ent["paused"] = False


@api.on_event("shutdown")
async def _va_on_shutdown():
    for ent in list(_va.values()):
        try:
            await _va_kill(ent)
        except Exception:
            pass
    shutil.rmtree(_VA_DIR, ignore_errors=True)


def _va_ent(chat: int, msg: int):
    global _va_reaper_task
    if _va_reaper_task is None or _va_reaper_task.done():
        _va_reaper_task = asyncio.create_task(_va_reaper())
    key = f"{chat}_{msg}"
    ent = _va.get(key)
    if ent is None:
        d = _VA_DIR / key
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True, exist_ok=True)
        ent = {"key": key, "dir": d, "proc": None, "have": set(), "hi": -1, "start": 0,
               "want": 0, "paused": False, "last": time.time(), "lock": asyncio.Lock()}
        _va[key] = ent
    return ent


@api.get("/va/{chat_id}/{message_id}/index.m3u8")
async def va_playlist(chat_id: int, message_id: int, request: Request,
                      exp: int = 0, sig: str = ""):
    check_hotlink(request)
    _vf_check_sig(chat_id, message_id, exp, sig)
    dur = await _va_duration(chat_id, message_id)
    if not dur:
        raise HTTPException(502, "va: אורך הסרט לא ידוע")
    q = f"?exp={exp}&sig={sig}" if SIGN_SECRET else ""
    base = f"/va/{chat_id}/{message_id}"
    n = max(1, int(-(-(dur - 0.5) // _VA_SEG)))       # בלי מקטע זנב של עשירית שנייה
    out = ["#EXTM3U", "#EXT-X-VERSION:3", f"#EXT-X-TARGETDURATION:{_VA_SEG + 1}",
           "#EXT-X-MEDIA-SEQUENCE:0", "#EXT-X-PLAYLIST-TYPE:VOD"]
    for i in range(n):
        d = min(_VA_SEG, dur - i * _VA_SEG)
        out += [f"#EXTINF:{max(d, 0.1):.3f},", f"{base}/s{i}.ts{q}"]
    out.append("#EXT-X-ENDLIST")
    return Response("\n".join(out) + "\n", media_type="application/vnd.apple.mpegurl",
                    headers={"Cache-Control": "no-store", **CORS_MEDIA})


@api.get("/va/{chat_id}/{message_id}/{name}")
async def va_segment(chat_id: int, message_id: int, name: str, request: Request,
                     exp: int = 0, sig: str = ""):
    check_hotlink(request)
    _vf_check_sig(chat_id, message_id, exp, sig)
    if not (name.startswith("s") and name.endswith(".ts") and name[1:-3].isdigit()):
        raise HTTPException(404, "not found")
    k = int(name[1:-3])
    async with _va_glock:
        ent = _va.get(f"{chat_id}_{message_id}")
        if ent is None:
            if sum(1 for e in _va.values() if _va_alive(e)) >= _VA_MAX:
                raise HTTPException(503, "va: עומס — נסה שוב בעוד רגע")
            ent = _va_ent(chat_id, message_id)
    ent["last"] = time.time()
    ent["want"] = k
    f = ent["dir"] / name
    async with ent["lock"]:
        _va_scan(ent)
        if k not in ent["have"]:
            near = _va_alive(ent) and ent["start"] <= k <= ent["hi"] + 3
            if not near:
                await _va_spawn(ent, chat_id, message_id, k)
            elif ent["paused"]:
                import signal as _sg
                _va_signal(ent, _sg.SIGCONT)
                ent["paused"] = False
    for _ in range(600):                                   # עד דקה למקטע ראשון אחרי קפיצה
        _va_scan(ent)
        if k in ent["have"] and f.exists():
            break
        if not _va_alive(ent):
            _va_scan(ent)
            if k in ent["have"] and f.exists():
                break
            raise HTTPException(502, "va: ההמרה נעצרה")
        await asyncio.sleep(0.1)
    else:
        raise HTTPException(504, "va: מקטע לא מוכן בזמן")
    ent["last"] = time.time()
    return Response(content=f.read_bytes(), media_type="video/mp2t",
                    headers={"Cache-Control": "public, max-age=300", **CORS_MEDIA})


'''


def block_end(src, i):
    j = src.find("\n# ── [", i + 1)
    k = src.index(ANCHOR, i)
    return min(k, j + 1) if j != -1 else k


def apply(src):
    if MARKER in src:
        print("✓ כבר מותקן")
        return src
    out = src
    if HEAD in out:
        i = out.index(HEAD)
        out = out[:i] + out[block_end(out, i):]
    if HOOK_NEW not in out:
        assert out.count(HOOK_OLD) == 1, "המסלול /vodinfo שונה — לא נוגעים"
        out = out.replace(HOOK_OLD, HOOK_NEW)
    for need in ("def _vf_local_url", "def _vf_check_sig", "def check_hotlink",
                 "CORS_MEDIA", "SIGN_SECRET", "import shutil"):
        assert need in out, f"חסר ב-main.py: {need}"
    assert out.count(ANCHOR) == 1, "לא נמצא /vodinfo"
    i = out.index(ANCHOR)
    out = out[:i] + BLOCK + out[i:]
    compile(out, "main.py", "exec")
    return out


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()
    bak = PATH + ".bak_avi_va"
    if arg == "--revert":
        if HEAD not in src:
            print("אין מה לשחזר"); return 0
        out = src.replace(HOOK_NEW, HOOK_OLD)
        i = out.index(HEAD)
        out = out[:i] + out[block_end(out, i):]
        open(PATH, "w", encoding="utf-8").write(out)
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
