#!/usr/bin/env bash
# ZOVEX · קישור קבוע ל-APK: https://zovex.duckdns.org/zovex.apk — תמיד הגרסה האחרונה.
# לא נוגע בשרת ולא צריך הפעלה מחדש: רק nginx (reload שקט) ושורה אחת בפאנל.
#   sudo ZOVEX_REF=<SHA> bash deploy_apk_fixed.sh [--rollback]
set -u
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
HTML=/opt/zovex-bot/admin.html
T=$(mktemp -d /tmp/apkf_XXXX); trap 'rm -rf "$T"' EXIT
die(){ echo "❌ $*" >&2; exit 1; }
for f in fix_nginx_apk_fixed.sh fix_panel_apk_fixed.py; do
  curl -fsSL "https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot/$f" -o "$T/$f" || die "הורדה נכשלה ($f)"
done
if [ "${1:-}" = "--rollback" ]; then
  bash "$T/fix_nginx_apk_fixed.sh" --remove
  python3 "$T/fix_panel_apk_fixed.py" "$HTML" --revert
  exit 0
fi
bash "$T/fix_nginx_apk_fixed.sh" || die "nginx לא עודכן — שלח לי את הפלט"
python3 "$T/fix_panel_apk_fixed.py" "$HTML"
echo
echo "✅ הקישור הקבוע: https://zovex.duckdns.org/zovex.apk"
echo "   תמיד מוריד את הגרסה האחרונה שהעלית בפאנל — אפשר להשתמש בו בקוד ההורדה לטלוויזיה."
