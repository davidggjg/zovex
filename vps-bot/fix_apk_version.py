#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_apk_version — טוען את zv_apk.py: ה-APK שמוגש תמיד מהגרסה האחרונה (לפי הגרסה שבתוך הקובץ),
  הורדה ברקע בלי תקרת 3 דקות, שמירת latest מפעילה הורדה, min לא עולה מעל הקובץ שבשרת,
  HEAD /app/apk, size ב-/app/version, /zovex-<גרסה>.apk, POST /app/apk/state.
    python3 fix_apk_version.py [--check|--revert]   ·   אחרי: systemctl restart zovex-bot"""
import os, re, shutil, sys
PATH = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
MARKER = "[fix_apk_version]"
TAIL = '''# [fix_apk_version] שומר גרסת APK — אחרי כל ההגדרות של /app/*
try:
    import zv_apk as _zv_apk
    _zv_apk.install(globals())
except Exception as _zv_apk_e:
    print("[zv_apk] לא נטען:", _zv_apk_e)'''

def _tail_insert(src, block):
    m = re.search(r"^if __name__ == [\"']__main__[\"']\s*:", src, re.M)
    if m: return src[:m.start()] + block + "\n\n" + src[m.start():]
    return src.rstrip("\n") + "\n\n" + block + "\n"

def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()
    if arg == "--revert":
        if MARKER not in src: print("אין מה לשחזר"); return 0
        out = src.replace("\n\n" + TAIL + "\n", "\n", 1).replace(TAIL, "", 1); compile(out, "main.py", "exec")
        shutil.copy2(PATH, PATH + ".bak_apkver"); open(PATH, "w", encoding="utf-8").write(out); print("✓ שוחזר"); return 0
    if MARKER in src: print("✓ כבר מותקן"); return 0
    for need in ("APK_CACHE_FILE", "def _refresh_apk_cache", '"/app/version/set"', "def load_app_version",
                 "def check_panel_password", "class AppVersionSetReq"):
        assert need in src, f"חסר {need}"
    m = re.search(r"^if __name__ == [\"']__main__[\"']\s*:", src, re.M)
    assert m is None or src.index("def _refresh_apk_cache") < m.start(), "ה-APK מוגדר אחרי __main__"
    out = _tail_insert(src, TAIL); compile(out, "main.py", "exec")
    if arg == "--check": print("✓ בדיקה עברה"); return 0
    shutil.copy2(PATH, PATH + ".bak_apkver"); open(PATH, "w", encoding="utf-8").write(out)
    print("✓ הוחל. גיבוי:", PATH + ".bak_apkver"); return 0
if __name__ == "__main__": sys.exit(main())
