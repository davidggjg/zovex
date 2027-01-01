#!/usr/bin/env bash
# ZOVEX · השרת לא עונה: תופס תוך חצי דקה למה (רק קורא), ואז שואל אם להפעיל מחדש.
#   sudo bash rescue.sh
set -u
SVC=zovex-bot; API="${API_URL:-http://127.0.0.1:8000}"; OUT=~/zovex-rescue-$(date +%H%M).txt; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
hide(){ sed -uE 's/[0-9]{8,}:[A-Za-z0-9_-]{30,}/<טוקן>/g; s/(sig|token|password|api_key)=[^& "]+/\1=<מוסתר>/gI; s/([0-9]{1,3}\.){3}[0-9]{1,3}/<IP>/g'; }
ping(){ curl -fs -m "${1:-4}" -o /dev/null "$API/ping"; }
P=$(systemctl show -p MainPID --value $SVC 2>/dev/null); P=${P:-0}
{
  echo "━━ $(date '+%d/%m %H:%M:%S') · שירות: $(systemctl is-active $SVC) · רץ מאז: $(systemctl show -p ActiveEnterTimestamp --value $SVC)"
  ping && echo "השרת עונה מבפנים" || echo "❌ השרת לא עונה גם מבפנים"
  echo "עומס: $(cut -d' ' -f1-3 /proc/loadavg) על $(nproc) ליבות · זיכרון: $(free -h | awk '/Mem/{print $3" מתוך "$2", פנוי "$7}') · swap: $(free -h | awk '/Swap/{print $3}')"
  df -h / | awk 'NR==2{print "דיסק: "$5" מלא, פנוי "$4}'
  if [ "$P" != 0 ]; then
    echo "התהליך: $(top -b -n2 -d1 -p "$P" | tail -1 | awk '{print "מעבד "$9"%, זיכרון "$6", מצב "$8}') · קבצים פתוחים: $(ls /proc/$P/fd 2>/dev/null | wc -l) מתוך $(awk '/open files/{print $4}' /proc/$P/limits)"
    echo "חיבורים בתור: $(ss -ltnH 'sport = :8000' | awk '{print $2" מתוך "$3}') · מחוברים: $(ss -tnH state established 'sport = :8000' | wc -l)"
    echo "━━ איפה הקוד עומד"
    timeout 25 python3 -m pip install -q --target "$T/p" py-spy >/dev/null 2>&1 || timeout 25 /opt/zovex-bot/venv/bin/python -m pip install -q --target "$T/p" py-spy >/dev/null 2>&1
    if [ -x "$T/p/bin/py-spy" ]; then for _ in 1 2; do timeout 10 "$T/p/bin/py-spy" dump --pid "$P" 2>&1 | awk '/MainThread/{f=1;print;next} /^Thread/{f=0} f' | head -14; echo "-"; sleep 2; done
    else echo "לא הצלחתי לבדוק"; fi
  fi
  echo "━━ היומן האחרון"; journalctl -u $SVC -n 400 --no-pager -o short-iso 2>/dev/null | grep -vE '"(GET|POST|HEAD|OPTIONS) ' | tail -18 | cut -c12-220
} 2>&1 | hide | tee "$OUT"
echo; echo "נשמר ב-$OUT"
ping 5 && { echo "✅ השרת עונה עכשיו, אין צורך בהפעלה מחדש"; exit 0; }
read -r -p "להפעיל מחדש עכשיו? [y = כן / Enter = לא] " A
[ "$A" = y ] || [ "$A" = Y ] || { echo "לא נגעתי בכלום"; exit 0; }
echo "מפעיל מחדש…"; timeout 120 systemctl restart $SVC
for i in $(seq 60); do sleep 2; ping && { echo "✅ השרת חזר. הבוטים מתחברים תוך כמה דקות"; exit 0; }; done
echo "❌ השרת עוד לא עונה. שלח לי את כל מה שהודפס"; exit 1
