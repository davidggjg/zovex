#!/usr/bin/env bash
# ZOVEX · ra_stream: בקשה אחת בכל פעם לכל בוט, 4 בוטים לכל צופה (במקום 3×3).
#
# נמדד בשרת (12/2026), בוט אחד, סרט מ-DC4:
#   1 במקביל: 4.1MB/s · 95% 0.43s · FloodWait 0
#   2 במקביל: 4.7MB/s · 95% 0.25s · FloodWait 8
#   3 במקביל: 3.1MB/s · 95% 2.24s · FloodWait 6   ← ההגדרה הקודמת
#   4 במקביל: 3.8MB/s · 95% 4.91s · FloodWait 14
# מעל בקשה אחת לבוט טלגרם מגביל, והחתיכות מתעכבות 2–5 שניות.
# משנה רק את ‎.env‎ (בלוק מסומן). בלי לגעת בקוד.
#   sudo bash deploy_ra_tune.sh [--rollback]
set -u
DIR=/opt/zovex-bot; ENVF=$DIR/.env; SVC=zovex-bot; API=http://127.0.0.1:8000
die(){ echo "❌ $*" >&2; exit 1; }
wait_up(){ for _ in $(seq 1 80); do curl -fsS -m 3 "$API/ping" >/dev/null 2>&1 && return 0; sleep 3; done; return 1; }
undo(){ sed -i '/^# ra_tune begin$/,/^# ra_tune end$/d' "$ENVF"; }

if [ "${1:-}" = "--rollback" ]; then
  undo; echo "↩️ הוסר מ-.env"
  read -r -p "להפעיל מחדש עכשיו? [y / Enter = אחר כך] " a < /dev/tty
  [ "$a" = "y" ] && { systemctl restart $SVC; wait_up && echo "✅ שוחזר"; }
  exit 0
fi

[ -f "$ENVF" ] || die "לא נמצא $ENVF"
cp "$ENVF" "$ENVF.bak_ra_tune"
undo
for k in STREAM_RA_LANES STREAM_RA_PER_LANE; do
  grep -q "^$k=" "$ENVF" && die "$k כבר מוגדר ב-.env ידנית — לא נגעתי"
done
[ -s "$ENVF" ] && [ -n "$(tail -c1 "$ENVF")" ] && echo >> "$ENVF"
{
  echo "# ra_tune begin"
  echo "STREAM_RA_LANES=4"
  echo "STREAM_RA_PER_LANE=1"
  grep -q '^STREAM_RA_BLOCK_MAX_WAIT=' "$ENVF" || echo "STREAM_RA_BLOCK_MAX_WAIT=12"
  echo "# ra_tune end"
} >> "$ENVF"
echo "נכתב ל-.env:"; sed -n '/^# ra_tune begin$/,/^# ra_tune end$/p' "$ENVF" | sed 's/^/   /'
echo "לפני: $(curl -s -m 5 $API/ra/stats)"
echo
read -r -p "להפעיל מחדש עכשיו? [y = כן / Enter = אחר כך] " ans < /dev/tty
if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
  systemctl restart $SVC || die "restart נכשל"
  if ! wait_up; then
    echo "⚠️ /ping לא ענה — משחזר"; undo; systemctl restart $SVC; die "שוחזר"
  fi
  echo "✅ פעיל: $(curl -s -m 5 $API/ra/stats)"
else
  echo "✅ ייכנס לפעולה בהפעלה הבאה"
fi
echo "בדיקה אחרי ערב של צפיות: curl -s $API/ra/stats   (hedges/streams ו-fallbacks/streams אמורים לרדת)"
