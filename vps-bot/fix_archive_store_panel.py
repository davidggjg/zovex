#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ZOVEX · פאנל: כרטיס "📦 ארכיון" בטאב "ייבוא ממאגר" (דורש fix_archive_store).
# נכנס לפני כרטיס "ייבוא ממאגר טלגרם", והסקריפט בתוך הכרטיס — לא נוגע בכרטיסי הגיבוי.
#   python3 fix_archive_store_panel.py [admin.html] [--check|--revert]
import os, shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/admin.html"
BAK = P + ".bak_archive"
TAG = "[archive_store.3]"
OLD = "<!-- [archive_store] -->"
A = '<div class="card"><h2>ייבוא ממאגר טלגרם</h2>'

CARD = '''<!-- [archive_store] --><!-- [archive_store.3] -->
    <div class="card" id="arCard"><h2>📦 ארכיון (archive.org) — לתוכן AI שלך</h2>
      <div class="muted">מעלה סרטים/פרקים שבחרת ל-archive.org. מהרגע שההעלאה מסתיימת, הצפייה מגיעה משם —
      <b>דרך אותו קישור שלנו</b> (הכתובת של archive.org לא מופיעה אצל הצופה), כולל המשך צפייה וקפיצות.
      אם archive.org לא עונה — הצפייה חוזרת לטלגרם לבד.</div>
      <div id="ar_keys" class="hidden" style="margin-top:8px">
        <div class="muted">מפתחות: נכנסים ל-archive.org עם החשבון שלך ← <span dir="ltr">archive.org/account/s3.php</span> ← מעתיקים את שני המפתחות לכאן.</div>
        <label>Access key</label><input id="ar_ak" dir="ltr">
        <label>Secret key</label><input id="ar_sk" dir="ltr" type="password">
        <button onclick="arSaveKeys()">💾 שמור מפתחות</button>
      </div>
      <label>חיפוש סרט או סדרה</label>
      <div style="display:flex;gap:8px"><input id="ar_q" placeholder="שם…" onkeydown="if(event.key==='Enter')arSearch()"><button onclick="arSearch()">🔎</button></div>
      <div id="ar_res" style="max-height:260px;overflow:auto;margin-top:6px"></div>
      <div id="ar_upbar" class="hidden" style="margin-top:6px"><button onclick="arUpload()">📦 העלה את המסומנים</button>
        <button class="sec" onclick="document.querySelectorAll('.arChk').forEach(c=>c.checked=true)">סמן הכל</button></div>
      <div id="ar_status" style="margin-top:10px"></div>
    </div>
<script>
/* [archive_store] */
let _arTimer=null;
const _arEsc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
async function _arPost(path, extra){
  const r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({password:PASS,...(extra||{})})});
  const d=await r.json().catch(()=>({}));
  if(!r.ok) throw new Error(d.detail||("שגיאה "+r.status));
  return d; }
async function arSaveKeys(){
  try{ await _arPost("/archive/keys",{access:$("ar_ak").value, secret:$("ar_sk").value});
    $("ar_ak").value=$("ar_sk").value=""; arPoll(); }catch(e){ alert(e.message); } }
async function arSearch(){
  const q=$("ar_q").value.trim(); if(q.length<2){ $("ar_res").textContent="לפחות 2 אותיות"; return; }
  try{ const d=await _arPost("/archive/search",{q});
    $("ar_res").innerHTML=d.items.length? d.items.map(i=>`<label style="display:flex;gap:8px;align-items:center;margin:2px 0">
      <input type="checkbox" class="arChk" value="${_arEsc(i.id)}" style="width:auto" ${i.status==="פעיל"?"disabled":""}>
      ${_arEsc(i.title)} ${i.status?`<span class="muted">· ${_arEsc(i.status)}</span>`:""}</label>`).join("") : "לא נמצא";
    $("ar_upbar").classList.toggle("hidden", !d.items.length);
  }catch(e){ $("ar_res").textContent="❌ "+e.message; } }
async function arUpload(){
  const ids=[...document.querySelectorAll(".arChk:checked")].map(c=>c.value);
  if(!ids.length){ alert("לא סומן כלום"); return; }
  try{ const d=await _arPost("/archive/upload",{ids}); alert(`נכנסו לתור: ${d.queued}`); arPoll(); }catch(e){ alert(e.message); } }
async function arOff(key){ if(!confirm("להחזיר את הפריט לניגון מטלגרם? (הקובץ נשאר ב-archive.org)")) return;
  try{ await _arPost("/archive/off",{key}); arPoll(); }catch(e){ alert(e.message); } }
async function arPoll(){
  if(!$("arCard")) return;
  let d; try{ d=await _arPost("/archive/status"); }catch(e){ $("ar_status").textContent="❌ "+e.message; return; }
  $("ar_keys").classList.toggle("hidden", d.keys);
  const busy=d.items.some(i=>["ממתין","מוריד","מעלה","בודק זמינות"].includes(i.status));
  const st=i=>i.status==="פעיל"?"✅ פעיל":(["מוריד","מעלה"].includes(i.status)?`${i.status} ${i.progress||0}%${i.speed?` · ${i.speed} MB/s`:""}${i.error?` · ⏳ ${i.error}`:""}`:i.status);
  $("ar_status").innerHTML=d.items.length?`<div style="overflow-x:auto"><table style="width:100%;font-size:12px">
    <tr><th>פריט</th><th>גודל</th><th>מצב</th><th></th></tr>${d.items.map(i=>`<tr><td>${_arEsc(i.title)}</td>
    <td>${i.size?(i.size/1048576).toFixed(0)+" MB":""}</td><td title="${_arEsc(i.error||"")}">${_arEsc(st(i))}</td>
    <td>${["מוריד","מעלה"].includes(i.status)?"":`<button class="mini sec" onclick="arOff('${_arEsc(i.key)}')">כבה</button>`}</td></tr>`).join("")}</table></div>`
    :`<div class="muted">עוד לא הועלה כלום.</div>`;
  clearTimeout(_arTimer);
  if(!$("pane-import").classList.contains("hidden")) _arTimer=setTimeout(arPoll, busy?4000:20000);
}
// עוטפים אחרי שהסקריפט הראשי הגדיר את showTab (הכרטיס נמצא לפניו בדף)
window.addEventListener("load",()=>{ const _o=window.showTab; window.showTab=function(n){ _o(n); if(n==="import") arPoll(); }; });
</script>
    ''' + A


def main():
    mode = next((a for a in sys.argv[1:] if a.startswith("--")), "")
    s = open(P, encoding="utf-8").read()
    if mode == "--revert":
        if OLD not in s:
            print("אין מה לשחזר"); return 0
        i = s.index("<!-- [archive_store] -->")
        j = s.index(A, i)
        open(P, "w", encoding="utf-8").write(s[:i] + s[j:])
        print("✓ הפאנל שוחזר"); return 0
    if TAG in s:
        print("✓ הפאנל כבר מעודכן"); return 0
    if OLD in s:                               # גרסה קודמת — מוציאים לפי הסימון
        i = s.index(OLD)
        s = s[:i] + s[s.index(A, i):]
    assert s.count(A) == 1, "לא נמצא כרטיס הייבוא בפאנל"
    out = s.replace(A, CARD, 1)
    if mode == "--check":
        print("✓ בדיקת פאנל עברה"); return 0
    shutil.copy2(P, BAK)
    open(P, "w", encoding="utf-8").write(out)
    print("✓ הפאנל עודכן. גיבוי:", BAK); return 0


if __name__ == "__main__":
    sys.exit(main())
