#!/usr/bin/env bash
# ZOVEX · משתיק את מה שמציף את הלוגים, ומפנה את המקום שהם תפסו. מתאים לשני השרתים.
# לא מפעיל מחדש את האתר, הבוטים, הקידוד או הטורנטים. לוגים ישנים נדחסים ולא נמחקים.
#   sudo bash srv_quiet.sh [--check | --revert]
set -u
[ "$(id -u)" = 0 ] || { echo "❌ צריך להריץ עם sudo"; exit 1; }
M=${1:-}; R=/etc/rsyslog.d/10-zovex-quiet.conf; J=/etc/systemd/journald.conf.d/zovex.conf; ST=/etc/zovex-quiet.mkvtool; AR=/var/log/zv-archive
ok(){ echo "✅ $*"; }; bad(){ echo "❌ $*"; }; inf(){ echo "•  $*"; }
mask(){ sed -E 's#(bot)?[0-9]{6,12}:[A-Za-z0-9_-]{20,}#<טוקן>#g; s/\b([0-9]{1,3}\.[0-9]{1,3})\.[0-9]{1,3}\.[0-9]{1,3}\b/\1.x.x/g; s#://[^/@ ]+@#://<פרטים>@#g; s/\+?[0-9]{9,}/<מספר>/g; s/\b[A-Fa-f0-9]{32,}\b/<מוסתר>/g' | cut -c1-190; }
MAIN=0; systemctl is-active -q zovex-bot && MAIN=1
[ $MAIN = 1 ] && echo "── שרת ההזרמה" || echo "── שרת הקידוד"
pre(){ rsyslogd -N1 >/dev/null 2>&1; }

if [ "$M" = --revert ]; then
  rm -f "$R" "$J"; systemctl restart rsyslog; [ -f $ST ] && { systemctl enable --now mkvtool >/dev/null 2>&1; rm -f $ST; inf "mkvtool הופעל שוב"; }
  ok "הוחזר לקדמותו. הלוגים הדחוסים נשארו ב-$AR"; exit 0; fi
F0=$(df --output=avail -B1M / | tail -1)

# 1. mkvtool שקורס בלולאה
N=$(systemctl show mkvtool -p NRestarts --value 2>/dev/null); N=${N:-0}
A=0; [ "$(systemctl is-active mkvtool)" = active ] && A=$(( $(cut -d. -f1 /proc/uptime) - $(systemctl show mkvtool -p ActiveEnterTimestampMonotonic --value)/1000000 ))
if [ "$N" -gt 100 ] && [ "$A" -lt 600 ]; then       # קרס הרבה, ולא יציב כבר 10 דקות
  inf "mkvtool קרס $N פעמים. השגיאה: $(journalctl -u mkvtool -n 300 --no-pager -o cat 2>/dev/null | grep -E '^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)*(Error|\.[A-Z][A-Za-z]+): |❌|Telegram says' | tail -1 | mask)"
  if [ "$M" = --check ]; then inf "ייעצר"; else touch $ST; systemctl disable --now mkvtool >/dev/null 2>&1; [ "$(systemctl is-active mkvtool)" = inactive ] || systemctl reset-failed mkvtool 2>/dev/null; ok "mkvtool נעצר"; fi
fi

# 2. השתקה. ביומן של systemd הכול ממשיך להישמר, רק בלי העותק השני ב-syslog
if [ "$M" != --check ]; then
  if [ -d /etc/rsyslog.d ] && command -v rsyslogd >/dev/null; then
    T=$(mktemp); cat > "$T" <<'C'
# ZOVEX: הודעות שגרה שחוזרות אלפי פעמים. הסרה: srv_quiet.sh --revert
if $programname == 'warp-svc' and $msg contains 'DEBUG' then stop
if $programname == 'python' and $msg contains '| INFO |' then stop
# שורות שיש בהן טוקן של בוט לא נכתבות לקובץ
if $msg contains 'api.telegram.org/bot' then stop
C
    if ! cmp -s "$T" "$R"; then cp "$T" "$R"; chmod 644 "$R"
      if pre; then systemctl restart rsyslog; sleep 1; systemctl is-active -q rsyslog && ok "ההודעות החוזרות הושתקו" || { rm -f "$R"; systemctl restart rsyslog; bad "ההשתקה לא עבדה, הוחזר"; }
      else rm -f "$R"; bad "ההגדרה לא תקינה, הוחזר"; fi
    else ok "ההודעות החוזרות כבר מושתקות"; fi; rm -f "$T"
  fi
  mkdir -p "${J%/*}"; printf '[Journal]\nSystemMaxUse=1G\n' > "$J"   # נכנס לתוקף בהפעלה מחדש הבאה של השרת

  # 3. דחיסת הלוגים הישנים
  mkdir -p $AR; chmod 750 $AR; D=$(date +%Y%m%d-%H%M%S)
  for f in /var/log/syslog.1 /var/log/syslog; do
    S=$(stat -c %s "$f" 2>/dev/null || echo 0); [ "$S" -lt 104857600 ] && continue
    A=$(df --output=avail -B1 / | tail -1); [ "$A" -lt $((S/3 + 1073741824)) ] && { inf "אין מספיק מקום לדחוס את $f, מדלג"; continue; }
    inf "דוחס $f ($(numfmt --to=iec "$S")), זה יכול לקחת כמה דקות..."
    O=$AR/$(basename "$f")-$D.gz
    if nice -n19 ionice -c3 gzip -1 -c "$f" > "$O" 2>/dev/null && gzip -t "$O"; then chmod 640 "$O"; if [ "$f" = /var/log/syslog ]; then : > "$f"; else rm -f "$f"; fi
    else rm -f "$O"; bad "הדחיסה נכשלה, הקובץ נשאר כמו שהוא"; fi
  done
  journalctl --vacuum-size=1G >/dev/null 2>&1
  ok "התפנו $(( ($(df --output=avail -B1M / | tail -1)-F0)/1024 ))GB · דיסק: $(df -h / | awk 'NR==2{print $5" תפוס, "$4" פנוי"}')"
fi

# 4. מידע להמשך (קריאה בלבד)
echo; echo "── למה זה נתקע"
for u in certbot unattended-upgrades; do [ "$(systemctl is-failed $u 2>/dev/null)" = failed ] && inf "$u: $(journalctl -u $u -n 60 --no-pager -o cat 2>/dev/null | grep -iE 'error|fail|unable|exception|could not' | tail -3 | mask | tr '\n' '|')"; done
if command -v certbot >/dev/null; then timeout 30 certbot certificates 2>/dev/null | grep -E 'Domains|Expiry' | sed -E 's/^ +//; s/\(VALID/(תקף/' | mask | sed 's/^/•  /'; fi
U=$(journalctl --since "-10 min" --no-pager -o verbose 2>/dev/null | awk '/^ +_SYSTEMD_UNIT=/{u=$1} /MESSAGE=.*api\.telegram\.org\/bot/{m=1} /^[A-Z][a-z][a-z] /{if(m)print u; m=0; u=""} END{if(m)print u}' | sort | uniq -c | sort -rn | head -4 | sed 's/_SYSTEMD_UNIT=//' | awk '{printf "%s ",$2}'); [ -n "$U" ] && inf "כותב טוקן ליומן: $U"
if [ $MAIN = 1 ]; then
  echo; echo "── חיבורי טלגרם של השרת (10 דקות אחרונות)"
  L=$(journalctl -u zovex-bot --since "-10 min" --no-pager -o cat 2>/dev/null)
  inf "סך הכול $(echo "$L" | wc -l) שורות"
  echo "$L" | sed -E 's/^[0-9-]+ [0-9:,]+ \| //' | mask | sed -E 's/[0-9]+(\.[0-9]+)*/N/g' | cut -c1-140 | sort | uniq -c | sort -rn | head -22 | sed 's/^/  /'
  for p in media-auth/stats; do echo "•  $p: $(curl -s -m 5 http://127.0.0.1:8000/$p | mask)"; done
fi
echo; echo "סיימתי."
