#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_zvx_guard — מחבר את zv_guard.py (הגנה על המדיה) ל-main.py.

שורת חיבור אחת לפני ‎if __name__ == "__main__"‎, בדיוק כמו fix_app_tokens.
כל ההיגיון יושב ב-zv_guard.py, ולכן הפאץ' הזה לא נוגע בשום שורה קיימת.

מתחיל במצב ‎monitor‎ לאתר ו-‎off‎ לאפליקציה: רק מודד ורושם, לא חוסם כלום.
המעבר ל-enforce הוא קריאה אחת ל-‎/admin/guard‎ (ראו ZVX-GUARD.md).

    python3 fix_zvx_guard.py [--check|--revert]   ·   אחרי: systemctl restart zovex-bot
"""
import os, re, shutil, sys

PATH = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
MARKER = "[fix_zvx_guard]"

N = '''# [fix_zvx_guard] הגנה על המדיה: סשן-ניגון, מניפסט אטום והצפנה קשורת-מכשיר.
# נטען *אחרי* zv_tokens כדי שיוכל לגזור מפתחות מה-handshake שלו. כשל במודול
# לעולם לא מפיל את השרת — במקרה הגרוע הגארד פשוט לא קיים.
try:
    import zv_guard as _zv_guard
    try:
        import zv_tokens as _zv_tok_for_guard
    except Exception:
        _zv_tok_for_guard = None
    _zv_guard.install(api, check_panel_password, _client_ip, is_local_request,
                      _stream_sig, _zv_tok_for_guard)
except Exception as _e:
    print("zv_guard לא נטען:", _e)'''


def _insert_tail(src, block):
    """מוסיף בסוף הקובץ, ולא לפני ‎if __name__‎.

    ב-main.py של zovex הבלוק ‎if __name__ == "__main__"‎ יושב באמצע (שורה
    ~9900) ואחריו עוד אלפי שורות של נתיבים שהצטברו מפאצ'ים מאוחרים. הוא גם
    לא נקודת הכניסה בפועל — השירות עולה דרך ‎uvicorn main:api‎, ולכן הבלוק
    הזה כלל לא רץ. חיבור לפניו היה מריץ את ‎install()‎ בזמן שחלק מהנתיבים
    עדיין לא נרשמו. בסוף הקובץ מובטח שכל ה-app כבר בנוי."""
    return src.rstrip("\n") + "\n\n" + block + "\n"


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()

    if arg == "--revert":
        if MARKER not in src:
            print("אין מה לשחזר")
            return 0
        out = (src.replace(N + "\n\n", "", 1)
                  .replace("\n\n" + N + "\n", "\n", 1)
                  .replace(N, "", 1))
        compile(out, "main.py", "exec")
        shutil.copy2(PATH, PATH + ".bak_zvxguard")
        open(PATH, "w", encoding="utf-8").write(out)
        print("✓ שוחזר")
        return 0

    if MARKER in src:
        print("✓ כבר מותקן")
        return 0

    # העוגנים שהמודול מקבל כפרמטרים. חסר אחד = הפאץ' לא מוחל בכלל,
    # במקום שהשרת ייפול על NameError בהפעלה.
    for need in ("def check_panel_password", "def _client_ip",
                 "def is_local_request", "def _stream_sig", "api = FastAPI"):
        assert need in src, f"חסר {need} ב-main.py"

    out = _insert_tail(src, N)
    compile(out, "main.py", "exec")
    if arg == "--check":
        print("✓ בדיקה עברה")
        return 0
    shutil.copy2(PATH, PATH + ".bak_zvxguard")
    open(PATH, "w", encoding="utf-8").write(out)
    print("✓ הוחל. גיבוי:", PATH + ".bak_zvxguard")
    return 0


if __name__ == "__main__":
    sys.exit(main())
