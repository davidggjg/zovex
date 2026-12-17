# ZOVEX · [ra_stream] הזרמה מכמה בוטים במקביל + באפר קדימה בזיכרון + מירוץ על בלוק תקוע.
# כלום לא נשמר בדיסק. מתג חזרה בלי קוד: STREAM_RA=0 בסביבת השירות.
#   python3 fix_ra_stream.py [main.py] [--check|--revert]
import os, py_compile, shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/main.py"
TAG = "[ra_stream]"
BAK = P + ".bak_ra_stream"
ANCHOR = "async def stream_from_channel(chat_id: int, message_id: int, request: Request):"
NEED = ["pick_stream_bot_for", "_get_bot_msg_fast", "get_media_session_pool_gen", "async def _get_block(",
        "BLOCK_TIMEOUT", "_mark_choked", "_mark_ok", "note_bot_speed", "_is_dead_conn", "drop_media_sessions",
        "_bot_streams", "MEDIA_CHUNK", "STREAM_MEDIA_CONNS", "class StreamGap", "def _channel_range_gen(",
        "def _file_location(", "FloodWait"]
EDITS = [('            _channel_range_gen(chat_id, message_id, start, end),\n            status_code=206, media_type=mime_type, headers=headers)\n', '            _ra_gen(chat_id, message_id, start, end),   # [ra_stream]\n            status_code=206, media_type=mime_type, headers=headers)\n'), ('        _channel_range_gen(chat_id, message_id, 0, file_size - 1),\n        status_code=200, media_type=mime_type, headers=headers)\n', '        _ra_gen(chat_id, message_id, 0, file_size - 1),   # [ra_stream]\n        status_code=200, media_type=mime_type, headers=headers)\n')]
BLOCK = r'''# [ra_stream] הזרמה מכמה בוטים במקביל, עם באפר קדימה בזיכרון ומירוץ על בלוק תקוע.
#
# המסלול המוצמד (_pinned_stream) מגיש כל בקשת HTTP מבוט *אחד*, עם 4MB בלבד
# קדימה. כשהבוט הזה מאט, הנגן מתרוקן; כשהוא נתקע, הצופה מחכה עד BLOCK_TIMEOUT
# (12ש') ועוד ניסיונות חוזרים, ואז עוד כמה שניות להצמדת בוט חדש. זו התקיעה
# "נעצר, ממשיך, נעצר" — גם עם צופה אחד.
#
# כאן כל בקשה מקבלת כמה "נתיבים" (RA_LANES בוטים, כל אחד עם ההודעה, המיקום
# והחיבורים שלו). הבלוקים (1MB) מתחלקים ביניהם ונמשכים במקביל, עד RA_AHEAD
# בלוקים קדימה, ומוגשים בסדר ברגע שהבא בתור מוכן. בלוק שלא הגיע תוך RA_HEDGE
# שניות מתבקש שוב מנתיב אחר — הראשון שחוזר מוגש. נתיב שנכשל יוצא, הבלוקים
# שלו עוברים לאחרים, ונפתח נתיב חלופי ברקע. כלום לא נשמר בדיסק.
#
# מתג: STREAM_RA=0 מחזיר למסלול הקודם.
RA_ON = os.environ.get("STREAM_RA", "1") not in ("0", "false", "no")
RA_LANES = int(os.environ.get("STREAM_RA_LANES", "3"))
RA_AHEAD = int(os.environ.get("STREAM_RA_AHEAD_MB", "24"))
RA_PER_LANE = int(os.environ.get("STREAM_RA_PER_LANE", "3"))
RA_HEDGE = float(os.environ.get("STREAM_RA_HEDGE", "2.5"))
RA_BLOCK_MAX_WAIT = float(os.environ.get("STREAM_RA_BLOCK_MAX_WAIT", "40"))
RA_REOPEN_MAX = int(os.environ.get("STREAM_RA_REOPEN_MAX", "6"))
_ra_stats = {"streams": 0, "hedges": 0, "hedge_wins": 0, "lane_fails": 0, "fallbacks": 0}


async def _ra_open_lane(chat_id, message_id, tried: set):
    """בוט מוכן להזרמה (הודעה + מיקום + חיבורי media), או None. לא זורק."""
    bot = None
    try:
        bot = await pick_stream_bot_for(chat_id, message_id, exclude=tried)
        if bot is None or bot["name"] in tried:
            return None
        name = bot["name"]
        tried.add(name)
        msg = await _get_bot_msg_fast(bot, chat_id, message_id)
        if msg is None:
            return None
        media = msg.video or msg.audio or msg.document or msg.video_note
        if not media:
            return None
        dc_id, location = _file_location(media)
        sessions, gen = await get_media_session_pool_gen(
            bot["client"], name, dc_id, STREAM_MEDIA_CONNS, block=False)
        if not sessions:
            sessions, gen = await get_media_session_pool_gen(
                bot["client"], name, dc_id, STREAM_MEDIA_CONNS, block=True)
        if not sessions:
            return None
        _bot_streams[name] = _bot_streams.get(name, 0) + 1
        return {"bot": bot, "name": name, "loc": location, "sessions": sessions,
                "dc": dc_id, "gen": gen, "busy": 0, "rr": 0, "dead": False, "got": 0}
    except asyncio.CancelledError:
        raise
    except FloodWait as e:
        if bot is not None:
            _mark_choked(bot, e.value, hard=True, escalate=False)
        return None
    except Exception as e:
        if bot is not None:
            _mark_choked(bot, 30, e)
        return None


def _ra_release(lane):
    if lane and not lane.get("released"):
        lane["released"] = True
        n = lane["name"]
        _bot_streams[n] = max(0, _bot_streams.get(n, 1) - 1)


async def _ra_gen(chat_id, message_id, start, end):
    """מזרים [start, end] מכמה בוטים במקביל. נופל למסלול הקודם כשאין נתיבים."""
    MB = MEDIA_CHUNK
    first = (start // MB) * MB
    n = (end - first) // MB + 1
    if not RA_ON or n <= 2 or len(_stream_bots) < 2:
        async for c in _channel_range_gen(chat_id, message_id, start, end):
            yield c
        return
    _ra_stats["streams"] += 1
    tried: set = set()
    lanes: list = []
    opening: list = []
    blocks: dict = {}        # i -> [tasks]
    tlane: dict = {}         # task -> lane (לא כתכונה על ה-Task — לא בכל גרסת פייתון מותר)
    hedge_t: set = set()
    blaunch: dict = {}       # i -> מתי הבלוק נשלח לראשונה (המירוץ לפי גיל הבלוק, לא לפי זמן ההמתנה)
    reopened = 0
    pos = start

    def adopt():
        for t in [t for t in opening if t.done()]:
            opening.remove(t)
            if not t.cancelled() and t.exception() is None and t.result():
                lanes.append(t.result())

    def alive(exclude=None):
        return [l for l in lanes if not l["dead"] and l is not exclude]

    def reopen():
        nonlocal reopened
        if reopened < RA_REOPEN_MAX and len(alive()) + len(opening) < RA_LANES:
            reopened += 1
            opening.append(asyncio.create_task(_ra_open_lane(chat_id, message_id, tried)))

    def launch(i, lane):
        lane["busy"] += 1
        s = lane["sessions"][lane["rr"] % len(lane["sessions"])]
        lane["rr"] += 1
        t = asyncio.create_task(_get_block(s, lane["loc"], first + i * MB, MB, lane["name"], BLOCK_TIMEOUT))
        tlane[t] = lane
        blaunch.setdefault(i, time.monotonic())

        def _done(_t, l=lane):
            l["busy"] -= 1
            if not _t.cancelled():
                _t.exception()          # נאסף — בלי אזהרות "never retrieved"
        t.add_done_callback(_done)
        blocks.setdefault(i, []).append(t)
        return t

    def lane_fail(lane, err):
        if lane["dead"]:
            return
        lane["dead"] = True
        _ra_stats["lane_fails"] += 1
        bot = lane["bot"]
        if isinstance(err, FloodWait):
            _mark_choked(bot, err.value, hard=True, escalate=False)
        else:
            note_bot_speed(bot, 0.0)
            _mark_choked(bot, 30, err)
            if _is_dead_conn(err):
                asyncio.create_task(drop_media_sessions(lane["name"], lane["dc"], lane["gen"]))
        _ra_release(lane)
        reopen()

    def pick(exclude=None, limit=True):
        c = [l for l in alive(exclude) if (not limit or l["busy"] < RA_PER_LANE)]
        return min(c, key=lambda l: l["busy"]) if c else None

    nxt = 0
    try:
        l0 = await _ra_open_lane(chat_id, message_id, tried)
        if l0 is None:
            _ra_stats["fallbacks"] += 1
            async for c in _channel_range_gen(chat_id, message_id, start, end):
                yield c
            return
        lanes.append(l0)
        for _ in range(RA_LANES - 1):
            opening.append(asyncio.create_task(_ra_open_lane(chat_id, message_id, tried)))

        for i in range(n):
            t0 = time.monotonic()
            data = None
            while data is None:
                adopt()
                # ממלאים את החלון קדימה (הבלוק הנוכחי ראשון)
                while nxt < n and nxt - i < RA_AHEAD:
                    l = pick()
                    if not l:
                        break
                    launch(nxt, l)
                    nxt += 1
                live = [t for t in blocks.get(i, []) if not t.done()]
                done_ok = [t for t in blocks.get(i, []) if t.done() and not t.cancelled()
                           and t.exception() is None and t.result()]
                if done_ok:
                    data = done_ok[0].result()
                    break
                if not live:
                    # הבלוק נכשל בכל הנתיבים שניסו אותו → נתיב אחר
                    l = pick(limit=False)
                    if l is None:
                        if not opening:
                            raise StreamGap("אין נתיבים חיים")
                        await asyncio.wait(opening, return_when=asyncio.FIRST_COMPLETED, timeout=10)
                        continue
                    launch(i, l)
                    if nxt <= i:
                        nxt = i + 1
                    continue
                waited = time.monotonic() - t0
                if waited > RA_BLOCK_MAX_WAIT:
                    raise StreamGap(f"בלוק {i} לא הגיע תוך {int(waited)}ש")
                hedged = len(blocks[i]) > 1
                age = time.monotonic() - blaunch.get(i, t0)
                wait_set = set(live) | set(opening)
                done, _p = await asyncio.wait(wait_set, return_when=asyncio.FIRST_COMPLETED,
                                              timeout=5.0 if hedged else max(0.05, RA_HEDGE - age))
                for t in done:
                    lane = tlane.get(t)
                    if lane is None:
                        continue                # נתיב שנפתח — ייאסף בסיבוב הבא
                    if t.cancelled():
                        continue
                    e = t.exception()
                    if e is not None or not t.result():
                        lane_fail(lane, e or StreamGap("בלוק ריק"))
                        # הבלוקים שעוד בדרך על הנתיב המת — לנתיב אחר
                        for j, ts in blocks.items():
                            if j > i and ts and all(tlane.get(x) is lane for x in ts):
                                l2 = pick(limit=False)
                                if l2 is not None:
                                    launch(j, l2)
                if not done and not hedged and time.monotonic() - blaunch.get(i, t0) >= RA_HEDGE:
                    cur = [tlane.get(t) for t in live]
                    others = [l for l in alive() if not any(l is c for c in cur)]
                    if others:
                        hl = min(others, key=lambda l: l["busy"])
                        hedge_t.add(launch(i, hl))
                        _ra_stats["hedges"] += 1
            # מנצח: מבטלים את השאר של הבלוק הזה
            win = None
            blaunch.pop(i, None)
            losers = [tlane.get(t) for t in blocks.get(i, []) if not t.done()]
            for t in blocks.pop(i, []):
                if win is None and t.done() and not t.cancelled() and t.exception() is None and t.result() is data:
                    win = t
                elif not t.done():
                    t.cancel()
                lw = tlane.pop(t, None)
                if t is win and lw is not None:
                    lw["got"] += 1
                if t is win and t in hedge_t:
                    _ra_stats["hedge_wins"] += 1
                hedge_t.discard(t)
            # נתיב שהפסיד שלוש פעמים במירוץ תקוע — מוציאים אותו ופותחים חלופי
            for lz in losers:
                if lz is not None and not lz["dead"]:
                    lz["lost"] = lz.get("lost", 0) + 1
                    if lz["lost"] >= 3:
                        lane_fail(lz, StreamGap("נתיב תקוע"))
            c_start = first + i * MB
            c_end = c_start + len(data)
            lo = max(start, c_start) - c_start
            hi = min(end + 1, c_end) - c_start
            if lo < hi:
                yield data[lo:hi]
                pos = c_start + hi
            if c_end > end or len(data) < MB:
                break
        for l in lanes:
            if not l["dead"] and l["got"]:
                _mark_ok(l["bot"])
    except (StreamGap, asyncio.TimeoutError) as e:
        if pos <= end:
            _ra_stats["fallbacks"] += 1
            log.info("ra: נקטע ב-%d/%d (%s) — ממשיך במסלול הקודם", pos, end, e)
            for ts in blocks.values():
                for t in ts:
                    t.cancel()
            blocks.clear()
            async for c in _channel_range_gen(chat_id, message_id, pos, end):
                yield c
    finally:
        for ts in blocks.values():
            for t in ts:
                if not t.done():
                    t.cancel()
        for t in opening:
            if not t.done():
                t.cancel()

            def _late(_t):
                if not _t.cancelled() and _t.exception() is None and _t.result():
                    _ra_release(_t.result())
            t.add_done_callback(_late)
        for l in lanes:
            _ra_release(l)


@api.get("/ra/stats")
async def ra_stats():
    """[ra_stream] מונים: כמה הזרמות, כמה מירוצים וכמה ניצחו, נתיבים שנפלו, חזרות למסלול הקודם."""
    return dict(_ra_stats, on=RA_ON, lanes=RA_LANES, ahead_mb=RA_AHEAD, hedge_secs=RA_HEDGE)


'''

s = open(P, encoding="utf-8").read()
if "--check" in sys.argv:
    print("מוחל" if TAG in s else "לא מוחל"); sys.exit(0 if TAG in s else 1)
if "--revert" in sys.argv:
    if os.path.exists(BAK): shutil.copy2(BAK, P); print("↩️ שוחזר")
    else: print("⚠️ אין גיבוי")
    sys.exit(0)
if TAG in s: print("✅ כבר מוחל"); sys.exit(0)
miss = [n for n in NEED if n not in s]
if miss: sys.exit("❌ חסר ב-main.py: %s — לא נגעתי בכלום" % ", ".join(miss))
if s.count(ANCHOR) != 1: sys.exit("❌ stream_from_channel לא נמצא בגרסה הצפויה — לא נגעתי בכלום")
new = s.replace(ANCHOR, BLOCK + ANCHOR, 1)
for old, rep in EDITS:
    if new.count(old) != 1:
        sys.exit("❌ לא מצאתי בדיוק פעם אחת: %r — לא נגעתי בכלום" % old.strip()[:70])
    new = new.replace(old, rep, 1)
tmp = P + ".tmp_ra.py"
open(tmp, "w", encoding="utf-8").write(new)
try: py_compile.compile(tmp, doraise=True)
except py_compile.PyCompileError as e: os.remove(tmp); sys.exit(f"❌ לא מתקמפל — לא נגעתי בכלום\n{e}")
shutil.copy2(P, BAK); shutil.copymode(P, tmp); os.replace(tmp, P)
print("✅ הזרמה מכמה בוטים במקביל הותקנה (גיבוי: %s)" % BAK)
