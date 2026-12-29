#!/usr/bin/env python3
# ZOVEX · סדרה שעלתה פעמיים: משאיר עותק אחד מכל פרק.
#   sudo python3 dedup_series.py https://zovex.duckdns.org/FullHouse          # מראה, שואל, ומוחק
#   sudo python3 dedup_series.py https://zovex.duckdns.org/FullHouse --undo   # מחזיר את מה שנמחק
# מוחק רק רשומות מהקטלוג. הקבצים בטלגרם נשארים. אין צורך בהפעלה מחדש.
import getpass, json, os, re, subprocess, sys, time, urllib.error, urllib.parse as up, urllib.request as ur
from collections import Counter, defaultdict

DIR = os.environ.get("ZV_DIR", "/opt/zovex-bot")
API = os.environ.get("ZV_API", "http://127.0.0.1:8000")
BAK = os.path.join(DIR, "dedup_backups")

def die(m): sys.exit("❌ " + m)

def setting(name):
    env = {}
    try:
        for l in open(DIR + "/.env", encoding="utf-8", errors="replace"):
            k, eq, v = l.strip().removeprefix("export ").partition("=")
            if eq: env[k.strip()] = v.strip().strip("\"'")
    except OSError: pass
    if env.get(name): return env[name]
    try:
        pid = subprocess.run(["systemctl", "show", "-p", "MainPID", "--value", "zovex-bot"], capture_output=True, text=True).stdout.strip()
        for l in open(f"/proc/{int(pid)}/environ", "rb").read().split(b"\0"):
            k, _, v = l.decode("utf-8", "replace").partition("=")
            if k == name: return v
    except (OSError, ValueError): pass
    return ""

def catalog():
    d = setting("DATA_DIR") or DIR + "/data"
    p = os.path.join(d if os.path.isabs(d) else os.path.join(DIR, d), "content.json")
    try: return json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError) as e: die(f"לא הצלחתי לקרוא את הקטלוג: {e}")

def mutate(**kw):
    pw = setting("PANEL_PASSWORD") or getpass.getpass("סיסמת הפאנל: ")
    r = ur.Request(API + "/content/mutate", json.dumps({"password": pw, **kw}).encode(), {"Content-Type": "application/json"})
    try: return json.load(ur.build_opener(ur.ProxyHandler({})).open(r, timeout=120))
    except urllib.error.HTTPError as e: die(f"השרת סירב ({e.code}): {e.read().decode('utf-8', 'replace')[:200]}")
    except OSError as e: die(f"השרת לא ענה: {e}. לבדוק מה המצב לפני שמריצים שוב")

def ask(q):
    try: return input(q + " [y = כן / Enter = לא] ").strip().lower() == "y"
    except EOFError: return False

norm = lambda s: re.sub(r"[^\w]+", " ", re.sub(r"[\u0591-\u05c7\"'׳״`’]", "", str(s or ""))).strip().lower()
dub = lambda s: bool(re.search(r"דובב|דיבוב", str(s or "")))
name = lambda e: str(e.get("series_name") or "").strip()
def num(v):
    try: return int(float(v))
    except (TypeError, ValueError): return None

args = [a for a in sys.argv[1:] if not a.startswith("--")]
if len(args) != 1: die("חסר קישור לסדרה")
slug = up.unquote(up.urlsplit(args[0]).path if "://" in args[0] else args[0]).strip("/").split("/")[0]
if not slug: die("הקישור לא מצביע על סדרה")
tag = re.sub(r"[^\w-]+", "_", slug)
rows = catalog()

if "--undo" in sys.argv:
    f = sorted(x for x in (os.listdir(BAK) if os.path.isdir(BAK) else []) if x.startswith(tag + "__") and x.endswith(".json"))
    if not f: die("אין מה להחזיר")
    have = {str(e.get("id")) for e in rows}
    old = [e for e in json.load(open(f"{BAK}/{f[-1]}", encoding="utf-8")) if str(e.get("id")) not in have]
    if not old: print("✅ הכול כבר בקטלוג"); sys.exit()
    if ask(f"להחזיר {len(old)} פרקים?"): print("✅ הוחזרו:", mutate(upsert=old)["added"])
    sys.exit()

main = Counter(name(e) for e in rows if name(e) and str(e.get("custom_slug") or "").lower() == slug.lower())
if not main:
    main = Counter(name(e) for e in rows if name(e) and norm(name(e)) == norm(slug.replace("-", " ")))
if not main: die(f"לא נמצאה סדרה עם הכתובת {slug}")
top = main.most_common(1)[0][0]
if any(dub(n) != dub(top) for n in main): die("הכתובת משותפת לגרסה רגילה ולמדובבת. לא נגעתי בכלום")
keys = {norm(n) for n in main}
eps = [e for e in rows if name(e) and norm(name(e)) in keys]
ids = Counter(str(e.get("id")) for e in rows)

def rank(e):        # הקטן נשאר: הכתובת שביקשת, אחר כך הרשומה המלאה, אחר כך הוותיקה (שם היסטוריית הצפייה)
    full = sum(bool(e.get(k)) for k in ("tmdb_id", "thumbnail_url", "description", "video_url"))
    return (not e.get("video_url"), str(e.get("custom_slug") or "").lower() != slug.lower(), name(e) != top, -full,
            str(e.get("created_date") or e.get("added_at") or "9"), num(e.get("channel_msg_id")) or 0)

groups, odd = defaultdict(list), []
for e in eps:
    s, n = num(e.get("season_number")), num(e.get("episode_number"))
    if n is None: odd.append(e)
    else: groups[(1 if s is None else s, n, num(e.get("episode_number_end")) or n)].append(e)

drop, skip = [], []
for k, g in sorted(groups.items()):
    g.sort(key=rank)
    for e in g[1:]:
        mixed = dub(e.get("title")) != dub(g[0].get("title")) or dub(e.get("episode_title")) != dub(g[0].get("episode_title"))
        bad = mixed or not e.get("id") or ids[str(e["id"])] != 1      # מזהה משותף: מחיקה הייתה מסירה את שניהם
        (skip if bad else drop).append((k, e, g[0]))

print(f"\nסדרה: {' / '.join(sorted({name(e) for e in eps}))}\nרשומות עכשיו: {len(eps)} · פרקים שונים: {len(groups)} · כפולים למחיקה: {len(drop)}\n")
for s in sorted({k[0] for k in groups}):
    print(f"  עונה {s}: {sum(k[0] == s for k in groups)} פרקים, {sum(k[0] == s for k, *_ in drop)} כפולים")
day = lambda e: str(e.get("created_date") or e.get("added_at") or "לא ידוע")[:10]
if drop:
    show = lambda c: ", ".join(f"{d} ({n})" for d, n in sorted(c.items()))
    print("\nנשארים, לפי יום העלאה:", show(Counter(day(g[0]) for g in groups.values())))
    print("נמחקים, לפי יום העלאה:", show(Counter(day(e) for _, e, _ in drop)))
    print("\nדוגמאות:")
    for (s, n, _), e, keep in drop[:4]:
        print(f"  ע{s} פ{n}: נשארת הודעה {keep.get('channel_msg_id') or '?'} · נמחקת הודעה {e.get('channel_msg_id') or '?'}")
if skip: print(f"\n⚠️ {len(skip)} כפולים שלא אגע בהם (מדובב מול רגיל, או מזהה משותף):", ", ".join(f"ע{k[0]} פ{k[1]}" for k, *_ in skip[:20]))
if odd: print(f"⚠️ {len(odd)} רשומות בלי מספר פרק. לא אגע בהן")
if not drop: print("✅ אין כפילויות למחיקה"); sys.exit()
if not ask(f"\nלמחוק {len(drop)} כפולים ולהשאיר עותק אחד מכל פרק?"): print("לא נגעתי בכלום"); sys.exit()

os.makedirs(BAK, mode=0o700, exist_ok=True)
f = f"{BAK}/{tag}__{time.strftime('%Y%m%d-%H%M%S')}.json"
with open(f, "w", encoding="utf-8") as h: json.dump([e for _, e, _ in drop], h, ensure_ascii=False, indent=1)
gone = {str(e["id"]) for _, e, _ in drop}
print("נמחקו:", mutate(delete_ids=sorted(gone)).get("deleted"))
now = {str(e.get("id")) for e in catalog()}
lost = [k for k, g in groups.items() if str(g[0].get("id")) not in now]
if gone & now or lost: die(f"הבדיקה אחרי המחיקה לא תקינה ({len(gone & now)} לא נמחקו, {len(lost)} פרקים חסרים). להחזיר: אותה פקודה עם --undo")
print(f"✅ נשאר עותק אחד מכל פרק: {len(groups)} פרקים. לרענן את האתר.\nלהחזרה: אותה פקודה עם ‎--undo")
