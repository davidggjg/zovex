#!/bin/bash
# ZOVEX · כתובת סודית לפאנל + עמוד /app/ + פקדים מעוצבים בפאנל + תמונת שיתוף לפאנל.
#   sudo bash deploy_pages.sh            ·   sudo bash deploy_pages.sh --rollback
set -u
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
DIR=/opt/zovex-bot; PY="$DIR/venv_k/bin/python"; [ -x "$PY" ] || PY="$DIR/venv/bin/python"
RAW="https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
die(){ echo "❌ $*"; exit 1; }
for f in fix_admin_path.py patch_panel_ui.py panel_ui.js patch_panel_links.py panel_links.js patch_panel_tokens.py panel_tokens.js zv-auth.js; do
  curl -fsSL "$RAW/$f" -o "$T/$f" || die "הורדת $f נכשלה"; done
if [ "${1:-}" = "--rollback" ]; then
  MAIN_PY=$DIR/main.py python3 $T/fix_admin_path.py --revert
  PANEL=$DIR/admin.html python3 $T/patch_panel_ui.py --revert
  systemctl restart zovex-bot; echo "✅ הוסר. הפאנל חזר ל-/admin (ADMIN_PATH נשאר ב-.env ולא פעיל)"; exit 0
fi
cp $DIR/main.py $T/main.before; cp $DIR/admin.html $T/admin.before; cp $DIR/.env $T/env.before
# ── 1. כתובת סודית — נוצרת כאן, בשרת, ולא נכתבת בשום קוד ציבורי ──────────
AP=$(grep -E '^ADMIN_PATH=' $DIR/.env | tail -1 | cut -d= -f2- | tr -d "\"' \r")
if [ -z "$AP" ]; then
  AP="admin-$(python3 -c 'import secrets,string;a=string.ascii_letters+string.digits;print("".join(secrets.choice(a) for _ in range(20)))')"
  printf '\nADMIN_PATH=%s\n' "$AP" >> $DIR/.env
fi
# ── 2. שרת ───────────────────────────────────────────────────────────────
MAIN_PY=$DIR/main.py python3 $T/fix_admin_path.py || die "התיקון לשרת לא הוחל (לא שונה כלום)"
"$PY" -m py_compile $DIR/main.py || { cp $T/main.before $DIR/main.py; die "שגיאת תחביר — שוחזר"; }
# ── 3. פאנל: הרחבות מעודכנות + פקדים מעוצבים ─────────────────────────────
grep -q 'id="zv-links"' $DIR/admin.html && PANEL=$DIR/admin.html JS=$T/panel_links.js python3 $T/patch_panel_links.py
grep -q 'id="zv-tokens"' $DIR/admin.html && PANEL=$DIR/admin.html JS=$T/panel_tokens.js AUTH_JS=$T/zv-auth.js python3 $T/patch_panel_tokens.py
PANEL=$DIR/admin.html UI_JS=$T/panel_ui.js python3 $T/patch_panel_ui.py || { cp $T/admin.before $DIR/admin.html; echo "⚠ הפאנל לא עודכן"; }
# ── 4. הפעלה ובדיקה ──────────────────────────────────────────────────────
systemctl restart zovex-bot
ok=0; for i in $(seq 1 45); do sleep 2; curl -fsS -m 5 -o /dev/null http://127.0.0.1:8000/app/version && { ok=1; break; }; done
if [ $ok != 1 ]; then cp $T/main.before $DIR/main.py; cp $T/admin.before $DIR/admin.html; systemctl restart zovex-bot; die "השרת לא עלה — שוחזר הכל"; fi
c_new=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/$AP)
c_old=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/admin)
c_app=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/app/)
echo "   כתובת סודית: $c_new · /admin: $c_old · /app/: $c_app"
if [ "$c_new" != "200" ]; then cp $T/main.before $DIR/main.py; cp $T/admin.before $DIR/admin.html; systemctl restart zovex-bot; die "הכתובת הסודית לא עונה — שוחזר"; fi
echo
echo "✅ מוכן. הכתובת החדשה של פאנל הניהול (שמור אותה!):"
echo
echo "   https://zovex.duckdns.org/$AP"
echo
echo "   ניהול מנהלים (הדף הישן): https://zovex.duckdns.org/$AP/admins"
[ "$c_app" = "200" ] || echo "   ℹ /app/ יעבוד אחרי פריסת האתר (deploy_site_v14.sh)"
