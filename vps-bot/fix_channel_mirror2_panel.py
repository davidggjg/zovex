#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ZOVEX · פאנל: "גיבוי וייבוא ערוצים" — הרבה מקורות → יעד, בכל החשבונות (דורש fix_channel_mirror2).
# מחליף את הכרטיס של גרסה 1 אם הוא קיים.
#   python3 fix_channel_mirror2_panel.py [admin.html] [--check|--revert]
import importlib.util, os, shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/admin.html"
BAK = P + ".bak_mirror2"
TAG = "[mirror2.1]"
A1 = '<div id="pane-import" class="hidden">'
A2 = '</body></html>'

CARD = '''<div id="pane-import" class="hidden">
    <!-- [mirror2] --><!-- [mirror2.1] -->
    <div class="card" id="mirrorCard"><h2>🛟 גיבוי וייבוא ערוצים</h2>
      <div class="muted">מעביר מכל מקור ליעד את <b>הסרטונים עם התיאור שלהם</b> (או את כל ההודעות, אם מבטלים את "רק וידאו"), מההודעה הראשונה,
      בכל חשבונות-המשתמש יחד (100 הודעות בכל העברה). בסיום — מעקב חי: הודעה חדשה במקור עוברת ליעד תוך כדקה.
      <br>⚠️ חשבונות-המשתמש צריכים להיות <b>חברים במקורות</b> ו<b>מנהלים עם הרשאת פרסום ביעד</b>. חשבון שלא חבר במקור פשוט לא יעבוד עליו.</div>
      <h3 style="margin:12px 0 4px">➕ הוספת משימות</h3>
      <label>יעד — ערוץ הגיבוי או המאגר</label><input id="mr_dst" dir="ltr" placeholder="-100…  /  @שם  /  t.me/שם">
      <label>מקורות — שורה לכל קבוצה או ערוץ (ריק = ערוץ התוכן הראשי)</label>
      <textarea id="mr_srcs" dir="ltr" rows="5" style="width:100%;font-family:monospace;font-size:13px" placeholder="@group1&#10;https://t.me/channel2&#10;-1001234567890"></textarea>
      <button onclick="mirrorAdd()">➕ הוסף</button>
      <div id="mr_addres" class="muted" style="font-size:12px;margin-top:4px"></div>
      <h3 style="margin:12px 0 4px">⚙️ הפעלה</h3>
      <label>קצב לכל חשבון — העברות בדקה (כל העברה = עד 100 הודעות). מומלץ 3</label><input id="mr_rate" type="number" min="1" max="10" value="3">
      <label>כמה חשבונות להפעיל (0 = כולם)</label><input id="mr_acc" type="number" min="0" value="0">
      <label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="mr_video" checked style="width:auto"> רק וידאו (עם התיאור שלו) — בלי הודעות טקסט ובלי תמונות</label>
      <label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="mr_live" checked style="width:auto"> מעקב חי אחרי סיום</label>
      <div style="display:flex;gap:8px;margin-top:8px">
        <button onclick="mirrorStart()">▶ התחל / המשך</button>
        <button class="sec" onclick="mirrorStop()">⏹ עצור</button>
      </div>
      <div id="mr_status" style="margin-top:10px"></div>
    </div>'''

JS = '''<script>
/* [mirror2] גיבוי וייבוא ערוצים */
let _mrTimer=null, _mrInit=false;
const _mrEsc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
function _mrFmt(s){ if(s<0) return "מחשב…"; if(s===0) return "—";
  const h=Math.floor(s/3600), m=Math.floor(s%3600/60);
  return h? `${h} שע׳ ${m} דק׳` : `${m||1} דק׳`; }
async function _mrPost(path, extra){
  const r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({password:PASS,...(extra||{})})});
  const d=await r.json().catch(()=>({}));
  if(!r.ok) throw new Error(d.detail||("שגיאה "+r.status));
  return d; }
async function mirrorAdd(){
  const dst=$("mr_dst").value.trim(); if(!dst){ alert("חסר יעד"); return; }
  const sources=$("mr_srcs").value.split(/\\n+/).map(x=>x.trim()).filter(Boolean);
  $("mr_addres").textContent="בודק את הערוצים…";
  try{ const d=await _mrPost("/mirror/add",{dst,sources});
    $("mr_addres").innerHTML=`נוספו ${d.added} משימות`+(d.bad&&d.bad.length?`<br>❌ לא נוספו:<br>${d.bad.map(_mrEsc).join("<br>")}`:"");
    if(d.added) $("mr_srcs").value=""; mirrorPoll();
  }catch(e){ $("mr_addres").textContent="❌ "+e.message; } }
async function mirrorRemove(pid){ if(!confirm("להסיר את המשימה? (ההודעות שכבר עברו נשארות ביעד)")) return;
  try{ await _mrPost("/mirror/remove",{pid}); mirrorPoll(); }catch(e){ alert(e.message); } }
async function mirrorStart(){
  try{ await _mrPost("/mirror/start",{per_min:+$("mr_rate").value||3, max_accounts:+$("mr_acc").value||0,
      live:$("mr_live").checked, only_video:$("mr_video").checked}); mirrorPoll(); }catch(e){ alert(e.message); } }
async function mirrorStop(){ try{ await _mrPost("/mirror/stop"); mirrorPoll(); }catch(e){ alert(e.message); } }
async function mirrorPoll(){
  if(!$("mirrorCard")) return;
  let d; try{ d=await _mrPost("/mirror/status"); }catch(e){ $("mr_status").textContent="❌ "+e.message; return; }
  if(!_mrInit){ _mrInit=true; $("mr_rate").value=d.per_min||3; $("mr_acc").value=d.max_accounts||0; $("mr_live").checked=d.live!==false; $("mr_video").checked=d.only_video!==false; }
  const ph={idle:"עצור",prepare:"מתכונן",catchup:"מעביר",live:"מעקב חי",done:"הושלם"}[d.phase]||d.phase;
  const pr=(d.pairs||[]).map(p=>`<tr><td>${_mrEsc(p.src)}</td><td>${_mrEsc(p.dst)}</td><td>${p.percent}%</td>
    <td>${(p.copied||0).toLocaleString()}</td><td>${_mrEsc(p.status)}</td>
    <td><button class="mini sec" onclick="mirrorRemove('${p.id}')">✕</button></td></tr>`).join("");
  const w=Object.entries(d.workers||{}).map(([n,x])=>
    `<tr><td>${_mrEsc(n)} ${_mrEsc(x.who)}</td><td>${(x.copied||0).toLocaleString()}</td><td>${x.tasks??""}</td><td>${x.flood}</td><td>${x.gap||""}</td><td>${_mrEsc(x.state)}</td></tr>`).join("");
  $("mr_status").innerHTML=`
    <div><b>${ph}</b> · ${_mrEsc(d.msg)}</div>
    <div style="background:#333;border-radius:6px;height:14px;margin:6px 0;overflow:hidden">
      <div style="background:#4caf50;height:100%;width:${d.percent||0}%"></div></div>
    <div>${d.percent||0}% · הועברו <b>${(d.copied||0).toLocaleString()}</b> הודעות · דולגו ${(d.skipped||0).toLocaleString()} (לא וידאו / נמחקו)</div>
    <div>קצב: ${d.rate||0} הודעות בדקה · <b>זמן משוער לסיום: ${d.phase==="catchup"?_mrFmt(d.eta_sec):"—"}</b>
      · <b>המתנות מטלגרם: ${d.flood||0}</b> · שגיאות: ${d.errors||0} · חשבונות זמינים: ${d.accounts_available}</div>
    ${pr?`<h3 style="margin:10px 0 4px">משימות (${d.pairs.length})</h3><div style="overflow-x:auto"><table style="width:100%;font-size:12px">
      <tr><th>מקור</th><th>יעד</th><th>התקדמות</th><th>הועברו</th><th>מצב</th><th></th></tr>${pr}</table></div>`:`<div class="muted">אין משימות עדיין — הוסף יעד ומקורות למעלה.</div>`}
    ${w?`<h3 style="margin:10px 0 4px">חשבונות</h3><div style="overflow-x:auto"><table style="width:100%;font-size:12px">
      <tr><th>חשבון</th><th>הועברו</th><th>משימות</th><th>המתנות</th><th>שניות בין העברות</th><th>מצב</th></tr>${w}</table></div>`:""}`;
  clearTimeout(_mrTimer);
  if(!$("pane-import").classList.contains("hidden")) _mrTimer=setTimeout(mirrorPoll, d.active?3000:10000);
}
(function(){ const _o=window.showTab; window.showTab=function(n){ _o(n); if(n==="import") mirrorPoll(); }; })();
</script>
</body></html>'''


def _v20():
    here = os.path.dirname(os.path.abspath(__file__))
    f = os.path.join(here, "fix_channel_mirror2_panel_v20.py")
    if not os.path.exists(f):
        return None
    spec = importlib.util.spec_from_file_location("mp20", f)
    m = importlib.util.module_from_spec(spec)
    sys_argv = sys.argv
    sys.argv = [f]
    try:
        spec.loader.exec_module(m)
    finally:
        sys.argv = sys_argv
    return m


def _v1():
    """המחרוזות של גרסה 1, כדי להסיר אותה בדיוק."""
    here = os.path.dirname(os.path.abspath(__file__))
    f = os.path.join(here, "fix_channel_mirror_panel.py")
    if not os.path.exists(f):
        return None
    spec = importlib.util.spec_from_file_location("mp1", f)
    m = importlib.util.module_from_spec(spec)
    sys_argv = sys.argv
    sys.argv = [f]
    try:
        spec.loader.exec_module(m)
    finally:
        sys.argv = sys_argv
    return m


def main():
    mode = next((a for a in sys.argv[1:] if a.startswith("--")), "")
    s = open(P, encoding="utf-8").read()
    if mode == "--revert":
        if TAG not in s:
            print("אין מה לשחזר"); return 0
        shutil.copy2(BAK, P); print("✓ הפאנל שוחזר"); return 0
    if TAG in s:
        print("✓ הפאנל כבר מעודכן"); return 0
    base = s
    if "<!-- [mirror2] -->" in base:           # גרסה 2.0 — מחליפים אותה
        v = _v20()
        assert v is not None, "חסר fix_channel_mirror2_panel_v20.py להסרת גרסה 2.0"
        assert base.count(v.CARD) == 1 and base.count(v.JS) == 1, "גרסה 2.0 בפאנל שונתה — לא נוגעים"
        base = base.replace(v.CARD, A1, 1).replace(v.JS, A2, 1)
    if "<!-- [mirror] -->" in base:
        v1 = _v1()
        assert v1 is not None, "חסר fix_channel_mirror_panel.py להסרת גרסה 1"
        assert base.count(v1.CARD) == 1 and base.count(v1.JS) == 1, "גרסה 1 בפאנל שונתה — לא נוגעים"
        base = base.replace(v1.CARD, A1, 1).replace(v1.JS, A2, 1)
    assert base.count(A1) == 1, "לא נמצא טאב הייבוא בפאנל"
    assert base.rstrip().endswith(A2), "סוף הקובץ לא כמצופה"
    out = base.replace(A1, CARD, 1)
    k = out.rstrip().rfind(A2)
    out = out[:k] + JS + "\n"
    if mode == "--check":
        print("✓ בדיקת פאנל עברה"); return 0
    shutil.copy2(P, BAK)
    open(P, "w", encoding="utf-8").write(out)
    print("✓ הפאנל עודכן. גיבוי:", BAK); return 0


if __name__ == "__main__":
    sys.exit(main())
