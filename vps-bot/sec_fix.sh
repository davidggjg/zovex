#!/usr/bin/env bash
# ZOVEX · תיקוני אבטחה דחופים. מזהה לבד באיזה שרת הוא רץ. לא מפעיל מחדש את השרת, את האתר,
# את docker, את הקידוד או את הטורנטים, לא נוגע בסיסמה ובהגדרות ה-SSH, ולא מוחק כלום.
#   curl -fsSL <raw>/vps-bot/sec_fix.sh -o /tmp/f.sh && sudo bash /tmp/f.sh [--check]
set -u
D=/opt/zovex-bot; SVC=zovex-bot; CHECK=0; [ "${1:-}" = "--check" ] && CHECK=1
ok(){ echo "✅ $*"; }; bad(){ echo "❌ $*"; }; inf(){ echo "•  $*"; }; die(){ bad "$*"; exit 1; }
[ "$(id -u)" = 0 ] || die "צריך להריץ עם sudo"
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l NEEDRESTART_SUSPEND=1
A(){ apt-get -o DPkg::Lock::Timeout=180 -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold "$@"; }
ver(){ dpkg-query -W -f '${Version}' "$1" 2>/dev/null; }
if systemctl is-active -q $SVC; then echo "── שרת ההזרמה"; else echo "── שרת הקידוד"; fi

# 1. קובצי הסודות: רק ל-root (השירות רץ כ-root, אז שום דבר לא משתנה בשבילו)
if [ -d $D ]; then
  U=$(systemctl show $SVC -p User --value 2>/dev/null)
  if [ -n "$U" ] && [ "$U" != root ]; then inf "zovex-bot לא רץ כ-root, לא נוגע בהרשאות"
  else
    F=(); while IFS= read -r -d '' f; do F+=("$f"); done < <(find $D -maxdepth 2 -type f \( -name '*.session' -o -name '.env' -o -name 'stream_bots*' -o -name '*secret*' -o -name '*_keys*.json' -o -name 'search_bot.json' -o -name 'zv_tokens_cfg.json' \) -perm /077 -print0)
    if [ ${#F[@]} = 0 ]; then ok "קובצי הסודות כבר סגורים"
    elif [ $CHECK = 1 ]; then inf "ייסגרו ${#F[@]} קובצי סודות"
    else chmod go-rwx "${F[@]}" && ok "נסגרו ${#F[@]} קובצי סודות למשתמשים אחרים"; fi
  fi
fi

# 2. SSH והצפנה
apt-get -o DPkg::Lock::Timeout=180 update -qq 2>/dev/null || inf "רענון רשימת העדכונים נכשל חלקית"
P=(); for p in openssh-server openssh-client openssh-sftp-server openssl libssl3; do
  C=$(apt-cache policy $p | awk '/Candidate:/{print $2}'); V=$(ver $p)
  [ -n "$V" ] && [ -n "$C" ] && [ "$C" != "(none)" ] && dpkg --compare-versions "$V" lt "$C" && P+=("$p"); done
if [ ${#P[@]} = 0 ]; then ok "SSH והצפנה כבר מעודכנים ($(ver openssh-server))"
else
  SIM=$(A -s install --only-upgrade "${P[@]}" 2>&1) || die "העדכון לא אפשרי כרגע: $(echo "$SIM" | tail -2)"
  echo "$SIM" | grep -q '^Remv' && die "העדכון היה מסיר תוכנה. לא נגעתי, שלח לי את השורה הזו"
  inf "יעודכנו: $(echo "$SIM" | awk '/^Inst/{print $2}' | tr '\n' ' ')"
  if [ $CHECK = 0 ]; then
    B=/root/ssh-backup-$(date +%Y%m%d-%H%M%S).tgz; tar -czf "$B" -C / etc/ssh 2>/dev/null; chmod 600 "$B"
    A install -y --only-upgrade "${P[@]}" >/tmp/sec_fix.log 2>&1 || { tail -5 /tmp/sec_fix.log; die "העדכון נכשל. החלון הזה עדיין מחובר, אל תסגור אותו ושלח לי את הפלט"; }
    sshd -t || die "הגדרות ה-SSH לא תקינות. אל תסגור את החלון ושלח לי את הפלט (גיבוי: $B)"
    systemctl is-active -q ssh || systemctl start ssh
    systemctl is-active -q ssh && ok "SSH עודכן ופועל ($(ver openssh-server))" || die "SSH לא פועל. אל תסגור את החלון ושלח לי את הפלט"
  fi
fi

# 3. חסימת ניחושי סיסמה
if systemctl is-active -q fail2ban; then ok "חסימת ניחושי סיסמה כבר פועלת"
elif [ $CHECK = 1 ]; then inf "תותקן חסימת ניחושי סיסמה (fail2ban)"
else
  A install -y fail2ban python3-systemd >>/tmp/sec_fix.log 2>&1 || die "התקנת fail2ban נכשלה: $(tail -2 /tmp/sec_fix.log)"
  [ -f /etc/fail2ban/jail.d/zovex.conf ] || cat > /etc/fail2ban/jail.d/zovex.conf <<'J'
# 6 סיסמאות שגויות ב-10 דקות = חסימה לחצי שעה, ואז היא מתבטלת לבד
[sshd]
enabled = true
backend = systemd
maxretry = 6
findtime = 10m
bantime = 30m
J
  fail2ban-client -t >/dev/null 2>&1 || die "הגדרת fail2ban לא תקינה"
  systemctl enable fail2ban >/dev/null 2>&1; systemctl restart fail2ban; sleep 3
  fail2ban-client status sshd >/dev/null 2>&1 && ok "חסימת ניחושי סיסמה פועלת" || bad "fail2ban לא עלה: $(systemctl is-active fail2ban)"
fi

# 4. מידע לבדיקה (קריאה בלבד). מכתובות מוצג רק החצי הראשון
echo; echo "── סימנים חשודים?"
L=$(journalctl -t sshd --since "-30 days" --no-pager -o cat 2>/dev/null)
inf "סיסמאות שגויות ב-30 יום: $(echo "$L" | grep -c 'Failed password')"
inf "כניסות שהצליחו: $(echo "$L" | sed -nE 's/^Accepted ([a-z]+) for ([^ ]+) from ([0-9]+\.[0-9]+)\..*/\2 (\1) \3.x.x/p' | sort | uniq -c | sort -rn | head -8 | awk '{printf "%s ×%s · ", $2" "$3" "$4, $1}')"
inf "משתמשים שיכולים להיכנס: $(awk -F: '$7!~/(nologin|false|sync)$/{print $1}' /etc/passwd | tr '\n' ' ')"
inf "הכי עמוסים: $(ps -eo comm,pcpu --sort=-pcpu --no-headers | head -5 | awk '{printf "%s %s%% · ",$1,$2}')"
inf "תופסים דיסק: $(du -xsh /home /opt /var/lib/docker /var/cache /var/log /root /tmp $D/data/* 2>/dev/null | sort -rh | head -9 | awk '{printf "%s %s · ",$2,$1}')"
inf "דיסק: $(df -h / | awk 'NR==2{print $5" תפוס, "$4" פנוי"}')"
echo; echo "סיימתי."
