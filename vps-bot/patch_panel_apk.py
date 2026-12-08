#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""patch_panel_apk — מצב קובץ ה-APK בשרת, "רענן APK" וקישור שיתוף (panel_apk.js).
מכניס <script id="zv-apkpanel"> לפני ‎</body>‎. מתחת ל"שמור גרסה"; מחליף את saveVersion כך שתוצג הודעת השרת.
    PANEL=... JS=... python3 patch_panel_apk.py [--check|--revert]"""
import os, re, shutil, sys
PATH = os.environ.get("PANEL", "/opt/zovex-bot/admin.html")
JS = os.environ.get("JS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "panel_apk.js"))
RE = re.compile(r'\n?<script id="zv-apkpanel">.*?</script>\n?', re.S)
def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()
    if arg == "--revert":
        out = RE.sub("", src)
        if out == src: print("אין מה לשחזר"); return 0
        shutil.copy2(PATH, PATH + ".bak_apkpanel"); open(PATH, "w", encoding="utf-8").write(out); print("✓ הוסר"); return 0
    js = open(JS, encoding="utf-8").read(); assert "</script>" not in js
    base = RE.sub("", src); assert base.count("</body>") == 1
    assert "function saveVersion" in base and "verMsg" in base, "הפאנל לא מכיל saveVersion/verMsg"
    out = base.replace("</body>", f'\n<script id="zv-apkpanel">\n{js}</script>\n</body>', 1)
    if arg == "--check": print("✓ בדיקה עברה"); return 0
    shutil.copy2(PATH, PATH + ".bak_apkpanel"); open(PATH, "w", encoding="utf-8").write(out)
    print("✓ מצב ה-APK בפאנל הוחל" + (" (עודכן)" if base != src else "")); return 0
if __name__ == "__main__": sys.exit(main())
