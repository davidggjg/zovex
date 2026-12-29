#!/usr/bin/env python3
# עולם הדרמות · בונה את העיצוב החדש בכתובת פנימית <האתר>/new/. האתר הרגיל לא משתנה.
#   python3 build_drama_new.py [/var/www/drama]      הנתונים נקראים מ-site/index.html הקיים, אז להריץ שוב אחרי כל עדכון
import collections, hashlib, json, os, re, sys
from pathlib import Path
from urllib.parse import quote
sys.path.insert(0, str(Path(__file__).resolve().parent))
from drama_art import poster

BASE = Path(sys.argv[1] if len(sys.argv) > 1 else "/var/www/drama")
SITE, OUT = BASE / "site", BASE / "site" / "new"


def grab(html, name):
    m = re.search(r"(?:var|const)\s+" + name + r"\s*=\s*", html)
    return json.JSONDecoder(strict=False).raw_decode(html, m.end())[0] if m else {}


def clean(s):
    return re.sub(r"\s+", " ", re.sub("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]", "", s)).strip()


def load(html):
    ch, logos = grab(html, "CHANNELS"), grab(html, "LOGOS")
    if not ch: sys.exit("❌ לא מצאתי סדרות ב-site/index.html — לא נגעתי בכלום")
    air, trail = grab(html, "AIRING"), grab(html, "TRAILERS")
    sums = {**grab(html, "SUM"), **grab(html, "LONG"), **grab(html, "AIRSUM")}
    names = {c["name"] for c in ch}
    out = []
    for c in ch:
        n = c["name"]
        if n + " 2" in names: continue                        # "שוליה" ו"שוליה 2" = סדרה אחת עם שתי עונות
        links, name, tag = [{"u": c["link"], "t": ""}], clean(n), ""
        base = n[:-2] if n.endswith(" 2") and n[:-2] in names else ""
        if base:
            first = next(x for x in ch if x["name"] == base)
            links, name = [{"u": first["link"], "t": "עונה 1"}, {"u": c["link"], "t": "עונה 2"}], clean(base)
        m = re.match(r"(.+?)\s*[—–-]\s*(עונה \d+)$", name)
        if m: name, tag = m[1], m[2]
        cat = clean(c["category"])
        out.append({"name": name, "orig": n, "tag": tag, "cat": "סדרות חדשות" if "חדשות" in cat else cat, "links": links,
                    "air": air.get(n, ""), "sum": sums.get(n) or sums.get(base, ""),
                    "trailer": next((u for k, u in trail.items() if k in n), ""), "logo": logos.get(c["link"], "")})
    seen = collections.Counter(s["name"] for s in out)
    for i, s in enumerate(out):
        s["i"] = i
        if seen[s["name"]] > 1 and s["tag"]: s["name"] += " " + s["tag"]
    return out


def top(series):
    """עשר הנצפות: רק סכומים מהסטטיסטיקה של האתר, בלי שום פרט על צופים."""
    c = collections.Counter()
    try:
        for line in open(BASE / "analytics" / "events.jsonl", encoding="utf-8"):
            try: r = json.loads(line)
            except ValueError: continue
            if r.get("ev") == "watch_click": c[(r.get("d") or {}).get("n")] += 1
    except OSError: return []
    ids = {s["orig"]: s["i"] for s in series if "סרטים" not in s["orig"]}
    return [ids[n] for n, _ in c.most_common(40) if n in ids][:10]


def main():
    html = (SITE / "index.html").read_text(encoding="utf-8")
    series = load(html)
    (OUT / "img").mkdir(parents=True, exist_ok=True)
    cf = OUT / "img" / "colors.json"
    colors = json.loads(cf.read_text()) if cf.exists() else {}
    bad = 0
    for s in series:
        src = SITE / "channel_logos" / s.pop("logo")
        s["img"], s["color"] = "../icon-512.png", "#123a52"
        if not src.is_file(): bad += 1; continue
        f = hashlib.md5(f"{src.name}{src.stat().st_size}v4".encode()).hexdigest()[:12] + ".webp"
        try:
            if f not in colors or not (OUT / "img" / f).exists():
                colors[f] = "#%02x%02x%02x" % tuple(v for v in poster(src, OUT / "img" / f))
            s["img"], s["color"] = "img/" + f, colors[f]
        except Exception as e:                                # תמונה פגומה לא מפילה את הבנייה
            bad += 1; s["img"] = "../channel_logos/" + quote(src.name); print("⚠️", src.name, type(e).__name__)
    used = {Path(s["img"]).name for s in series}                # תמונות מבנייה קודמת
    for old in (OUT / "img").glob("*.webp"):
        if old.name not in used: old.unlink(); colors.pop(old.name, None)
    cf.write_text(json.dumps(colors))
    data = json.dumps({"series": series, "top": top(series)}, ensure_ascii=False).replace("<", "\\u003c")
    t = (Path(__file__).resolve().parent / "drama_new.html").read_text(encoding="utf-8")
    t = t.replace("__ROBOTS__", '<meta name="robots" content="noindex,nofollow">')
    t = t.replace("__TG__", '<script src="https://telegram.org/js/telegram-web-app.js"></script>\n<script>try{const w=Telegram.WebApp;w.ready();w.expand();w.BackButton.onClick(()=>close())}catch(e){}</script>')
    t = t.replace("__TRACK__", "false").replace("__DATA__", data)      # תצוגה מקדימה: לא נספרת בסטטיסטיקה
    tmp = OUT / "index.html.tmp"; tmp.write_text(t, encoding="utf-8"); os.replace(tmp, OUT / "index.html")
    print(f"✅ {len(series)} סדרות · {bad} בלי תמונה · {OUT}/index.html")


if __name__ == "__main__": main()
