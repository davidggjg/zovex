#!/usr/bin/env bash
# ZOVEX · חיבור הורדה אחד לכל בוט במקום 4 (321 חיבורים פתוחים לטלגרם → ~90).
#
# נמדד בשרת (12/2026): ~45 ניתוקים בדקה; ב-25 מתוך 29 טלגרם הוא שסגר את החיבור.
# 42 בוטים × (חיבור רגיל + 4 חיבורי הורדה) = 321 חיבורים מכתובת אחת.
# בבדיקה, חיבור אחד לבוט נותן את מלוא המהירות שטלגרם מרשה לבוט (~4MB/s).
# משנה רק את ‎.env‎ (בלוק מסומן). בלי לגעת בקוד.
#   sudo bash deploy_media_conns.sh [--rollback]
set -u
DIR=/opt/zovex-bot; ENVF=$DIR/.env; SVC=zovex-bot; API=http://127.0.0.1:8000
die(){ echo "❌ $*" >&2; exit 1; }
wait_up(){ for _ in $(seq 1 80); do curl -fsS -m 3 "$API/ping" >/dev/null 2>&1 && return 0; sleep 3; done; return 1; }
undo(){ sed -i '/^# media_conns begin$/,/^# media_conns end$/d' "$ENVF"; }

if [ "${1:-}" = "--rollback" ]; then
  undo; echo "↩️ הוסר מ-.env"
  read -r -p "להפעיל מחדש עכשיו? [y / Enter = אחר כך] " a < /dev/tty
  [ "$a" = "y" ] && { systemctl restart $SVC; wait_up && echo "✅ שוחזר"; }
  exit 0
fi

[ -f "$ENVF" ] || die "לא נמצא $ENVF"
cp "$ENVF" "$ENVF.bak_media_conns"
undo
for k in STREAM_MEDIA_CONNS; do
  grep -q "^$k=" "$ENVF" && die "$k כבר מוגדר ב-.env ידנית — לא נגעתי"
done
[ -s "$ENVF" ] && [ -n "$(tail -c1 "$ENVF")" ] && echo >> "$ENVF"
{
  echo "# media_conns begin"
  echo "STREAM_MEDIA_CONNS=1"
  echo "# media_conns end"
} >> "$ENVF"
echo "נכתב ל-.env:"; sed -n '/^# media_conns begin$/,/^# media_conns end$/p' "$ENVF" | sed 's/^/   /'
echo "ניתוקים בדקה האחרונה (לפני): $(journalctl -u $SVC --since '1 min ago' | grep -c 'null packet')"
echo
read -r -p "להפעיל מחדש עכשיו? [y = כן / Enter = אחר כך] " ans < /dev/tty
if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
  systemctl restart $SVC || die "restart נכשל"
  if ! wait_up; then
    echo "⚠️ /ping לא ענה — משחזר"; undo; systemctl restart $SVC; die "שוחזר"
  fi
  echo "✅ פעיל. חיבורים לטלגרם עכשיו: $(ss -tn state established | grep -cE '149\.154\.|91\.108\.')"
else
  echo "✅ ייכנס לפעולה בהפעלה הבאה"
fi
echo "בדיקה בעוד 10 דקות: journalctl -u $SVC --since '5 min ago' | grep -c 'null packet'   (היה ~225 ב-5 דקות)"
