#!/usr/bin/env bash
# התקנה ראשונה וגם עדכון. הנתונים, החשבונות והסודות נשמרים בין גרסאות.
set -euo pipefail
umask 022
SRC="$(cd "$(dirname "$0")/.." && pwd)"
ROOT=/opt/channel-backup
ENVF=/etc/channel-backup.env
[ "$(id -u)" = 0 ] || { echo "צריך להריץ כ-root"; exit 1; }

if ! python3 -c 'import venv, ensurepip' 2>/dev/null; then
  apt-get update -qq && DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1 apt-get install -y -qq python3 python3-venv
fi
python3 -c 'import sys; sys.exit(sys.version_info < (3,8))' || { echo "צריך Python 3.8 ומעלה"; exit 1; }

id channelbackup >/dev/null 2>&1 || useradd --system --home-dir "$ROOT" --shell /usr/sbin/nologin channelbackup
mkdir -p "$ROOT"
install -d -o channelbackup -g channelbackup -m 700 "$ROOT/data"

[ -x "$ROOT/venv/bin/pip" ] || python3 -m venv "$ROOT/venv"
"$ROOT/venv/bin/pip" install -q --upgrade -r "$SRC/requirements.txt"
"$ROOT/venv/bin/pip" install -q cryptg || echo "אזהרה: cryptg לא הותקן, ההעברה תהיה איטית יותר"

if [ ! -s "$ENVF" ]; then
  [[ "${SOURCE_ID:-}" =~ ^-100[0-9]+$ && "${BACKUP_ID:-}" =~ ^-100[0-9]+$ && "${MANAGERS:-}" =~ ^[0-9][0-9\ ]+$ ]] \
    || { echo "❌ חסרים מזהים. הרץ את שורת ההתקנה המלאה, עם SOURCE_ID, BACKUP_ID ו-MANAGERS"; exit 1; }
  echo
  echo "הגדרה חד-פעמית. ההדבקה לא מוצגת על המסך, זה תקין."
  while :; do
    read -rsp "הדבק את טוקן הבוט ולחץ Enter: " T; echo
    [[ "$T" =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]] && break
    echo "זה לא נראה כמו טוקן, נסה שוב"
  done
  while :; do
    read -rp "ה-API ID (מספר, מ-my.telegram.org) ולחץ Enter: " I
    [[ "$I" =~ ^[0-9]{4,12}$ ]] && break
    echo "צריך להיות מספר, נסה שוב"
  done
  while :; do
    read -rsp "הדבק את ה-API HASH ולחץ Enter: " H; echo
    [[ "$H" =~ ^[0-9a-fA-F]{32}$ ]] && break
    echo "ה-API HASH צריך להיות 32 תווים, נסה שוב"
  done
  (umask 077; printf 'BOT_TOKEN=%s\nAPI_ID=%s\nAPI_HASH=%s\nSOURCE_ID=%s\nBACKUP_ID=%s\nMANAGERS="%s"\n' "$T" "$I" "$H" "$SOURCE_ID" "$BACKUP_ID" "$MANAGERS" > "$ENVF.new")
  if ! (set -a; . "$ENVF.new"; cd "$SRC"; "$ROOT/venv/bin/python" -m app.cli checkbot && "$ROOT/venv/bin/python" -m app.cli checkapi); then
    rm -f "$ENVF.new"; echo "לא נשמר. הרץ שוב את הפקודה."; exit 1
  fi
  mv "$ENVF.new" "$ENVF"
fi

# בודקים את הגרסה החדשה לפני שנוגעים במה שרץ
(cd "$SRC" && "$ROOT/venv/bin/python" -m app.cli selftest)

WAS=$(cat "$ROOT/current/VERSION" 2>/dev/null || true)
rm -rf "$ROOT/next"
mkdir "$ROOT/next"
cp -r "$SRC/app" "$SRC/VERSION" "$SRC/requirements.txt" "$ROOT/next/"
find "$ROOT/next" -name __pycache__ -prune -exec rm -rf {} +
chmod -R a+rX "$ROOT/next"; chmod a+rx "$ROOT"
rm -rf "$ROOT/old"
[ -d "$ROOT/current" ] && mv "$ROOT/current" "$ROOT/old"
mv "$ROOT/next" "$ROOT/current"

cp "$SRC"/deploy/*.service /etc/systemd/system/
cat > /usr/local/bin/channel-backup <<'S'
#!/usr/bin/env bash
# channel-backup login | speed | logs | status | remove
set -euo pipefail
case "${1:-}" in
  logs) exec journalctl -u channel-backup-worker -u channel-backup-bot -n 100 -f ;;
  status) exec systemctl --no-pager status channel-backup-worker channel-backup-bot ;;
  login|limit|speed) set -a; . /etc/channel-backup.env; DATA_DIR=/opt/channel-backup/data; set +a; umask 077
    cd /opt/channel-backup/current
    exec runuser -u channelbackup -- /opt/channel-backup/venv/bin/python -m app.cli "$@" ;;
  remove) systemctl disable --now channel-backup-worker channel-backup-bot; rm -rf /opt/channel-backup/data/tmp
    echo "נעצר, והקבצים הזמניים נמחקו. החשבונות וההתקדמות נשמרו. להפעלה: systemctl enable --now channel-backup-worker channel-backup-bot" ;;
  *) echo "שימוש: channel-backup login | limit ID כמות | speed | logs | status | remove"; exit 1 ;;
esac
S
chmod 755 /usr/local/bin/channel-backup
systemctl daemon-reload
systemctl enable -q channel-backup-worker channel-backup-bot
# מה עיכב את הבוט ביממה האחרונה, לפי היומן שלו
if [ -n "${WAS:-}" ]; then
  J=$(journalctl -u channel-backup-bot --since "-24h" --no-pager -o cat 2>/dev/null || true)
  c(){ grep -cE "$1" <<<"$J" || true; }
  echo "ביממה האחרונה בבוט: תקיעות רשת $(c 'URLError|TimeoutError|timeout|OSError|RemoteDisconnected|ConnectionReset') · טלגרם ביקשה להאט $(c 'Too Many Requests') · בסיס נתונים נעול $(c 'database is locked') · בוט כפול $(c 'Conflict')"
fi
# באמצע קובץ לא מפילים את המנוע, אחרת הקובץ מתחיל מההתחלה. הוא עובר לגרסה החדשה לבד ברגע שמתפנה
busy(){ "$ROOT/venv/bin/python" - "$ROOT/data/backup.db" <<'Q'
import sqlite3, sys
try: print(sqlite3.connect("file:%s?mode=ro" % sys.argv[1], uri=True, timeout=20).execute("SELECT COUNT(*) FROM files WHERE status='working'").fetchone()[0])
except sqlite3.Error: print(0)
Q
}
systemctl stop channel-backup-swap 2>/dev/null || true
if systemctl is-active -q channel-backup-worker && [ "$(busy)" != 0 ]; then
  cat > "$ROOT/swap.sh" <<Q
#!/usr/bin/env bash
$(declare -f busy)
ROOT=$ROOT
while [ "\$(busy)" != 0 ]; do sleep 10; done
systemctl restart channel-backup-worker
Q
  systemd-run -q --collect --unit=channel-backup-swap bash "$ROOT/swap.sh"
  echo "המנוע באמצע קובץ, אז הוא ממשיך כרגיל ויעבור לגרסה החדשה לבד בסוף הקובץ"
else systemctl restart channel-backup-worker; fi
systemctl restart channel-backup-bot
sleep 5
for s in worker bot; do
  systemctl is-active -q "channel-backup-$s" || { echo "❌ $s לא עלה:"; journalctl -u "channel-backup-$s" -n 20 --no-pager; exit 1; }
done
timeout 60 /usr/local/bin/channel-backup speed || true
echo "✅ גיבוי ערוצים $(cat "$SRC/VERSION") פועל. פתח את הבוט ושלח /start"
