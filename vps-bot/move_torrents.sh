#!/usr/bin/env bash
# ZOVEX · העברת הטורנטים (qBittorrent + הקבצים) לשרת אחר. האתר נשאר כאן, באותה כתובת.
#
# מריצים בשרת ההזרמה, כ-root:
#   sudo bash move_torrents.sh                              # בדיקה → העתקה → החלפה (שואל לפני)
#   sudo bash move_torrents.sh --status                     # מה המצב
#   sudo bash move_torrents.sh --rollback                   # חזרה לשרת הזה
#   sudo bash move_torrents.sh --cleanup                    # מחיקת העותק הישן כאן (שואל לפני)
#
# איך זה בנוי:
#   • בשרת השני רצים qBittorrent ושרת קבצים קטן, ושניהם מאזינים רק על 127.0.0.1.
#   • מכאן יוצאת אליו מנהרת SSH קבועה (zovex-torrents-tunnel). הפורט המקומי 8080 נשאר
#     הכתובת של qBittorrent, כך שהדף וה-nginx ממשיכים לעבוד. לא נפתח שום פורט ניהול.
#   • למפתח שנשאר בשרת הזה מותר רק לפתוח את שני הפורטים האלה. אין לו כניסה לשרת השני.
#   • הנתיבים זהים (/home/torrents) וגם קובצי ההתקדמות עוברים, ולכן לא מורידים מחדש.
#   • אף טורנט לא רץ בשני השרתים יחד: כאן נעצר לפני ששם מתחיל.
#   • הקבצים כאן לא נמחקים עד --cleanup.
set -uo pipefail
umask 077

REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
RAW="${ZOVEX_RAW:-https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot}"
BW="${BW:-20}"                              # תקרת ההעתקה, MB לשנייה (הצופים באותו קו). 0 = בלי תקרה
CFG=/etc/zovex-torrents; RUN=/run/zovex-torrents
DL=/home/torrents; QH=/home/qbt; CONF_REL=.config/qBittorrent/qBittorrent.conf
SNIP=/etc/nginx/snippets/qbt-ui.conf
TUN=zovex-torrents-tunnel; FILES=zovex-torrents-files
QUNIT=/etc/systemd/system/qbittorrent-nox.service
LOCALSVC="qbt-diskguard.timer qbt-noseed qbittorrent-nox"

ok(){ printf '  ✓ %s\n' "$*"; }
info(){ printf '  • %s\n' "$*"; }
step(){ printf '\n── %s ──\n' "$*"; }
die(){ printf '\n❌ %s\n' "$*" >&2; exit 1; }
ask(){ local a; read -r -p "$1 " a < /dev/tty || a=""; printf %s "$a"; }
[ "$EUID" -eq 0 ] || die "צריך להריץ עם sudo"
mkdir -p "$CFG" "$RUN"
exec 9> "$RUN/lock"; flock -n 9 || die "הסקריפט כבר רץ בחלון אחר"

# ── עזרים ─────────────────────────────────────────────────────────────────
HOST=""; SUSER=root; SPORT=22; QP=""; FP=""; LFP=""; MOVED=0
# shellcheck disable=SC1091
[ -f "$CFG/env" ] && . "$CFG/env"
save_cfg(){ printf '%s=%q\n' HOST "$HOST" SUSER "$SUSER" SPORT "$SPORT" QP "$QP" FP "$FP" LFP "$LFP" MOVED "$MOVED" > "$CFG/env"; }
SSHO=(-o "ControlPath=$RUN/ssh" -o "UserKnownHostsFile=$CFG/known_hosts" -o StrictHostKeyChecking=accept-new
      -o ConnectTimeout=15 -o ServerAliveInterval=15 -o ServerAliveCountMax=8)
SUDO=""
R(){ ssh -n "${SSHO[@]}" -p "$SPORT" "$SUSER@$HOST" "$SUDO $*" 9>&-; }          # פקודה בודדת
RS(){ ssh "${SSHO[@]}" -p "$SPORT" "$SUSER@$HOST" "$SUDO bash -s -- $*" 9>&-; }   # סקריפט מ-stdin

connect(){
  ssh "${SSHO[@]}" -p "$SPORT" -O check "$SUSER@$HOST" >/dev/null 2>&1 && ok "מחובר ל-$HOST" || {
    echo "  מתחבר ל-$SUSER@$HOST. אם תתבקש, הקלד את הסיסמה של השרת *השני* (לא תוצג ולא נשמרת):"
    ssh "${SSHO[@]}" -o ControlMaster=yes -o ControlPersist=12h -o NumberOfPasswordPrompts=3 \
        -p "$SPORT" -fN "$SUSER@$HOST" < /dev/tty 9>&- || die "ההתחברות לשרת השני נכשלה. שום דבר לא השתנה"
    ok "מחובר ל-$HOST"
  }
  [ "$SUSER" = root ] || SUDO="sudo -n"
  [ "$(R id -u 2>/dev/null)" = 0 ] || die "אין הרשאת root בשרת השני. התחבר כ-root"
}

# API של qBittorrent. qapi <פורט> → שורות "hash<TAB>state<TAB>amount_left"
qapi_py(){ cat <<'PY'
import http.cookiejar, json, sys, urllib.parse, urllib.request
port, what = sys.argv[1], sys.argv[2]
B = f"http://127.0.0.1:{port}/api/v2"
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def c(p, d=None):
    with op.open(B + p, urllib.parse.urlencode(d).encode() if d is not None else None, timeout=15) as r:
        return r.read().decode()
if "Fails" in c("/auth/login", {"username": "admin", "password": open("/etc/qbt-webui.pass").read().strip()}):
    sys.exit("login")
if what == "list":
    for t in json.loads(c("/torrents/info")):
        print(t["hash"], t["state"], t.get("amount_left", 0), sep="\t")
elif what == "port":
    print(json.loads(c("/app/preferences")).get("listen_port", ""))
PY
}
qapi(){ qapi_py | python3 - "$1" "$2"; }

local_start(){ systemctl enable qbittorrent-nox >/dev/null 2>&1; systemctl start qbittorrent-nox
  for s in qbt-noseed qbt-diskguard.timer; do
    [ -f "/etc/systemd/system/$s" ] || [ -f "/etc/systemd/system/$s.service" ] || continue
    systemctl enable --now "$s" >/dev/null 2>&1; done; }
local_stop(){ local s; for s in $LOCALSVC; do systemctl disable --now "$s" >/dev/null 2>&1; done
  ! systemctl is-active --quiet qbittorrent-nox && ! pgrep -x qbittorrent-nox >/dev/null; }
remote_stop(){ R "systemctl disable --now qbt-diskguard.timer qbt-noseed qbittorrent-nox $FILES" >/dev/null 2>&1
  local st; st=$(R "systemctl is-active qbittorrent-nox; echo end" 2>/dev/null)      # בלי תשובה = לא יודעים = לא נעצר
  [[ "$st" == *end && "$st" != active* ]]; }

STARTED=1      # 0 = עוד לא הופעל שם qBittorrent, ואז מותר לחזור גם אם השרת השני לא עונה
undo(){
  echo; echo "↩️ מחזיר את הטורנטים לשרת הזה…"
  remote_stop || [ "$STARTED" = 0 ] || { echo "❌ לא הצלחתי לעצור את qBittorrent בשרת השני, ולכן לא מפעיל אותו כאן (אסור ששניהם ירוצו)."
                   echo "   בדוק שהשרת השני דולק והרץ: sudo bash $0 --rollback"; exit 1; }
  systemctl disable --now $TUN >/dev/null 2>&1
  [ -f "$CFG/qbt-ui.conf.bak" ] && cp -p "$CFG/qbt-ui.conf.bak" "$SNIP"
  nginx -t >/dev/null 2>&1 && nginx -s reload
  local_start; MOVED=0; save_cfg
  sleep 3; systemctl is-active --quiet qbittorrent-nox && echo "✅ הטורנטים רצים שוב בשרת הזה, כמו לפני ההעברה" \
    || echo "❌ qBittorrent לא עלה כאן: journalctl -u qbittorrent-nox -n 30"
}

# ── מצבים נוספים ──────────────────────────────────────────────────────────
case "${1:-}" in
--status)
  [ -n "$HOST" ] || { echo "עוד לא התחילה העברה"; exit 0; }
  echo "השרת השני: $HOST · $([ "$MOVED" = 1 ] && echo 'הטורנטים שם' || echo 'הטורנטים עדיין כאן')"
  if [ "$MOVED" = 1 ]; then
    echo "מנהרה: $(systemctl is-active $TUN)"
    L=$(qapi 8080 list 2>/dev/null) && echo "טורנטים: $(grep -c . <<<"$L") · עם שגיאה: $(grep -cE $'\t(error|missingFiles)\t' <<<"$L")" \
      || echo "⚠️ qBittorrent בשרת השני לא עונה"
    echo "קבצים: $(curl -s -m 10 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$LFP/files/") (200 = תקין)"
  fi
  df -h / | tail -1; exit 0 ;;
--rollback)
  [ "$MOVED" = 1 ] || die "הטורנטים כבר בשרת הזה"
  [ -n "$(ls -A "$DL/complete" 2>/dev/null)" ] || [ -n "$(ls -A "$DL/incomplete" 2>/dev/null)" ] \
    || die "הקבצים כאן כבר נמחקו (--cleanup), אז אי אפשר פשוט לחזור"
  echo "מה שנוסף או ירד בשרת השני מאז ההעברה לא יחזור לכאן."
  [ "$(ask 'להחזיר לשרת הזה? [y / Enter = לא]')" = y ] || exit 0
  connect; touch "$CFG/rolled_back"; undo; exit 0 ;;
--cleanup)
  [ "$MOVED" = 1 ] || die "הטורנטים עוד בשרת הזה — לא מוחק"
  systemctl is-active --quiet qbittorrent-nox && die "qBittorrent עוד רץ כאן — לא מוחק"
  L=$(qapi 8080 list) || die "השרת השני לא עונה — לא מוחק"
  grep -qE $'\t(error|missingFiles)\t' <<<"$L" && die "יש טורנטים עם שגיאה בשרת השני — לא מוחק"
  [ "$(curl -s -m 15 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$LFP/files/")" = 200 ] || die "הקבצים בשרת השני לא נגישים — לא מוחק"
  echo "בשרת השני: $(grep -c . <<<"$L") טורנטים, בלי שגיאות."
  echo "יימחק מכאן לתמיד: $(du -sh "$DL" | cut -f1) ב-$DL"
  [ "$(ask 'למחיקה כתוב: מחק   (Enter = ביטול)')" = "מחק" ] || { echo "לא נמחק כלום"; exit 0; }
  find "$DL" -mindepth 1 -delete; mkdir -p "$DL/complete" "$DL/incomplete"; chown qbt:qbt "$DL"/*
  echo "✅ נמחק. הדיסק עכשיו:"; df -h / | tail -1; exit 0 ;;
"") ;;
*) die "לא מכיר: $1" ;;
esac

# ── 1. בדיקה כאן ──────────────────────────────────────────────────────────
[ "$MOVED" = 1 ] && die "ההעברה כבר בוצעה. לבדיקה: --status"
step "1. השרת הזה"
for f in "$QH/$CONF_REL" /etc/qbt-webui.pass "$QUNIT" "$SNIP"; do [ -f "$f" ] || die "לא נמצא $f"; done
[ -d "$DL/complete" ] || die "לא נמצאה $DL/complete"
systemctl is-active --quiet qbittorrent-nox || die "qBittorrent לא רץ כאן"
grep -q 'location /files/' "$SNIP" || die "הגדרת nginx של הטורנטים שונה מהצפוי — לא נגעתי"
command -v rsync >/dev/null || { info "מתקין rsync"; apt-get install -y -qq rsync >/dev/null 2>&1; command -v rsync >/dev/null || die "התקנת rsync נכשלה"; }
BEFORE=$(qapi 8080 list) || die "qBittorrent כאן לא מקבל את הסיסמה מ-/etc/qbt-webui.pass"
NEED=$(du -sm "$DL" | cut -f1)
ok "$(grep -c . <<<"$BEFORE") טורנטים, $((NEED/1024))GB"

# ── 2. השרת השני ──────────────────────────────────────────────────────────
step "2. השרת השני"
if [ -z "$HOST" ]; then
  HOST=$(ask "כתובת ה-IP של השרת השני:"); [[ "$HOST" =~ ^[A-Za-z0-9.:-]+$ && "$HOST" != -* ]] || die "כתובת לא תקינה"
  SPORT=$(ask "פורט SSH [Enter = 22]:"); SPORT=${SPORT:-22}; [[ "$SPORT" =~ ^[0-9]+$ ]] || die "פורט לא תקין"
  SUSER=$(ask "שם משתמש [Enter = root]:"); SUSER=${SUSER:-root}; [[ "$SUSER" =~ ^[a-z_][a-z0-9_-]*$ ]] || die "שם משתמש לא תקין"
fi
connect
[ "$(R cat /proc/sys/kernel/random/boot_id)" != "$(cat /proc/sys/kernel/random/boot_id)" ] || { rm -f "$CFG/env"; die "זו הכתובת של השרת הזה עצמו"; }
save_cfg
SURVEY=$(RS "$DL" <<'E'
. /etc/os-release; echo "OS=$ID"; echo "NAME=$PRETTY_NAME"; mkdir -p "$1"
echo "FREE=$(df -Pm "$1" | awk 'NR==2{print $4}')"; echo "USED=$(du -sm "$1" | cut -f1)"
echo "MINE=$([ -f /etc/zovex-torrents-host ] && echo 1 || echo 0)"
echo "FULL=$([ -n "$(ls -A "$1")" ] && echo 1 || echo 0)"
echo "QBT=$(pgrep -f qbittorrent >/dev/null && echo 1 || echo 0)"
echo "CORES=$(nproc)"; echo "RAM=$(free -m | awk '/^Mem/{print $2}')"
echo "PORTS=$(ss -Hlnt | awk '{n=split($4,a,":"); printf "%s ", a[n]}')"
E
) || die "הבדיקה בשרת השני נכשלה"
g(){ sed -n "s/^$1=//p" <<<"$SURVEY"; }
info "$(g NAME) · $(g CORES) ליבות · $(($(g RAM)/1024))GB זיכרון · $(($(g FREE)/1024))GB פנויים"
[[ "$(g OS)" =~ ^(ubuntu|debian)$ ]] || die "ההעברה מתאימה רק לאובונטו או דביאן. לא שיניתי כלום"
if [ "$(g MINE)" = 0 ]; then
  [ "$(g QBT)" = 0 ] || die "בשרת השני כבר רץ qBittorrent. לא נוגע בו"
  [ "$(g FULL)" = 0 ] || die "בשרת השני כבר יש קבצים ב-$DL. לא נוגע בהם"
fi
(( $(g FREE) + $(g USED) >= NEED + ${SPARE_GB:-10}*1024 )) || die "אין מספיק מקום בשרת השני: צריך $((NEED/1024 + ${SPARE_GB:-10}))GB. לא שיניתי כלום"
free_port(){ local p; for p in "$@"; do [[ " $PORTS " == *" $p "* ]] || { echo "$p"; return; }; done; }
PORTS=$(g PORTS)
[ -n "$QP" ] || QP=$(free_port 18080 18090 28080); [ -n "$FP" ] || FP=$(free_port 18081 18091 28081)
PORTS=$(ss -Hlnt | awk '{n=split($4,a,":"); printf "%s ", a[n]}')
[ -n "$LFP" ] || LFP=$(free_port 18081 18091 28081)
[ -n "$QP" ] && [ -n "$FP" ] && [ -n "$LFP" ] || die "לא נמצאו פורטים פנויים"
save_cfg; ok "השרת השני מתאים"

# ── 3. התקנה בשרת השני + מנהרה (עוד לא נוגעים בטורנטים) ────────────────────
step "3. הכנת השרת השני"
[ -f "$CFG/tunnel_key" ] || ssh-keygen -q -t ed25519 -N "" -C zovex-torrents-tunnel -f "$CFG/tunnel_key"
RS "$QP" "$FP" "$DL" "$QH" "'$(cat "$CFG/tunnel_key.pub")'" <<'E' || die "ההכנה בשרת השני נכשלה. הטורנטים כאן ממשיכים כרגיל"
set -u; QP=$1; FP=$2; DL=$3; QH=$4; KEY=$5
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1
miss=""; for c in qbittorrent-nox mktorrent rsync python3; do command -v $c >/dev/null || miss="$miss $c"; done
if [ -n "$miss" ]; then
  apt-get update -qq >/dev/null 2>&1; apt-get install -y -qq --no-install-recommends $miss >/tmp/zv_apt.log 2>&1
  for c in $miss; do command -v $c >/dev/null || { tail -5 /tmp/zv_apt.log >&2; echo "לא הותקן: $c" >&2; exit 1; }; done
fi
touch /etc/zovex-torrents-host
id qbt >/dev/null 2>&1 || useradd -r -m -d "$QH" -s /usr/sbin/nologin qbt
id zvtunnel >/dev/null 2>&1 || useradd -r -m -d /var/lib/zvtunnel -s /usr/sbin/nologin zvtunnel
usermod -p '*' zvtunnel
mkdir -p "$DL"/complete "$DL"/incomplete "$QH" /var/lib/zvtunnel/.ssh
chown qbt:qbt "$DL" "$DL"/complete "$DL"/incomplete "$QH"; chmod 750 "$DL" "$QH"
printf 'restrict,port-forwarding,permitopen="127.0.0.1:%s",permitopen="127.0.0.1:%s" %s\n' "$QP" "$FP" "$KEY" > /var/lib/zvtunnel/.ssh/authorized_keys
chown -R zvtunnel:zvtunnel /var/lib/zvtunnel; chmod 700 /var/lib/zvtunnel/.ssh; chmod 600 /var/lib/zvtunnel/.ssh/authorized_keys
cat > /etc/systemd/system/zovex-torrents-files.service <<U
[Unit]
Description=ZOVEX: torrent files over HTTP (localhost only)
After=network.target
[Service]
User=qbt
Environment=QBT_FILES_PORT=$FP QBT_API_PORT=$QP QBT_DL_ROOT=$DL PYTHONDONTWRITEBYTECODE=1
ExecStart=/usr/bin/python3 /usr/local/lib/zovex-torrents/qbt_remote_files.py
Restart=always
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
[Install]
WantedBy=multi-user.target
U
E
T=$(mktemp); HERE=$(cd "$(dirname "$0")" && pwd)/qbt_remote_files.py      # ליד הסקריפט, ואם אין — מגיטהאב
if [ -f "$HERE" ]; then cp "$HERE" "$T"; else curl -fsSL "$RAW/qbt_remote_files.py" -o "$T"; fi && python3 -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$T" || die "הורדת שרת הקבצים נכשלה"
R "mkdir -p /usr/local/lib/zovex-torrents"
ssh "${SSHO[@]}" -p "$SPORT" "$SUSER@$HOST" "$SUDO tee /usr/local/lib/zovex-torrents/qbt_remote_files.py >/dev/null" < "$T" 9>&-; rm -f "$T"
R "chmod -R a+rX /usr/local/lib/zovex-torrents; systemctl daemon-reload; systemctl enable $FILES >/dev/null 2>&1; systemctl restart $FILES"
ok "qBittorrent ושרת הקבצים מותקנים"

cat > /etc/systemd/system/$TUN.service <<U
[Unit]
Description=ZOVEX: encrypted tunnel to the torrents server
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=0
[Service]
ExecStart=/usr/bin/ssh -N -T -i $CFG/tunnel_key -p $SPORT -o BatchMode=yes -o IdentitiesOnly=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -o ConnectTimeout=15 -o UserKnownHostsFile=$CFG/known_hosts -o StrictHostKeyChecking=yes -L 127.0.0.1:8080:127.0.0.1:$QP -L 127.0.0.1:$LFP:127.0.0.1:$FP zvtunnel@$HOST
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
U
systemctl daemon-reload
# בודקים את המנהרה עכשיו, בפורט זמני, לפני שעוצרים משהו
ssh -N -T -i "$CFG/tunnel_key" -p "$SPORT" -o BatchMode=yes -o IdentitiesOnly=yes -o ExitOnForwardFailure=yes -o ConnectTimeout=15 \
    -o "UserKnownHostsFile=$CFG/known_hosts" -o StrictHostKeyChecking=yes -L "127.0.0.1:$LFP:127.0.0.1:$FP" "zvtunnel@$HOST" 2>"$RUN/tun.log" 9>&- & TP=$!
G=0; for _ in $(seq 1 20); do curl -fs -m 3 "http://127.0.0.1:$LFP/health" >/dev/null 2>&1 && { G=1; break; }; kill -0 $TP 2>/dev/null || break; sleep 1; done
kill $TP 2>/dev/null; wait $TP 2>/dev/null
[ $G = 1 ] || { tail -3 "$RUN/tun.log" >&2; die "המנהרה לשרת השני לא עובדת. הטורנטים כאן ממשיכים כרגיל"; }
ok "המנהרה המוצפנת עובדת"

# ── 4. העתקה, בזמן שהטורנטים כאן ממשיכים ───────────────────────────────────
step "4. העתקת הקבצים (הכול ממשיך לעבוד בינתיים)"
RP="rsync"; [ -n "$SUDO" ] && RP="sudo -n rsync"
printf -v RSH '%q ' ssh "${SSHO[@]}" -p "$SPORT"
RSH=${RSH//\\=/=}
# אחרי חזרה אחורה יכולים להיות בשרת השני קבצים שנוספו רק שם: שומרים אותם בצד, לא מוחקים
KEEP=""; [ -f "$CFG/rolled_back" ] && KEEP="--backup --backup-dir=/home/zovex-torrents-kept"
sync_dir(){ # מקור יעד [אפשרויות]
  local s=$1 d=$2; shift 2
  # shellcheck disable=SC2086
  rsync -a $KEEP --chown=qbt:qbt --bwlimit="${BW}m" --rsync-path="$RP" -e "$RSH" "$@" "$s/" "$SUSER@$HOST:$d/"; }
PIDF=$RUN/copy.pid; LOG=$RUN/copy.log
if [ -f "$PIDF" ] && kill -0 "$(cat "$PIDF")" 2>/dev/null; then info "ההעתקה כבר רצה, מתחבר אליה"; else
  rm -f "$RUN/copy.rc"; : > "$LOG"
  export -f sync_dir; export KEEP RP RSH BW SUSER HOST DL RUN
  setsid nohup nice -n 15 ionice -c3 bash -c 'sync_dir "$DL" "$DL" --partial --info=progress2 --no-inc-recursive; echo $? > "$RUN/copy.rc"' > "$LOG" 2>&1 < /dev/null 9>&- &
  echo $! > "$PIDF"
fi
echo "  אפשר לסגור את החלון. ההעתקה תמשיך, והרצה חוזרת של אותה פקודה תמשיך מכאן."
while kill -0 "$(cat "$PIDF")" 2>/dev/null; do
  printf '\r  %s          ' "$(tail -c 200 "$LOG" | tr '\r' '\n' | grep -a '%' | tail -1 | awk '{print $2" · "$3" · נשאר "$4}')"; sleep 2; done; echo
RC=$(cat "$RUN/copy.rc" 2>/dev/null || echo 99); rm -f "$PIDF"
# 24 = קובץ נעלם באמצע (טורנט שהסתיים ועבר תיקייה). תקין, ההשלמה בסוף תופסת אותו
[ "$RC" = 0 ] || [ "$RC" = 24 ] || { grep -a rsync "$LOG" | tail -3 >&2; die "ההעתקה נעצרה (קוד $RC). הרץ שוב את אותה פקודה והיא תמשיך"; }
ok "הועתק"

# ── 5. החלפה ──────────────────────────────────────────────────────────────
step "5. החלפה"
echo "  הטורנטים ייעצרו כאן לכמה דקות, מה שהשתנה יושלם, והם ימשיכו בשרת השני."
echo "  האתר וההזרמה לא נעצרים. אם משהו לא יעבוד, הכול חוזר לכאן לבד."
[ "$(ask 'להחליף עכשיו? [y / Enter = אחר כך]')" = y ] || { echo "  לא הוחלף. הקבצים כבר שם; הרץ שוב כשתרצה."; exit 0; }
BEFORE=$(qapi 8080 list) || die "qBittorrent כאן לא עונה — לא החלפתי"
cp -p "$SNIP" "$CFG/qbt-ui.conf.bak"
STARTED=0; trap 'undo; exit 1' INT TERM HUP
fail(){ echo; echo "❌ $*"; trap - INT TERM HUP; undo; exit 1; }
local_stop || fail "qBittorrent לא נעצר כאן"
ok "נעצר כאן"
sync_dir "$DL" "$DL" --delete || fail "השלמת הקבצים נכשלה"
sync_dir "$QH" "$QH" --exclude '*.lock' --exclude lockfile --exclude ipc-socket --exclude .cache || fail "העתקת הרשימה וההתקדמות נכשלה"
tar -C / -cf - etc/qbt-webui.pass etc/systemd/system/qbittorrent-nox.service \
    $(cd / && ls -d etc/systemd/system/qbittorrent-nox.service.d usr/local/bin/qbt-noseed etc/systemd/system/qbt-noseed.service 2>/dev/null) \
  | ssh "${SSHO[@]}" -p "$SPORT" "$SUSER@$HOST" "$SUDO tar -C / --no-same-owner -xpf -" 9>&- || fail "העתקת ההגדרות נכשלה"
STARTED=1
RS "$QP" "$DL" "$QH/$CONF_REL" "$(g RAM)" <<'E' || fail "qBittorrent לא עלה בשרת השני"
set -u; QP=$1; DL=$2; C=$3; RAM=$4; U=/etc/systemd/system/qbittorrent-nox.service
key(){ if grep -q "^$1=" "$C"; then sed -i "s|^$1=.*|$1=$2|" "$C"; else sed -i "/^\[Preferences\]/a $1=$2" "$C"; fi; }
key 'WebUI\\Port' "$QP"; key 'WebUI\\Address' 127.0.0.1
chown qbt:qbt "$C"; chmod 600 "$C"
chown root:qbt /etc/qbt-webui.pass; chmod 640 /etc/qbt-webui.pass          # שרת הקבצים רץ כ-qbt
sed -i -E "s/--webui-port=[0-9]+/--webui-port=$QP/" "$U"
M=$(sed -nE 's/^MemoryMax=([0-9]+)M$/\1/p' "$U"); [ -n "$M" ] && [ "$M" -gt $((RAM/2)) ] && sed -i "s/^MemoryMax=.*/MemoryMax=$((RAM/2))M/" "$U"
# שומר דיסק: משהה הורדות כשנגמר המקום, כדי לא להפיל את הקידוד
cat > /usr/local/bin/qbt-diskguard.sh <<G
#!/usr/bin/env bash
F=\$(df -Pm "$DL" | awk 'NR==2{print \$4}'); [ "\$F" -ge 5120 ] && exit 0
K=\$(mktemp); B=http://127.0.0.1:$QP/api/v2
curl -s -c "\$K" --data-urlencode username=admin --data-urlencode "password=\$(cat /etc/qbt-webui.pass)" \$B/auth/login >/dev/null
for a in pause stop; do curl -s -b "\$K" -d hashes=all \$B/torrents/\$a >/dev/null; done; rm -f "\$K"
logger -t qbt-diskguard "free \${F}MB - all torrents paused"
G
chmod 700 /usr/local/bin/qbt-diskguard.sh
printf '[Unit]\nDescription=qBittorrent disk guard\n[Service]\nType=oneshot\nExecStart=/usr/local/bin/qbt-diskguard.sh\n' > /etc/systemd/system/qbt-diskguard.service
printf '[Unit]\nDescription=Run qBittorrent disk guard every 5 minutes\n[Timer]\nOnCalendar=*:0/5\n[Install]\nWantedBy=timers.target\n' > /etc/systemd/system/qbt-diskguard.timer
command -v curl >/dev/null || NEEDRESTART_SUSPEND=1 DEBIAN_FRONTEND=noninteractive apt-get install -y -qq curl >/dev/null 2>&1
systemctl daemon-reload
systemctl enable --now qbittorrent-nox qbt-diskguard.timer >/dev/null 2>&1
[ -f /etc/systemd/system/qbt-noseed.service ] && systemctl enable --now qbt-noseed >/dev/null 2>&1
systemctl restart zovex-torrents-files
for _ in $(seq 1 60); do ss -Hlnt | grep -q "127.0.0.1:$QP " && exit 0; sleep 1; done
journalctl -u qbittorrent-nox -n 8 --no-pager -o cat >&2; exit 1
E
systemctl enable $TUN >/dev/null 2>&1; systemctl restart $TUN
AFTER=""; WANT=$(cut -f1 <<<"$BEFORE" | sort)
for _ in $(seq 1 60); do
  AFTER=$(qapi 8080 list 2>/dev/null) && [ "$(cut -f1 <<<"$AFTER" | sort)" = "$WANT" ] && ! grep -q checkingResumeData <<<"$AFTER" && break
  sleep 2; done
[ "$(cut -f1 <<<"$AFTER" | sort)" = "$WANT" ] || fail "לא כל הטורנטים הופיעו בשרת השני ($(grep -c . <<<"$AFTER") מתוך $(grep -c . <<<"$BEFORE"))"
bad(){ grep -cE $'\t(error|missingFiles)\t' <<<"$1"; }
[ "$(bad "$AFTER")" -le "$(bad "$BEFORE")" ] || fail "בשרת השני יש טורנטים עם שגיאה שלא הייתה כאן"
# טורנט שהסתיים כאן חייב להיות גמור גם שם, אחרת הוא התחיל להוריד מחדש
LOST=$(join -t $'\t' <(awk -F'\t' '$3==0{print $1}' <<<"$BEFORE" | sort) <(awk -F'\t' '$3>0{print $1}' <<<"$AFTER" | sort) | grep -c .)
[ "$LOST" = 0 ] || fail "$LOST טורנטים שהסתיימו כאן לא זוהו כגמורים שם"
ok "כל $(grep -c . <<<"$AFTER") הטורנטים שם, עם ההתקדמות"

python3 - "$SNIP" "$LFP" <<'PY' || fail "עדכון nginx נכשל"
import re, sys
p, port = sys.argv[1:]
s = open(p, encoding="utf-8").read()
m = re.search(r"^location /files/ \{\n(.*?)^\}\n", s, re.M | re.S)
if not m or "alias" not in m[1]: sys.exit("location /files/ שונה מהצפוי")
keep = "".join(l for l in m[1].splitlines(True)
               if not re.match(r"\s*(alias|autoindex\w*|charset|sendfile|tcp_nopush)\s", l))
proxy = (f"    proxy_pass http://127.0.0.1:{port};      # הקבצים יושבים בשרת השני (move_torrents.sh)\n"
         "    proxy_http_version 1.1;\n    proxy_set_header Connection \"\";\n"
         "    proxy_connect_timeout 10s;\n    proxy_max_temp_file_size 0;\n")
mk = (f"location = /api/maketorrent {{\n    proxy_pass http://127.0.0.1:{port};\n    proxy_connect_timeout 10s;\n"
      "    proxy_read_timeout 620s;\n    client_max_body_size 64k;\n}\n")
open(p, "w", encoding="utf-8").write(s[:m.start()] + "location /files/ {\n" + proxy + keep + "}\n\n" + mk + s[m.end():])
PY
chmod 644 "$SNIP"
nginx -t >/dev/null 2>&1 || { nginx -t; fail "הגדרת nginx לא תקינה"; }
nginx -s reload; sleep 1
[ "$(curl -s -m 20 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$LFP/files/")" = 200 ] || fail "הקבצים לא נגישים דרך המנהרה"
SN=$(grep -hoE '^\s*server_name\s+[^;_ ]+' /etc/nginx/sites-enabled/* 2>/dev/null | awk '{print $2}' | head -1); SN=${SN:-zovex.duckdns.org}
for u in /torrent/=200 /files/=200 /qbt-api/api/v2/app/version=403; do
  c=$(curl -sk -m 20 -o /dev/null -w '%{http_code}' --resolve "$SN:443:127.0.0.1" "https://$SN${u%=*}")
  [ "$c" = "${u#*=}" ] || { [ "$u" = /files/=200 ] && [ "$c" = 401 ]; } || fail "${u%=*} החזיר $c דרך האתר"; done
trap - INT TERM HUP
MOVED=1; save_cfg
ok "הדף, הקבצים והניהול עובדים מאותה כתובת"
LP=$(qapi 8080 port 2>/dev/null)
[[ "$LP" =~ ^[0-9]+$ ]] && R "command -v ufw >/dev/null && ufw status | grep -q '^Status: active' && ufw allow $LP >/dev/null && echo '  ✓ נפתח בחומת האש הפורט של הטורנטים'"
ssh "${SSHO[@]}" -p "$SPORT" -O exit "$SUSER@$HOST" >/dev/null 2>&1
echo
echo "✅ הטורנטים עברו. הדף באותה כתובת: https://$SN/torrent/"
echo "   הקבצים כאן עוד לא נמחקו. בדוק יום-יומיים, ואז לפינוי המקום הרץ: sudo bash $0 --cleanup"
echo "   לחזרה אחורה: sudo bash $0 --rollback"
