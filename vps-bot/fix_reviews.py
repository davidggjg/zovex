#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_reviews — רישום ראוטר הביקורות (reviews_router.py) על השרת.
  /reviews/list · /reviews/mine · /reviews/submit · DELETE /reviews/mine
  /reviews/admin/list · DELETE /reviews/admin/{id}   (ניהול: גם x-panel-password)
  POST /admin/reviews/list · POST /admin/reviews/delete   (פאנל ראשי, {password})
  בסיס נתונים: ZV_REVIEWS_DB, ברירת מחדל DATA_DIR/reviews.db. לא נוגע ב-/feedback.
    python3 fix_reviews.py [--check|--revert]   ·   אחרי: systemctl restart zovex-bot"""
import os, re, shutil, sys
PATH = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
MARKER = "[fix_reviews]"
TAIL_V1 = '''# [fix_reviews] ראוטר ביקורות — קובץ נפרד, נרשם רק אם עוד לא קיים
try:
    os.environ.setdefault("ZV_REVIEWS_DB", str(DATA_DIR / "reviews.db"))
    import reviews_router as _rv
    def _rv_admin_ok(req, pw):
        return panel_role(req, pw) == "admin"
    _rv.ADMIN_CHECK = _rv_admin_ok
    _rv.IP_OF = _client_ip
    if not any(str(getattr(r, "path", "")).startswith("/reviews/") for r in api.router.routes):
        api.include_router(_rv.router)
except Exception as _rv_e:
    print("[reviews] לא נטען:", _rv_e)'''
TAIL = '''# [fix_reviews] ראוטר ביקורות — קובץ נפרד, נרשם רק אם עוד לא קיים
try:
    os.environ.setdefault("ZV_REVIEWS_DB", str(DATA_DIR / "reviews.db"))
    import reviews_router as _rv
    def _rv_admin_ok(req, pw):
        return panel_role(req, pw) == "admin"
    _rv.ADMIN_CHECK = _rv_admin_ok
    _rv.IP_OF = _client_ip
    if not any(str(getattr(r, "path", "")).startswith("/reviews/") for r in api.router.routes):
        api.include_router(_rv.router)
    if hasattr(_rv, "panel_router") and not any(
            str(getattr(r, "path", "")).startswith("/admin/reviews/") for r in api.router.routes):
        api.include_router(_rv.panel_router)  # [fix_reviews v2]
except Exception as _rv_e:
    print("[reviews] לא נטען:", _rv_e)'''

def _tail_insert(src, block):
    m = re.search(r"^if __name__ == [\"']__main__[\"']\s*:", src, re.M)
    if m: return src[:m.start()] + block + "\n\n" + src[m.start():]
    return src.rstrip("\n") + "\n\n" + block + "\n"

def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()
    if arg == "--revert":
        if MARKER not in src: print("אין מה לשחזר"); return 0
        out = src
        for t in (TAIL, TAIL_V1):
            out = out.replace("\n\n" + t + "\n", "\n", 1).replace(t, "", 1)
        compile(out, "main.py", "exec")
        shutil.copy2(PATH, PATH + ".bak_reviews"); open(PATH, "w", encoding="utf-8").write(out); print("✓ שוחזר"); return 0
    if MARKER in src and TAIL in src: print("✓ כבר מותקן"); return 0
    if MARKER in src and TAIL_V1 in src:
        out = src.replace(TAIL_V1, TAIL, 1); compile(out, "main.py", "exec")
        if arg == "--check": print("✓ בדיקה עברה (שדרוג)"); return 0
        shutil.copy2(PATH, PATH + ".bak_reviews"); open(PATH, "w", encoding="utf-8").write(out)
        print("✓ שודרג (ניהול מהפאנל)"); return 0
    if MARKER in src: print("❌ גרסה לא מוכרת של fix_reviews ב-main.py"); return 1
    for need in ("DATA_DIR", "def panel_role", "def _client_ip", "api = FastAPI"):
        assert need in src, f"חסר {need}"
    out = _tail_insert(src, TAIL); compile(out, "main.py", "exec")
    if arg == "--check": print("✓ בדיקה עברה"); return 0
    shutil.copy2(PATH, PATH + ".bak_reviews"); open(PATH, "w", encoding="utf-8").write(out)
    print("✓ הוחל. גיבוי:", PATH + ".bak_reviews"); return 0
if __name__ == "__main__": sys.exit(main())
