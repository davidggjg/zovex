#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_sign_grace — קישור וידאו לא פג באמצע סרט.

התקלה: קישור /stream נחתם כשהקטלוג נבנה (תוקף STREAM_SIGN_TTL, 24ש), לא כשמתחילים
לנגן. אפליקציה/טאב שטענו קטלוג לפני ~22.5 שעות מקבלים קישור שפג שעה וחצי לתוך
הסרט — והשרת דוחה (403) כל בקשה מאותו רגע. הנגן ממשיך מה שבבאפר, נתקע, מנסה
שוב את אותו קישור, נדחה שוב: "נעצר לשנייה, ממשיך לשנייה". יציאה וכניסה = קטלוג
חדש = קישור חדש = עובד. בדיוק התיאור מהשטח.

התיקון: חתימה *תקפה* (HMAC נכון) מתקבלת גם עד STREAM_SIGN_GRACE שניות אחרי
התוקף (ברירת מחדל 12 שעות). חתימה מזויפת — נדחית תמיד כמו קודם.
STREAM_SIGN_GRACE=0 מחזיר את ההתנהגות הקודמת.
    python3 fix_sign_grace.py [--check|--revert]   ·   אחרי: systemctl restart zovex-bot"""
import os, shutil, sys
PATH = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
MARKER = "[fix_sign_grace]"
A_DEF = 'SIGN_TTL = int(os.environ.get("STREAM_SIGN_TTL", "86400"))'
N_DEF = A_DEF + '''
# [fix_sign_grace] חתימה תקפה מתקבלת עוד חלון זמן אחרי התוקף — כדי שסרט לא ייעצר באמצע
SIGN_GRACE = int(os.environ.get("STREAM_SIGN_GRACE", "43200"))'''
OLD = [("if not exp or exp < int(time.time()):", "if not exp or exp + SIGN_GRACE < int(time.time()):  # [fix_sign_grace]")]

def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()
    if arg == "--revert":
        if MARKER not in src: print("אין מה לשחזר"); return 0
        out = src.replace(N_DEF, A_DEF, 1)
        for a, n in OLD: out = out.replace(n, a)
        compile(out, "main.py", "exec")
        shutil.copy2(PATH, PATH + ".bak_signgrace"); open(PATH, "w", encoding="utf-8").write(out); print("✓ שוחזר"); return 0
    if MARKER in src: print("✓ כבר מותקן"); return 0
    assert src.count(A_DEF) == 1, "הגדרת SIGN_TTL לא נמצאה"
    n = src.count(OLD[0][0])
    assert n >= 1, "לא נמצאה בדיקת תוקף"
    out = src.replace(A_DEF, N_DEF, 1)
    for a, b in OLD: out = out.replace(a, b)
    # SIGN_GRACE חייב להיות מוגדר לפני כל שימוש (בזמן ריצה — כל השימושים בתוך פונקציות)
    compile(out, "main.py", "exec")
    if arg == "--check": print(f"✓ בדיקה עברה ({n} בדיקות תוקף יקבלו חלון חסד)"); return 0
    shutil.copy2(PATH, PATH + ".bak_signgrace"); open(PATH, "w", encoding="utf-8").write(out)
    print(f"✓ הוחל על {n} בדיקות תוקף. גיבוי:", PATH + ".bak_signgrace"); return 0
if __name__ == "__main__": sys.exit(main())
