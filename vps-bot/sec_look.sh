#!/usr/bin/env bash
# ZOVEX · חיפוש סימני פריצה ומה תופס מקום. קריאה בלבד: לא משנה, לא מוחק ולא עוצר כלום.
# כתובות IP, טוקנים וסיסמאות מוסתרים בפלט.
#   curl -fsSL <raw>/vps-bot/sec_look.sh | sudo bash
set -u
[ "$(id -u)" = 0 ] || { echo "❌ צריך להריץ עם sudo"; exit 1; }
T(){ timeout "$@" 2>/dev/null; }
mask(){ sed -E 's/\b([0-9]{1,3}\.[0-9]{1,3})\.[0-9]{1,3}\.[0-9]{1,3}\b/\1.x.x/g; s/[0-9]{7,12}:[A-Za-z0-9_-]{25,}/<טוקן>/g; s#://[^/@ ]+@#://<פרטים>@#g; s/((pass|token|key|secret|sig|hash)[a-z_]*[= :]+)[^ ]+/\1<מוסתר>/Ig; s/\b[A-Fa-f0-9]{32,}\b/<מוסתר>/g' | cut -c1-190; }
main(){
systemctl is-active -q zovex-bot && echo "── שרת ההזרמה" || echo "── שרת הקידוד"

echo; echo "── 1. מי יכול להיכנס"
echo "•  משתמשים עם הרשאת root: $(awk -F: '$3==0{print $1}' /etc/passwd | tr '\n' ' ')"
while IFS=: read -r u _ id _ _ h sh; do
  [ "$u" = root ] && continue
  case "$sh" in */nologin|*/false|*/sync) continue;; esac
  p=$(passwd -S "$u" 2>/dev/null | awk '{print $2}'); [ "$p" = P ] && p="יש סיסמה" || p="בלי סיסמה"
  sudo -l -U "$u" 2>/dev/null | grep -q 'may run' && s="יש לו sudo" || s="בלי sudo"
  echo "•  $u (מספר $id): נוצר $(stat -c %w "$h" 2>/dev/null | cut -c1-16) · $p · $s · קבוצות: $(id -nG "$u")"
  echo "     כניסה אחרונה: $(lastlog -u "$u" 2>/dev/null | tail -1 | mask) · תהליכים עכשיו: $(ps -u "$u" -o comm= | sort | uniq -c | awk '{print $2"×"$1}' | tr '\n' ' ')"
  echo "     בתיקייה שלו: $(ls -A "$h" 2>/dev/null | head -14 | tr '\n' ' ')"
done < /etc/passwd
sshd -T 2>/dev/null | grep -E '^(authorizedkeysfile|authorizedkeyscommand) ' | sed 's/^/•  /'
for f in /root/.ssh/authorized_keys /root/.ssh/authorized_keys2 /home/*/.ssh/authorized_keys /var/lib/*/.ssh/authorized_keys; do
  [ -s "$f" ] && ssh-keygen -lf "$f" 2>/dev/null | awk -v f="$f" -v d="$(stat -c %y "$f" | cut -c1-16)" '{k=$2; $1=$2=""; print "•  מפתח ב-"f" (שונה "d"): "substr(k,8,8)" "$0}'; done

echo; echo "── 2. כניסות שהצליחו (שעון UTC)"
L=$(T 25 journalctl -t sshd -t sshd-session --since "-60 days" --no-pager -o short-iso | grep 'Accepted '; T 15 zgrep -h 'sshd.*Accepted ' /var/log/auth.log* )
echo "$L" | sed -nE 's/^([0-9]{4}-[0-9-]+|[A-Z][a-z]{2} +[0-9]+)[T ]([0-9]{2}:[0-9]{2}).*Accepted ([a-z]+) for ([^ ]+) from ([0-9]+\.[0-9]+)\.[^ ]+ port ([0-9]+)[^:]*:?( [A-Z0-9-]+ SHA256:(.{8}))?.*/\6 \1 \2 \4 \3 \5.x.x \8/p' | sort -u -k1,1 | cut -d' ' -f2- | sort | awk '{d=$1; m=$0; sub(/ [0-9][0-9]:[0-9][0-9]/,"",m); if(!(m in c)){o[++n]=m} c[m]++} END{for(i=1;i<=n;i++) print "•  "o[i]" ×"c[o[i]]}' | tail -30
echo "•  היומן מתחיל ב: $(T 10 journalctl --no-pager -o short-iso | head -1 | cut -c1-16)"

echo; echo "── 3. דברים שרצים לבד"
[ -s /etc/ld.so.preload ] && echo "❌ יש ld.so.preload: $(cat /etc/ld.so.preload)" || echo "✅ אין ld.so.preload"
BAD=$(T 40 dpkg --verify openssh-server openssh-client coreutils procps sudo login passwd libpam-modules libpam-modules-bin libpam-runtime iproute2 systemd bash curl cron 2>/dev/null | awk '$1 ~ /5/ && $2!="c" && $NF ~ /\/s?bin\/|\/lib\// {print $NF}' | head -12 | tr '\n' ' ')
[ -z "$BAD" ] && echo "✅ קובצי המערכת מקוריים, לא הוחלפו" || echo "❌ קובצי מערכת שונו: $BAD"
for u in $(cut -d: -f1 /etc/passwd); do crontab -l -u "$u" 2>/dev/null | grep -vE '^\s*(#|$)' | sed "s/^/•  cron של $u: /" | mask; done
for f in /etc/cron.d/* /etc/cron.hourly/* /etc/cron.daily/* /etc/rc.local /etc/profile.d/*; do [ -f "$f" ] && ! dpkg -S "$f" >/dev/null 2>&1 && echo "•  קובץ שלא מאובונטו: $f ($(stat -c %y "$f" | cut -c1-10))"; done
for f in $(find /etc/systemd/system /usr/local/lib/systemd /root/.config/systemd /home/*/.config/systemd -type f \( -name '*.service' -o -name '*.timer' \) 2>/dev/null); do
  echo "$(stat -c %y "$f" | cut -c1-10) $(basename "$f") $(systemctl is-active "$(basename "$f")" 2>/dev/null) $(grep -m1 '^ExecStart=' "$f" | cut -d= -f2- | awk '{print $1,$2,$3}')"; done | sort -r | mask | sed 's/^/•  /' | head -45

echo; echo "── 4. תהליכים"
for p in /proc/[0-9]*; do x=$(readlink "$p/exe" 2>/dev/null) || continue
  case "$x" in *"(deleted)"*|/tmp/*|/var/tmp/*|/dev/shm/*) echo "❗ $(cat "$p/comm") רץ מ: $x";; esac; done | sort | uniq -c | awk '{n=$1;$1="";print $0" ×"n}' | head -12
one(){ local p=$1; echo "•  $(ps -o user=,lstart=,pcpu= -p "$p" | awk '{print $1" · מאז "$3" "$4" "$5" · "$NF"%"}') · $(cat /proc/"$p"/comm) · $(readlink /proc/"$p"/exe) · תיקייה: $(readlink /proc/"$p"/cwd) · שירות: $(sed -n 's#^0::.*/##p' /proc/"$p"/cgroup | head -1)" | mask; }
{ pgrep -f 'zovex-next'; ps -eo pid= --sort=-pcpu | head -9; pgrep -u claude 2>/dev/null | head -4; } | awk '$1 && !s[$1]++{print $1}' | while read -r p; do [ -e /proc/"$p"/exe ] && one "$p"; done
echo "•  פתוח לעולם: $(ss -H -ltnp | awk '/users:/ && $4 !~ /^(127\.|\[::1\])/{n=split($4,a,":"); q=$0; sub(/.*users:\(\("/,"",q); sub(/".*/,"",q); print a[n]"("q")"}' | sort -u | tr '\n' ' ')"
echo "•  לאן השרת מחובר (הכי הרבה): $(ss -H -tnp state established | awk '/users:/ {q=$0; sub(/.*users:\(\("/,"",q); sub(/".*/,"",q); n=split($4,a,":"); print q"→:"a[n]}' | grep -vE ':[0-9]{5}$' | sort | uniq -c | sort -rn | head -8 | awk '{printf "%s ×%s · ",$2,$1}')"

echo; echo "── 5. מה תופס את הדיסק"
for d in /tmp /root /var/log /var/cache /opt /home; do echo "•  $d:"
  T 30 du -xs "$d"/* "$d"/.[!.]* | sort -rn | head -5 | while IFS=$'\t' read -r k f; do [ "$k" -lt 102400 ] && continue; echo "     $(numfmt --to=iec $((k*1024))) $f (שונה $(stat -c %y "$f" 2>/dev/null | cut -c1-10))"; done; done | mask
echo; echo "סיימתי. שום דבר לא השתנה."
}
main
