#!/usr/bin/env bash
# ZOVEX · עוצר זריעה ב-qBittorrent, וההורדות ממשיכות.
#
# בזמן ריצה, דרך ה-API — בלי restart. הורדות פתוחות ממשיכות מאיפה שהן,
# קבצים שהושלמו נשארים בדיסק וקישורי /files/ ממשיכים לעבוד.
#
#   • תקרת העלאה כללית: 1KB/s (0 ב-qBittorrent = בלי תקרה, לכן 1 ולא 0)
#   • טורנט שהושלם נעצר מיד (יחס יעד 0, פעולה = השהיה — לא מחיקה!)
#   • כל מה שכבר הושלם ועדיין זורע — נעצר עכשיו
#   • ההגדרות הקודמות נשמרות, ו---revert מחזיר אותן
#
#   sudo bash qbt_stop_seeding.sh            # עצירת זריעה
#   sudo bash qbt_stop_seeding.sh --up 500   # במקום עצירה: תקרה 500KB/s
#   sudo bash qbt_stop_seeding.sh --revert   # חזרה להגדרות הקודמות
set -u
CONF=/home/qbt/.config/qBittorrent/qBittorrent.conf
SAVE=/etc/qbt-prefs-before-stopseed.json
PASSF=/etc/qbt-webui.pass
UP_KB=1; MODE=stop
case "${1:-}" in
  --revert) MODE=revert ;;
  --up) UP_KB="${2:?חסר מספר}"; MODE=cap ;;
esac
die(){ echo "❌ $*" >&2; exit 1; }
[ "$EUID" -eq 0 ] || die "צריך root"
[ -f "$PASSF" ] || die "לא נמצא $PASSF"
PORT=$(grep -oP '^WebUI\\\\Port=\K\d+' "$CONF" 2>/dev/null | head -1); PORT=${PORT:-8080}
B="http://127.0.0.1:$PORT/api/v2"
CK=$(mktemp); trap 'rm -f "$CK"' EXIT
r=$(curl -s -c "$CK" --data-urlencode "username=admin" --data-urlencode "password=$(cat $PASSF)" "$B/auth/login")
[ "$r" = "Ok." ] || die "התחברות ל-qBittorrent נכשלה ($r)"
setp(){ curl -s -b "$CK" --data-urlencode "json=$1" "$B/app/setPreferences" -o /dev/null -w "%{http_code}"; }

if [ "$MODE" = revert ]; then
  [ -f "$SAVE" ] || die "אין הגדרות שמורות ב-$SAVE"
  [ "$(setp "$(cat $SAVE)")" = 200 ] || die "השחזור נכשל"
  for ep in resume start; do curl -s -b "$CK" -d "hashes=all" "$B/torrents/$ep" -o /dev/null; done
  echo "✅ ההגדרות הקודמות הוחזרו והטורנטים חודשו"; exit 0
fi

curl -s -b "$CK" "$B/app/preferences" | python3 -c '
import json,sys; p=json.load(sys.stdin)
keys=["up_limit","max_ratio_enabled","max_ratio","max_ratio_act","max_seeding_time_enabled","max_seeding_time"]
print(json.dumps({k:p[k] for k in keys if k in p}))' > /tmp/qbt_prev.json || die "קריאת ההגדרות נכשלה"
[ -f "$SAVE" ] || { cp /tmp/qbt_prev.json "$SAVE"; chmod 600 "$SAVE"; echo "💾 ההגדרות הקודמות נשמרו ב-$SAVE"; }

UP=$(( UP_KB * 1024 ))
if [ "$MODE" = stop ]; then
  J="{\"up_limit\":$UP,\"max_ratio_enabled\":true,\"max_ratio\":0,\"max_ratio_act\":0}"
else
  J="{\"up_limit\":$UP}"
fi
[ "$(setp "$J")" = 200 ] || die "עדכון ההגדרות נכשל"
echo "✅ תקרת העלאה: ${UP_KB}KB/s"

if [ "$MODE" = stop ]; then
  H=$(curl -s -b "$CK" "$B/torrents/info?filter=completed" | python3 -c '
import json,sys; print("|".join(t["hash"] for t in json.load(sys.stdin) if t.get("amount_left",1)==0))')
  if [ -n "$H" ]; then
    for ep in pause stop; do curl -s -b "$CK" -d "hashes=$H" "$B/torrents/$ep" -o /dev/null; done
    echo "⏸  נעצרה זריעה של $(echo "$H" | tr '|' '\n' | wc -l) טורנטים שהושלמו (הקבצים נשארים)"
  fi
  echo "✅ הורדות פתוחות ממשיכות. כל טורנט שיסתיים ייעצר אוטומטית."
fi
curl -s -b "$CK" "$B/torrents/info" | python3 -c '
import json,sys
for t in json.load(sys.stdin):
    print("  %-12s %3d%%  ↑%dKB/s  %s" % (t["state"], int(t["progress"]*100), t["upspeed"]//1024, t["name"][:50]))'
