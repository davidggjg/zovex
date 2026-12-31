#!/usr/bin/env bash
# ZOVEX · המשך הבדיקה: כניסה אחת לפרטים, המפתחות, ומה מציף את הלוגים. קריאה בלבד.
#   curl -fsSL <raw>/vps-bot/sec_look2.sh | sudo bash -s -- 84.13
set -u
[ "$(id -u)" = 0 ] || { echo "❌ צריך להריץ עם sudo"; exit 1; }
P=${1:-84.13}; [[ $P =~ ^[0-9]{1,3}\.[0-9]{1,3}$ ]] || { echo "❌ תחילת כתובת לא תקינה"; exit 1; }
mask(){ sed -E 's/\b([0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3})\.[0-9]{1,3}\b/\1.x/g; s/[0-9]{7,12}:[A-Za-z0-9_-]{25,}/<טוקן>/g; s#://[^/@ ]+@#://<פרטים>@#g; s/((pass|token|key|secret|sig|hash)[a-z_]*[= :]+)[^ ]+/\1<מוסתר>/Ig; s/\b[A-Fa-f0-9]{32,}\b/<מוסתר>/g' | cut -c1-200; }
main(){
systemctl is-active -q zovex-bot && echo "── שרת ההזרמה" || echo "── שרת הקידוד"
A=$( { timeout 20 zgrep -h 'sshd' /var/log/auth.log*; timeout 20 journalctl -t sshd --since "-60 days" --no-pager; } 2>/dev/null )
echo; echo "── 1. הכניסה מ-$P"
L=$(echo "$A" | grep -F " $P." | sed -E 's/^([A-Z][a-z]{2} +[0-9]+ [0-9:]+) [^ ]+ /\1 /' | sort -u)
[ -z "$L" ] && echo "✅ אין כניסה כזו" || {
  echo "$L" | head -12 | mask | sed 's/^/•  /'
  PIDS=$(echo "$L" | grep Accepted | sed -nE 's/.*sshd\[([0-9]+)\].*/\1/p' | sort -u)
  for p in $PIDS; do echo "$A" | grep "sshd\[$p\]" | grep -E 'session (opened|closed)|Disconnected|subsystem' | sort -u | mask | sed 's/^/     /' | head -5; done
  echo "$L" | grep Accepted | awk '{print $1" "$2" "$3}' | sort -u | head -3 | while read -r t; do
    s=$(date -d "$t" +%s 2>/dev/null) || continue; [ "$s" -gt "$(date +%s)" ] && s=$(date -d "$t last year" +%s)
    echo "•  קבצים שהשתנו בשעתיים שאחרי $t:"
    timeout 40 find /etc /root /usr/local /opt /home /var/spool/cron -xdev \( -path '*/node_modules' -o -path /home/torrents -o -path '*/.cache' -o -path '*/site-packages' -o -path '*/.git' \) -prune -o -type f -newermt "@$((s-60))" ! -newermt "@$((s+7200))" -print 2>/dev/null | head -25 | mask | sed 's/^/     /'
  done; }
echo "•  שעות הכניסות באותו יום מכל הכתובות:"
D=$(echo "$L" | grep Accepted | awk '{printf "%s +%s ",$1,$2}' | head -1 | awk '{print $1" "$2}')
[ -n "$D" ] && echo "$A" | grep -E "^${D/ / } .*Accepted" | sort -u | sed -nE 's/^[A-Za-z]+ +[0-9]+ ([0-9]{2}:[0-9]{2}).* from ([0-9]+\.[0-9]+)\..*/\1 \2/p' | uniq | tr '\n' ' ' | fold -w 180 | sed 's/^/     /'

echo; echo; echo "── 2. כניסות עם מפתח"
for f in /root/.ssh/authorized_keys /home/*/.ssh/authorized_keys; do [ -s "$f" ] && ssh-keygen -lf "$f" 2>/dev/null | awk -v f="$f" -v d="$(stat -c %y "$f" | cut -c1-16)" '{print "•  "f" · "d" · "substr($2,8,8)" "$3}'; done
echo "$A" | grep 'Accepted publickey' | sed -nE 's/^([A-Za-z]+ +[0-9]+ [0-9]{2}:[0-9]{2}).* for ([^ ]+) from ([0-9.]+) .*SHA256:(.{8}).*/\1 \2 \3 \4/p' | sort -u | tail -12 | mask | sed 's/^/•  /'

echo; echo "── 3. rc.local"
[ -f /etc/rc.local ] && grep -vE '^\s*(#|$)' /etc/rc.local | head -12 | mask | sed 's/^/•  /'

echo; echo "── 4. מה מציף את הלוגים"
S=$(tail -n 150000 /var/log/syslog 2>/dev/null)
echo "•  150 אלף השורות האחרונות מכסות מ-$(echo "$S" | head -1 | cut -c1-15) עד $(echo "$S" | tail -1 | cut -c1-15)"
echo "$S" | awk '{t=$5; sub(/\[.*/,"",t); sub(/:$/,"",t); n[t]++; b[t]+=length($0)} END{for(k in n) print b[k],n[k],k}' | sort -rn | head -5 | while read -r b n k; do
  echo "•  $k: $n שורות, $((b/1048576))MB. לדוגמה:"
  echo "$S" | awk -v k="$k" '{t=$5; sub(/\[.*/,"",t); sub(/:$/,"",t); if(t==k){$1=$2=$3=$4=$5=""; gsub(/[0-9]+/,"N"); c[substr($0,1,150)]++}} END{for(x in c) print c[x],x}' | sort -rn | head -3 | mask | sed 's/^/     /'; done
systemctl list-units --type=service --state=activating,failed --no-legend --plain 2>/dev/null | awk '{print $1}' | while read -r u; do echo "•  תקוע: $u · הופעל מחדש $(systemctl show "$u" -p NRestarts --value) פעמים"; done
echo; echo "סיימתי. שום דבר לא השתנה."
}
main
