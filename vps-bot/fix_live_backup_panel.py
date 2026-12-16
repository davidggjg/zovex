#!/usr/bin/env python3
# ZOVEX · פאנל: מקורות גיבוי לשידור חי + מקום לקישורי http (אפליקציה בלבד).
#
# בטופס "הוסף שידור חי" נוספו שני שדות:
#   • קישורי גיבוי (https) — שורה לכל קישור. האתר והאפליקציה עוברים אליהם
#     לפי הסדר כשהמקור הראשי לא עולה או נתקע.
#   • קישורי http — לאפליקציה בלבד. האתר מדלג עליהם (דף https חוסם http).
#     ערוץ שאין לו אף קישור https מוצג רק באפליקציה.
# הכל נשמר בשדה backup_urls של הערוץ. אין שינוי בשרת ואין restart —
# רק הדף. ‎--revert‎ מחזיר.
#   python3 fix_live_backup_panel.py [admin.html] [--check|--revert]
import os, shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/admin.html"
BAK = P + ".bak_live_backup"
TAG = "[live_backup]"
R = [
# ── שדות בטופס ──
('''      <label>פוסטר (לא חובה)</label><input id="l_thumb" dir="ltr">''',
'''      <!-- [live_backup] -->
      <label>קישורי גיבוי — https (שורה לכל קישור, לפי סדר הניסיון)</label>
      <textarea id="l_backups" dir="ltr" rows="3" placeholder="https://גיבוי-1/stream.m3u8&#10;https://גיבוי-2/stream.m3u8" style="width:100%;font-family:monospace;font-size:13px"></textarea>
      <label>קישורי http — 📱 לאפליקציה בלבד (שורה לכל קישור)</label>
      <textarea id="l_http" dir="ltr" rows="2" placeholder="http://server:8080/live/…" style="width:100%;font-family:monospace;font-size:13px"></textarea>
      <div class="muted" id="l_srcInfo" style="font-size:12px;margin:2px 0 8px">אם המקור לא עולה או נתקע — עוברים לבא בתור. קישורי http לא מוצגים באתר (הדפדפן חוסם אותם), רק באפליקציה.</div>
      <label>פוסטר (לא חובה)</label><input id="l_thumb" dir="ltr">'''),
# ── איפוס ──
('''function liveReset(){ liveEditId=null; ["l_title","l_url","l_thumb","l_slug"].forEach(i=>$(i).value="");''',
'''function liveReset(){ liveEditId=null; ["l_title","l_url","l_thumb","l_slug","l_backups","l_http"].forEach(i=>{ if($(i)) $(i).value=""; });'''),
# ── עריכה: פיצול backup_urls לשני השדות ──
('''  liveEditId=id; $("l_title").value=m.title||""; $("l_url").value=m.video_url||""; $("l_thumb").value=m.thumbnail_url||""; $("l_slug").value=m.custom_slug||"";''',
'''  liveEditId=id; $("l_title").value=m.title||""; $("l_url").value=m.video_url||""; $("l_thumb").value=m.thumbnail_url||""; $("l_slug").value=m.custom_slug||"";
  { const b=Array.isArray(m.backup_urls)?m.backup_urls:[];   // [live_backup]
    $("l_backups").value=b.filter(u=>!/^http:\\/\\//i.test(u)).join("\\n");
    $("l_http").value=b.filter(u=>/^http:\\/\\//i.test(u)).join("\\n"); }'''),
# ── שמירה ──
('''  const data={ title:t, video_url:u, video_id:null, thumbnail_url:$("l_thumb").value.trim(),''',
'''  // [live_backup] גיבויים: קודם ה-https (גם לאתר), אחריהם http (אפליקציה בלבד).
  const _lines=id=>($(id).value||"").split(/\\n+/).map(x=>x.trim()).filter(Boolean);
  const _bad=[..._lines("l_backups"),..._lines("l_http")].filter(x=>!/^https?:\\/\\//i.test(x));
  if(_bad.length){ $("liveMsg").innerHTML='<span class="err">קישור לא תקין: '+esc(_bad[0])+'</span>'; return; }
  const _all=[..._lines("l_backups"),..._lines("l_http")];
  const backup_urls=[..._all.filter(x=>/^https:/i.test(x)),..._all.filter(x=>/^http:/i.test(x))]
    .filter((x,i,a)=>x!==u && a.indexOf(x)===i);
  const _webOk=[u,...backup_urls].some(x=>!/^http:\\/\\//i.test(x));
  if(!_webOk && !confirm("לערוץ הזה אין אף קישור https — הוא יוצג רק באפליקציה, לא באתר. לשמור?")) return;
  const data={ title:t, video_url:u, video_id:null, backup_urls, thumbnail_url:$("l_thumb").value.trim(),'''),
# ── רשימה: תגיות ──
('''    <div class="meta"><div class="t">${esc(ch.title||"—")}</div><div class="s">${esc((ch.video_url||"").slice(0,40))}…</div></div>''',
'''    <div class="meta"><div class="t">${esc(ch.title||"—")}${liveBadges(ch)}</div><div class="s">${esc((ch.video_url||"").slice(0,40))}…</div></div>'''),
('''function liveReset(){''',
'''function liveBadges(ch){   // [live_backup]
  const b=Array.isArray(ch.backup_urls)?ch.backup_urls:[];
  const web=[ch.video_url,...b].filter(x=>x&&!/^http:\\/\\//i.test(x)).length;
  let s=b.length?` <span class="pill" style="background:#e8f0fe;color:#1a56db">+${b.length} גיבוי</span>`:"";
  if(!web) s+=` <span class="pill" style="background:#fff4e5;color:#b26a00">📱 אפליקציה בלבד</span>`;
  return s;
}
function liveReset(){'''),
]
s = open(P, encoding="utf-8").read()
if "--check" in sys.argv:
    print("מוחל" if TAG in s else "לא מוחל"); sys.exit(0 if TAG in s else 1)
if "--revert" in sys.argv:
    if os.path.exists(BAK): shutil.copy2(BAK, P); print("↩️ שוחזר")
    else: print("⚠️ אין גיבוי")
    sys.exit(0)
if TAG in s: print("✅ כבר מוחל"); sys.exit(0)
for old, _ in R:
    if s.count(old) != 1:
        sys.exit("❌ הפאנל לא בגרסה הצפויה — לא נגעתי בכלום:\n   " + old.strip()[:70])
for old, new in R: s = s.replace(old, new, 1)
shutil.copy2(P, BAK)
tmp = P + ".tmp_lb"; open(tmp, "w", encoding="utf-8").write(s); shutil.copymode(P, tmp); os.replace(tmp, P)
print("✅ הפאנל עודכן (גיבוי: %s) — רענן את /admin" % BAK)
