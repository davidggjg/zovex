#!/usr/bin/env bash
# ZOVEX · האם הייבוא תקע את השרת? מצליב את שעות הייבוא עם קפיאות וניתוקים. רק קורא, לא משנה כלום.
#   sudo bash why_stuck2.sh [משעה]        ברירת מחדל: 11:00 היום, שעון השרת
set -u
SVC=zovex-bot; A=${1:-11:00}
echo "⏳ קורא את היומן, עד דקה וחצי…"
{ echo "━━ ① ייבוא (יממה אחרונה)"
timeout 60 journalctl -u $SVC --since "-24 hours" --no-pager -o short-iso 2>/dev/null | grep -E 'POST /import/(start|stop)|\| import: |bulk import' | sed -E 's/^[0-9]{4}-([0-9-]+)T([0-9:]{5})\S* \S+ \S+ /\1 \2 /; s/[0-9-]+ [0-9:,]+ \| //; s/([0-9]{1,3}\.[0-9]{1,3})\.[0-9]{1,3}\.[0-9]{1,3}:[0-9]+/\1.x.x/; s/(t\.me\/|-100)[^ ]+/\1…/g' | cut -c1-150 | uniq -c -f2 | tail -14
timeout 70 journalctl -u $SVC --since "$(date +%F) $A" --no-pager -o short-iso-precise 2>/dev/null | python3 -c '
import sys, re
from collections import Counter, defaultdict
from datetime import datetime
B, why, ours, gaps, before, prev, last = defaultdict(Counter), Counter(), Counter(), [], Counter(), None, ""
def clean(s):
    s = re.sub(r"\d{8,}:[\w-]{30,}", "<טוקן>", s); s = re.sub(r"\?\S*", "", s)
    return re.sub(r"\d+", "#", re.sub(r"(?:pool_)?(?:bot|user|live)_?\d+", "<בוט>", s))[:105]
LIB = re.compile(r"Connecting|Connection established|NetworkTask|Disconnected|Session (?:stopped|started|init)|PingTask|^\w+ \| (?:Device|System):|HTTP/1")
for l in sys.stdin:
    m = re.match(r"(\d{4}-\S+?)(?:[+-]\d\d:?\d\d|Z) \S+ ([^:\[]+)(?:\[\d+\])?: (.*)", l)
    if not m or m[2].startswith("systemd"):
        prev = None; continue
    t = datetime.fromisoformat(m[1].replace(",", ".")); s = re.sub(r"^\d{4}-\d\d-\d\d [\d:,]+ \| ", "", m[3])
    b = B[t.strftime("%H:") + "%02d" % (t.minute // 5 * 5)]
    if prev:
        g = (t - prev).total_seconds()
        if g >= 1: b["קפיאות"] += 1; b["שניות"] += g; b["ארוכה"] = max(b["ארוכה"], g); before[clean(last)] += g; gaps.append(g)
    prev, last = t, s
    if "Connecting to" in s: b["חיבורים"] += 1
    if re.search(r"/import/start", s): b["ייבוא"] += 1
    if "POST /content" in s: b["שמירות"] += 1
    r = re.search(r"Restarting session due to - (.*)", s)
    if r: why[clean(r[1])] += 1; b["נפילות"] += 1
    elif not LIB.search(s) and not re.search(r"^\s|Traceback|zv_guard", s): ours[clean(s)] += 1
print("\n━━ ② כל 5 דקות (קפיאה = השרת שתק שנייה ומעלה)\nשעה   חיבורים נפילות קפיאות סהכ-שניות הארוכה שמירות ייבוא")
for k in sorted(B):
    b = B[k]; print(k, *(str(round(b[x])).rjust(7) for x in ("חיבורים", "נפילות", "קפיאות", "שניות", "ארוכה", "שמירות")), "  ◀ התחיל" if b["ייבוא"] else "")
print("\n━━ ③ למה חיבורים נפלו"); [print(f"{v:6} {k}") for k, v in why.most_common(8)]
print("\n━━ ④ מה היה ממש לפני הקפיאות (סך שניות)"); [print(f"{v:6.0f} {k}") for k, v in before.most_common(8)]
print("\n━━ ⑤ הודעות של הקוד שלנו"); [print(f"{v:6} {k}") for k, v in ours.most_common(14)]
'
echo; echo "━━ ⑥ עכשיו · עומס $(cut -d' ' -f1-3 /proc/loadavg) · קטלוג $(du -h /opt/zovex-bot/data/content.json | cut -f1) · חיבורים פתוחים $(ss -tnHp state established 2>/dev/null | grep -c "pid=$(systemctl show -p MainPID --value $SVC),")"
top -b -n2 -d2 | awk '/^top/{n++} n==2 && $1 ~ /^[0-9]+$/ {print $9"%", $12}' | head -5
curl -s -m 8 -o /dev/null -w 'תשובה %{http_code} תוך %{time_total} שניות\n' http://127.0.0.1:8000/ping
} 2>&1 | tee ~/zovex-why2.txt
echo; echo "לא שיניתי כלום בשרת."
