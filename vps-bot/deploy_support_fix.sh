#!/bin/bash
# ZOVEX · תמיכה: מגבלות שמתאימות לצ'אט + שחרור מכשירים שנחסמו בגלל הצ'אט. --rollback להסרה.
set -u
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
DIR=/opt/zovex-bot; PY="$DIR/venv_k/bin/python"; [ -x "$PY" ] || PY="$DIR/venv/bin/python"
RAW="https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
die(){ echo "❌ $*"; exit 1; }
for f in zv_tokens.py fix_support_limits.py; do curl -fsSL "$RAW/$f" -o "$T/$f" || die "הורדת $f נכשלה"; done
if [ "${1:-}" = "--rollback" ]; then
  MAIN_PY=$DIR/main.py python3 $T/fix_support_limits.py --revert
  [ -f $DIR/zv_tokens.py.before_support ] && cp $DIR/zv_tokens.py.before_support $DIR/zv_tokens.py
  systemctl restart zovex-bot; echo "✅ הוסר"; exit 0; fi
"$PY" -c "import ast;ast.parse(open('$T/zv_tokens.py').read())" || die "קובץ פגום"
cp $DIR/main.py $T/main.before
systemctl stop zovex-bot
[ -f $DIR/zv_tokens.py ] && cp $DIR/zv_tokens.py $DIR/zv_tokens.py.before_support && cp $T/zv_tokens.py $DIR/zv_tokens.py
MAIN_PY=$DIR/main.py python3 $T/fix_support_limits.py
"$PY" -m py_compile $DIR/main.py || { cp $T/main.before $DIR/main.py; echo "⚠ שגיאת תחביר — שוחזר"; }
# שחרור סשנים שנחסמו בגלל ריענון/שליחה בצ'אט התמיכה (רק אלה)
python3 - "$DIR/zv_sessions.json" <<'PY'
import json,sys,os
p=sys.argv[1]
if os.path.exists(p):
    d=json.load(open(p,encoding="utf-8")); n=0
    for s in d.values():
        if isinstance(s,dict) and any(k in str(s.get("blocked","")) for k in ("fb_read","fb_send")):
            s.pop("blocked",None); s.pop("blocked_at",None); s["h"]={}; n+=1
    json.dump(d,open(p,"w",encoding="utf-8"),ensure_ascii=False)
    print(f"   שוחררו {n} מכשירים שנחסמו בגלל צ'אט התמיכה")
PY
systemctl start zovex-bot
ok=0; for i in $(seq 1 45); do sleep 2; curl -fsS -m 5 -o /dev/null http://127.0.0.1:8000/app/version && { ok=1; break; }; done
if [ $ok != 1 ]; then cp $T/main.before $DIR/main.py; cp $DIR/zv_tokens.py.before_support $DIR/zv_tokens.py 2>/dev/null; systemctl restart zovex-bot; die "השרת לא עלה — שוחזר"; fi
echo "✅ התמיכה מתאימה לצ'אט: ריענון כל 15 שניות לא חוסם יותר, עד 20 הודעות ל-10 דקות, ואימייל עם + עובד."
