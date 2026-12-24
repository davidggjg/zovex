#!/usr/bin/env bash
# ZOVEX · לוח שידורים: מקורות חדשים ל-17 ערוצים + דוח של כל ערוץ חי בלי לוח.
# מחליף רק את /opt/zovex-bot/epg_build.py (עם גיבוי), מריץ אותו פעם אחת ומדפיס דוח.
# בלי restart לבוט.   sudo ZOVEX_REF=<SHA> bash deploy_epg_fix.sh [--rollback]
set -u
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
DEST=/opt/zovex-bot/epg_build.py; BAK=$DEST.bak_epg_fix
if [ "${1:-}" = "--rollback" ]; then
  [ -f "$BAK" ] && cp "$BAK" "$DEST" && python3 "$DEST" >/dev/null 2>&1; echo "↩️ שוחזר"; exit 0
fi
T=$(mktemp); trap 'rm -f "$T"' EXIT
curl -fsSL "https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot/epg_build.py" -o "$T" || { echo "❌ הורדה נכשלה"; exit 1; }
python3 -c "import ast,sys; ast.parse(open('$T').read())" || { echo "❌ הקובץ פגום — לא נגעתי"; exit 1; }
# מגבים את מה שמותקן עכשיו; הרצה חוזרת של אותו קובץ לא דורסת את הגיבוי
cmp -s "$T" "$DEST" || cp "$DEST" "$BAK" 2>/dev/null
install -m 644 "$T" "$DEST"
echo "→ בונה לוח שידורים…"
python3 "$DEST" 2>&1 | grep -E "וואלה:|HOT|FreeTV|נכשל|ערוצים" | head -12
echo
echo "══════ דוח ערוצים חיים ══════"
python3 - <<'PY'
import json, time, importlib.util
from collections import defaultdict
now = time.time()
items = [e for e in json.load(open("/opt/zovex-bot/data/content.json")) if e.get("is_live")]
epg = json.load(open("/opt/zovex-bot/data/epg.json")).get("channels", {})
s = importlib.util.spec_from_file_location("e", "/opt/zovex-bot/epg_build.py")
m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
def has(slug):
    return any(p.get("end", 0) > now for p in (epg.get(slug) or {}).get("programs", []))
on = lambda e: "🟢" if e.get("live_enabled") else "⚪"
noslug = [e for e in items if not e.get("custom_slug")]
nomap  = [e for e in items if e.get("custom_slug") and e["custom_slug"] not in m.MAP]
empty  = [e for e in items if e.get("custom_slug") in m.MAP and not has(e["custom_slug"])]
ok     = [e for e in items if e.get("custom_slug") in m.MAP and has(e["custom_slug"])]
print(f"ערוצים חיים: {len(items)} · עם לוח: {len(ok)} · ממופים בלי לוח: {len(empty)} · לא ממופים: {len(nomap)} · בלי slug: {len(noslug)}")
print("\n— ממופים אבל בלי לוח (המקור לא מחזיר) —")
for e in empty: print(f"  {on(e)} {e['custom_slug']:<22} {e.get('title','')}")
print("\n— לא ממופים בכלל (אין להם מקור לוח) —")
for e in nomap: print(f"  {on(e)} {e['custom_slug']:<22} {e.get('title','')}")
print("\n— בלי custom_slug (לוח לא יכול להופיע) —")
for e in noslug: print(f"  {on(e)} {e.get('title','')}")
# אותו מקור על כמה ערוצים — לפעמים בכוונה (גיבוי), לפעמים טעות
use = defaultdict(list)
for slug, v in m.MAP.items():
    first = (v if isinstance(v, list) else [v])[0]
    use[first].append(slug)
print("\n— אותו מקור ראשי לכמה ערוצים (לבדוק שזה בכוונה) —")
titles = {e.get("custom_slug"): e.get("title", "") for e in items}
for k, slugs in use.items():
    if len(slugs) > 1:
        print(f"  {k}: " + " | ".join(f"{s} ({titles.get(s,'?')})" for s in slugs))
PY
