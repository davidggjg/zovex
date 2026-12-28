#!/usr/bin/env python3
# ZOVEX · דף הטורנטים: קישור "הורדה" רק לטורנט שבאמת הסתיים.
#
# הבאג: pct = Math.round(progress*100) — טורנט ב-99.5% הוצג כ-100% וקיבל
# קישור הורדה בזמן שהוא עוד יורד. ובטורנט שכן הסתיים הוצג "נותרו 230 שע׳"
# (זה ה-ETA של qBittorrent לזריעה עד יחס היעד), כך שנראה שהוא עוד מוריד.
#
# עכשיו "הושלם" = progress מלא, amount_left == 0, מצב זריעה (לא בודק/מעביר/
# שגיאה) והקובץ כבר בתיקיית complete. האחוז מעוגל למטה. משנה רק את הדף —
# qBittorrent ו-nginx לא מופעלים מחדש, ההורדות והזריעה ממשיכות, הקישורים זהים.
#   python3 fix_qbt_done.py [index.html|qbt_hebrew_ui.sh] [--check|--revert]
import os, shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/qbt-ui/index.html"
BAK = P + ".bak_qbt_done"
TAG = "[fix_qbt_done]"
R = [
("""    const pct = Math.round(t.progress * 100);
    const done = pct >= 100;""",
"""    // [fix_qbt_done] "הושלם" רק כשבאמת אין מה להוריד והקובץ כבר במקומו.
    const pct = Math.floor((t.progress || 0) * 100);
    const done = (t.progress || 0) >= 1 && (t.amount_left || 0) === 0 &&
      UP_STATES.has(t.state) &&
      String(t.content_path || '').startsWith('/home/torrents/complete/');"""),
("""    const e = eta(t.eta);""",
"""    const e = done ? '' : eta(t.eta);"""),
("""const STATE = {""",
"""const UP_STATES = new Set(['uploading','forcedUP','stalledUP','queuedUP','pausedUP','stoppedUP']);
const STATE = {"""),
("""  queuedUP: 'הושלם', pausedUP: 'הושלם', pausedDL: 'מושהה',""",
"""  queuedUP: 'הושלם', pausedUP: 'הושלם', pausedDL: 'מושהה',
  stoppedUP: 'הושלם', stoppedDL: 'מושהה',"""),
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
    if s.count(old) != 1: sys.exit("❌ לא נמצא בדף בגרסה הצפויה — לא נגעתי בכלום:\n" + old.strip()[:60])
for old, new in R: s = s.replace(old, new, 1)
shutil.copy2(P, BAK)
tmp = P + ".tmp_qd"; open(tmp, "w", encoding="utf-8").write(s); shutil.copymode(P, tmp); os.replace(tmp, P)
print("✅ עודכן (גיבוי: %s) — רענן את הדף" % BAK)
