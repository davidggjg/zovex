#!/bin/bash
# ZOVEX · שידורים חיים: מוסתרים כברירת מחדל + הפעלה ערוץ-ערוץ בפאנל. --rollback להסרה.
set -u
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
DIR=/opt/zovex-bot; PY="$DIR/venv_k/bin/python"; [ -x "$PY" ] || PY="$DIR/venv/bin/python"
RAW="https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
die(){ echo "❌ $*"; exit 1; }
for f in fix_live_gate.py patch_panel_live.py panel_live.js; do curl -fsSL "$RAW/$f" -o "$T/$f" || die "הורדת $f נכשלה"; done
if [ "${1:-}" = "--rollback" ]; then
  MAIN_PY=$DIR/main.py python3 $T/fix_live_gate.py --revert; PANEL=$DIR/admin.html python3 $T/patch_panel_live.py --revert
  systemctl restart zovex-bot; echo "✅ הוסר — כל הערוצים חזרו להופיע כמו קודם"; exit 0; fi
# ── 1. גיבוי מלא לפני כל שינוי ─────────────────────────────────────────────
TS=$(date +%Y%m%d-%H%M%S); B=$DIR/data/live_backup_$TS; mkdir -p "$B"
cp $DIR/data/content.json "$B/content.json" || die "גיבוי התוכן נכשל — לא נגעתי בכלום"
python3 - "$DIR/data/content.json" "$B/live_channels.json" <<'PY'
import json,sys
d=json.load(open(sys.argv[1],encoding="utf-8"))
live=[m for m in d if isinstance(m,dict) and (m.get("is_live") is True or m.get("category")=="שידורים חיים")]
json.dump(live,open(sys.argv[2],"w",encoding="utf-8"),ensure_ascii=False,indent=1)
print(f"   גובו {len(live)} ערוצים חיים (מתוך {len(d)} פריטים) + התוכן המלא")
PY
echo "   גיבוי: $B"
cp $DIR/main.py $T/main.before; cp $DIR/admin.html $T/admin.before
# ── 2. שרת + פאנל ───────────────────────────────────────────────────────────
MAIN_PY=$DIR/main.py python3 $T/fix_live_gate.py || die "התיקון לשרת לא הוחל (לא שונה כלום)"
"$PY" -m py_compile $DIR/main.py || { cp $T/main.before $DIR/main.py; die "שגיאת תחביר — שוחזר"; }
PANEL=$DIR/admin.html JS=$T/panel_live.js python3 $T/patch_panel_live.py || { cp $T/admin.before $DIR/admin.html; echo "⚠ הפאנל לא עודכן"; }
systemctl restart zovex-bot
ok=0; for i in $(seq 1 45); do sleep 2; curl -fsS -m 5 -o /dev/null http://127.0.0.1:8000/app/version && { ok=1; break; }; done
[ $ok = 1 ] || { cp $T/main.before $DIR/main.py; cp $T/admin.before $DIR/admin.html; systemctl restart zovex-bot; die "השרת לא עלה — שוחזר"; }
# ── 3. אימות ─────────────────────────────────────────────────────────────────
python3 - <<'PY'
import json,urllib.request
g=lambda p: json.load(urllib.request.urlopen("http://127.0.0.1:8000"+p, timeout=120))
full=g("/content"); lite=g("/content/lite"); live=g("/content/live")
isl=lambda m: m.get("is_live") is True or m.get("category")=="שידורים חיים"
print(f"   בפאנל (/content): {sum(map(isl,full))} ערוצים — שום דבר לא נמחק")
print(f"   לציבור (/content/live): {len(live)} · בקטלוג הציבורי: {sum(map(isl,lite))} ערוצים")
PY
echo "✅ השידורים החיים מוסתרים. מפעילים ערוץ-ערוץ בפאנל → טאב 'שידורים חיים' (מתג ירוק = מוצג)."
