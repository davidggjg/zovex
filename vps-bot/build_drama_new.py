#!/usr/bin/env python3
# עולם הדרמות · בונה את העיצוב החדש בכתובת פנימית <האתר>/new/. האתר הרגיל לא משתנה.
#   python3 build_drama_new.py [/var/www/drama]           תצוגה מקדימה ב-/new/
#   python3 build_drama_new.py [/var/www/drama] --live    האתר עצמו. build_site.py קורא לזה לבד, אחרי שהוא כותב את site/old.html
import collections, hashlib, json, os, re, sys
from pathlib import Path
from urllib.parse import quote
sys.path.insert(0, str(Path(__file__).resolve().parent))
from drama_art import poster

LIVE = "--live" in sys.argv
BASE = Path(next((a for a in sys.argv[1:] if not a.startswith("--")), "/var/www/drama"))
SITE = BASE / "site"
OUT, IMG, UP = (SITE, "posters", "") if LIVE else (SITE / "new", "img", "../")
SRC = SITE / "old.html" if (SITE / "old.html").exists() else SITE / "index.html"      # מקור הנתונים: הפלט של build_site.py
TG = """<script src="https://telegram.org/js/telegram-web-app.js"></script>
<script>try{const w=Telegram.WebApp;w.ready();w.expand();w.BackButton.onClick(()=>close());if(w.initData){w.disableVerticalSwipes&&w.disableVerticalSwipes();w.setHeaderColor&&w.setHeaderColor('#a50812')}}catch(e){}</script>"""
# אותה סטטיסטיקה של האתר הקיים: אותם אירועים ואותו מזהה מוצפן
STATS = """
<script>(()=>{
 const own=()=>{let u=localStorage.getItem('drama_uuid');if(!u){u='w-'+Math.random().toString(36).slice(2,10)+Date.now().toString(36);localStorage.setItem('drama_uuid',u)}return u};
 const who=(async()=>{try{const id=Telegram.WebApp.initDataUnsafe.user.id,h=await crypto.subtle.digest('SHA-256',new TextEncoder().encode('drama-bot:v1:'+id));return[...new Uint8Array(h)].map(b=>b.toString(16).padStart(2,'0')).join('').slice(0,12)}catch(e){}try{return own()}catch(e){return'anon'}})();
 window.__track=(ev,d)=>{who.then(u=>{const b=JSON.stringify(d?{ev,u,d}:{ev,u});if(!(navigator.sendBeacon&&navigator.sendBeacon('/api/track',new Blob([b],{type:'application/json'}))))fetch('/api/track',{method:'POST',headers:{'Content-Type':'application/json'},body:b,keepalive:true}).catch(()=>{})}).catch(()=>{})};
 __track('webapp_open');try{if(!sessionStorage.getItem('drama_session')){sessionStorage.setItem('drama_session','1');__track('webapp_session')}}catch(e){}
 /* טלגרם שומר דפים ישנים: אם יש גרסה חדשה, נטענת לבד */
 fetch('ver.txt?'+Date.now(),{cache:'no-store'}).then(r=>r.ok?r.text():'').then(v=>{v=v.trim();if(/^[0-9a-f]{8}$/.test(v)&&v!=='__VER__'&&new URLSearchParams(location.search).get('v')!==v&&!cur)location.replace(location.pathname+'?v='+v+location.hash)}).catch(()=>{});
})()</script>"""


def grab(html, name):
    m = re.search(r"(?:var|const)\s+" + name + r"\s*=\s*", html)
    return json.JSONDecoder(strict=False).raw_decode(html, m.end())[0] if m else {}


def clean(s):
    return re.sub(r"\s+", " ", re.sub("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]", "", s)).strip()


DAYS = ["ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת"]


def days(v):
    """ימי השידור מתוך הטקסט של החבר: "רביעי", "שני, רביעי", "שני עד שישי" או "כל יום"."""
    if "כל יום" in v: return DAYS
    one = "(" + "|".join(DAYS) + ")"
    out = set(re.findall(one, v))
    for a, b in re.findall(one + r"\s*(?:עד|[-–—])\s*(?:יום\s+)?" + one, v):
        i, j = DAYS.index(a), DAYS.index(b)
        out |= {DAYS[k % 7] for k in range(i, (j if j >= i else j + 7) + 1)}
    return [d for d in DAYS if d in out]


def lead(short, full):
    """שורת הפתיחה בראש העמוד: תמיד משפט שלם. התקציר הקצר אם יש, אחרת המשפטים הראשונים."""
    if short: return short
    out = ""
    for s in re.findall(r"[^.!?]+[.!?]*", full):
        if out and len(out + s) > 120: break
        out += s
    return out.strip()


def load(html):
    ch, logos = grab(html, "CHANNELS"), grab(html, "LOGOS")
    if not ch: sys.exit("❌ לא מצאתי סדרות ב-" + SRC.name + " — לא נגעתי בכלום")
    air, trail = grab(html, "AIRING"), grab(html, "TRAILERS")
    short = grab(html, "SUM")
    sums = {**short, **grab(html, "LONG"), **grab(html, "AIRSUM")}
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
                    "air": air.get(n, ""), "days": days(air.get(n, "")), "lead": lead(short.get(n) or short.get(base, ""), sums.get(n) or sums.get(base, "")), "sum": sums.get(n) or sums.get(base, ""),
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


def write(path, text):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8"); tmp.chmod(0o644); os.replace(tmp, path)


def main():
    html = SRC.read_text(encoding="utf-8")
    series = load(html)
    (OUT / IMG).mkdir(parents=True, exist_ok=True)
    cf = OUT / IMG / "colors.json"
    colors = json.loads(cf.read_text()) if cf.exists() else {}
    bad = 0
    for s in series:
        src = SITE / "channel_logos" / s.pop("logo")
        s["img"], s["color"] = UP + "icon-512.png", "#123a52"
        if not src.is_file(): bad += 1; continue
        f = hashlib.md5(f"{src.name}{src.stat().st_size}v4".encode()).hexdigest()[:12] + ".webp"
        try:
            if f not in colors or not (OUT / IMG / f).exists():
                colors[f] = "#%02x%02x%02x" % tuple(v for v in poster(src, OUT / IMG / f))
            s["img"], s["color"] = IMG + "/" + f, colors[f]
        except Exception as e:                                # תמונה פגומה לא מפילה את הבנייה
            bad += 1; s["img"] = UP + "channel_logos/" + quote(src.name); print("⚠️", src.name, type(e).__name__)
    used = {Path(s["img"]).name for s in series}                # תמונות מבנייה קודמת
    for old in (OUT / IMG).glob("*.webp"):
        if old.name not in used: old.unlink(); colors.pop(old.name, None)
    cf.write_text(json.dumps(colors))
    data = json.dumps({"series": series, "top": top(series)}, ensure_ascii=False).replace("<", "\\u003c")
    t = (Path(__file__).resolve().parent / "drama_new.html").read_text(encoding="utf-8")
    t = t.replace("__ROBOTS__", '<link rel="manifest" href="manifest.json">' if LIVE else '<meta name="robots" content="noindex,nofollow">')
    t = t.replace('href="../icon', f'href="{UP}icon').replace("__TG__", TG + (STATS if LIVE else ""))
    t = t.replace("__TRACK__", "true" if LIVE else "false").replace("__DATA__", data)      # תצוגה מקדימה לא נספרת
    ver = hashlib.md5(t.encode()).hexdigest()[:8]
    write(OUT / "index.html", t.replace("__VER__", ver))
    if LIVE:
        write(OUT / "ver.txt", ver)
        if (SITE / "new").is_dir(): write(SITE / "new" / "index.html", '<!doctype html><meta charset="utf-8"><title>עולם הדרמות</title><script>location.replace("../"+location.hash)</script>')
    print(f"✅ {len(series)} סדרות · {bad} בלי תמונה · {OUT}/index.html")


if __name__ == "__main__": main()
