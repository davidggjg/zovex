#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_support_limits — מגבלות התמיכה מתאימות לצ'אט.
  · שליחה: 20 ל-10 דקות ו-150 ליום (היה 5 ו-30 — צ'אט רגיל נחסם אחרי 5 הודעות).
  · מזהה משתמש: מותר גם '+' (אימייל כמו name+tag@gmail.com נדחה עד עכשיו).
    python3 fix_support_limits.py [--check|--revert]   ·   אחרי: systemctl restart zovex-bot"""
import os, shutil, sys
PATH = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
MARKER = "[fix_support_limits]"
EDITS = [
    ('    "fb_send": [(600, 5), (86400, 30)],',
     '    "fb_send": [(600, 20), (86400, 150)],   # [fix_support_limits]'),
    ('_UID_RE = re.compile(r"^[A-Za-z0-9_\\-.:@]{1,128}$")',
     '_UID_RE = re.compile(r"^[A-Za-z0-9_\\-.:@+]{1,128}$")   # [fix_support_limits]'),
]
def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()
    if arg == "--revert":
        if MARKER not in src: print("אין מה לשחזר"); return 0
        out = src
        for a, n in EDITS: out = out.replace(n, a, 1)
        compile(out, "main.py", "exec")
        shutil.copy2(PATH, PATH + ".bak_supplim"); open(PATH, "w", encoding="utf-8").write(out); print("✓ שוחזר"); return 0
    if MARKER in src: print("✓ כבר מותקן"); return 0
    if "[fix_abuse_limits]" not in src: print("ℹ fix_abuse_limits לא מותקן — אין מגבלות לעדכן"); return 0
    out = src
    for a, n in EDITS:
        c = out.count(a); assert c == 1, f"עוגן לא נמצא ({c}): {a[:50]}"
        out = out.replace(a, n, 1)
    compile(out, "main.py", "exec")
    if arg == "--check": print("✓ בדיקה עברה"); return 0
    shutil.copy2(PATH, PATH + ".bak_supplim"); open(PATH, "w", encoding="utf-8").write(out)
    print("✓ הוחל. גיבוי:", PATH + ".bak_supplim"); return 0
if __name__ == "__main__": sys.exit(main())
