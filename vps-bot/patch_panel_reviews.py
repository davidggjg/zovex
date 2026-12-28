#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""patch_panel_reviews — טאב "ביקורות" בפאנל הראשי (panel_reviews.js).
מכניס <script id="zv-reviews"> לפני ‎</body>‎. מוסיף טאב "⭐ ביקורות"; עוטף את showTab.
    PANEL=... JS=... python3 patch_panel_reviews.py [--check|--revert]"""
import os, re, shutil, sys
PATH = os.environ.get("PANEL", "/opt/zovex-bot/admin.html")
JS = os.environ.get("JS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "panel_reviews.js"))
RE = re.compile(r'\n?<script id="zv-reviews">.*?</script>\n?', re.S)
def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()
    if arg == "--revert":
        out = RE.sub("", src)
        if out == src: print("אין מה לשחזר"); return 0
        shutil.copy2(PATH, PATH + ".bak_reviews"); open(PATH, "w", encoding="utf-8").write(out); print("✓ הוסר"); return 0
    js = open(JS, encoding="utf-8").read(); assert "</script>" not in js
    base = RE.sub("", src); assert base.count("</body>") == 1
    assert "function showTab" in base and "PASS" in base, "הפאנל לא מכיל showTab/PASS"
    out = base.replace("</body>", f'\n<script id="zv-reviews">\n{js}</script>\n</body>', 1)
    if arg == "--check": print("✓ בדיקה עברה"); return 0
    shutil.copy2(PATH, PATH + ".bak_reviews"); open(PATH, "w", encoding="utf-8").write(out)
    print("✓ טאב הביקורות הוחל" + (" (עודכן)" if base != src else "")); return 0
if __name__ == "__main__": sys.exit(main())
