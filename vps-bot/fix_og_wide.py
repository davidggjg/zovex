#!/usr/bin/env python3
# ZOVEX · [og_wide] בשיתוף קישור: תמונה רחבה 16:9 מ-TMDB במקום הפוסטר העומד. אין תמונה רחבה = הפוסטר, כמו קודם.
#   python3 fix_og_wide.py [main.py] [--check|--revert]      כיבוי בלי הפעלה מחדש: touch /opt/zovex-bot/data/og_wide.off
import os, py_compile, shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/main.py"
TAG = "[og_wide]"
A_DEF = '@api.get("/og-render", include_in_schema=False)\n'
A_IMG = '    img = e.get("thumbnail_url") or e.get("backdrop_url") or f"{OG_SITE}/og.jpg"\n'
A_META = '<meta property="og:image" content="{i}"><meta property="og:image:secure_url" content="{i}">'
A_SLUG = '''    mov = next((x for x in items if not x.get("series_name") and x.get("custom_slug") == slug), None)
    if mov:
        return mov, None
'''
DEF = '''# [og_wide] תמונה רחבה לשיתוף: קודם עם כיתוב בעברית, אחר כך הרגילה של TMDB. התוצאה נשמרת בקובץ.
_og_wide_mem: dict = {}

async def _og_wide(e, series):
    try:
        if (DATA_DIR / "og_wide.off").exists() or e.get("is_live"):
            return ""
        src = [e]
        if series:
            src += [x for x in load_content() if x.get("series_name") == series]
        own = next((str(x["backdrop_url"]) for x in src if x.get("backdrop_url")), "").replace("/t/p/w780/", "/t/p/w1280/")
        ref = next((x for x in src if x.get("tmdb_id")), None)
        if not ref or not TMDB_API_KEY:
            return own
        kind = "tv" if series else (ref.get("tmdb_type") or ref.get("media_kind") or "movie")
        if kind not in ("movie", "tv"):
            kind = "movie"
        ck, f = f"{kind}:{int(ref['tmdb_id'])}", DATA_DIR / "og_wide.json"
        if not _og_wide_mem and f.exists():
            _og_wide_mem.update(json.loads(f.read_text(encoding="utf-8")))
        hit = _og_wide_mem.get(ck)
        if not hit or time.time() - hit["at"] > (30 if hit["p"] else 3) * 86400:
            async with httpx.AsyncClient(timeout=4) as cx:
                r = await cx.get(f"https://api.themoviedb.org/3/{kind}/{int(ref['tmdb_id'])}",
                                 params={"api_key": TMDB_API_KEY, "append_to_response": "images", "include_image_language": "he,null"})
            if r.status_code not in (200, 404):
                return own
            j = r.json() if r.status_code == 200 else {}
            he = [b for b in (j.get("images") or {}).get("backdrops") or []
                  if b.get("iso_639_1") == "he" and 1.7 < (b.get("aspect_ratio") or 0) < 1.85]
            best = max(he, key=lambda b: b.get("vote_average") or 0)["file_path"] if he else j.get("backdrop_path")
            hit = _og_wide_mem[ck] = {"p": best or "", "at": int(time.time())}
            _atomic_write_text(f, json.dumps(_og_wide_mem))
        return ("https://image.tmdb.org/t/p/w1280" + hit["p"]) if hit["p"] else own
    except Exception as ex:
        log.info("og_wide: %s", type(ex).__name__)      # בלי ההודעה: יש בה כתובת עם המפתח
        return ""

'''
SLUG = '''    was = next((x for x in items if slug in (x.get("old_slugs") or [])), None)      # [og_wide] כתובת ישנה
    if was:
        return ({**was, "_series_only": True}, was["series_name"]) if was.get("series_name") else (was, None)
'''
EDITS = [
    (A_DEF, DEF + A_DEF),
    (A_IMG, '    wide = await _og_wide(e, series)      # [og_wide]\n    img = wide or e.get("thumbnail_url") or e.get("backdrop_url") or f"{OG_SITE}/og.jpg"\n'
            '    size = \'<meta property="og:image:width" content="1280"><meta property="og:image:height" content="720">\' if "/t/p/w1280/" in wide else ""\n'),
    (A_META, A_META + "{size}"),
    (A_SLUG, A_SLUG + SLUG),
]
s = open(P, encoding="utf-8").read()
on, rev = TAG in s, "--revert" in sys.argv
if "--check" in sys.argv: print("מוחל" if on else "לא מוחל"); sys.exit(0 if on else 1)
if on != rev: print("✅ כבר במצב הזה"); sys.exit(0)
miss = [n for n in ("DATA_DIR", "TMDB_API_KEY", "def load_content(", "def _atomic_write_text(", "import httpx", "\nlog = ", "async def _og_render(") if n not in s]
if miss: sys.exit("❌ חסר ב-main.py: " + ", ".join(miss) + " — לא נגעתי בכלום")
for a, b in EDITS:
    x, y = (b, a) if rev else (a, b)
    if s.count(x) != 1: sys.exit("❌ הקוד שונה מהצפוי — לא נגעתי בכלום:\n" + x[:90])
    s = s.replace(x, y)
t = P + ".tmp_ogw.py"
open(t, "w", encoding="utf-8").write(s)
try: py_compile.compile(t, cfile=t + "c", doraise=True)
except py_compile.PyCompileError as ex: os.remove(t); sys.exit(f"❌ לא מתקמפל — לא נגעתי בכלום\n{ex}")
os.remove(t + "c")
if not rev: shutil.copy2(P, P + ".bak_og_wide")
shutil.copymode(P, t); os.replace(t, P)
print("↩️ הוסר" if rev else "✅ תמונה רחבה בשיתוף")
