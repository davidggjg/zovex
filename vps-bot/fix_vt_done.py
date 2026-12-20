#!/usr/bin/env python3
# ZOVEX · /vt: המרה שהסתיימה בהצלחה לא נמחקת ומתחילה מאפס.
#
# נמצא ביומן (12/2026): 115 "ffmpeg מת" אחרי הפעלה אחת, כמעט כולם קוד 0.
# קוד 0 = ffmpeg סיים להמיר את כל הקובץ (בהעתקה ישירה זה לוקח ~75 שניות).
# _vt_start בדק רק "התהליך עדיין רץ?" — אז בבקשת הפלייליסט הבאה הוא מחק את
# התיקייה המוכנה והתחיל המרה חדשה מההתחלה, באמצע הצפייה. זו התקיעה.
#
# כאן: קוד 0 + פלייליסט סגור (#EXT-X-ENDLIST) + בלי "ends prematurely" ביומן
# = מוכן, מגישים אותו. רק קריסה או קלט שנקטע מתחילים מחדש.
# וגם: היומן נפתח מחדש בכל המרה (wb), כדי שהשורות יהיו של ההרצה האחרונה.
#   python3 fix_vt_done.py [main.py] [--check|--revert]
import os, shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/main.py"
BAK = P + ".bak_vt_done"
TAG = "[vt_done]"
R = [
('''        if ent and ent["proc"].returncode is not None:   # [vt_log]
''',
'''        if ent and ent["proc"].returncode == 0:   # [vt_done] סיים — לא מוחקים
            try:
                _dlog = (_VT_DIR / f"{key}.log").read_text(errors="replace")
                _didx = (ent["dir"] / "index.m3u8").read_text(errors="replace")
            except Exception:
                _dlog, _didx = "", ""
            if "#EXT-X-ENDLIST" in _didx and "ends prematurely" not in _dlog:
                ent["last"] = time.time()
                return ent
        if ent and ent["proc"].returncode is not None:   # [vt_log]
'''),
('''            _errf = open(_VT_DIR / f"{key}.log", "ab")   # [vt_log]''',
'''            _errf = open(_VT_DIR / f"{key}.log", "wb")   # [vt_log] [vt_done]'''),
]
s = open(P, encoding="utf-8").read()
if "--check" in sys.argv:
    print("מוחל" if TAG in s else "לא מוחל"); sys.exit(0 if TAG in s else 1)
if "--revert" in sys.argv:
    if os.path.exists(BAK): shutil.copy2(BAK, P); print("↩️ שוחזר")
    else: print("⚠️ אין גיבוי")
    sys.exit(0)
if TAG in s: print("✅ כבר מוחל"); sys.exit(0)
if "[vt_log]" not in s:
    sys.exit("❌ צריך קודם את vt_log (deploy_vt_log.sh) — לא נגעתי בכלום")
for old, _ in R:
    if s.count(old) != 1:
        sys.exit("❌ main.py לא בגרסה הצפויה — לא נגעתי בכלום:\n   " + old.strip()[:70])
for old, new in R: s = s.replace(old, new, 1)
compile(s, P, "exec")
shutil.copy2(P, BAK)
tmp = P + ".tmp_vtdone"; open(tmp, "w", encoding="utf-8").write(s); shutil.copymode(P, tmp); os.replace(tmp, P)
print("✅ המרה שהסתיימה נשמרת ומוגשת (גיבוי: %s)" % BAK)
