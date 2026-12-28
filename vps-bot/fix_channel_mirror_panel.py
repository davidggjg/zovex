#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ZOVEX · פאנל: כרטיס "גיבוי ערוץ" בטאב "ייבוא ממאגר" (דורש fix_channel_mirror).
#   python3 fix_channel_mirror_panel.py [admin.html] [--check|--revert]
import os, shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/admin.html"
BAK = P + ".bak_mirror"
TAG = "[mirror]"
A1 = '<div id="pane-import" class="hidden">'
A2 = '</body></html>'

CARD = '''<div id="pane-import" class="hidden">
    <!-- [mirror] -->
    <div class="card" id="mirrorCard"><h2>🛟 גיבוי ערוץ</h2>
      <div class="muted">מעביר את <b>כל</b> ההודעות מערוץ המקור לערוץ הגיבוי, מההודעה הראשונה, בכמה חשבונות-משתמש במקביל
      (100 הודעות בכל העברה). בסיום ממשיך במעקב חי: כל הודעה חדשה במקור עוברת גם לגיבוי תוך כחצי דקה.
      <br>⚠️ כל חשבונות-המשתמש צריכים להיות <b>חברים בערוץ המקור</b> ו<b>מנהלים עם הרשאת פרסום בערוץ הגיבוי</b>.</div>
      <label>ערוץ מקור (ריק = ערוץ התוכן הראשי)</label><input id="mr_src" dir="ltr" placeholder="-100…">
      <label>ערוץ גיבוי</label><input id="mr_dst" dir="ltr" placeholder="-100… או ‎@שם">
      <label>קצב לכל חשבון — העברות בדקה (כל העברה = עד 100 הודעות). מומלץ 3–5</label><input id="mr_rate" type="number" min="1" max="30" value="4">
      <label>כמה חשבונות להפעיל (0 = כולם)</label><input id="mr_acc" type="number" min="0" value="0">
      <label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="mr_live" checked style="width:auto"> מעקב חי אחרי סיום</label>
      <label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="mr_fresh" style="width:auto"> להתחיל מההתחלה (מוחק את ההתקדמות)</label>
      <div style="display:flex;gap:8px;margin-top:8px">
        <button onclick="mirrorStart()">▶ התחל / המשך</button>
        <button class="sec" onclick="mirrorStop()">⏹ עצור</button>
      </div>
      <div id="mr_status" style="margin-top:10px"></div>
    </div>'''

JS = '''<script>
/* [mirror] גיבוי ערוץ */
let _mrTimer=null;
function _mrFmt(s){ if(s<0) return "מחשב…"; if(s===0) return "—";
  const h=Math.floor(s/3600), m=Math.floor(s%3600/60);
  return h? `${h} שע׳ ${m} דק׳` : `${m||1} דק׳`; }
async function _mrPost(path, extra){
  const r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({password:PASS,...(extra||{})})});
  const d=await r.json().catch(()=>({}));
  if(!r.ok) throw new Error(d.detail||("שגיאה "+r.status));
  return d; }
async function mirrorStart(){
  try{
    await _mrPost("/mirror/start",{src:$("mr_src").value.trim(), dst:$("mr_dst").value.trim(),
      per_min:+$("mr_rate").value||4, max_accounts:+$("mr_acc").value||0,
      live:$("mr_live").checked, from_start:$("mr_fresh").checked});
    $("mr_fresh").checked=false; mirrorPoll();
  }catch(e){ alert(e.message); } }
async function mirrorStop(){ try{ await _mrPost("/mirror/stop"); mirrorPoll(); }catch(e){ alert(e.message); } }
async function mirrorPoll(){
  const card=$("mirrorCard"); if(!card) return;
  let d; try{ d=await _mrPost("/mirror/status"); }catch(e){ $("mr_status").textContent=e.message; return; }
  if(!$("mr_dst").value && d.dst) $("mr_dst").value=d.dst;
  if(!$("mr_src").value && d.src) $("mr_src").value=d.src;
  const ph={idle:"עצור",prepare:"מתכונן",catchup:"מגבה",live:"מעקב חי",done:"הושלם"}[d.phase]||d.phase;
  const w=Object.entries(d.workers||{}).map(([n,x])=>
    `<tr><td>${n} ${x.who||""}</td><td>${x.copied}</td><td>${x.flood}</td><td>${x.gap||""}</td><td>${x.state}</td></tr>`).join("");
  $("mr_status").innerHTML=`
    <div><b>${ph}</b> · ${d.msg||""}</div>
    <div style="background:#333;border-radius:6px;height:14px;margin:6px 0;overflow:hidden">
      <div style="background:#4caf50;height:100%;width:${d.percent||0}%"></div></div>
    <div>${d.percent||0}% · הועברו <b>${(d.copied||0).toLocaleString()}</b> הודעות · דולגו ${(d.skipped||0).toLocaleString()} (נמחקו/הודעות מערכת)
      · הודעה אחרונה במקור #${(d.top_id||0).toLocaleString()}</div>
    <div>קצב: ${d.rate||0} הודעות בדקה · <b>זמן משוער לסיום: ${d.phase==="catchup"?_mrFmt(d.eta_sec):"—"}</b>
      · המתנות מטלגרם: ${d.flood||0} · שגיאות: ${d.errors||0} · חשבונות זמינים: ${d.accounts_available}</div>
    ${w?`<table style="width:100%;font-size:12px;margin-top:6px"><tr><th>חשבון</th><th>הועברו</th><th>המתנות</th><th>שניות בין העברות</th><th>מצב</th></tr>${w}</table>`:""}`;
  clearTimeout(_mrTimer);
  if(!$("pane-import").classList.contains("hidden")) _mrTimer=setTimeout(mirrorPoll, d.active?3000:10000);
}
(function(){ const _o=window.showTab; window.showTab=function(n){ _o(n); if(n==="import") mirrorPoll(); }; })();
</script>
</body></html>'''


def main():
    mode = next((a for a in sys.argv[1:] if a.startswith("--")), "")
    s = open(P, encoding="utf-8").read()
    if mode == "--revert":
        if TAG not in s:
            print("אין מה לשחזר"); return 0
        shutil.copy2(BAK, P); print("✓ הפאנל שוחזר"); return 0
    if TAG in s:
        print("✓ הפאנל כבר מעודכן"); return 0
    assert s.count(A1) == 1, "לא נמצא טאב הייבוא בפאנל"
    assert s.rstrip().endswith(A2), "סוף הקובץ לא כמצופה"
    out = s.replace(A1, CARD, 1)
    k = out.rstrip().rfind(A2)
    out = out[:k] + JS + "\n"
    if mode == "--check":
        print("✓ בדיקת פאנל עברה"); return 0
    shutil.copy2(P, BAK)
    open(P, "w", encoding="utf-8").write(out)
    print("✓ הפאנל עודכן. גיבוי:", BAK); return 0


if __name__ == "__main__":
    sys.exit(main())
