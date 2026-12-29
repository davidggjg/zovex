/* ZOVEX · טאב "📤 העברה אוטומטית": וידאו משולח מסוים, שתואם לתבנית, עולה לערוץ עם קישור. */
(function(){
  if (window.__zvAuto) return; window.__zvAuto = true;
  const tabs=document.querySelector(".tabs"); if(!tabs) return;
  const zvAsk = m => window.zvConfirm ? window.zvConfirm(m) : Promise.resolve(confirm(m));
  const tb=document.createElement("button"); tb.id="tab-autopost"; tb.textContent="📤 העברה אוטומטית"; tabs.appendChild(tb);
  const pane=document.createElement("div"); pane.id="pane-autopost"; pane.className="hidden";
  document.querySelector('[id^="pane-"]').parentElement.appendChild(pane);
  pane.innerHTML=`
  <div class="card"><h2>מצב</h2><div id="apState" class="muted">טוען…</div><div id="apItems"></div></div>
  <div class="card"><h2>הגדרות</h2>
    <label for="apAcc">חשבון מהבריכה (מקבל את הווידאו ומפרסם בערוץ)</label><select id="apAcc"></select>
    <label for="apSender">מזהה השולח</label><input id="apSender" dir="ltr" inputmode="numeric">
    <label for="apUser">שם המשתמש של השולח</label><input id="apUser" dir="ltr" placeholder="@">
    <label for="apChan">מזהה הערוץ</label><input id="apChan" dir="ltr" placeholder="-100…">
    <label for="apLink">קישור שנוסף בסוף כל כיתוב</label><input id="apLink" dir="ltr" placeholder="https://t.me/…">
    <label for="apTpl">תבנית</label><textarea id="apTpl" rows="6"></textarea>
    <div class="muted" style="margin-bottom:10px">אפשר להשאיר ריק — אז כל וידאו שהוא שולח עולה לבד. או להדביק כיתוב לדוגמה, ואז רק מה שתואם עולה אוטומטית (כל מספר מתאים לכל מספר, * מתאים לכל טקסט בשורה). בכל מקרה אפשר לאשר ידנית כל וידאו למטה.</div>
    <label style="display:flex;gap:8px;align-items:center;font-size:14px"><input id="apOn" type="checkbox" style="width:auto;margin:0">פעיל. מתחיל מווידאו שיגיע אחרי ההפעלה</label>
    <button id="apSave" style="width:100%">שמור</button><div id="apMsg" aria-live="polite"></div>
    <div id="apPrev" class="muted" style="white-space:pre-wrap;overflow-wrap:anywhere;margin-top:8px"></div></div>
  <div class="card"><div class="toprow"><h2>הסרטונים שהוא שלח — אישור ידני</h2><button id="apCheck" class="mini sec">הצג מה שהוא שלח</button></div>
    <div class="muted">מציג את הסרטונים האחרונים מהשולח (לא הודעות טקסט). שום דבר לא עולה בלי לחיצה על "שלח לערוץ".</div>
    <div id="apRecent" aria-live="polite"></div></div>`;
  const q=id=>pane.querySelector("#"+id);
  const S={sent:"✅ עלה לערוץ",sending:"⚠️ לא ברור אם עלה, לבדוק בערוץ",fail:"❌ לא עלה"};
  const when=t=>new Date(t*1000).toLocaleString("he-IL",{day:"numeric",month:"numeric",hour:"2-digit",minute:"2-digit"});
  async function call(action,extra){
    const r=await fetch("/panel/autopost",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({password:PASS,action,...(extra||{})})});
    const d=await r.json().catch(()=>({}));
    if(!r.ok) throw new Error(typeof d.detail==="string"?d.detail:"שגיאה "+r.status);
    return d;
  }
  function state(d){
    const c=d.cfg, s=d.state;
    q("apState").innerHTML=(d.off_file?"⏸ כבוי בשרת (הקובץ autopost.off)":c.on?"🟢 פעיל":"⚪ כבוי")
      +(s.checked?` · נבדק לאחרונה ${when(s.checked)}`:"")
      +(c.on&&s.nomatch?`<br>${s.nomatch} סרטונים חדשים לא תואמים לתבנית ולא נשלחו. אם מתקנים את התבנית תוך 48 שעות, הם יעלו לבד.`:"")
      +(s.error?`<div class="err">${esc(s.error)}</div>`:"");
    q("apItems").innerHTML=d.items.map(i=>`<div class="item"><div class="meta"><div class="t">${S[i.s]||""}</div><div class="s">הודעה ${esc(i.id)} · ${when(i.t)}${i.e?" · "+esc(i.e):""}</div></div></div>`).join("");
    q("apPrev").textContent=d.preview?"כך זה ייראה בערוץ:\n\n"+d.preview:"";
  }
  function form(d){
    const c=d.cfg, acc=d.accounts.slice();
    if(c.account&&!acc.some(a=>a.uid===c.account)) acc.push({uid:c.account,who:"לא מחובר כרגע"});
    q("apAcc").innerHTML='<option value="">בחירה…</option>'+acc.map(a=>`<option value="${a.uid}">${esc(a.who)} (${a.uid})</option>`).join("");
    q("apAcc").value=c.account||"";
    q("apSender").value=c.sender||""; q("apUser").value=c.sender_user; q("apChan").value=c.channel||"";
    q("apLink").value=c.link; q("apTpl").value=c.template; q("apOn").checked=c.on;
  }
  function recent(d){
    state(d);
    q("apRecent").innerHTML='<div class="ok">החיבור תקין: החשבון, השולח והערוץ זוהו.</div>'+(d.recent.length?d.recent.map(v=>`<div class="item"><div class="meta">
      <div style="white-space:pre-wrap;overflow-wrap:anywhere;font-size:14px">${esc(v.text)||'<span class="muted">(בלי כיתוב)</span>'}</div>
      <div class="s">${when(v.t)}${v.ok?" · תואם לתבנית":""}${S[v.s]?" · "+S[v.s]:""}</div></div>
      <button class="mini" data-id="${v.id}">שלח לערוץ</button></div>`).join(""):'<div class="muted">אין וידאו מהשולח הזה.</div>');
    q("apRecent").querySelectorAll("[data-id]").forEach(b=>b.onclick=async()=>{
      if(!await zvAsk("לשלוח את הווידאו הזה לערוץ עכשיו?")) return;
      run(b,"apRecent",async()=>recent(await call("send",{id:+b.dataset.id})),true);
    });
  }
  async function run(btn,out,fn,keep){
    btn.disabled=true; if(!keep) q(out).innerHTML='<div class="muted">רגע…</div>';
    try{ await fn(); }
    catch(e){ const m=`<div class="err">${esc(e.message)}</div>`; if(keep) q(out).insertAdjacentHTML("afterbegin",m); else q(out).innerHTML=m; }
    btn.disabled=false;
  }
  q("apSave").onclick=()=>run(q("apSave"),"apMsg",async()=>{
    const d=await call("save",{account:q("apAcc").value,sender:q("apSender").value,sender_user:q("apUser").value,
      channel:q("apChan").value,link:q("apLink").value,template:q("apTpl").value,on:q("apOn").checked});
    state(d); form(d); q("apMsg").innerHTML='<div class="ok">נשמר ✓</div>';
  });
  q("apCheck").onclick=()=>run(q("apCheck"),"apRecent",async()=>recent(await call("recent")));
  const origShow=window.showTab;
  window.showTab=function(n){
    pane.classList.add("hidden"); tb.classList.remove("active");
    if(n!=="autopost") return origShow.apply(this,arguments);
    document.querySelectorAll('[id^="pane-"]').forEach(p=>p.classList.add("hidden"));
    document.querySelectorAll(".tabs button").forEach(b=>b.classList.remove("active"));
    pane.classList.remove("hidden"); tb.classList.add("active");
    call("status").then(d=>{ state(d); form(d); }).catch(e=>{ q("apState").innerHTML=`<div class="err">${esc(e.message)}</div>`; });
  };
  tb.onclick=()=>showTab("autopost");
})();
