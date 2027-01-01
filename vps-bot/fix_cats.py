#!/usr/bin/env python3
# ZOVEX · מסדר את הקטגוריות באתר: סרטים, סדרות ושורות השידורים החיים. שום דבר לא משתנה לפני אישור.
#   sudo python3 fix_cats.py           מציג רשימה ממוספרת ושואל      --undo   מחזיר
# cats_fix.json נבדק ידנית מול TMDB על הקטלוג של 27.12. מה שעלה אחריו נבדק כאן, לפי אותם כללים (zv_cats).
import json, os, sys, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import fix_names_en as F
import zv_cats as Z
BAK, LIVE, SINCE = os.path.join(F.DIR, "cats_backups"), "שידורים חיים", "2026-12-27"
KIDS, DOC, SER, MOV, FUN = "👶 ילדים", "🌍 דוקו וטבע", "📺 סדרות ודרמה", "🎬 סרטים", "✨ לייף סטייל ובידור"
# ערוץ → השורה הנכונה, לפי לוח השידורים שלו או הלוגו הרשמי. רק ערוצים שהאתר מנחש להם שורה לא נכונה
CHANNELS = {"זום": KIDS, "זום טון": KIDS, "HOT משפחה": KIDS, "FreeTV משפחה": KIDS, "HOT 8": DOC, "HOT 3": SER, "הוט זון": SER,
            "FreeTV גלובלי": SER, "הוט דרמה": MOV, "FreeTV דרמה": MOV, "FreeTV סרטי אקשן": MOV, "ערוץ 24": FUN}
text = lambda v: str(v or "").strip()
is_live = lambda e: bool(e.get("is_live")) or e.get("category") == LIVE

def fresh(cat, done):
    """מה שעלה אחרי הבדיקה הידנית, עם מזהה TMDB. [(פריטים, קטגוריה נכונה)]"""
    units = {}
    for e in cat:
        if is_live(e) or str(e["id"]) in done: continue
        n = text(e.get("series_name")); units.setdefault(("tv", n) if n else ("movie", str(e["id"])), []).append(e)
    new = [(k, v) for (k, _), v in units.items() if any(e.get("tmdb_id") for e in v) and min(text(e.get("added_at") or e.get("created_date")) for e in v) > SINCE]
    if not new: return []
    F.KEY, rules = F.setting("TMDB_API_KEY"), Z.Cats(e.get("category") for e in cat)
    if not F.KEY: print(f"⚠️ אין מפתח TMDB, אז {len(new)} פריטים שעלו אחרי 27.12 לא נבדקו"); return []
    print(f"בודק עוד {len(new)} סרטים וסדרות שעלו אחרי 27.12…", flush=True)
    bad = []
    def one(x):
        kind, v = x; tid = Counter(e["tmdb_id"] for e in v if e.get("tmdb_id")).most_common(1)[0][0]
        try: d = F.tmdb(f"/{kind}/{tid}", language="en-US", append_to_response="keywords," + ("content_ratings" if kind == "tv" else "release_dates"))
        except F.Stop: bad.append(1); return v, []
        return v, rules.fit(Z.features(d, kind)) if d.get("genres") else []
    with ThreadPoolExecutor(12) as ex: out = [(v, f) for v, f in ex.map(one, new) if f]
    if bad: print(f"⚠️ TMDB לא ענה על {len(bad)} מהם, והם נשארים כמו שהם")
    return [([e for e in v if text(e.get("category")) not in f], f[0]) for v, f in out]

def main():
    cat = [e for e in F.catalog() if e.get("id")]
    want = {(r["s"], r["n"], r["y"], r["from"]): r["to"] for r in json.load(open(HERE + "/cats_fix.json", encoding="utf-8"))}
    groups, done = {}, set()                               # (שדה, מ, אל) → {שם: פריטים}
    def add(field, e, old, to, name): groups.setdefault((field, old, to), {}).setdefault(name, []).append(e); done.add(str(e["id"]))
    for e in cat:
        if is_live(e):
            n, to = text(e.get("title")), CHANNELS.get(text(e.get("title")))
            if to and not text(e.get("live_group")): add("live_group", e, "", to, n)      # מה שבחרת ידנית בפאנל לא משתנה
            continue
        n, c = text(e.get("series_name")), text(e.get("category"))
        to = want.get((1, n, "", c) if n else (0, text(e.get("title")), text(e.get("year")), c))
        if to: add("category", e, c, to, n or text(e.get("title")))
    for v, to in fresh(cat, done):
        for e in v: add("category", e, text(e.get("category")), to, text(e.get("series_name")) or text(e.get("title")))
    if not groups: print("✅ הכול כבר מסודר"); return
    items = []
    for (field, old, to), names in sorted(groups.items(), key=lambda g: (g[0][0] == "live_group", g[0])):
        print(f"\n{'📺 ערוצים' if field == 'live_group' else old or 'בלי קטגוריה'}  ←  {to}")
        for n, v in names.items(): items.append((field, to, v)); print(f"  {len(items):3}. {n}" + (f"  ({len(v)} פרקים)" if len(v) > 1 and field == "category" else ""))
    print(f"\nסה\"כ {len(items)} שינויים. שום קובץ לא נמחק, משתנה רק המקום באתר ובאפליקציה.")
    if not sys.stdin.isatty() and not os.environ.get("ZV_YES"): F.die("צריך להריץ בטרמינל כדי לאשר. לא שיניתי כלום")
    a = input("לשנות הכול? y = כן · מספרים (למשל 3 17) = הכול חוץ מהם · כל דבר אחר = לא: ").replace(",", " ").split()
    if a and all(x.isdigit() for x in a):
        if any(not 1 <= int(x) <= len(items) for x in a): F.die("יש מספר שלא ברשימה. לא שיניתי כלום")
        items = [x for i, x in enumerate(items, 1) if str(i) not in {str(int(y)) for y in a}]
    elif [x.lower() for x in a] not in (["y"], ["yes"], ["כן"]): print("לא שיניתי כלום"); return
    rows = [{"id": e["id"], "old": {f: e.get(f)}, "new": {f: to}} for f, to, v in items for e in v]
    if not rows: print("לא נשאר מה לשנות"); return
    os.makedirs(BAK, mode=0o700, exist_ok=True); p = f"{BAK}/{time.strftime('%Y%m%d-%H%M%S')}.json"
    with open(p, "w", encoding="utf-8") as h: json.dump(rows, h, ensure_ascii=False)
    try: F.mutate([{"id": r["id"], **r["new"]} for r in rows])
    except BaseException: now = state(rows, "new"); os.remove(p) if not now else None; raise
    left = len(rows) - len(state(rows, "new"))
    print(f"✅ סודרו {len(items)} ({len(rows)} פריטים). לביטול: אותה פקודה עם --undo בסוף" if not left else f"⚠️ {left} מתוך {len(rows)} פריטים לא השתנו. אפשר להריץ שוב")

def state(rows, k):
    """השורות שהערך שלהן עכשיו בקטלוג הוא r[k]."""
    now = {str(e.get("id")): e for e in F.catalog()}
    return [r for r in rows if str(r["id"]) in now and all(now[str(r["id"])].get(f) == v for f, v in r[k].items())]

def undo():
    f = sorted(x for x in (os.listdir(BAK) if os.path.isdir(BAK) else []) if x.endswith(".json"))
    if not f: F.die("אין מה להחזיר")
    rows = state(json.load(open(f"{BAK}/{f[-1]}", encoding="utf-8")), "new")      # רק מה שלא שינית מאז
    if rows:
        if not F.ask(f"להחזיר {len(rows)} פריטים לקטגוריה הקודמת?"): return
        F.mutate([{"id": r["id"], **r["old"]} for r in rows])
    os.rename(f"{BAK}/{f[-1]}", f"{BAK}/{f[-1]}.undone"); print("✅ הוחזרו", len(rows))

if __name__ == "__main__":
    try: undo() if "--undo" in sys.argv else main()
    except KeyboardInterrupt: print("\nנעצר")
