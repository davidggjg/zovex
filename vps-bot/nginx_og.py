#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""nginx_og — סורקי תצוגה מקדימה (וואטסאפ/טלגרם/פייסבוק...) מקבלים HTML עם og מהשרת.
  · /etc/nginx/conf.d/zovex-og.conf: map לפי User-Agent + כתובת (רק עמודים, לא קבצים).
  · בבלוק השרת של האתר: location פנימי /__zv_og → 127.0.0.1:8000/og-render,
    ובתוך location / שורת if אחת שמפנה סורקים בלבד. משתמשים וגוגל — ללא שינוי.
    python3 nginx_og.py <site.conf> [--check|--revert]"""
import os, re, sys, shutil
MAP_FILE = os.environ.get("ZV_OG_MAP", "/etc/nginx/conf.d/zovex-og.conf")
MAP = r'''# [zv-og] סורקי תצוגה מקדימה → HTML עם og (fix_og_render)
map $http_user_agent $zv_og_ua {
    default 0;
    "~*(WhatsApp|TelegramBot|facebookexternalhit|Facebot|meta-externalagent|Twitterbot|Slackbot|Discordbot|LinkedInBot|SkypeUriPreview|Pinterest|vkShare|redditbot|Iframely|Embedly|Viber|Snapchat|Line/|KAKAOTALK)" 1;
}
map "$zv_og_ua:$uri" $zv_og {
    default 0;
    "~^1:/$" 0;
    "~^1:/(assets|vendor|privacy|legal|app|stream|vh|fs|api|content|admin|hls-relay|epg)(/|$)" 0;
    "~^1:.*\.[A-Za-z0-9]{2,5}$" 0;
    "~^1:/" 1;
}
'''
LOC = '''    location = /__zv_og {  # [zv-og]
        internal;
        proxy_set_header X-Orig-URI $request_uri;
        proxy_set_header Host $host;
        proxy_pass http://127.0.0.1:8000/og-render;
    }  # [/zv-og]
'''
IFLINE = "        if ($zv_og) { rewrite ^ /__zv_og last; }  # [zv-og]\n"

def server_blocks(txt):
    out = []
    for m in re.finditer(r"(^|\n)\s*server\s*\{", txt):
        i = m.end(); depth = 1
        while i < len(txt) and depth:
            c = txt[i]
            if c == "#":
                j = txt.find("\n", i); i = len(txt) if j < 0 else j; continue
            depth += (c == "{") - (c == "}"); i += 1
        out.append((m.start(), i))
    return out

def pick(txt):
    blocks = server_blocks(txt)
    def score(b):
        s = txt[b[0]:b[1]]
        return (("zovex" in s) * 2 + ("443" in s) + bool(re.search(r"location\s+/\s*\{", s)))
    good = [b for b in blocks if re.search(r"location\s+/\s*\{", txt[b[0]:b[1]])]
    return max(good, key=score) if good else None

def apply(txt):
    if "[zv-og]" in txt:
        return txt, "כבר מותקן"
    b = pick(txt)
    if not b:
        raise SystemExit("❌ לא נמצא בלוק server עם location / — לא נגעתי בכלום")
    s, e = b
    blk = txt[s:e]
    m = re.search(r"\n([ \t]*)location\s+/\s*\{[^\n]*\n", blk)
    if not m:
        raise SystemExit("❌ location / לא בפורמט צפוי — לא נגעתי בכלום")
    new_blk = blk[:m.start()] + "\n" + LOC.rstrip("\n") + blk[m.start():m.end()] + IFLINE + blk[m.end():]
    return txt[:s] + new_blk + txt[e:], "הוחל"

def revert(txt):
    txt = re.sub(r"\n[ \t]*location = /__zv_og \{  # \[zv-og\].*?\}  # \[/zv-og\]", "", txt, flags=re.S)
    return "".join(l for l in txt.splitlines(True) if "# [zv-og]" not in l)

def main():
    if len(sys.argv) < 2: print(__doc__); return 2
    conf = sys.argv[1]; arg = sys.argv[2] if len(sys.argv) > 2 else ""
    txt = open(conf, encoding="utf-8").read()
    if arg == "--revert":
        open(conf, "w", encoding="utf-8").write(revert(txt))
        if os.path.exists(MAP_FILE): os.remove(MAP_FILE)
        print("✓ הוסר"); return 0
    out, msg = apply(txt)
    if arg == "--check": print("✓", msg); return 0
    shutil.copy2(conf, conf + ".bak_zvog")
    open(conf, "w", encoding="utf-8").write(out)
    open(MAP_FILE, "w", encoding="utf-8").write(MAP)
    print("✓", msg); return 0
if __name__ == "__main__": sys.exit(main())
