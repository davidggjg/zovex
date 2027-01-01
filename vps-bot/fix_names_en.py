#!/usr/bin/env python3
# ZOVEX · כתובות באנגלית לפי השם האמיתי ב-TMDB, במקום עברית או תעתיק (hmchtrt).
#   sudo python3 fix_names_en.py          # בודק, מראה רשימה, ושואל לפני שמירה
#   sudo python3 fix_names_en.py --bg     # אותו דבר ברקע, ושומר לבד בסוף. אפשר לסגור את הטרמינל
#   sudo python3 fix_names_en.py --status # מה המצב      --stop # עוצר
#   sudo python3 fix_names_en.py --undo   # מחזיר את מה שהיה לפני השמירה האחרונה
# משנה רק: custom_slug, en_title, tmdb_id (אם חסר), old_slugs. כתובת אנגלית תקינה לא משתנה.
# נשמר רק זיהוי ודאי. מה שלא ודאי נכתב לרשימה ולא נוגעים בו. אין צורך בהפעלה מחדש.
import fcntl, getpass, html, json, os, re, signal, socket, subprocess, sys, threading, time, unicodedata
import urllib.error, urllib.parse as up, urllib.request as ur
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

DIR = os.environ.get("ZV_DIR", "/opt/zovex-bot")
SITE = os.environ.get("ZV_SITE", "/opt/zovex-site")
API = os.environ.get("ZV_API", "http://127.0.0.1:8000")
TMDB = os.environ.get("ZV_TMDB", "https://api.themoviedb.org/3")
OUT = os.environ.get("ZV_REPORT", os.path.expanduser("~/zovex-names.txt"))
BAK = os.path.join(DIR, "names_backups")
LOG, LOCK = OUT + ".log", OUT + ".lock"
CACHE = OUT + ".cache"           # מה שכבר נבדק, כדי שהרצה שנעצרה תמשיך ולא תתחיל מההתחלה

# קודם IPv4: בשרת ש-IPv6 שלו לא עובד, כל פנייה הייתה מחכה עד סוף הזמן הקצוב לפני שניסתה IPv4
_gai = socket.getaddrinfo
socket.getaddrinfo = lambda *a, **k: sorted(_gai(*a, **k), key=lambda x: x[0] != socket.AF_INET)
RESERVED = set("search live admin panel stream watch api content cast fs vh vt vf hls-relay zovex sitemap robots assets vendor uploads feedback "
               "speedtest ping media-auth debug index app legal privacy epg files emby pool import channels restart dashboard og-render ra".split())
MARK = "<!-- zv-old-slug -->"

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

def data_dir():
    d = setting("DATA_DIR") or DIR + "/data"
    return d if os.path.isabs(d) else os.path.join(DIR, d)

def catalog():
    try: return json.load(open(data_dir() + "/content.json", encoding="utf-8"))
    except (OSError, ValueError) as e: die(f"לא הצלחתי לקרוא את הקטלוג: {e}")

BG, PW = False, ""

def mutate(rows):
    pw = PW or setting("PANEL_PASSWORD") or getpass.getpass("סיסמת הפאנל: ")
    r = ur.Request(API + "/content/mutate", json.dumps({"password": pw, "upsert": rows}).encode(), {"Content-Type": "application/json"})
    try: return json.load(ur.build_opener(ur.ProxyHandler({})).open(r, timeout=180))
    except urllib.error.HTTPError as e: die(f"השרת סירב ({e.code}): {e.read().decode('utf-8', 'replace')[:200]}")
    except OSError as e: die(f"השרת לא ענה: {e}. לבדוק מה המצב לפני שמריצים שוב")

def ask(q):
    if BG: return True
    try: return input(q + " [y = כן / Enter = לא] ").strip().lower() == "y"
    except EOFError: return False

# ── שמות ──
HEB = re.compile("[א-ת]")
TR = dict(zip("אבגדהוזחטיכךלמםנןסעפףצץקרשת", ["", "b", "g", "d", "h", "v", "z", "ch", "t", "y", "k", "k", "l", "m", "m", "n", "n", "s", "", "p", "p", "tz", "tz", "k", "r", "sh", "t"]))
TR2 = {**TR, "א": "a", "ע": "a", "ף": "f"}                       # התעתיק של טאב "קישורים" בפאנל
DUB = re.compile(r"(?<![א-ת])(?:ב?דיבוב(?:\s+(?:ל|ב)?עברי(?:ת)?)?|מדובב(?:ת|ים)?(?:\s+(?:ל|ב)?עברית)?)(?![א-ת])")
SUB = re.compile(r"(?<![א-ת])(?:(?:לא|כולל)\s+)?(?:מתורגמ?ת?|מתורגם|תרגום\s+מובנה)(?:\s+(?:ל|ב)?עברית)?(?![א-ת])")
LET = str.maketrans({"ı": "i", "İ": "I", "ø": "o", "Ø": "O", "æ": "ae", "Æ": "Ae", "œ": "oe", "ł": "l", "Ł": "L", "đ": "d", "ß": "ss", "ð": "d", "þ": "th"})
strip = lambda s: unicodedata.normalize("NFC", "".join(c for c in unicodedata.normalize("NFKD", str(s or "").translate(LET)) if not unicodedata.combining(c)))
norm = lambda s: re.sub(r"^(?:the|a|an) ", "", re.sub(r"[\W_]+", " ", re.sub(r"[\"'׳״`’]", "", strip(s).lower().replace("×", "x"))).strip())
dash = lambda s: re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")

def slugify(t):
    s = dash(re.sub(r"['’`]", "", strip(t).replace("&", " and ")))
    return s if len(s) <= 60 else s[:61].rsplit("-", 1)[0]

def latin(t):                    # שם שאפשר לבנות ממנו כתובת בלי לאבד חלק ממנו
    c = [x for x in strip(t) if x.isalpha()]
    return bool(slugify(t)) and all(x.isascii() for x in c)

def bad_slug(slug, name):
    s = str(slug or "").strip().lower()
    if not s: return "חסרה"
    if re.search(r"[^\x00-\x7f]|%", s): return "לא באנגלית"
    if HEB.search(name):
        for t in (TR, TR2):
            b = dash("".join(t.get(c, c) for c in strip(name)))
            if b and re.fullmatch(re.escape(b[:60].strip("-")) + r"(?:-\d+)?", dash(s)): return "תעתיק"
        l = re.sub("[^a-z]", "", s)
        if len(l) >= 5 and sum(c in "aeiou" for c in l) / len(l) < 0.18: return "תעתיק"
    return ""

# ── TMDB ──
KEY = ""
class Stop(Exception): pass

def tmdb(path, **q):
    u = f"{TMDB}{path}?" + up.urlencode({"api_key": KEY, **q})
    for i in range(4):
        try: return json.load(ur.urlopen(ur.Request(u, headers={"Accept": "application/json"}), timeout=10))
        except urllib.error.HTTPError as e:
            if e.code == 404: return {}
            if e.code in (401, 403): raise Stop("TMDB דחה את המפתח")
        except (OSError, ValueError): pass
        time.sleep(1 + 2 * i)
    raise Stop("TMDB לא עונה")

year_of = lambda o: int(((o.get("release_date") or o.get("first_air_date") or "")[:4]) or 0)
titles = lambda o: [o[k] for k in ("title", "name", "original_title", "original_name") if o.get(k)]

def wanted(name):                # השם המלא, ואם יש בו עברית ואנגלית יחד, גם כל חלק לבד
    n = re.sub(r"\(?\b(?:19|20)\d\d\b\)?\s*$", " ", SUB.sub(" ", DUB.sub(" ", name))).strip(" -–|·/") or name
    out = [n]
    if HEB.search(n) and re.search("[A-Za-z]{3}", n):
        out += [re.sub(r"[A-Za-z][A-Za-z0-9 '’:&.,!-]*", " ", n), " ".join(re.findall(r"[A-Za-z][A-Za-z0-9 '’:&.,!-]*", n))]
    return [x for x in dict.fromkeys(x.strip(" -–|·/()") for x in out) if len(norm(x)) > 1]

def details(kind, tid):
    d = tmdb(f"/{kind}/{tid}", language="en-US", append_to_response="translations,alternative_titles")
    if not d: return None
    tr = [(t.get("iso_639_1"), (t.get("data") or {}).get("title") or (t.get("data") or {}).get("name") or "") for t in (d.get("translations") or {}).get("translations", [])]
    al = d.get("alternative_titles") or {}
    al = [(a.get("iso_3166_1"), a.get("title") or "") for a in al.get("titles") or al.get("results") or []]
    en = [d.get("title") or d.get("name") or ""] + [t for l, t in tr if l == "en"] + [t for c, t in al if c in ("US", "GB")]
    return {"id": d["id"], "year": year_of(d), "en": next((t for t in en if latin(t)), ""),
            "names": {norm(t) for t in titles(d) + [t for _, t in tr + al] if t}}

def find(u):
    """(פרטים, סיבה). סיבה ריקה = ודאי."""
    names, y, kind = wanted(u["name"]), u["year"], u["kind"]
    if u["tid"]:
        d = details(kind, u["tid"])
        if not d: return None, "מזהה ה-TMDB השמור לא קיים"
        if any(norm(n) in d["names"] for n in names) or (y and y == d["year"]): return d, ""
        return d, "השם לא תואם למזהה ה-TMDB השמור"
    for n in names:
        hit = {}
        for lang in ("he", "en-US"):
            for r in tmdb(f"/search/{kind}", query=n, language=lang, include_adult="false").get("results", []):
                if norm(n) in {norm(t) for t in titles(r)}: hit[r["id"]] = r
        c = list(hit.values())
        if y: near = [r for r in c if year_of(r) == y] or [r for r in c if year_of(r) and abs(year_of(r) - y) <= 1]
        else: near = c
        if len(near) == 1: return details(kind, near[0]["id"]), ""
        if len(near) > 1: return None, "כמה תוצאות עם אותו שם"
        if c: return None, "השם נמצא, אבל השנה שונה"
    return None, "לא נמצא ב-TMDB"

# ── דפי הפניה מכתובת ישנה לחדשה, עד בניית האתר הבאה (היא מייצרת אותם מ-old_slugs) ──
def alias(old, new, remove=False):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", old) or old.lower() in RESERVED or not os.path.isdir(SITE): return
    for sub in ("", "/watch"):
        d = f"{SITE}/{old}{sub}"; f = d + "/index.html"; t = html.escape(f"/{new}{sub}")
        if remove:
            try:
                if MARK in open(f, encoding="utf-8").read(): os.remove(f)
            except OSError: pass
            continue
        os.makedirs(d, exist_ok=True)
        with open(f, "w", encoding="utf-8") as h:
            h.write(f'<!doctype html>{MARK}<meta charset="utf-8"><title>ZOVEX</title><link rel="canonical" href="https://zovex.duckdns.org/{html.escape(new)}/">'
                    f'<meta http-equiv="refresh" content="0;url={t}"><script>location.replace({json.dumps(f"/{new}{sub}")}+location.search)</script>')
        os.chmod(d, 0o755); os.chmod(f, 0o644)

def undo():
    f = sorted(x for x in (os.listdir(BAK) if os.path.isdir(BAK) else []) if x.endswith(".json"))
    if not f: die("אין מה להחזיר")
    b = json.load(open(f"{BAK}/{f[-1]}", encoding="utf-8")); now = {str(e.get("id")): e for e in catalog()}
    rows = []
    for x in b["rows"]:                                    # רק שדה שלא שונה מאז
        e = now.get(str(x["id"]))
        r = {k: x["old"].get(k) for k, v in x["new"].items() if e and e.get(k) == v}
        if r: rows.append({"id": x["id"], **r})
    if not rows: print("✅ אין מה להחזיר"); return
    if not ask(f"להחזיר {len(rows)} פריטים למה שהיה?"): return
    n = mutate(rows)["updated"]
    for o, w in b["alias"]: alias(o, w, True)
    os.rename(f"{BAK}/{f[-1]}", f"{BAK}/{f[-1]}.undone"); print("✅ הוחזרו:", n)

def main():
    global KEY
    if "--undo" in sys.argv: return undo()
    rows = catalog(); units = {}
    is_live = lambda e: e.get("is_live") or e.get("category") == "שידורים חיים"
    for e in rows:
        n = str(e.get("series_name") or "").strip()
        if is_live(e) or not e.get("id") or not (n or str(e.get("title") or "").strip()): continue
        u = units.setdefault(("s", n) if n else ("m", str(e["id"])), {"kind": "tv" if n else "movie", "name": n or str(e["title"]).strip(), "rows": []})
        u["rows"].append(e)
    top = lambda u, k: next(iter(Counter(e[k] for e in u["rows"] if e.get(k)).most_common(1)), (None,))[0]
    used, todo = {}, []
    for k, u in units.items():
        u["slug"], u["tid"] = str(top(u, "custom_slug") or "").strip(), top(u, "tmdb_id")
        try: u["year"] = int(str(top(u, "year") or 0)[:4])
        except ValueError: u["year"] = 0
        u["why"] = bad_slug(u["slug"], u["name"])
        if u["why"] or not u["tid"]: todo.append(u)
    fixing = {id(e) for u in todo if u["why"] for e in u["rows"]}
    for e in rows:                                          # תפוס = כל כתובת של מי שלא משתנה, כולל ערוצים חיים
        if e.get("custom_slug") and id(e) not in fixing: used[str(e["custom_slug"]).lower()] = 1
    print(f"\nבקטלוג {len(units)} סרטים וסדרות · {sum(bool(u['why']) for u in todo)} עם כתובת לא באנגלית · {sum(not u['tid'] for u in units.values())} בלי מזהה TMDB")
    if not todo: print("✅ הכול תקין"); return
    try: extra = json.load(open(data_dir() + "/tmdb_keys.json"))
    except (OSError, ValueError): extra = []
    keys = [k for k in dict.fromkeys([setting("TMDB_API_KEY"), *extra]) if k]
    if not keys: die("אין מפתח TMDB בשרת")
    for KEY in keys:
        try: tmdb("/configuration"); break
        except Stop as e: err = e
    else: die(str(err))
    try:
        old = json.load(open(CACHE, encoding="utf-8"))
        cache = {k: v for k, v in old.items() if time.time() - v[2] < 86400}
    except (OSError, ValueError, TypeError, IndexError, AttributeError): cache = {}
    ck = lambda u: json.dumps([u["kind"], u["name"], u["year"], u["tid"]], ensure_ascii=False)
    have = sum(ck(u) in cache for u in todo); left = len(todo) - have
    if have: print(f"ממשיך: {have} כבר נבדקו")
    done, lock, t0, last = [0], threading.Lock(), time.time(), [time.time()]
    def keep():
        t = CACHE + ".tmp"
        with open(t, "w", encoding="utf-8") as h: json.dump(cache, h, ensure_ascii=False)
        os.replace(t, CACHE)
    def work(u):
        k = ck(u)
        if k in cache: return cache[k][0], cache[k][1]
        try: d, why = find(u)
        except Stop as e: return None, str(e)
        finally:
            with lock:
                done[0] += 1; now = time.time()
                if now - last[0] >= 5:
                    last[0] = now; n = done[0]
                    print(f"  {n} מתוך {left} · נשארו בערך {max(1, round((now - t0) / n * (left - n) / 60))} דק׳", flush=True); keep()
        if d: d = {x: d[x] for x in ("id", "year", "en")}
        with lock: cache[k] = [d, why, time.time()]
        return d, why
    ex = ThreadPoolExecutor(12)
    try: res = list(ex.map(work, todo))
    except KeyboardInterrupt:
        ex.shutdown(wait=False, cancel_futures=True)
        with lock: keep()
        print("\nנעצר. לא נגעתי בכלום. בהרצה הבאה אמשיך מכאן", flush=True); os._exit(130)
    with lock: keep()
    if sum(r[1].startswith("TMDB") for r in res) > len(res) / 5: die("TMDB לא עונה כמו שצריך. לא נגעתי בכלום, לנסות שוב מאוחר יותר")

    plan, ok, unsure, img, links = [], [], [], 0, []
    for u, (d, why) in zip(todo, res):
        if why or not d:
            if u["why"]: unsure.append((u, why or "לא נמצא ב-TMDB"))
            if u["why"] and u["slug"]: used.setdefault(u["slug"].lower(), 1)
            u["d"] = None
        else: u["d"] = d
    for u in todo:
        d = u["d"]
        if not d: continue
        new = {}
        if not u["tid"]: new["tmdb_id"] = d["id"]; img += 1
        base = slugify(d["en"])
        if u["why"] and base and re.fullmatch(re.escape(base) + r"(?:-.*)?", u["slug"].lower()):      # כבר השם באנגלית (psycho)
            u["why"] = ""; used.setdefault(u["slug"].lower(), 1)
        if u["why"] and d["en"]:
            base = slugify(d["en"]) + ("-dubbed" if DUB.search(u["name"]) else "")
            c = next(x for x in (base, f"{base}-{d['year'] or u['year'] or d['id']}", f"{base}-{d['id']}", f"{base}-{u['rows'][0]['id']}"[:80])
                     if x.lower() not in used and x not in RESERVED and len(x) > 1)
            used[c] = 1; new["custom_slug"] = c; ok.append((u, c))
            if u["slug"]: links.append((u["slug"], c))
        elif u["why"]:
            unsure.append((u, "אין לו שם באנגלית ב-TMDB"))
            if u["slug"]: used.setdefault(u["slug"].lower(), 1)
        for e in u["rows"]:
            w = {k: v for k, v in new.items() if e.get(k) != v and not (k == "tmdb_id" and e.get(k))}
            if latin(d["en"]) and not e.get("en_title"): w["en_title"] = d["en"]
            o = str(e.get("custom_slug") or "").strip()
            if o and "custom_slug" in w: w["old_slugs"] = list(dict.fromkeys([*(e.get("old_slugs") or []), o]))
            if w: plan.append({"id": e["id"], "new": w, "old": {k: e.get(k) for k in w}})
    links = [(o, n) for o, n in links if o.lower() not in used]
    with open(OUT, "w", encoding="utf-8") as h:
        h.write(f"ישתנו ({len(ok)}):\n" + "".join(f"{u['name']} ({u['year'] or '?'})  /{u['slug'] or '(בעברית)'}  →  /{c}   [{u['d']['en']}, {u['d']['year']}]\n" for u, c in ok))
        h.write(f"\nלא ודאי, לא ייגעו ({len(unsure)}):\n" + "".join(f"{u['name']} ({u['year'] or '?'})  /{u['slug'] or '(בעברית)'}  {w}\n" for u, w in unsure))
    print(f"\n✅ כתובות שיתוקנו: {len(ok)}\n🖼  יקבלו מזהה TMDB, ודרכו תמונה רחבה: {img}\n❔ לא ודאי, לא אגע: {len(unsure)}")
    for r, n in Counter(w for _, w in unsure).most_common(): print(f"     {n} · {r}")
    step = max(1, len(ok) // 15)
    if ok: print("\nדוגמאות:")
    for u, c in ok[::step][:15]: print(f"  {u['name'][:40]} ({u['year'] or '?'})  →  /{c}")
    print(f"\nהרשימה המלאה: less {OUT}")
    if not plan: print("אין מה לשמור"); return
    if not ask("\nלשמור את השינויים?"): print("לא נגעתי בכלום"); return
    if BG: signal.signal(signal.SIGINT, signal.SIG_IGN)     # משהתחילה השמירה, --stop לא קוטע אותה באמצע
    os.makedirs(BAK, mode=0o700, exist_ok=True)
    cur = {str(e.get("id")): e for e in catalog()}          # מה שנערך בפאנל בזמן הבדיקה נשאר כמו שערכו אותו
    skip = [p for p in plan if str(p["id"]) not in cur or any(cur[str(p["id"])].get(k) != v for k, v in p["old"].items())]
    if skip:
        off = {id(p) for p in skip}; plan = [p for p in plan if id(p) not in off]; kept = {p["new"].get("custom_slug") for p in plan}
        links = [(o, n) for o, n in links if n in kept]; print(f"{len(skip)} פריטים השתנו בינתיים, לא נגעתי בהם")
        if not plan: print("אין מה לשמור"); return
    f = f"{BAK}/{time.strftime('%Y%m%d-%H%M%S')}.json"
    with open(f, "w", encoding="utf-8") as h: json.dump({"rows": plan, "alias": links}, h, ensure_ascii=False)
    n = mutate([{"id": p["id"], **p["new"]} for p in plan]).get("updated")
    now = {str(e.get("id")): e for e in catalog()}
    miss = sum(1 for p in plan if str(p["id"]) in now and any(now[str(p["id"])].get(k) != v for k, v in p["new"].items()))
    if miss: die(f"{miss} פריטים לא נשמרו כמו שצריך. להחזיר: אותה פקודה עם --undo")
    try:
        for o, w in links: alias(o, w)
    except OSError as e: print(f"⚠️ דפי ההפניה מהכתובות הישנות לא נכתבו: {e}")
    print(f"✅ נשמר ({n} פריטים). לרענן את האתר.\nלהחזרה: sudo python3 {sys.argv[0]} --undo")

# ── רקע ──
def running():
    """מספר התהליך שרץ עכשיו, או 0. הנעילה משתחררת לבד כשהוא נגמר."""
    try:
        with open(LOCK) as h:
            try: fcntl.flock(h, fcntl.LOCK_EX | fcntl.LOCK_NB); return 0
            except OSError: return int(h.read().strip() or 0)
    except (OSError, ValueError): return 0

def status():
    print("🟢 רץ עכשיו ברקע" if running() else "⚪ לא רץ כרגע")
    try: print("".join(open(LOG, encoding="utf-8").readlines()[-12:]).rstrip())
    except OSError: print("עוד לא הורץ")

def stop():
    pid = running()
    if not pid: print("לא רץ כלום"); return
    os.kill(pid, signal.SIGINT); print("⏹ נעצר. בהרצה הבאה ימשיך מאותו מקום")

def background():
    global BG, PW
    if running(): print("🟢 כבר רץ ברקע"); return status()
    PW = setting("PANEL_PASSWORD") or getpass.getpass("סיסמת הפאנל (כדי לשמור בסוף לבד): ")
    sys.stdout.flush()
    me = os.path.abspath(sys.argv[0])
    if os.fork():
        time.sleep(1)
        print(f"🟢 רץ ברקע, ושומר לבד בסוף. אפשר לסגור את הטרמינל או להריץ פקודות אחרות.\n"
              f"מה המצב:  sudo python3 {me} --status\nלעצור:    sudo python3 {me} --stop\nלהחזיר:   sudo python3 {me} --undo"); return
    os.setsid(); signal.signal(signal.SIGHUP, signal.SIG_IGN); signal.signal(signal.SIGINT, signal.default_int_handler)
    if os.fork(): os._exit(0)
    lock = open(LOCK, "a+")
    try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: os._exit(0)
    lock.truncate(0); lock.write(str(os.getpid())); lock.flush()
    os.chdir("/"); os.nice(10); BG = True
    i, o = os.open(os.devnull, os.O_RDONLY), os.open(LOG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.dup2(i, 0); os.dup2(o, 1); os.dup2(o, 2); sys.stdout.reconfigure(line_buffering=True)
    for n in range(10):
        try: main(); break
        except KeyboardInterrupt: print("נעצר. לא נגעתי בכלום"); break
        except SystemExit as e:
            print(e.code)
            if "TMDB לא עונה" not in str(e.code) or n == 9: break
            print("מנסה שוב לבד בעוד 2 דקות"); time.sleep(float(os.environ.get("ZV_RETRY", "120")))
        except Exception as e: print(f"❌ {type(e).__name__}: {e}"); break
    print("נגמר ב-" + time.strftime("%H:%M")); sys.stdout.flush(); os._exit(0)

if __name__ == "__main__":
    {"--bg": background, "--status": status, "--stop": stop}.get((sys.argv[1:] or [""])[0], main)()
