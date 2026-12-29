#!/usr/bin/env python3
# בדיקה בלבד: איזו כתובת הבוט של אתר הדרמות פותח, והאם העיצוב החדש שם. לא משנה כלום ולא מדפיס טוקן.
import json, re, subprocess, sys, urllib.request
from pathlib import Path
BASE = sys.argv[1] if len(sys.argv) > 1 else "/var/www/drama"


def sh(*c):
    try: return subprocess.run(c, capture_output=True, text=True, timeout=30).stdout
    except Exception: return ""


def page(u):
    try: h = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=12).read().decode("utf-8", "replace")
    except Exception: return "dead"
    return "new" if 'id="flag"' in h else "old" if "const CHANNELS" in h else "other"


units = [u for u in re.findall(r"^\W*([\w@.-]*(?:drama|dizi|turk)[\w@.-]*)\.service", sh("systemctl", "list-units", "--all", "--plain", "--no-legend", "--type=service"), re.M | re.I)
         if not re.search(r"tunnel|analytic|stats|api", u)]
if not units: print("🤖 לא מצאתי בשרת שירות של בוט דרמות. לשלוח לי: systemctl list-units --type=service | grep -iE 'bot|drama'"); sys.exit()
for u in units:
    show = dict(l.split("=", 1) for l in sh("systemctl", "show", u, "-p", "WorkingDirectory,ExecStart,Environment,EnvironmentFiles,ActiveState").splitlines() if "=" in l)
    print(f"🤖 {u}: {'פועל' if show.get('ActiveState') == 'active' else 'לא פועל!'}")
    files = [Path(p) for p in re.findall(r"(/[^\s;]+\.(?:py|js|env|json|sh|ini|cfg))", show.get("ExecStart", "") + " " + show.get("EnvironmentFiles", ""))]
    for f in re.findall(r"(/\S*\.?env\S*)", show.get("EnvironmentFiles", "")): files.append(Path(f))
    wd = show.get("WorkingDirectory", "").lstrip("!-")
    for d in {Path(wd)} | {f.parent for f in files if f.suffix == ".py"}:
        if str(d) not in ("", ".", "/", "/root", "/home") and d.is_dir():
            files += [f for g in ("*.py", "*.js", "*.env", ".env", "*.json", "*.ini") for f in d.glob(g)]
    text = show.get("Environment", "")
    for f in dict.fromkeys(files):
        try: text += "\n" + (f.read_text("utf-8", "replace") if f.stat().st_size < 2_000_000 else "")
        except OSError: pass
    urls = set(re.findall(r"https?://[A-Za-z0-9.-]+\.[a-z]{2,}(?:/[\w./-]*)?", text))
    for tok in set(re.findall(r"\b\d{8,11}:[A-Za-z0-9_-]{35}\b", text)):      # הכפתור שליד שורת ההקלדה נשמר בטלגרם, לא בקוד
        try: urls.add(json.load(urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/getChatMenuButton", timeout=12))["result"]["web_app"]["url"].split("?")[0])
        except Exception: pass
    urls = sorted(x.rstrip("/.") for x in urls if not re.search(r"//(?:[\w-]+\.)*(?:t\.me|telegram\.(?:org|me)|github\.com|githubusercontent\.com|googleapis\.com|w3\.org|python\.org|localhost)(?:/|$)", x))
    seen = {x: page(x + "/" if x.count("/") == 2 else x) for x in urls[:20]}
    say = {"new": "✅ נפתח בעיצוב החדש", "old": "⚠️ עדיין העיצוב הישן", "dead": "⚠️ לא נענתה"}
    for x, st in seen.items():
        if st in say: print(f"   {say[st]}: {x}")
    if "new" in seen.values(): print("   הבוט כבר עבר: הכפתור שלו פותח את העיצוב החדש, ולא צריך להפעיל אותו מחדש")
    else: print("   לא מצאתי כפתור שפותח את האתר. לשלוח לי צילום של הבוט אחרי /start")
