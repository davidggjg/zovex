#!/usr/bin/env bash
# ZOVEX · התקנה ועדכון של בוט גיבוי הערוצים. מריצים בשרת הקידוד. בהתקנה ראשונה עם SOURCE_ID, BACKUP_ID ו-MANAGERS בסביבה.
set -euo pipefail
RAW="https://raw.githubusercontent.com/davidggjg/zovex/${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}/vps-bot/channel-backup"
if [ -f /opt/zovex-bot/main.py ]; then
  echo "⚠️ זה שרת ההזרמה. מומלץ להתקין בשרת הקידוד, כדי לא להאט את הצופים."
  read -r -p "להתקין כאן בכל זאת? [y / Enter = לא] " a < /dev/tty; [ "$a" = y ] || { echo "לא הותקן כלום"; exit 0; }
fi
D=$(mktemp -d); trap 'rm -rf "$D"' EXIT; mkdir "$D/app" "$D/deploy"; echo "מוריד מגיטהאב…"
for f in VERSION requirements.txt app/{__init__,bot,cli,config,db,engine,errors,tg,worker}.py \
         deploy/{update.sh,channel-backup-bot.service,channel-backup-worker.service}; do
  curl -fsSL "$RAW/$f" -o "$D/$f" || { echo "❌ ההורדה נכשלה: $f"; exit 1; }
done
bash "$D/deploy/update.sh"
