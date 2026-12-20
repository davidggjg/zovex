#!/usr/bin/env python3
# ZOVEX · ra_stream: כשנתקעים — פותחים נתיבים חדשים במקום ליפול לבוט אחד עד סוף הסרט.
#
# נמדד (12/2026): 8.6% מהצפיות נקטעו ("ra: נקטע") ועברו ל-_channel_range_gen —
# בוט אחד, בלי מירוצים, בלי החלפת בוט — לכל שארית הבקשה. נגן MP4 מבקש בדרך
# כלל טווח אחד פתוח עד סוף הקובץ, כך שמהנקודה הזו כל הסרט עובר במסלול החלש:
# "נתקע 200 פעם".
# כאן: עד STREAM_RA_RESUME (ברירת מחדל 3) פעמים ממשיכים מאותה נקודה ב-ra חדש
# (נתיבים חדשים, הבוטים שנכשלו כבר בצינון). רק אחרי זה — המסלול הקודם.
# הנתיבים הישנים משתחררים לפני ההמשך (finally רץ קודם).
#   python3 fix_ra_resume.py [main.py] [--check|--revert]
import os, shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/main.py"
BAK = P + ".bak_ra_resume"
TAG = "[ra_resume]"
R = [
('''async def _ra_gen(chat_id, message_id, start, end):
''',
'''RA_RESUME = int(os.environ.get("STREAM_RA_RESUME", "3"))   # [ra_resume]


async def _ra_gen(chat_id, message_id, start, end, _resume=0):
'''),
('''    nxt = 0
    try:
        l0 = await _ra_open_lane(chat_id, message_id, tried)
''',
'''    nxt = 0
    resume_at = None   # [ra_resume]
    try:
        l0 = await _ra_open_lane(chat_id, message_id, tried)
'''),
('''    except (StreamGap, asyncio.TimeoutError) as e:
        if pos <= end:
            _ra_stats["fallbacks"] += 1
''',
'''    except (StreamGap, asyncio.TimeoutError) as e:
        if pos <= end and _resume < RA_RESUME:   # [ra_resume]
            _ra_stats["resumes"] = _ra_stats.get("resumes", 0) + 1
            log.info("ra: נקטע ב-%d/%d (%s) — נתיבים חדשים (%d/%d)",
                     pos, end, e, _resume + 1, RA_RESUME)
            resume_at = pos
        elif pos <= end:
            _ra_stats["fallbacks"] += 1
'''),
('''        for l in lanes:
            _ra_release(l)


@api.get("/ra/stats")''',
'''        for l in lanes:
            _ra_release(l)
    if resume_at is not None:   # [ra_resume] אחרי שהנתיבים הישנים שוחררו
        async for c in _ra_gen(chat_id, message_id, resume_at, end, _resume + 1):
            yield c


@api.get("/ra/stats")'''),
]
s = open(P, encoding="utf-8").read()
if "--check" in sys.argv:
    print("מוחל" if TAG in s else "לא מוחל"); sys.exit(0 if TAG in s else 1)
if "--revert" in sys.argv:
    if os.path.exists(BAK): shutil.copy2(BAK, P); print("↩️ שוחזר")
    else: print("⚠️ אין גיבוי")
    sys.exit(0)
if TAG in s: print("✅ כבר מוחל"); sys.exit(0)
if "[ra_stream]" not in s:
    sys.exit("❌ ra_stream לא מותקן — לא נגעתי בכלום")
for old, _ in R:
    if s.count(old) != 1:
        sys.exit("❌ main.py לא בגרסה הצפויה — לא נגעתי בכלום:\n   " + old.strip()[:70])
for old, new in R: s = s.replace(old, new, 1)
compile(s, P, "exec")
shutil.copy2(P, BAK)
tmp = P + ".tmp_raresume"; open(tmp, "w", encoding="utf-8").write(s); shutil.copymode(P, tmp); os.replace(tmp, P)
print("✅ נקטע ← נתיבים חדשים במקום בוט אחד (גיבוי: %s)" % BAK)
