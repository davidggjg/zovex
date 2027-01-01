#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_calm — טוען את zv_calm.py מסוף main.py. לא נוגע בשום קוד קיים.   python3 fix_calm.py [--check|--revert]"""
import os, shutil, sys
PATH = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
MARKER = "[fix_calm]"
TAIL = '''

# ── [fix_calm] פחות עומס + תפיסת קפיאות — zv_calm.py
try:
    import zv_calm as _zv_calm
    _zv_calm.install(globals())
except Exception as _zv_calm_e:
    log.warning("zv_calm לא נטען: %s", _zv_calm_e)
'''
def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()
    if arg == "--revert":
        if MARKER not in src: print("אין מה לשחזר"); return 0
        assert src.count(TAIL) == 1, "הבלוק שונה ידנית — לא נוגעים"
        out = src.replace(TAIL, "", 1)
    else:
        if MARKER in src: print("✓ כבר מותקן"); return 0
        for need in ("def load_json", "def save_json", "def _atomic_write_text", "PROGRESS_FILE", "HISTORY_FILE", "DATA_DIR", "@api.get(\"/ping\")", "\"main:api\""):
            assert need in src, f"חסר {need}"
        out = src + TAIL
    compile(out, "main.py", "exec")
    if arg == "--check": print("✓ בדיקה עברה"); return 0
    shutil.copy2(PATH, PATH + ".bak_calm")
    with open(PATH, "w", encoding="utf-8") as f: f.write(out)
    print("✓ הוסר" if arg else "✓ הוחל"); return 0
if __name__ == "__main__": sys.exit(main())
