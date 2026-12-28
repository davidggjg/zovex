#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""patch_panel_ui — פקדים מעוצבים בפאנל (panel_ui.js) + תמונת שיתוף לפאנל.
  · מזריק <script id="zv-ui"> ב-<head> (select/checkbox/number/alert/confirm/prompt מעוצבים).
  · ממיר בקוד הפאנל confirm( → await zvConfirm( ו-prompt( → await zvPrompt(
    (כולן בתוך פונקציות async; onCatChange הופכת ל-async). בלוקים של הרחבות
    <script id="zv-…"> לא נוגעים — הן משתמשות ב-zvConfirm בעצמן.
  · תגיות og לתצוגה מקדימה בוואטסאפ (og-admin.jpg) + noindex.
    PANEL=... UI_JS=... python3 patch_panel_ui.py [--check|--revert]"""
import os, re, shutil, sys
PATH = os.environ.get("PANEL", "/opt/zovex-bot/admin.html")
JS = os.environ.get("UI_JS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "panel_ui.js"))
UI_RE = re.compile(r'\n?<script id="zv-ui">.*?</script>\n?', re.S)
OG_RE = re.compile(r'\n?<!--zv-og-->.*?<!--/zv-og-->\n?', re.S)
BLOCK_RE = re.compile(r'(<script id="zv-[^"]+">.*?</script>|<style id="zv-[^"]+">.*?</style>)', re.S)
OG = '''<!--zv-og-->
<meta name="robots" content="noindex, nofollow" />
<meta property="og:type" content="website" />
<meta property="og:site_name" content="ZOVEX" />
<meta property="og:title" content="ZOVEX · פאנל ניהול" />
<meta property="og:description" content="ניהול תוכן, העלאות ותמיכה — גישה למורשים בלבד." />
<meta property="og:image" content="https://zovex.duckdns.org/og-admin.jpg?v=1" />
<meta property="og:image:secure_url" content="https://zovex.duckdns.org/og-admin.jpg?v=1" />
<meta property="og:image:type" content="image/jpeg" />
<meta property="og:image:width" content="1200" />
<meta property="og:image:height" content="630" />
<meta name="twitter:card" content="summary_large_image" />
<meta name="twitter:image" content="https://zovex.duckdns.org/og-admin.jpg?v=1" />
<!--/zv-og-->'''

def _outside_blocks(src, fn):
    parts = BLOCK_RE.split(src)
    return "".join(p if BLOCK_RE.fullmatch(p) else fn(p) for p in parts)

def to_async(seg):
    seg = re.sub(r'(?<![\w.$])confirm\(', 'await zvConfirm(', seg)
    seg = re.sub(r'(?<![\w.$])prompt\(', 'await zvPrompt(', seg)
    seg = seg.replace("\nfunction onCatChange(){", "\nasync function onCatChange(){")
    return seg

def from_async(seg):
    seg = seg.replace("await zvConfirm(", "confirm(").replace("await zvPrompt(", "prompt(")
    return seg.replace("\nasync function onCatChange(){", "\nfunction onCatChange(){")

def strip(src):
    return _outside_blocks(OG_RE.sub("\n", UI_RE.sub("\n", src)), from_async)

def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()
    if arg == "--revert":
        if 'id="zv-ui"' not in src: print("אין מה לשחזר"); return 0
        out = strip(src)
        shutil.copy2(PATH, PATH + ".bak_ui"); open(PATH, "w", encoding="utf-8").write(out); print("✓ הוסר"); return 0
    js = open(JS, encoding="utf-8").read(); assert "</script>" not in js
    base = strip(src)
    assert base.count("</head>") == 1, "אין </head> יחיד"
    out = _outside_blocks(base, to_async)
    out = out.replace("</head>", f"{OG}\n<script id=\"zv-ui\">\n{js}</script>\n</head>", 1)
    # בדיקת שפיות: אף confirm( / prompt( לא נשאר בקוד הראשי
    left = len(re.findall(r'(?<![\w.$])(confirm|prompt)\(', _outside_blocks(out, lambda s: s) if False else BLOCK_RE.sub("", out)))
    assert left == 0, f"נשארו {left} קריאות confirm/prompt לא מומרות"
    n = out.count("await zvConfirm(") + out.count("await zvPrompt(")
    if arg == "--check": print(f"✓ בדיקה עברה ({n} חלונות יומרו)"); return 0
    shutil.copy2(PATH, PATH + ".bak_ui"); open(PATH, "w", encoding="utf-8").write(out)
    print(f"✓ פקדים מעוצבים הוחלו ({n} חלונות הומרו)" + (" (עודכן)" if base != src else "")); return 0
if __name__ == "__main__": sys.exit(main())
