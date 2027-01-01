#!/usr/bin/env python3
# ZOVEX · משווה את הקטגוריות באתר מול TMDB. רק קורא ומדפיס, לא משנה כלום.
#   sudo python3 cat_check.py      הדוח המלא: ~/zovex-cats.txt
import json, os, sys, threading, time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fix_names_en as F
import zv_cats as Z
OUT = os.environ.get("ZV_REPORT", os.path.expanduser("~/zovex-cats.txt")); CACHE = OUT + ".cache"

def old(f):
    """השיטה של הייבוא הקיים (_auto_category), להשוואה."""
    g, jp, il = set(f["genres"]), "JP" in f["origin"] or f["lang"] == "ja", "IL" in f["origin"] or f["lang"] == "he"
    if 16 in g and jp: return "אנימה"
    if f["kind"] == "tv":
        return "סדרות ישראליות" if il else "אימה" if 27 in g else "סדרות לילדים" if g & {10762, 10751} else "סדרות"
    return "אימה" if 27 in g else "סרטים לילדים (מתאים גם למשפחה)" if g & {16, 10751} else "סרטים"

def main():
    units = {}
    for e in F.catalog():
        if e.get("is_live") or e.get("category") == "שידורים חיים": continue
        n = str(e.get("series_name") or "").strip(); u = units.setdefault(("s", n) if n else ("m", str(e.get("id"))), {"kind": "tv" if n else "movie", "name": n or str(e.get("title") or ""), "c": Counter(), "t": Counter()})
        u["c"][str(e.get("category") or "")] += 1
        if e.get("tmdb_id"): u["t"][e["tmdb_id"]] += 1
    todo = [u for u in units.values() if u["t"]]; cats = Z.Cats(c for u in units.values() for c in u["c"])
    print(f"{len(units)} סרטים וסדרות · {len(units) - len(todo)} בלי מזהה TMDB, אותם אי אפשר להשוות", flush=True)
    try: extra = json.load(open(F.data_dir() + "/tmdb_keys.json"))
    except (OSError, ValueError): extra = []
    err = "אין מפתח TMDB בשרת"
    for F.KEY in [k for k in dict.fromkeys([F.setting("TMDB_API_KEY"), *extra]) if k]:
        try: F.tmdb("/configuration"); break
        except F.Stop as e: err = str(e)
    else: F.die(err)
    try: cache = json.load(open(CACHE, encoding="utf-8"))
    except (OSError, ValueError): cache = {}
    lock, t0, last, done = threading.Lock(), time.time(), [time.time()], [0]
    for u in todo: u["k"] = f"{u['kind']}:{u['t'].most_common(1)[0][0]}"
    left = [u for u in todo if u["k"] not in cache]
    def keep():
        with open(CACHE + ".tmp", "w", encoding="utf-8") as h: json.dump(cache, h, ensure_ascii=False)
        os.replace(CACHE + ".tmp", CACHE)
    def work(u):
        kind, i = u["k"].split(":")
        try: d = F.tmdb(f"/{kind}/{i}", language="en-US", append_to_response="keywords," + ("content_ratings" if kind == "tv" else "release_dates"))
        except F.Stop: return
        with lock:
            cache[u["k"]] = Z.features(d, kind) if d else {}
            done[0] += 1
            if time.time() - last[0] > 5:
                last[0] = time.time(); keep(); print(f"  {done[0]} מתוך {len(left)} · נשארו בערך {max(1, round((last[0] - t0) / done[0] * (len(left) - done[0]) / 60))} דק׳", flush=True)
    with ThreadPoolExecutor(12) as ex: list(ex.map(work, left))
    keep()
    good = [u for u in todo if cache.get(u["k"])]
    if not good: F.die("TMDB לא החזיר נתונים")
    print(f"התקבלו נתונים על {len(good)} מתוך {len(todo)}\n")
    move, lines, both, diff = defaultdict(list), [], Counter(), Counter()
    ways, maybe = Counter(), defaultdict(list)
    for u in good:
        f = cache[u["k"]]; fit = cats.fit(f); now = u["c"].most_common(1)[0][0]; o = old(f)
        diff["same" if o == (fit or [""])[0] else "other"] += 1
        if now not in fit: move[(now, (fit or ["?"])[0])].append(u["name"])
        if len(fit) > 1: both[" + ".join(fit)] += 1
        for cc, lang, w in (("IL", "he", "ישראלי"), ("TR", "tr", "טורקי")):
            s = (f["lang"] == lang, cc in f["origin"], cc in f["made"])
            if any(s):
                ways[(w, s)] += 1
                if not all(s) and len(maybe[(w, s)]) < 6: maybe[(w, s)].append(u["name"])
        if u["kind"] == "tv" and len(u["c"]) > 1: lines.append(f"סדרה מפוצלת: {u['name']}  {dict(u['c'])}")
        lines.append(f"{'✓' if now in fit else '≠'} {u['name']} | באתר: {now or '-'} | TMDB: {' / '.join(fit) or '?'} | שיטה ישנה: {o} | {f['lang']} {','.join(f['origin'])} {f['genres']} {f['cert']}")
    ok = len(good) - sum(map(len, move.values()))
    print(f"① הקטגוריה באתר מתאימה ל-TMDB: {ok} ({ok * 100 // len(good)}%) · שונה: {len(good) - ok}")
    for (a, b), v in sorted(move.items(), key=lambda x: -len(x[1]))[:16]: print(f"  {len(v):4} · {a or 'בלי קטגוריה'} ← לפי TMDB: {b}\n         {', '.join(x[:26] for x in v[::max(1, len(v) // 5)][:5])}")
    print("\n② זיהוי ישראלי/טורקי, איזה סימן תפס (שפה, ארץ מקור, ארץ הפקה)")
    for (w, s), n in sorted(ways.items(), key=lambda x: (x[0][0], -x[1])): print(f"  {n:4} · {w} {''.join('✓' if x else '✗' for x in s)}  {', '.join(x[:24] for x in maybe[(w, s)])}")
    print("\n③ מתאימים לכמה קטגוריות (הראשונה נבחרת)")
    for k, n in both.most_common(8): print(f"  {n:4} · {k}")
    print(f"\n④ השיטה הישנה של הייבוא הייתה בוחרת אחרת ב-{diff['other']} מתוך {len(good)}")
    if cats.unknown: print("⑤ קטגוריות שאין לי כלל בשבילן:", ", ".join(cats.unknown))
    with open(OUT, "w", encoding="utf-8") as h: h.write("\n".join(sorted(lines)) + "\n")
    print(f"\nלא שיניתי כלום. הרשימה המלאה: less {OUT}")

if __name__ == "__main__": main()
