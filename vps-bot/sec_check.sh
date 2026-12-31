#!/usr/bin/env bash
# ZOVEX · בדיקת אבטחה לשרת. קריאה בלבד: לא מתקינה, לא משנה ולא מפעילה מחדש כלום.
# לא מדפיסה סיסמאות, טוקנים או כתובות IP. אפשר לשלוח את הפלט.
#   curl -fsSL <raw>/vps-bot/sec_check.sh | sudo bash
D=/opt/zovex-bot; SVC=zovex-bot
ok(){ echo "✅ $*"; }; bad(){ echo "❌ $*"; }; inf(){ echo "•  $*"; }
has(){ command -v "$1" >/dev/null 2>&1; }

echo "── 1. השרת והקובץ הראשי"
A=$(getent ahostsv4 zovex.duckdns.org | awk 'NR==1{print $1}')
if [ -n "$A" ] && ip -4 -o addr 2>/dev/null | awk '{print $4}' | cut -d/ -f1 | grep -qxF "$A"; then ok "זה שרת ההזרמה"; HERE=1; else bad "זה לא שרת ההזרמה (הדומיין מצביע לשרת אחר)"; fi
inf "השירות: $(systemctl is-active $SVC 2>/dev/null) · עלה: $(systemctl show $SVC -p ActiveEnterTimestamp --value 2>/dev/null)"
inf "תיקיית העבודה: $(systemctl show $SVC -p WorkingDirectory --value 2>/dev/null)"
if [ -s $D/main.py ]; then ok "main.py קיים ($(stat -c '%s בייט, %y' $D/main.py | cut -c1-36))"; elif [ -z "$HERE" ] && [ ! -d $D ]; then inf "המערכת לא מותקנת בשרת הזה, אז טבעי שאין בו main.py"; else
  bad "main.py חסר. לא להפעיל מחדש את השרת! עותקים שנמצאו:"
  timeout 20 find /opt /root /home /var/backups /tmp -xdev -maxdepth 6 -name 'main.py*' -size +300k 2>/dev/null | xargs -r ls -lat 2>/dev/null | awk '{print "     ",$5,$6,$7,$8,$9}' | head -6
fi

echo; echo "── 2. ספריות פייתון (מול רשימת הפרצות הרשמית)"
PID=$(systemctl show -p MainPID --value $SVC 2>/dev/null); PY=""
[ "${PID:-0}" != 0 ] && PY=$(tr '\0' '\n' </proc/$PID/cmdline 2>/dev/null | head -1)
case "$PY" in *python*) :;; *) PY=$D/venv_k/bin/python; [ -x "$PY" ] || PY=$D/venv/bin/python;; esac
if [ -x "$PY" ]; then timeout 100 "$PY" -I -W ignore - <<'P'
import json, re, ssl, urllib.request
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import distributions
EVIL = {"pyronut", "vlifegram", "vlife-gram", "pyrogram-navy", "pyrogram-styled", "pyrogram-zeeb", "kelragram",
        "sepgram", "pyrogram-kelra", "telegram-helper", "tdata-grabber"}
pk = {re.sub(r"[-_.]+", "-", d.metadata["Name"] or "").lower(): d.version for d in distributions()}
def q(x):
    n, v = x
    try:
        with urllib.request.urlopen(f"https://pypi.org/pypi/{n}/{v}/json", timeout=15) as r:
            vs = json.load(r).get("vulnerabilities") or []
    except Exception as e:
        return n, v, None
    seen, out = set(), []
    for i in vs:
        if i.get("withdrawn"): continue
        ids = set([i["id"]] + (i.get("aliases") or [])); cve = next((a for a in sorted(ids) if a.startswith("CVE")), i["id"])
        if cve not in seen:
            seen.add(cve); out.append((cve, (i.get("fixed_in") or ["?"])[-1]))
    return n, v, out
R = list(ThreadPoolExecutor(8).map(q, sorted(pk.items())))
m = [f"{n} {v}" for n, v, o in R if o is None]; b = [r for r in R if r[2]]
print("  ".join(["• "] + [f"{n} {pk[n]}" for n in ("kurigram", "pyrogram", "fastapi", "starlette", "uvicorn", "httpx", "h11", "python-multipart", "cryptography") if n in pk]))
for n, v, o in b: print(f"❌ {n} {v}: " + ", ".join(f"{c} (תוקן ב-{f})" for c, f in o[:5]) + (f" ועוד {len(o)-5}" if len(o) > 5 else ""))
e = EVIL & set(pk); print("❌ ספריות זדוניות מוכרות: " + ", ".join(e) if e else f"✅ אין ספרייה זדונית מוכרת, מתוך {len(pk)}")
if not b: print("✅ אין פרצות ידועות בספריות שנבדקו")
if m: print("•  לא נבדקו: " + ", ".join(m[:12]))
P
else inf "אין כאן סביבת פייתון של ZOVEX, מדלג"; fi

echo; echo "── 3. מערכת ההפעלה"
. /etc/os-release; inf "$PRETTY_NAME · רשימת העדכונים בשרת רועננה: $(stat -c %y /var/lib/apt/periodic/update-success-stamp /var/lib/apt/lists 2>/dev/null | sort | tail -1 | cut -c1-10)"
v(){ dpkg-query -W -f '${db:Status-Status} ${Version}\n' "$1" 2>/dev/null | awk '$1=="installed"{print $2}' | head -1; }
# הגרסאות המתוקנות של אובונטו 22.04, נכון ל-31.12.2026
chk(){ local V; V=$(v "$1"); [ -z "$V" ] && return
  if [ "$VERSION_ID" != 22.04 ]; then inf "$2: $V"
  elif dpkg --compare-versions "$V" ge "$3"; then ok "$2 מעודכן ($V)"; else bad "$2 ישן: $V, צריך $3"; fi; }
chk nginx "nginx (האתר)" 1.18.0-6ubuntu14.25
chk openssh-server "SSH (הכניסה לשרת)" 1:8.9p1-3ubuntu0.18
chk libssl3 "OpenSSL (הצפנה)" 3.0.2-0ubuntu1.31
P=$( { ls /usr/bin/php[0-9]* /usr/sbin/php-fpm* /usr/local/bin/php 2>/dev/null; dpkg-query -W -f '${db:Status-Status} ${Package}\n' 'php*' 'libapache2-mod-php*' 2>/dev/null | awk '$1=="installed"{print $2}'; } | xargs -r -n1 basename | sort -u | tr '\n' ' ')
[ -z "$P" ] && ok "אין PHP בשרת הזה" || { bad "יש PHP בשרת הזה: $P"; V=$(v php8.1-common); [ -n "$V" ] && chk php8.1-common "PHP" 8.1.2-1ubuntu2.32; }
V=$(v ffmpeg); [ -z "$V" ] && has ffmpeg && V="לא מאובונטו: $(ffmpeg -version 2>/dev/null | awk 'NR==1{print $3}')"
[ -n "$V" ] && case "$V" in *esm*) ok "ffmpeg עם תיקוני Ubuntu Pro ($V)";; 7:4.4*) bad "ffmpeg $V: בלי התיקונים של 2026";; *) inf "ffmpeg $V";; esac
if has qbittorrent-nox; then V=$(timeout 5 qbittorrent-nox --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+(\.[0-9]+)*' | head -1)
  dpkg --compare-versions "${V:-0}" ge 5.2.1 && ok "qBittorrent מעודכן ($V)" || bad "qBittorrent ישן: ${V:-?}, צריך 5.2.1 ומעלה · $(systemctl is-active qbittorrent-nox 2>/dev/null)"; fi
for x in apache2 mysqld mariadbd postgres redis-server mongod docker node java webmin; do has $x && printf '•  מותקן גם: %s %s\n' "$x" "$( { [ $x = java ] && timeout 5 java -version 2>&1 | grep -i version || timeout 5 $x --version 2>/dev/null; } | grep -oE '[0-9]+(\.[0-9]+)+' | head -1)"; done
if has apt-get; then
  N=$(apt-get -s -o Debug::NoLocking=1 upgrade 2>/dev/null | grep '^Inst' | grep -ci security)
  [ "$N" = 0 ] && ok "אין עדכוני אבטחה שמחכים (לפי הבדיקה האחרונה של השרת)" || bad "$N עדכוני אבטחה מחכים: $(apt-get -s -o Debug::NoLocking=1 upgrade 2>/dev/null | grep '^Inst' | grep -i security | awk '{print $2}' | head -12 | tr '\n' ' ')"
fi
systemctl is-enabled unattended-upgrades >/dev/null 2>&1 && ok "עדכוני אבטחה אוטומטיים פועלים" || bad "עדכוני אבטחה אוטומטיים כבויים"
[ -f /var/run/reboot-required ] && inf "עדכון שהותקן מחכה להפעלה מחדש של השרת"

echo; echo "── 4. כניסה לשרת ורשת"
S=$(sshd -T 2>/dev/null); g(){ echo "$S" | awk -v k="$1" '$1==k{print $2;exit}'; }
inf "SSH: root=$(g permitrootlogin) סיסמה=$(g passwordauthentication) · מפתחות מורשים: $(grep -cE '^(ssh|ecdsa|sk)-' /root/.ssh/authorized_keys 2>/dev/null || true)"
systemctl is-active fail2ban >/dev/null 2>&1 && ok "fail2ban פועל · חסומים עכשיו: $(fail2ban-client status sshd 2>/dev/null | awk -F: '/Currently banned/{print $2+0}')" || bad "fail2ban לא פועל: אפשר לנחש סיסמת SSH בלי הגבלה"
if has ufw && ufw status 2>/dev/null | grep -q '^Status: active'; then ok "חומת אש פעילה"; else bad "חומת אש כבויה"; fi
inf "פתוח לעולם: $(ss -Htlnp 2>/dev/null | awk '$4!~/^(127\.|\[::1\])/{n=split($4,a,":"); p=$0; sub(/.*users:\(\("/,"",p); sub(/".*/,"",p); print a[n]"("p")"}' | sort -un | tr '\n' ' ')"

echo; echo "── 5. הרשאות והגבלות"
U=$(systemctl show $SVC -p User --value 2>/dev/null); [ -d $D ] || U="-"; [ "$U" = - ] || { [ -z "$U" ] || [ "$U" = root ] && bad "zovex-bot רץ כ-root" || ok "zovex-bot רץ כ-$U"; }
W=$(find $D -maxdepth 2 \( -name '*.session' -o -name '.env' -o -name 'stream_bots*' -o -name '*secret*' -o -name '*_keys*.json' -o -name 'search_bot.json' -o -name 'zv_tokens_cfg.json' \) -perm /044 2>/dev/null | xargs -r -n1 basename | sort -u | tr '\n' ' ')
[ -z "$W" ] && ok "קובצי הסודות סגורים למשתמשים אחרים" || bad "קובצי סודות שכל משתמש בשרת יכול לקרוא: $W"
has nginx && { T=$(nginx -T 2>/dev/null); inf "nginx: הגבלת קצב $(echo "$T" | grep -cE '^\s*limit_req ') · הגבלת חיבורים $(echo "$T" | grep -cE '^\s*limit_conn ') · מודול mp4 $(echo "$T" | grep -cE '^\s*mp4;')"; }
inf "זיכרון: $(free -h | awk '/^Mem/{print $3" מתוך "$2}') · דיסק: $(df -h / | awk 'NR==2{print $5" תפוס, "$4" פנוי"}') · עומס: $(cut -d' ' -f1-3 /proc/loadavg)"
echo; echo "סיימתי. שום דבר לא השתנה."
