#!/usr/bin/env bash
# ZOVEX · מחזיר לטאב «ייבוא ממאגר» את הכרטיסים שהייבוא החדש הסתיר (העברה אוטומטית, ארכיון). בלי הפעלה מחדש.
#   sudo ZOVEX_REF=<sha> bash fix_import_cards.sh
set -u
DIR=${ZV_DIR:-/opt/zovex-bot}; REF="${ZOVEX_REF:?חסר ZOVEX_REF}"; P=$DIR/admin.html
die(){ echo "❌ $*" >&2; exit 1; }
[ "$EUID" -eq 0 ] || die "צריך sudo"
[ -f "$P" ] && [ -f "$DIR/main.py" ] || die "זה לא שרת ההזרמה"
T=$(mktemp -d) || exit 1; trap 'rm -rf "$T"' EXIT
PY=$DIR/venv_k/bin/python; [ -x "$PY" ] || PY=python3
echo "── ההעברה האוטומטית ──"
"$PY" - "${DATA_DIR:-$DIR/data}/mirror_state.json" "$DIR/main.py" <<'PYE'
import json,sys
if "[mirror2]" not in open(sys.argv[2],encoding="utf-8").read(): print("  לא מותקנת בשרת הזה"); sys.exit()
try: s=json.load(open(sys.argv[1]))
except Exception: print("  מותקנת, אבל עוד לא הוגדרה"); sys.exit()
n=len(s.get("pairs") or [])
print("  %s · %d העברות מוגדרות · מעקב אחרי הודעות חדשות: %s · הועברו עד היום %s"%("פועלת ✅" if s.get("running") and n else "כבויה ⏹",n,"כן" if s.get("live",True) else "לא","{:,}".format(s.get("copied") or 0)))
if not s.get("running") and n: print("  להדלקה: בפאנל ← ייבוא ממאגר ← גיבוי וייבוא ערוצים ← ▶ התחל / המשך")
PYE
echo; echo "── המסך בפאנל ──"
grep -q 'id="imp-old"' "$P" || { echo "  הייבוא החדש לא מותקן, אז הוא לא הסתיר כלום. לא שיניתי כלום."; exit 0; }
for f in fix_import2.py zv_import_panel.html; do curl -fsSL --retry 3 "https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot/$f" -o "$T/$f" || die "ההורדה נכשלה, לא שיניתי כלום"; done
grep -q "\[fix_import2\]" "$DIR/main.py" || die "ההתקנה של הייבוא החדש לא שלמה. לא שיניתי כלום, שלח לי את זה"
run(){ MAIN_PY=$DIR/main.py PANEL_HTML=$P "$PY" -W ignore "$T/fix_import2.py" "$@"; }
run --check && run || die "לא מתאים, לא שיניתי כלום"
"$PY" - "$P" <<'PYE'
import re,sys
h=open(sys.argv[1],encoding="utf-8").read(); v=re.sub(r'<template id="imp-old">.*?</template><!--/imp-old-->',"",h,flags=re.S)
for i,n in (("im_box","הייבוא החדש"),("mirrorCard","העברה אוטומטית מקבוצות וערוצים"),("arCard","ארכיון")):
    if 'id="%s"'%i in h: print("  %s %s"%("✅" if 'id="%s"'%i in v else "❌ עדיין מוסתר:",n))
PYE
echo "  לרענן את הפאנל. לא הייתה הפעלה מחדש."
