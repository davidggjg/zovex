#!/usr/bin/env python3
# ZOVEX · /admins בבוט ההעלאה: מפריד בין חשבונות (יוזר-בוטים) שמזרימים לאלה
# שמנהלים בערוץ אבל לא בבריכה. קודם הופיעה רק רשימת "אנשים" בלי הבחנה.
#   python3 fix_admins_users.py [main.py] [--check|--revert]
import os, py_compile, shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/main.py"
TAG = "[fix_admins_users]"
BAK = P + ".bak_admins_users"
OLD = '''        lines.append(f"👤 אנשים ({len(hu)}): " + ", ".join("@" + (x["username"] or str(x["id"])) for x in hu))'''
NEW = '''        _on = [x for x in hu if x["status"] == "panel"]   # [fix_admins_users]
        _off = [x for x in hu if x["status"] != "panel"]
        _fmt = lambda L: ", ".join("@" + (x["username"] or str(x["id"])) for x in L)
        lines.append(f"👤 חשבונות מנהלים ({len(hu)}):")
        lines.append(f"🟢 מזרימים ({len(_on)}): " + (_fmt(_on) or "אין"))
        lines.append(f"🔴 מנהלים ולא מזרימים ({len(_off)}): " + (_fmt(_off) or "אין ✓"))'''
s = open(P, encoding="utf-8").read()
if "--check" in sys.argv:
    print("מוחל" if TAG in s else "לא מוחל"); sys.exit(0 if TAG in s else 1)
if "--revert" in sys.argv:
    if os.path.exists(BAK): shutil.copy2(BAK, P); print("↩️ שוחזר")
    else: print("⚠️ אין גיבוי")
    sys.exit(0)
if TAG in s: print("✅ כבר מוחל"); sys.exit(0)
if s.count(OLD) != 1: sys.exit("❌ פקודת /admins לא נמצאה בגרסה הצפויה — לא נגעתי בכלום")
new = s.replace(OLD, NEW, 1)
tmp = P + ".tmp_au.py"
open(tmp, "w", encoding="utf-8").write(new)
try: py_compile.compile(tmp, doraise=True)
except py_compile.PyCompileError as e: os.remove(tmp); sys.exit(f"❌ לא מתקמפל — לא נגעתי בכלום\n{e}")
shutil.copy2(P, BAK); shutil.copymode(P, tmp); os.replace(tmp, P)
print("✅ /admins עודכן (גיבוי: %s)" % BAK)
