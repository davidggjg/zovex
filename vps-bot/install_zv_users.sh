#!/bin/bash
# ZOVEX · zv-users: חשבונות (יוזר-בוטים) שמנהלים בערוץ — מי מזרים ומי לא בבריכה.
# קריאה בלבד. הסרה: rm /usr/local/bin/zv-users
cat > /usr/local/bin/zv-users <<'R'
#!/bin/bash
PW=$(grep -E "^PANEL_PASSWORD=" /opt/zovex-bot/.env | head -1 | cut -d= -f2- | tr -d "\"'\r")
J=$(PW="$PW" python3 -c 'import json,os;print(json.dumps({"password":os.environ["PW"]}))')
curl -s -m 120 -X POST http://127.0.0.1:8000/pool/channel-admins -H "Content-Type: application/json" -d "$J" | python3 -c '
import json,sys; d=json.load(sys.stdin)
if "channels" not in d: print("שגיאה:", d); sys.exit()
for c in d["channels"]:
    hu=[x for x in c["admins"] if not x["is_bot"]]
    print("\n📺 ערוץ %s · %d חשבונות מנהלים" % (c["channel"], len(hu)))
    if c["error"] and not c["admins"]: print("  שגיאה:", c["error"]); continue
    on=[x for x in hu if x["status"]=="panel"]
    off=[x for x in hu if x["status"]!="panel"]
    print("🟢 מזרימים (בבריכה) (%d):" % len(on))
    for x in on: print("   @%-22s id=%s  %s" % (x["username"] or "-", x["id"], x["name"]))
    print("🔴 מנהלים אבל לא מזרימים (%d):" % len(off))
    for x in off: print("   @%-22s id=%s  %s" % (x["username"] or "-", x["id"], x["name"]))
    if off: print("   (ייתכן שאחד מהם הוא החשבון האישי שלך — הוא לא אמור להיות בבריכה)")
'
R
chmod +x /usr/local/bin/zv-users
echo "✅ מותקן"; zv-users
