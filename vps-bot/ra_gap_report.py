"""ra_gap_report — ניתוח יומן בלבד (קריאה, בלי שינוי). למה הזרמות נקטעות?

השאלה לפני ra_resume: כשהזרמה נקטעת ("ra: נקטע") — זה בוט אחד תקוע
(בוטים חדשים יעזרו), או שכל הבוטים נתקעו יחד, למשל ניתוק רשת לטלגרם
(בוטים חדשים ייתקעו גם הם, וההמשך רק יוסיף המתנה)?

    journalctl -u zovex-bot --since "24 hours ago" | python3 ra_gap_report.py
"""
import re, sys
from collections import Counter, defaultdict
from datetime import datetime

TS = re.compile(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+")
EV = [
    ("cut",     re.compile(r"ra: נקטע ב-(\d+)/(\d+) \((.*?)\)")),
    ("restart", re.compile(r"Restarting session|Session stopped|Connection lost|null packet|Connection reset|future salts", re.I)),
    ("choke",   re.compile(r"נחנק")),
    ("fail",    re.compile(r"נכשל \(\d+/\d+\) — עדיין בשירות")),
    ("flood",   re.compile(r"FloodWait|FLOOD_WAIT|Waiting for \d+ seconds", re.I)),
    ("vt",      re.compile(r"vt: ffmpeg מת .*?\(קוד (-?\d+)")),
    ("vtstart", re.compile(r"vt: התחלת המרה")),
    ("gap_old", re.compile(r"missing \d+ bytes|no bot could serve|subrange short|אין בוט בריא")),
]
ev = defaultdict(list)       # kind -> [(t, extra)]
for line in sys.stdin:
    m = TS.search(line)
    if not m:
        continue
    t = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").timestamp()
    for kind, rx in EV:
        mm = rx.search(line)
        if mm:
            ev[kind].append((t, mm.groups()))

def near(kind, t, w):
    return sum(1 for x, _ in ev[kind] if abs(x - t) <= w)

cuts = ev["cut"]
print(f"══ הזרמות שנקטעו: {len(cuts)} ══")
if not cuts:
    print("אין שורות 'ra: נקטע' בטווח."); sys.exit(0)
reasons = Counter(re.sub(r"\d+", "N", g[2]) for _, g in cuts)
print("סיבות:")
for r, n in reasons.most_common(6):
    print(f"   {n:4}  {r}")

iso = sysw = 0
rows = []
for t, g in cuts:
    others = near("cut", t, 60) - 1
    rs = near("restart", t, 45)
    ch = near("choke", t, 45) + near("fail", t, 45)
    systemic = others >= 2 or rs >= 3 or ch >= 4
    sysw += systemic; iso += not systemic
    rows.append((t, others, rs, ch, systemic, g))
print(f"\nמבודדות (בוט/נתיב בודד — בוטים חדשים יעזרו): {iso}  ({100 * iso // len(cuts)}%)")
print(f"מערכתיות (הרבה נקטעו/התנתקו באותה דקה):      {sysw}  ({100 * sysw // len(cuts)}%)")

print("\nלפי שעה:  שעה  נקטעו  ניתוקי-session  חניקות  ffmpeg-מת")
hours = defaultdict(lambda: [0, 0, 0, 0])
for k, i in (("cut", 0), ("restart", 1), ("choke", 2), ("vt", 3)):
    for t, _ in ev[k]:
        hours[datetime.fromtimestamp(t).strftime("%m-%d %H")][i] += 1
for h in sorted(hours)[-24:]:
    a = hours[h]
    print(f"   {h}   {a[0]:5}  {a[1]:14}  {a[2]:6}  {a[3]:9}")

print("\nדוגמאות (10 אחרונות):  זמן · נקטעו-בדקה · ניתוקים±45ש · חניקות±45ש · סוג")
for t, o, rs, ch, s, g in rows[-10:]:
    print(f"   {datetime.fromtimestamp(t):%H:%M:%S} · {o:2} · {rs:3} · {ch:3} · {'מערכתי' if s else 'מבודד '} · {g[2][:50]}")

print(f"\nאחרי נפילה למסלול הקודם — תקלות בו (5 דק' אחרי): "
      f"{sum(1 for t, _ in cuts if any(0 <= x - t <= 300 for x, _ in ev['gap_old']))}/{len(cuts)}")
codes = Counter(g[0] for _, g in ev["vt"])
print(f"ffmpeg מת: {len(ev['vt'])} (קודים: {dict(codes)}) · המרות שהתחילו: {len(ev['vtstart'])}")
print(f"סה\"כ ביומן: ניתוקי session {len(ev['restart'])} · חניקות {len(ev['choke'])} · FloodWait {len(ev['flood'])}")
