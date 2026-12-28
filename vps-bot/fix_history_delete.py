#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_history_delete — מחיקה מההיסטוריה / מ"המשך צפייה" (האפליקציה קוראת לזה).
  DELETE /api/history/{media_id} · DELETE /api/history · DELETE /api/progress/{media_id}
  (x-user-id). כל נתיב נרשם רק אם עוד לא קיים בשרת.
    python3 fix_history_delete.py [--check|--revert]   ·   אחרי: systemctl restart zovex-bot"""
import os, re, shutil, sys
PATH = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
MARKER = "[fix_history_delete]"
TAIL = '''# [fix_history_delete] מחיקה מההיסטוריה ומההתקדמות (נרשם רק אם חסר)
def _hd_has(path, method):
    return any(getattr(r, "path", None) == path and method in (getattr(r, "methods", None) or set())
               for r in api.router.routes)

async def _hd_history_one(media_id: str, x_user_id: str = Header(...)):
    db = load_json(HISTORY_FILE)
    db[x_user_id] = [h for h in (db.get(x_user_id) or []) if str(h.get("media_id")) != str(media_id)]
    save_json(HISTORY_FILE, db, "history.json")
    return {"ok": True}

async def _hd_history_all(x_user_id: str = Header(...)):
    db = load_json(HISTORY_FILE)
    db.pop(x_user_id, None)
    save_json(HISTORY_FILE, db, "history.json")
    return {"ok": True}

async def _hd_progress_one(media_id: str, x_user_id: str = Header(...)):
    db = load_json(PROGRESS_FILE)
    if x_user_id in db:
        db[x_user_id].pop(str(media_id), None)
        save_json(PROGRESS_FILE, db, "progress.json")
    return {"ok": True}

for _p, _f in (("/api/history/{media_id}", _hd_history_one), ("/api/history", _hd_history_all),
               ("/api/progress/{media_id}", _hd_progress_one)):
    if not _hd_has(_p, "DELETE"):
        api.add_api_route(_p, _f, methods=["DELETE"], include_in_schema=False)'''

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
        shutil.copy2(PATH, PATH + ".bak_histdel"); open(PATH, "w", encoding="utf-8").write(out); print("✓ שוחזר"); return 0
    if MARKER in src: print("✓ כבר מותקן"); return 0
    for need in ("HISTORY_FILE", "PROGRESS_FILE", "def load_json", "def save_json", "Header"):
        assert need in src, f"חסר {need}"
    out = _tail_insert(src, TAIL); compile(out, "main.py", "exec")
    if arg == "--check": print("✓ בדיקה עברה"); return 0
    shutil.copy2(PATH, PATH + ".bak_histdel"); open(PATH, "w", encoding="utf-8").write(out)
    print("✓ הוחל. גיבוי:", PATH + ".bak_histdel"); return 0
if __name__ == "__main__": sys.exit(main())
