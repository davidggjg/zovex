#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zv_pc_app — מביא לשרת את אפליקציית המחשב הכי חדשה, ומגיש אותה מהדומיין שלנו.

  בודק מה הגרסה האחרונה שפורסמה. אם היא חדשה: מוריד לקובץ זמני, מוודא גודל וחתימת SHA-256
  מול מה שפורסם, ורק אז מחליף. כל תקלה באמצע משאירה את הקובץ הקודם במקומו.
    python3 zv_pc_app.py [תיקייה]        רץ לבד כל חצי שעה (zovex-pc.timer)"""
import hashlib, json, os, re, shutil, sys, time, urllib.request
from pathlib import Path

API = os.environ.get("PC_API", "https://api.github.com/repos/davidggjg/Zovexpc1/releases/latest")
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/opt/zovex-bot/data/pc")
EXE, INFO = OUT / "ZOVEX-Setup.exe", OUT / "pc.json"


def get(url, timeout=60):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "curl/8"}), timeout=timeout)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    os.chmod(OUT, 0o755)
    with get(API) as r:
        rel = json.load(r)
    a = next((a for a in rel.get("assets", []) if re.fullmatch(r"ZOVEX-Setup[\w.-]*\.exe", a["name"])), None)
    if not a:
        return "בפרסום האחרון אין קובץ התקנה. הקובץ הקודם נשאר"
    sha = (a.get("digest") or "").replace("sha256:", "")
    if not re.fullmatch(r"[0-9a-f]{64}", sha):
        return "לפרסום אין חתימת SHA-256, ולכן לא מחליפים. הקובץ הקודם נשאר"
    m = re.search(r"\d+\.\d+\.\d+", rel.get("tag_name", "")) or re.search(r"\d+\.\d+\.\d+", rel.get("name") or "")
    info = {"version": m.group(0) if m else "", "size": a["size"], "sha256": sha,
            "date": (rel.get("published_at") or "")[:10], "url": "/ZOVEX-Setup.exe"}
    try:
        old = json.loads(INFO.read_text())
    except (OSError, ValueError):
        old = {}
    if old == info and EXE.exists() and EXE.stat().st_size == a["size"]:
        print("✓ כבר מעודכן: גרסה %s" % info["version"])
        return
    if shutil.disk_usage(OUT).free < a["size"] + 500 * 2 ** 20:
        return "אין מספיק מקום בדיסק. הקובץ הקודם נשאר"
    tmp, h, n, t = OUT / "new.part", hashlib.sha256(), 0, time.time()
    try:
        with get(a["browser_download_url"], 90) as r, tmp.open("wb") as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                if not n and b[:2] != b"MZ":
                    return "מה שירד הוא לא תוכנת Windows. הקובץ הקודם נשאר"
                f.write(b); h.update(b); n += len(b)
                if n > a["size"] or time.time() - t > 1500:
                    break
            f.flush(); os.fsync(f.fileno())
        if n != a["size"] or h.hexdigest() != sha:
            return "הקובץ ירד לא שלם או לא זהה למה שפורסם. הקובץ הקודם נשאר"
        os.chmod(tmp, 0o644)
        os.replace(tmp, EXE)
    finally:
        tmp.unlink(missing_ok=True)
    new = OUT / "pc.json.new"
    new.write_text(json.dumps(info))
    os.chmod(new, 0o644)
    os.replace(new, INFO)
    print("✅ גרסה %s בשרת (%.0f MB)" % (info["version"], n / 1e6))


if __name__ == "__main__":
    try:
        err = main()
    except Exception as e:
        err = "%s: %s. הקובץ הקודם נשאר" % (type(e).__name__, e)
    if err:
        sys.exit("❌ " + err)
