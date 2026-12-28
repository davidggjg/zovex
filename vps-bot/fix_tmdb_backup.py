#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_tmdb_backup — טוען את zv_tmdb.py (מפתח גיבוי ל-TMDB + /content/wall). לא נוגע בשום קוד קיים.
    python3 fix_tmdb_backup.py [--check|--revert]   ·   אחרי: systemctl restart zovex-bot"""
import os, re, shutil, sys
PATH = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
MARKER = "[fix_tmdb_backup]"
TAIL = '''# ── [fix_tmdb_backup] מפתח גיבוי ל-TMDB וקיר הפתיח — zv_tmdb.py
try:
    import zv_tmdb as _zv_tm
    _zv_tm.attach(globals())
except Exception as _zv_tm_e:
    print("[zv_tmdb] לא נטען:", _zv_tm_e)'''

def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()
    if arg == "--revert":
        if MARKER not in src: print("אין מה לשחזר"); return 0
        assert TAIL in src, "הבלוק שונה ידנית — לא נוגעים"
        out = src.replace("\n\n" + TAIL + "\n", "", 1)
        compile(out, "main.py", "exec"); open(PATH, "w", encoding="utf-8").write(out); print("✓ הוסר"); return 0
    if MARKER in src: print("✓ כבר מותקן"); return 0
    for need in ("TMDB_API_KEY ", "import httpx", "JSONResponse", "DATA_DIR = ", "log = "):
        assert need in src, f"חסר {need}"
    m = re.search(r"^if __name__ == [\"']__main__[\"']\s*:", src, re.M)
    add = "\n\n" + TAIL + "\n"
    out = src[:m.start()] + add + src[m.start():] if m else src + add
    compile(out, "main.py", "exec")
    if arg == "--check": print("✓ בדיקה עברה"); return 0
    shutil.copy2(PATH, PATH + ".bak_tmdbkeys"); open(PATH, "w", encoding="utf-8").write(out)
    print("✓ הוחל. גיבוי:", PATH + ".bak_tmdbkeys"); return 0
if __name__ == "__main__": sys.exit(main())
