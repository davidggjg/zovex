#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_search_bot — טוען את zv_search_bot.py (בוט חיפוש אישי). לא נוגע בשום קוד קיים.
    python3 fix_search_bot.py [--check|--revert]   ·   אחרי: systemctl restart zovex-bot"""
import os, re, shutil, sys
PATH = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
MARKER = "[fix_search_bot]"
TAIL = '''# ── [fix_search_bot] בוט חיפוש אישי — zv_search_bot.py
try:
    import zv_search_bot as _zv_sb
    _zv_sb.attach(globals())
except Exception as _zv_sb_e:
    print("[zv_search_bot] לא נטען:", _zv_sb_e)'''

def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()
    if arg == "--revert":
        if MARKER not in src: print("אין מה לשחזר"); return 0
        assert TAIL in src, "הבלוק שונה ידנית — לא נוגעים"
        out = src.replace("\n\n" + TAIL + "\n", "", 1)
        compile(out, "main.py", "exec"); open(PATH, "w", encoding="utf-8").write(out); print("✓ הוסר"); return 0
    if MARKER in src: print("✓ כבר מותקן"); return 0
    for need in ("_stream_bots: list", "def clean_name", "CallbackQueryHandler", "MessageHandler", "InlineKeyboardMarkup",
                 "InlineKeyboardButton", "types as raw_types", "import functions", "FloodWait", "DATA_DIR", "API_HASH"):
        assert need in src, f"חסר {need}"
    m = re.search(r"^if __name__ == [\"']__main__[\"']\s*:", src, re.M)
    add = "\n\n" + TAIL + "\n"
    out = src[:m.start()] + add + src[m.start():] if m else src + add
    compile(out, "main.py", "exec")
    if arg == "--check": print("✓ בדיקה עברה"); return 0
    shutil.copy2(PATH, PATH + ".bak_searchbot"); open(PATH, "w", encoding="utf-8").write(out)
    print("✓ הוחל. גיבוי:", PATH + ".bak_searchbot"); return 0
if __name__ == "__main__": sys.exit(main())
