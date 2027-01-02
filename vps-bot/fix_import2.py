#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_import2 — הייבוא החדש בפאנל, במקום הישן.   python3 fix_import2.py [--check|--revert]
main.py: רק טעינה של zv_import_api.py בסוף הקובץ. admin.html: המסך הישן נשמר בתוך הקובץ ככבוי, וחוזר ב---revert."""
import os, shutil, sys
MAIN = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
PANEL = os.environ.get("PANEL_HTML", os.path.join(os.path.dirname(MAIN), "admin.html"))
TAIL = '''

# ── [fix_import2] הייבוא הנפרד בפאנל — zv_import_api.py
try:
    import zv_import_api as _zv_import_api
    _zv_import_api.install(globals())
except Exception as _zv_import_api_e:
    log.warning("zv_import_api לא נטען: %s", _zv_import_api_e)
'''
A, Z = '<div id="pane-import" class="hidden">', '<div class="card"><div class="toprow"><h2>ערוצי אחסון</h2>'
OLD0, OLD1 = '<template id="imp-old">', '</template><!--/imp-old-->'
HTML = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "zv_import_panel.html"), encoding="utf-8").read()
TOP, JS = HTML.split("<!--JS-->\n")
# מסתירים רק את הכרטיסים של הייבוא הישן. כרטיסים של תיקונים אחרים באותו טאב (העברה אוטומטית, ארכיון) נשארים על המסך
T0, OLD = "<!--imp-new-->", '<div class="card"><h2>ייבוא ממאגר טלגרם</h2>'

JS0 = "<script>/* [import2]"
assert JS.startswith(JS0) and JS.count("</script>") == 1 and JS.endswith("</script>\n")

def strip(h):
    """מסיר כל גרסה של המסך החדש, לפי הסימנים ולא לפי התוכן."""
    if OLD0 not in h: return h
    assert all(h.count(x) == 1 for x in (A, OLD0, OLD1, JS0)), "הפאנל שונה ידנית — לא נוגעים"
    a, o, b = h.index(T0) if T0 in h else h.index(A) + len(A), h.index(OLD0), h.index(OLD1); assert a <= o < b < h.index(JS0), "הפאנל שונה ידנית — לא נוגעים"
    h = h[:a] + h[o + len(OLD0):b] + h[b + len(OLD1):]; j = h.index(JS0)
    return h[:j] + h[h.index("</script>\n", j) + len("</script>\n"):]

def panel(h, back):
    base = strip(h)
    if back: return base if base != h else None
    assert base.count(A) == 1 and base.count(OLD) == 1 and base.count(Z) == 1 and base.count("</body>") == 1 and "function pollImport(" in base and "function showTab(" in base, "הפאנל לא בגרסה הצפויה"
    a = base.index(OLD); z = base.index(Z); assert base.index(A) < a < z and "pane-" not in base[a:z], "הפאנל לא בגרסה הצפויה"
    out = (base[:a] + T0 + TOP + OLD0 + base[a:z] + OLD1 + base[z:]).replace("</body>", JS + "</body>", 1)
    return out if out != h else None

def main_py(s, back):
    if back:
        if "[fix_import2]" not in s: return None
        assert s.count(TAIL) == 1, "הבלוק ב-main.py שונה ידנית — לא נוגעים"
        return s.replace(TAIL, "", 1)
    if "[fix_import2]" in s: return None
    for need in ("def check_panel_password", "HTTPException", "BaseModel", "DATA_DIR", '"main:api"'): assert need in s, f"חסר {need}"
    return s + TAIL

def run():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""; back = arg == "--revert"; todo = []
    for p, fn in ((MAIN, main_py), (PANEL, panel)):
        out = fn(open(p, encoding="utf-8").read(), back)
        if out is not None: todo.append((p, out))
        if out is not None and p == MAIN: compile(out, "main.py", "exec")
    if arg == "--check": print("✓ בדיקה עברה"); return
    for p, out in todo:
        shutil.copy2(p, p + ".bak_import2"); t = p + ".new_import2"
        with open(t, "w", encoding="utf-8") as h: h.write(out)
        shutil.copystat(p, t); s = os.stat(p); os.chown(t, s.st_uid, s.st_gid); os.replace(t, p)
    print(("✓ הוסר" if back else "✓ הוחל") if todo else "✓ אין מה לשנות")
if __name__ == "__main__": run()
