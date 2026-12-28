#!/usr/bin/env python3
# ZOVEX · פאנל שידורים חיים: קטגוריה לכל ערוץ, מחיקה שנראית מיד, שמירה מהירה.
#
#   • שדה "קטגוריה בשידורים חיים" (live_group). ריק = אוטומטי לפי השם, כמו היום.
#     האתר/האפליקציה צריכים לקרוא את השדה כדי להציג לפיו (ראה liveGenres.js).
#   • 🗑 ברשימת השידורים: מוחק דרך /content/mutate ומרענן את הרשימה עצמה
#     (קודם רוענן מסך אחר, והערוץ נשאר מוצג כאילו לא נמחק).
#   • שמירת שידור: נשלח רק הערוץ עצמו (/content/mutate) במקום כל הקטלוג
#     (~19MB ל-/content/save) — זה מה שלקח דקות.
# רק הדף. בלי שינוי בשרת ובלי restart. ‎--revert‎ מחזיר.
#   python3 fix_live_panel2.py [admin.html] [--check|--revert]
import os, shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/admin.html"
BAK = P + ".bak_live_panel2"
TAG = "[live_panel2]"
GROUPS = ["👶 ילדים", "⚽ ספורט", "📰 חדשות ואקטואליה", "🌍 דוקו וטבע", "🎬 סרטים",
          "📺 סדרות ודרמה", "✨ לייף סטייל ובידור", "📡 עוד ערוצים"]
R = [
# ── שדה קטגוריה בטופס ──
('''      <label>פוסטר (לא חובה)</label><input id="l_thumb" dir="ltr">''',
'''      <!-- [live_panel2] -->
      <label>קטגוריה בשידורים חיים</label>
      <select id="l_group" onchange="liveGroupPick(this)"></select>
      <label>פוסטר (לא חובה)</label><input id="l_thumb" dir="ltr">'''),
# ── איפוס ──
('''function liveReset(){ liveEditId=null; ["l_title","l_url","l_thumb","l_slug","l_backups","l_http"].forEach(i=>{ if($(i)) $(i).value=""; });''',
'''function liveReset(){ liveEditId=null; ["l_title","l_url","l_thumb","l_slug","l_backups","l_http"].forEach(i=>{ if($(i)) $(i).value=""; }); fillLiveGroups("");'''),
# ── עריכה ──
('''  liveEditId=id; $("l_title").value=m.title||""; $("l_url").value=m.video_url||""; $("l_thumb").value=m.thumbnail_url||""; $("l_slug").value=m.custom_slug||"";''',
'''  liveEditId=id; $("l_title").value=m.title||""; $("l_url").value=m.video_url||""; $("l_thumb").value=m.thumbnail_url||""; $("l_slug").value=m.custom_slug||""; fillLiveGroups(m.live_group||"");'''),
# ── שמירה: השדה + שליחת הערוץ בלבד ──
('''    custom_slug:$("l_slug").value.trim()||null, category:"שידורים חיים", is_live:true, type:null,''',
'''    custom_slug:$("l_slug").value.trim()||null, category:"שידורים חיים", is_live:true, type:null,
    live_group:(($("l_group")||{}).value||"").trim()||null,'''),
('''  if(liveEditId){ movies=movies.map(m=>m.id===liveEditId?{...m,...data}:m); }
  else { movies=[{...data,id:crypto.randomUUID(),created_date:new Date().toISOString()}, ...movies]; }
  if(await persist()){ refreshDerived(); liveReset(); renderLive(); }''',
'''  // [live_panel2] רק הערוץ הזה — לא כל הקטלוג
  const _item = liveEditId ? {...data, id:liveEditId}
                           : {...data, id:crypto.randomUUID(), created_date:new Date().toISOString()};
  if(await mutate({upsert:[_item]})){ refreshDerived(); liveReset(); renderLive();
    $("liveMsg").textContent="✓ נשמר"; }'''),
# ── מילוי הבורר כשהלשונית נפתחת ──
('''function renderLive(){
  const all=movies.filter(m=>m.category==="שידורים חיים");''',
'''function renderLive(){
  if($("l_group")&&!$("l_group").options.length) fillLiveGroups("");   // [live_panel2]
  const all=movies.filter(m=>m.category==="שידורים חיים");'''),
# ── רשימה: מחיקה ייעודית + תגית קטגוריה ──
('''    <button class="mini gray" onclick="quickDel('${ch.id}')">🗑</button></div>`).join("")''',
'''    <button class="mini gray" onclick="liveDel('${ch.id}')">🗑</button></div>`).join("")'''),
('''    <div class="meta"><div class="t">${esc(ch.title||"—")}${liveBadges(ch)}</div>''',
'''    <div class="meta"><div class="t">${esc(ch.title||"—")}${liveBadges(ch)}${ch.live_group?` <span class="pill">${esc(ch.live_group)}</span>`:""}</div>'''),
('''function liveReset(){''',
'''// [live_panel2] קטגוריות לשידורים חיים
const LIVE_GROUPS=%s;
function fillLiveGroups(cur){
  const sel=$("l_group"); if(!sel) return;
  const used=[...new Set(movies.filter(m=>m.is_live&&m.live_group).map(m=>m.live_group))];
  const all=[...LIVE_GROUPS,...used.filter(g=>!LIVE_GROUPS.includes(g))];
  if(cur&&!all.includes(cur)) all.push(cur);
  sel.innerHTML='<option value="">🤖 אוטומטי (לפי שם הערוץ)</option>'+
    all.map(g=>`<option value="${esc(g)}">${esc(g)}</option>`).join("")+
    '<option value="__new__">➕ קטגוריה חדשה…</option>';
  sel.value=cur||"";
}
function liveGroupPick(sel){
  if(sel.value!=="__new__") return;
  const n=(prompt("שם הקטגוריה החדשה:")||"").trim();
  fillLiveGroups(n);
}
async function liveDel(id){
  const ch=movies.find(m=>m.id===id);
  if(!confirm(`למחוק לצמיתות את «${ch?ch.title:id}»? הוא ייעלם מהאתר ומהאפליקציה.`)) return;
  if(await mutate({delete_ids:[id]})){ refreshDerived(); if(liveEditId===id) liveReset(); renderLive(); }
}
function liveReset(){''' % repr(GROUPS).replace("'", '"')),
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
tmp = P + ".tmp_lp2"; open(tmp, "w", encoding="utf-8").write(s); shutil.copymode(P, tmp); os.replace(tmp, P)
print("✅ הפאנל עודכן (גיבוי: %s) — רענן את /admin" % BAK)
