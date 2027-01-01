#!/usr/bin/env bash
# ZOVEX · פאנל: שם באנגלית מ-TMDB גם לסדרות, במקום תעתיק של העברית. בלי הפעלה מחדש.
# אחר כך מתקן ברקע את הכתובות של מה שכבר באתר, ושומר לבד בסוף (רק זיהוי ודאי, עם גיבוי ו---undo).
#   sudo ZOVEX_REF=<SHA> bash deploy_series_en.sh [--rollback]
set -u
DIR=${ZV_DIR:-/opt/zovex-bot}; PANEL=$DIR/admin.html
RAW="${RAW_URL:-https://raw.githubusercontent.com/davidggjg/zovex/${ZOVEX_REF:-}/vps-bot}"
die(){ echo "❌ $*" >&2; exit 1; }
[ -f "$PANEL" ] || die "לא נמצא $PANEL — זה לא שרת ההזרמה"
[ -n "${ZOVEX_REF:-}${RAW_URL:-}" ] || die "חסר ZOVEX_REF"
T=$(mktemp -d) || die "אין מקום לקובץ זמני"; trap 'rm -rf "$T"' EXIT
for f in fix_panel_en_slug.py fix_names_en.py; do
  curl -fsSL -m 40 "$RAW/$f" -o "$T/$f" && python3 -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$T/$f" || die "ההורדה של $f נכשלה — לא נגעתי בכלום"
done
if [ "${1:-}" = "--rollback" ]; then
  python3 "$T/fix_panel_en_slug.py" "$PANEL" --revert || die "הפאנל לא הוחזר"
  echo "להחזיר גם כתובות ששמרת: sudo python3 ~/zv-names.py --undo"; exit 0
fi
echo "① הפאנל"; python3 "$T/fix_panel_en_slug.py" "$PANEL" || die "הפאנל לא השתנה"
python3 "$T/fix_panel_en_slug.py" "$PANEL" --check >/dev/null || die "הבדיקה אחרי ההתקנה נכשלה"
echo; echo "② מה שכבר באתר: ברקע, ונשמר לבד בסוף"
install -m 644 "$T/fix_names_en.py" ~/zv-names.py
if [ -r /dev/tty ] && : 2>/dev/null </dev/tty; then python3 ~/zv-names.py --bg < /dev/tty; else python3 ~/zv-names.py --bg < /dev/null; fi
