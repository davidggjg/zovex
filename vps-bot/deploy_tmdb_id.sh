#!/usr/bin/env bash
# ZOVEX · חיפוש TMDB בפאנל גם לפי מזהה או קישור (למשל 2661), והמזהה נשמר בפריט.
#   sudo ZOVEX_REF=<SHA> bash deploy_tmdb_id.sh [--rollback]
set -u
DIR=/opt/zovex-bot; LIVE=$DIR/main.py; HTML=$DIR/admin.html; SVC=zovex-bot; API=http://127.0.0.1:8000
PY=$DIR/venv_k/bin/python; [ -x "$PY" ] || PY=$DIR/venv/bin/python; [ -x "$PY" ] || PY=python3
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
T=$(mktemp -d /tmp/tmdb_XXXX); trap 'rm -rf "$T"' EXIT
die(){ echo "❌ $*" >&2; exit 1; }
wait_up(){ for _ in $(seq 1 80); do curl -fsS -m 3 "$API/ping" >/dev/null 2>&1 && return 0; sleep 3; done; return 1; }
for f in fix_tmdb_id.py fix_panel_tmdb_id.py; do
  curl -fsSL "https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot/$f" -o "$T/$f" || die "הורדה נכשלה ($f)"
done
if [ "${1:-}" = "--rollback" ]; then
  MAIN_PY=$LIVE "$PY" "$T/fix_tmdb_id.py" --revert
  "$PY" "$T/fix_panel_tmdb_id.py" "$HTML" --revert
  systemctl restart $SVC; wait_up && echo "✅ שוחזר"; exit 0
fi
MAIN_PY=$LIVE "$PY" "$T/fix_tmdb_id.py" --check || die "לא הוחל — שום דבר לא השתנה"
"$PY" "$T/fix_panel_tmdb_id.py" "$HTML" --check || die "לא הוחל — שום דבר לא השתנה"
MAIN_PY=$LIVE "$PY" "$T/fix_tmdb_id.py" || die "השרת לא עודכן"
"$PY" "$T/fix_panel_tmdb_id.py" "$HTML" || die "הפאנל לא עודכן"
echo
echo "עובד אחרי הפעלה מחדש (גיבוי הערוצים והארכיון ימשיכו מאותה נקודה)."
read -r -p "להפעיל מחדש עכשיו? [y = כן / Enter = אחר כך] " ans < /dev/tty
if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
  systemctl restart $SVC || die "restart נכשל"
  if ! wait_up; then
    echo "⚠️ /ping לא ענה — משחזר"
    MAIN_PY=$LIVE "$PY" "$T/fix_tmdb_id.py" --revert
    systemctl restart $SVC; die "שוחזר לגרסה הקודמת"
  fi
  echo "בדיקה (צריך לראות Batman / באטמן):"
  curl -s -m 30 "$API/admin/tmdb?q=2661" | head -c 200; echo
  echo "✅ פעיל. בפאנל: הוספה ← חיפוש TMDB ← כתוב 2661 או הדבק את הקישור."
else
  echo "✅ מוחל ומחכה להפעלה הבאה"
fi
