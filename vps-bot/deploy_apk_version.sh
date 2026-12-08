#!/bin/bash
# ZOVEX · ה-APK שמוגש תמיד מהגרסה האחרונה + מצב חי בפאנל + קישור שיתוף /zovex-<גרסה>.apk.   --rollback להסרה.
# לא נוגע בדריסת url/apk ב-/app/version, בשומר של _apk_source_url, ב-/feedback ובאימות האפליקציה.
set -u
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
DIR=/opt/zovex-bot; PY="$DIR/venv_k/bin/python"; [ -x "$PY" ] || PY="$DIR/venv/bin/python"; [ -x "$PY" ] || PY=python3
RAW="https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot"
GH_APK="https://github.com/davidggjg/zovex-android/releases/latest/download/zovex.apk"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
die(){ echo "❌ $*"; exit 1; }
for f in zv_apk.py fix_apk_version.py nginx_apk.py panel_apk.js patch_panel_apk.py; do curl -fsSL "$RAW/$f" -o "$T/$f" || die "הורדת $f נכשלה"; done
SITE=$(grep -lE "server_name[^;]*zovex\.duckdns\.org" /etc/nginx/sites-enabled/* 2>/dev/null | head -1); [ -n "$SITE" ] && SITE=$(readlink -f "$SITE")
if [ "${1:-}" = "--rollback" ]; then
  MAIN_PY=$DIR/main.py python3 $T/fix_apk_version.py --revert
  PANEL=$DIR/admin.html JS=$T/panel_apk.js python3 $T/patch_panel_apk.py --revert
  [ -n "$SITE" ] && python3 $T/nginx_apk.py "$SITE" --revert && nginx -t && systemctl reload nginx
  systemctl restart zovex-bot; echo "✅ הוסר"; exit 0; fi
"$PY" -m py_compile "$T/zv_apk.py" || die "קובץ פגום"
cp $DIR/main.py $T/main.before; cp $DIR/admin.html $T/admin.before
[ -f $DIR/zv_apk.py ] && cp $DIR/zv_apk.py $T/zv_apk.before
cp $T/zv_apk.py $DIR/zv_apk.py; chown --reference=$DIR/main.py $DIR/zv_apk.py 2>/dev/null
MAIN_PY=$DIR/main.py python3 $T/fix_apk_version.py || die "התיקון ב-main.py נכשל"
"$PY" -m py_compile $DIR/main.py || { cp $T/main.before $DIR/main.py; die "שגיאת תחביר — שוחזר"; }
PANEL=$DIR/admin.html JS=$T/panel_apk.js python3 $T/patch_panel_apk.py || { cp $T/admin.before $DIR/admin.html; echo "⚠ הפאנל לא עודכן"; }
restore(){ cp $T/main.before $DIR/main.py; cp $T/admin.before $DIR/admin.html
  if [ -f $T/zv_apk.before ]; then cp $T/zv_apk.before $DIR/zv_apk.py; else rm -f $DIR/zv_apk.py; fi
  systemctl restart zovex-bot; }
systemctl restart zovex-bot
ok=0; for i in $(seq 1 60); do sleep 2; curl -fsS -m 5 -o /dev/null http://127.0.0.1:8000/app/version && { ok=1; break; }; done
[ $ok = 1 ] || { restore; die "השרת לא עלה — שוחזר"; }
SC=$(curl -s -o /dev/null -w '%{http_code}' -m 8 -X POST -H 'Content-Type: application/json' -d '{"password":""}' http://127.0.0.1:8000/app/apk/state)
case "$SC" in 401|403|429) echo "   המודול נטען (/app/apk/state → $SC בלי סיסמה)";;
  *) journalctl -u zovex-bot --since "-3 min" --no-pager | grep -i "zv_apk"; restore; die "המודול לא נטען (/app/apk/state → $SC) — שוחזר";; esac
# ── nginx: קישור השיתוף ──
if [ -n "$SITE" ]; then
  cp "$SITE" $T/site.before
  if python3 $T/nginx_apk.py "$SITE"; then
    nginx -t 2>$T/ngx.err && systemctl reload nginx || { cat $T/ngx.err; cp $T/site.before "$SITE"; echo "⚠ nginx -t נכשל — קישור השיתוף לא פעיל (השאר עובד)"; }
  fi
else echo "⚠ לא נמצא קובץ nginx — קישור השיתוף לא פעיל (השאר עובד)"; fi
# ── מצב ──
PW=$(grep -E '^PANEL_PASSWORD=' $DIR/.env 2>/dev/null | head -1 | cut -d= -f2- | tr -d '"'"'"'\r')
GHS=$(curl -sIL -m 20 "$GH_APK" | grep -i '^content-length' | tail -1 | tr -dc '0-9')
echo "   בגיטהאב עכשיו: ${GHS:-?} בתים"
if [ -n "$PW" ]; then
  J=$(PW="$PW" python3 -c 'import json,os;print(json.dumps({"password":os.environ["PW"]}))')
  curl -s -m 10 -X POST -H 'Content-Type: application/json' -d "$J" http://127.0.0.1:8000/app/apk/refresh >/dev/null
  for i in $(seq 1 20); do
    sleep 3
    S=$(curl -s -m 10 -X POST -H 'Content-Type: application/json' -d "$J" http://127.0.0.1:8000/app/apk/state)
    L=$(echo "$S" | python3 -c 'import json,sys;d=json.load(sys.stdin);print(("מוריד %s/%sMB · %sKB/ש" % (d["got_mb"],d["total_mb"],d["speed_kbps"])) if d["downloading"] else ("✓ תואם" if d["match"] else "✗ לא תואם"), "| אחרונה:", d["latest"], "| בשרת:", d["file_version"] or "—", "|", d["size"], "בתים", ("| "+d["error"]) if d["error"] else "")' 2>/dev/null)
    echo "   $L"; echo "$S" | grep -q '"downloading":true' || break
  done
  echo "$S" | grep -q '"downloading":true' && echo "   ההורדה ממשיכה ברקע — רואים את ההתקדמות בפאנל (ניהול → גרסת אפליקציה)."
else echo "   (לא נמצאה סיסמה ב-.env — המצב מוצג בפאנל)"; fi
H=$(curl -sI -m 10 --resolve zovex.duckdns.org:443:127.0.0.1 https://zovex.duckdns.org/app/apk | head -1 | tr -d '\r')
echo "   HEAD /app/apk → $H   (200 = תואם, 503 = עוד לא — לא מוגש קובץ ישן)"
echo "✅ הותקן. בפאנל: ניהול → גרסת אפליקציה — מצב חי, '🔄 רענן APK' וקישור לשיתוף."
