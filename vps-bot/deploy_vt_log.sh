#!/usr/bin/env bash
# ZOVEX · /vt רושם למה ffmpeg מת + המתנה קצרה יותר לחלק שלא מגיע ב-ra_stream (40→12 שניות).
#   sudo ZOVEX_REF=<SHA> bash deploy_vt_log.sh [--rollback]
set -u
DIR=/opt/zovex-bot; LIVE=$DIR/main.py; ENVF=$DIR/.env; SVC=zovex-bot; API=http://127.0.0.1:8000
PY=$DIR/venv_k/bin/python; [ -x "$PY" ] || PY=$DIR/venv/bin/python; [ -x "$PY" ] || PY=python3
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
T=$(mktemp /tmp/vtl_XXXX.py); trap 'rm -f "$T"' EXIT
die(){ echo "❌ $*" >&2; exit 1; }
wait_up(){ for _ in $(seq 1 80); do curl -fsS -m 3 "$API/ping" >/dev/null 2>&1 && return 0; sleep 3; done; return 1; }
curl -fsSL "https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot/fix_vt_log.py" -o "$T" || die "הורדה נכשלה"
undo_env(){ sed -i '/^# vt_log: ra_stream max wait$/{N;d}' "$ENVF"; }
if [ "${1:-}" = "--rollback" ]; then
  "$PY" "$T" "$LIVE" --revert; undo_env; systemctl restart $SVC; wait_up && echo "✅ שוחזר"; exit 0
fi
"$PY" "$T" "$LIVE" || die "לא הוחל — שום דבר לא השתנה"
[ -s "$ENVF" ] && [ -n "$(tail -c1 "$ENVF")" ] && echo >> "$ENVF"
grep -q '^STREAM_RA_BLOCK_MAX_WAIT=' "$ENVF" 2>/dev/null || printf '# vt_log: ra_stream max wait\nSTREAM_RA_BLOCK_MAX_WAIT=12\n' >> "$ENVF"
echo
echo "השינוי ייכנס לפעולה רק אחרי הפעלה מחדש (הבוטים עולים מחדש תוך כמה דקות)."
read -r -p "להפעיל מחדש עכשיו? [y = כן / Enter = אחר כך] " ans < /dev/tty
if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
  systemctl restart $SVC || die "restart נכשל"
  if ! wait_up; then
    echo "⚠️ /ping לא ענה — משחזר"; "$PY" "$T" "$LIVE" --revert; undo_env; systemctl restart $SVC; die "שוחזר לגרסה הקודמת"
  fi
  echo "✅ פעיל. כשהמרה מתה: journalctl -u $SVC | grep 'ffmpeg מת'"
else
  echo "✅ מוחל ומחכה להפעלה הבאה"
fi
