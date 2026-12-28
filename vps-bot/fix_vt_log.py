#!/usr/bin/env python3
# ZOVEX · /vt: שומרים למה ffmpeg מת (במקום לזרוק את ההודעות ל-DEVNULL).
#
# נמדד בשרת: המרה של פריט אחד התחילה מאפס כל ~75 שניות, והצופה נתקע בכל פעם.
# הסיבה לא ידועה כי הפלט של ffmpeg נזרק. מכאן: כל המרה כותבת שגיאות ל-
# /tmp/zovex-vt/<key>.log, וכשמזהים שהיא מתה לפני שמתחילים מחדש — נרשמת
# ביומן שורת "vt: ffmpeg מת" עם קוד היציאה ו-3 השורות האחרונות.
# בלי שינוי בהתנהגות הניגון.  python3 fix_vt_log.py [main.py] [--check|--revert]
import os, shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/main.py"
BAK = P + ".bak_vt_log"
TAG = "[vt_log]"
R = [
('''        ent = _vt.get(key)
        if ent and ent["proc"].returncode is None:
            ent["last"] = time.time()
            return ent
''',
'''        ent = _vt.get(key)
        if ent and ent["proc"].returncode is None:
            ent["last"] = time.time()
            return ent
        if ent and ent["proc"].returncode is not None:   # [vt_log]
            try:
                _tail = (_VT_DIR / f"{key}.log").read_text(errors="replace").strip().splitlines()[-3:]
            except Exception:
                _tail = []
            log.warning("vt: ffmpeg מת %s (קוד %s, %.0fs אחרי צפייה אחרונה): %s",
                        key, ent["proc"].returncode, time.time() - ent["last"],
                        " | ".join(_tail)[-400:] or "—")
'''),
('''            proc = await asyncio.create_subprocess_exec(
                *args, stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL)''',
'''            _errf = open(_VT_DIR / f"{key}.log", "ab")   # [vt_log]
            proc = await asyncio.create_subprocess_exec(
                *args, stdout=asyncio.subprocess.DEVNULL,
                stderr=_errf)
            _errf.close()'''),
]
s = open(P, encoding="utf-8").read()
if "--check" in sys.argv:
    print("מוחל" if TAG in s else "לא מוחל"); sys.exit(0 if TAG in s else 1)
if "--revert" in sys.argv:
    if os.path.exists(BAK): shutil.copy2(BAK, P); print("↩️ שוחזר")
    else: print("⚠️ אין גיבוי")
    sys.exit(0)
if TAG in s: print("✅ כבר מוחל"); sys.exit(0)
for old, _ in R:
    if s.count(old) != 1:
        sys.exit("❌ main.py לא בגרסה הצפויה — לא נגעתי בכלום:\n   " + old.strip()[:70])
for old, new in R: s = s.replace(old, new, 1)
compile(s, P, "exec")
shutil.copy2(P, BAK)
tmp = P + ".tmp_vtlog"; open(tmp, "w", encoding="utf-8").write(s); shutil.copymode(P, tmp); os.replace(tmp, P)
print("✅ /vt רושם עכשיו למה ffmpeg מת (גיבוי: %s)" % BAK)
