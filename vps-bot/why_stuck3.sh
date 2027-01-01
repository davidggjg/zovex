#!/usr/bin/env bash
# ZOVEX · איפה השרת מבזבז זמן, ואיך חיבורי טלגרם נסגרים. רק מודד (45 שניות), לא משנה כלום.
set -u
[ "$(id -u)" = 0 ] || { echo "צריך sudo"; exit 1; }
SVC=zovex-bot; P=$(systemctl show -p MainPID --value $SVC); D=${ZV_DATA:-/opt/zovex-bot/data}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
SPY=~/zv-tools/py-spy; SEC=${ZV_SEC:-45}
echo "⏳ מודד כדקה…"
[ -x $SPY ] && { timeout $((SEC+15)) $SPY record -d $SEC -r 20 --gil -f raw -o "$T/cpu" --pid "$P" >"$T/spy.log" 2>&1 & }
timeout 50 journalctl -u $SVC --since "${ZV_DAY:-2027-01-01} 12:38" --until "${ZV_DAY:-2027-01-01} 12:52" --no-pager -o short-iso-precise >"$T/log" 2>/dev/null &
python3 - "$P" "$SEC" >"$T/net" <<'PY'
import subprocess, re, sys, time
from statistics import median
pid, sec = sys.argv[1], int(sys.argv[2]); S, first, t0 = {}, None, time.time()
while time.time() - t0 < sec:
    now = time.time(); seen = set()
    o = subprocess.run(["ss", "-tinpH"], capture_output=True, text=True).stdout.splitlines()
    for a, b in zip(o, o[1:]):
        if f"pid={pid}," not in a or not b[:1].isspace(): continue
        f = a.split(); ip = f[4].rsplit(":", 1)[0]
        if not re.match(r"149\.154|91\.108|91\.105", ip): continue
        k = f[3].rsplit(":", 1)[1] + ip; seen.add(k); g = lambda n: int((re.search(n + r":(\d+)", b) or [0, 0])[1])
        if k not in S: S[k] = {"born": now, "ip": ip, "old": first is None}
        S[k].update(end=now, rcv=g("lastrcv"), snd=g("lastsnd"), got=g("bytes_received"), st=f[0], retr=g("retrans"))
    first = first or seen; time.sleep(max(0, 1 - (time.time() - now)))
dead = [c for c in S.values() if c["end"] < now - 0.5]; new = [c for c in dead if not c["old"]]
print(f"חיבורים עכשיו {len(S) - len(dead)} · נסגרו ב-{sec} שניות {len(dead)}")
if dead:
    life = [c["end"] - c["born"] for c in new]
    print("משך חיים של חיבור שנפתח ונסגר:", f"{median(life):.0f} שניות ({len(life)})" if life else "אף אחד")
    print("שתיקה לפני הסגירה: עד 2ש", sum(c["rcv"] < 2000 for c in dead), "· 2-8ש", sum(2000 <= c["rcv"] < 8000 for c in dead), "· מעל 8ש", sum(c["rcv"] >= 8000 for c in dead))
    print("כמה הורידו לפני הסגירה: עד 20KB", sum(c["got"] < 20000 for c in dead), "· עד 1MB", sum(20000 <= c["got"] < 1e6 for c in dead), "· יותר", sum(c["got"] >= 1e6 for c in dead))
    print("מצב אחרון:", {s: sum(c["st"] == s for c in dead) for s in {c["st"] for c in dead}}, "· עם חבילות אבודות", sum(c["retr"] > 0 for c in dead))
for ip in sorted({c["ip"] for c in S.values()}): x = [c for c in S.values() if c["ip"] == ip]; print(f"  {ip}: סהכ {len(x)}, נסגרו {sum(c in dead for c in x)}")
PY
wait
echo; echo "━━ ① חיבורי טלגרם"; cat "$T/net"
echo; echo "━━ ② מה תופס את המעבד בתוך השרת"
if [ -s "$T/cpu" ]; then python3 - "$T/cpu" <<'PY'
import sys, re
from collections import Counter
mine, leaf, n = Counter(), Counter(), 0
for l in open(sys.argv[1], encoding="utf-8"):
    st, _, c = l.rpartition(" ")
    if not c.strip().isdigit(): continue
    c = int(c); fr = st.split(";"); n += c; short = lambda x: re.sub(r"\(.*/", "(", x)[:70]
    leaf[short(fr[-1])] += c; m = [f for f in fr if "main.py" in f and "<module>" not in f and "uvicorn" not in f]
    mine[short(m[-1]) if m else "ספרייה: " + next((short(f) for f in fr if re.search(r"pyrogram|starlette|httpx|uvicorn/prot", f)), short(fr[-1]))] += c
print("פונקציות:"); [print(f"{v*100/n:5.1f}% {k}") for k, v in mine.most_common(12)]
print("שורות:"); [print(f"{v*100/n:5.1f}% {k}") for k, v in leaf.most_common(8)]
PY
else echo "לא נמדד: $(tail -2 "$T/spy.log" 2>/dev/null)"; fi
echo; echo "━━ ③ מסביב לקפיאות של הייבוא"
python3 - "$T/log" <<'PY'
import sys, re
from datetime import datetime
L = []
for l in open(sys.argv[1], encoding="utf-8", errors="replace"):
    m = re.match(r"(\d{4}-\S+?)(?:[+-]\d\d:?\d\d|Z) \S+ [^:]+: (.*)", l)
    if m: L.append((datetime.fromisoformat(m[1].replace(",", ".")), m[2]))
def c(s):
    s = re.sub(r"\d{8,}:[\w-]{30,}", "<טוקן>", re.sub(r"^\d{4}-\d\d-\d\d [\d:,]+ \| ", "", s)); s = re.sub(r"\?\S*", "", s)
    return re.sub(r"(\d+\.\d+)\.\d+\.\d+", r"\1.x.x", s)[:115]
noise = re.compile(r"Connect|Network|Disconn|Session|Ping|Device|System:|Time synced|Handler")
for i in range(1, len(L)):
    g = (L[i][0] - L[i-1][0]).total_seconds()
    if g < 15: continue
    print(f"● {L[i-1][0]:%H:%M:%S} ← שתק {g:.0f} שניות\n  לפני:"); [print("   ", c(s)) for _, s in [x for x in L[max(0, i-400):i] if not noise.search(x[1])][-5:]]
    print("  אחרי:"); [print("   ", c(s)) for _, s in [x for x in L[i:i+400] if not noise.search(x[1])][:4]]
imp = [x for x in L if re.search(r"import|TMDB|tmdb|copy|Waiting for", x[1])]; print("שורות של הייבוא:", len(imp)); [print("   ", f"{t:%H:%M:%S}", c(s)) for t, s in imp[:8]]
PY
echo; echo "━━ ④ קבצים כבדים"; find "$D" -maxdepth 1 -type f -size +1M -printf '%s %f\n' 2>/dev/null | sort -rn | head -8 | awk '{printf "%6.1fMB %s\n",$1/1048576,$2}'
echo; echo "לא שיניתי כלום בשרת."
