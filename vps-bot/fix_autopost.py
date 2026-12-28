#!/usr/bin/env python3
# ZOVEX · [autopost] מחבר את zv_autopost.py ל-main.py ואת panel_autopost.js ל-admin.html.
#   python3 fix_autopost.py [תיקייה] [--check|--revert]
# בודק את שני הקבצים לפני שכותב. אם משהו לא כצפוי, לא נוגע בכלום.
import os, py_compile, re, shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
D = args[0] if args else "/opt/zovex-bot"
HERE = os.path.dirname(os.path.abspath(__file__))
CHECK, REVERT = "--check" in sys.argv, "--revert" in sys.argv
ANCHOR = '@api.on_event("startup")\nasync def startup():\n'
LOAD = '''# [autopost] העברה אוטומטית לערוץ. הכול ב-zv_autopost.py; תקלה שם לא מפילה את השרת
try:
    import zv_autopost as _autopost
    _autopost.setup(globals())
except Exception as _ape:
    log.warning("autopost: לא נטען: %s", _ape)

'''
JS_RE = re.compile(r'\n?<script id="zv-autopost">\n.*?</script>\n?', re.S)
M, A = os.path.join(D, "main.py"), os.path.join(D, "admin.html")


def read(p):
    with open(p, encoding="utf-8", newline="") as f:
        return f.read()


main, panel = read(M), read(A)
if CHECK:
    on = LOAD in main, bool(JS_RE.search(panel))
    print("main.py:", "מוחל" if on[0] else "לא מוחל", "| admin.html:", "מוחל" if on[1] else "לא מוחל")
base, pbase = main.replace(LOAD, ""), JS_RE.sub("", panel)
if "[autopost]" in base or 'id="zv-autopost"' in pbase:
    sys.exit("❌ התוספת שונתה ידנית, לא נגעתי בכלום")
if REVERT:
    new, pnew = base, pbase
else:
    miss = [n for n in ("def check_panel_password(", "_stream_bots", "\nDATA_DIR", "\nlog = ", "\napi = ") if n not in base]
    if miss or base.count(ANCHOR) != 1:
        sys.exit("❌ main.py שונה מהצפוי, לא נגעתי בכלום. חסר: %s" % (", ".join(m.strip() for m in miss) or "async def startup"))
    if pbase.count("</body>") != 1 or 'class="tabs"' not in pbase or "function showTab" not in pbase or "function esc(" not in pbase:
        sys.exit("❌ admin.html שונה מהצפוי, לא נגעתי בכלום")
    js = read(os.path.join(HERE, "panel_autopost.js"))
    new = base.replace(ANCHOR, LOAD + ANCHOR)
    pnew = pbase.replace("</body>", '\n<script id="zv-autopost">\n' + js + "</script>\n</body>")
if CHECK:
    print("✅ הקוד מתאים, אפשר להתקין"); sys.exit(0)
out = [(p, n) for p, o, n in ((M, main, new), (A, panel, pnew)) if o != n]
for p, n in out:
    with open(p + ".tmp_ap", "w", encoding="utf-8", newline="") as f:
        f.write(n)
try:
    if any(p == M for p, _ in out):
        py_compile.compile(M + ".tmp_ap", cfile=M + ".tmp_apc", doraise=True); os.remove(M + ".tmp_apc")
except py_compile.PyCompileError as e:
    for p, _ in out: os.remove(p + ".tmp_ap")
    sys.exit("❌ לא מתקמפל, לא נגעתי בכלום\n%s" % e)
for p, _ in out:
    if not REVERT: shutil.copy2(p, p + ".bak_autopost")
    shutil.copystat(p, p + ".tmp_ap"); st = os.stat(p); os.chown(p + ".tmp_ap", st.st_uid, st.st_gid)
    os.replace(p + ".tmp_ap", p)
    print("↩️ הוסר" if REVERT else "✅ הוחל", p)
if not out: print("כבר במצב הזה")
