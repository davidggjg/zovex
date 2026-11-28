#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_admin_path — כתובת סודית לפאנל + עמוד הורדת האפליקציה ב-/app/.

  · ADMIN_PATH ב-.env (נוצר בשרת בלבד — לא בקוד הציבורי בגיטהאב).
    כשמוגדר: הפאנל מוגש ב-/<ADMIN_PATH>, ‎/admin‎ ו-‎/panel‎ מחזירים 404,
    ודף "ניהול מנהלים" הישן עובר ל-/<ADMIN_PATH>/admins. לא מופיע ב-/docs.
    בלי ADMIN_PATH — הכל נשאר כמו קודם (בטוח לחלוטין).
  · /app/ — עמוד הורדת האפליקציה (קובץ app/index.html מתיקיית האתר).
    ‎/app/version‎ ו-‎/app/apk‎ ממשיכים לעבוד כרגיל.
    python3 fix_admin_path.py [--check|--revert]   ·   אחרי: systemctl restart zovex-bot"""
import os, re, shutil, sys
PATH = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
MARKER = "[fix_admin_path]"
TAIL = '''# [fix_admin_path] כתובת פאנל סודית (ADMIN_PATH ב-.env) + עמוד /app/
SITE_DIR_FOR_PAGES = Path(os.environ.get("SITE_DIR", "/opt/zovex-site"))

async def _app_download_page():
    f = SITE_DIR_FOR_PAGES / "app" / "index.html"
    if not f.exists():
        raise HTTPException(status_code=404)
    return HTMLResponse(f.read_text(encoding="utf-8"), headers={"Cache-Control": "no-cache"})

api.add_api_route("/app/", _app_download_page, methods=["GET"], response_class=HTMLResponse, include_in_schema=False)

_ADMIN_PATH = os.environ.get("ADMIN_PATH", "").strip().strip("/")
if re.fullmatch(r"[A-Za-z0-9_-]{12,80}", _ADMIN_PATH or ""):
    api.router.routes = [r for r in api.router.routes
                         if not (getattr(r, "path", None) in ("/admin", "/panel")
                                 and "GET" in (getattr(r, "methods", None) or set()))]
    api.add_api_route("/" + _ADMIN_PATH, admin_page, methods=["GET"], response_class=HTMLResponse, include_in_schema=False)
    api.add_api_route("/" + _ADMIN_PATH + "/admins", panel_page, methods=["GET"], response_class=HTMLResponse, include_in_schema=False)
    log.info("🔐 הפאנל זמין רק בכתובת הסודית (ADMIN_PATH); /admin ו-/panel מחזירים 404")
elif _ADMIN_PATH:
    log.warning("ADMIN_PATH לא תקין (12-80 תווים: אותיות/ספרות/-/_) — הפאנל נשאר ב-/admin")'''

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
        shutil.copy2(PATH, PATH + ".bak_adminpath"); open(PATH, "w", encoding="utf-8").write(out); print("✓ שוחזר"); return 0
    if MARKER in src: print("✓ כבר מותקן"); return 0
    for need in ("async def admin_page(", "async def panel_page(", "HTMLResponse", "api = FastAPI", "\nimport re", "Path("):
        assert need in src, f"חסר {need!r} ב-main.py"
    out = _tail_insert(src, TAIL); compile(out, "main.py", "exec")
    if arg == "--check": print("✓ בדיקה עברה"); return 0
    shutil.copy2(PATH, PATH + ".bak_adminpath"); open(PATH, "w", encoding="utf-8").write(out)
    print("✓ הוחל. גיבוי:", PATH + ".bak_adminpath"); return 0
if __name__ == "__main__": sys.exit(main())
