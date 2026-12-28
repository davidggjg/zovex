/* ZOVEX · panel_ui — רכיבים מעוצבים במקום הפקדים המכניים של הדפדפן בפאנל.
   · <select> → כפתור + רשימה מעוצבת (ה-select המקורי נשאר מוסתר ומסונכרן,
     כך שכל הקוד הקיים — onchange, ‎.value‎ — ממשיך לעבוד בלי שינוי).
   · checkbox ו-number מעוצבים ב-CSS (בלי חצי הגלילה של הדפדפן).
   · alert → הודעה מעוצבת · zvConfirm / zvPrompt → חלונות מעוצבים (Promise).
   נטען ב-<head> כדי שיהיה זמין לפני כל קוד אחר בפאנל. */
(function () {
  if (window.__zvUi) return; window.__zvUi = true;
  const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  const css = `
  .zv-sel-native{position:absolute!important;opacity:0!important;pointer-events:none!important;width:1px!important;height:1px!important;overflow:hidden!important;margin:0!important;padding:0!important;border:0!important}
  .zv-sel{display:flex;align-items:center;justify-content:space-between;gap:8px;width:100%;min-height:42px;padding:10px 12px;cursor:pointer;
    font:inherit;font-size:14px;text-align:right;direction:rtl;color:#1d1d1f;background:rgba(255,255,255,.78);
    border:1.5px solid rgba(60,60,67,.18);border-radius:12px;transition:border-color .15s,box-shadow .15s;box-sizing:border-box}
  .zv-sel:hover{border-color:rgba(94,92,230,.45)}
  .zv-sel.open{border-color:#5e5ce6;box-shadow:0 0 0 3px rgba(94,92,230,.15)}
  .zv-sel:disabled{opacity:.55;cursor:default}
  .zv-sel .lbl{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
  .zv-sel .lbl.ph{color:#8e8e93}
  .zv-sel svg{flex:none;transition:transform .16s}
  .zv-sel.open svg{transform:rotate(180deg)}
  .zv-pop{position:fixed;z-index:99999;display:flex;flex-direction:column;overflow:hidden;direction:rtl;font-family:inherit;
    background:rgba(255,255,255,.97);backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px);
    border:1px solid rgba(60,60,67,.16);border-radius:14px;box-shadow:0 16px 40px rgba(0,0,0,.18);animation:zvPopIn .14s ease-out}
  @keyframes zvPopIn{from{opacity:0;transform:translateY(-4px)}to{opacity:1;transform:none}}
  .zv-pop .q{display:flex;align-items:center;gap:6px;padding:8px 10px;border-bottom:1px solid rgba(60,60,67,.1)}
  .zv-pop .q input{flex:1;border:0;outline:0;background:transparent;font:inherit;font-size:14px;color:#1d1d1f;padding:0;margin:0;min-height:0;box-shadow:none}
  .zv-pop .list{overflow-y:auto;padding:4px;overscroll-behavior:contain}
  .zv-pop .it{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:10px 11px;border-radius:9px;cursor:pointer;font-size:14px;color:#1d1d1f}
  .zv-pop .it:hover{background:rgba(94,92,230,.08)}
  .zv-pop .it.on{background:rgba(94,92,230,.12);color:#5e5ce6;font-weight:700}
  .zv-pop .it.dis{opacity:.4;pointer-events:none}
  .zv-pop .it span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .zv-pop .none{padding:10px 12px;color:#8e8e93;font-size:13px}
  input[type=checkbox]{-webkit-appearance:none;appearance:none;width:20px;height:20px;flex:none;margin:0;cursor:pointer;
    border:1.5px solid rgba(60,60,67,.3);border-radius:6px;background:#fff;display:inline-grid;place-content:center;vertical-align:middle;transition:background .12s,border-color .12s}
  input[type=checkbox]::before{content:"";width:11px;height:11px;transform:scale(0);transition:transform .12s;
    clip-path:polygon(14% 44%,0 65%,50% 100%,100% 16%,80% 0,43% 62%);background:#fff}
  input[type=checkbox]:checked{background:#5e5ce6;border-color:#5e5ce6}
  input[type=checkbox]:checked::before{transform:scale(1)}
  input[type=checkbox]:focus-visible{outline:none;box-shadow:0 0 0 3px rgba(94,92,230,.25)}
  input[type=number]{-moz-appearance:textfield}
  input[type=number]::-webkit-inner-spin-button,input[type=number]::-webkit-outer-spin-button{-webkit-appearance:none;margin:0}
  .zv-dlg-bg{position:fixed;inset:0;z-index:100000;background:rgba(10,12,20,.42);backdrop-filter:blur(5px);-webkit-backdrop-filter:blur(5px);
    display:flex;align-items:center;justify-content:center;padding:16px;animation:zvFade .15s ease-out;direction:rtl}
  @keyframes zvFade{from{opacity:0}to{opacity:1}}
  .zv-dlg{width:100%;max-width:400px;background:rgba(255,255,255,.98);border-radius:20px;padding:22px 20px 16px;
    box-shadow:0 24px 60px rgba(0,0,0,.3);animation:zvPop .18s cubic-bezier(.2,.8,.2,1);font-family:inherit}
  @keyframes zvPop{from{opacity:0;transform:scale(.96)}to{opacity:1;transform:none}}
  .zv-dlg .msg{color:#1d1d1f;font-size:15px;line-height:1.65;white-space:pre-wrap;font-weight:600;word-break:break-word}
  .zv-dlg input.zv-in{width:100%;margin-top:12px;padding:11px 12px;font:inherit;font-size:15px;border-radius:12px;border:1.5px solid rgba(60,60,67,.2);outline:0;box-sizing:border-box}
  .zv-dlg input.zv-in:focus{border-color:#5e5ce6;box-shadow:0 0 0 3px rgba(94,92,230,.15)}
  .zv-dlg .row{display:flex;gap:8px;margin-top:18px}
  .zv-dlg .row button{flex:1;border-radius:12px;padding:11px 0;font:inherit;font-size:14px;font-weight:800;cursor:pointer;border:0}
  .zv-dlg .ok{background:#5e5ce6;color:#fff}
  .zv-dlg .ok.danger{background:#ff3b30}
  .zv-dlg .cancel{background:#f2f2f7!important;color:#1d1d1f!important;border:1px solid rgba(60,60,67,.14)!important}`;
  const st = document.createElement("style"); st.id = "zv-ui-css"; st.textContent = css;
  (document.head || document.documentElement).appendChild(st);

  // ── חלונות: alert / confirm / prompt ───────────────────────────────────────
  function dialog({ message, input, def, ok = "אישור", cancel, danger }) {
    return new Promise(resolve => {
      const prevFocus = document.activeElement;
      const bg = document.createElement("div"); bg.className = "zv-dlg-bg";
      bg.innerHTML = `<div class="zv-dlg" role="alertdialog" aria-modal="true">
        <div class="msg">${esc(message)}</div>
        ${input ? `<input class="zv-in" type="text" value="${esc(def == null ? "" : def)}">` : ""}
        <div class="row"><button class="ok${danger ? " danger" : ""}">${esc(ok)}</button>${cancel ? `<button class="cancel">${esc(cancel)}</button>` : ""}</div></div>`;
      const inp = bg.querySelector(".zv-in");
      const done = v => {
        document.removeEventListener("keydown", onKey, true); bg.remove();
        try { prevFocus && prevFocus.focus && prevFocus.focus(); } catch (_) {}
        resolve(v);
      };
      const yes = () => done(input ? inp.value : true);
      const no = () => done(input ? null : false);
      const onKey = e => {
        if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); cancel ? no() : yes(); }
        else if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); yes(); }
      };
      document.addEventListener("keydown", onKey, true);
      bg.querySelector(".ok").onclick = yes;
      if (cancel) bg.querySelector(".cancel").onclick = no;
      bg.onclick = e => { if (e.target === bg) (cancel ? no() : yes()); };
      document.body.appendChild(bg);
      setTimeout(() => { if (inp) { inp.focus(); inp.select(); } else bg.querySelector(".ok").focus(); }, 30);
    });
  }
  const DANGER = /מחק|למחוק|הסר|להסיר|מחיקה/;
  window.zvAlert = m => dialog({ message: m });
  window.zvConfirm = m => dialog({ message: m, cancel: "ביטול", danger: DANGER.test(String(m)) });
  window.zvPrompt = (m, d) => dialog({ message: m, input: true, def: d, cancel: "ביטול" });
  // alert לא מחזיר ערך, ולכן מותר להחליף אותו בלי לשנות את הקוד שקורא לו
  window.alert = m => { window.zvAlert(m); };

  // ── select מעוצב ───────────────────────────────────────────────────────────
  const CHEV = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#8e8e93" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>';
  let openPop = null;
  function closePop() { if (!openPop) return; openPop.pop.remove(); openPop.btn.classList.remove("open"); openPop.btn.setAttribute("aria-expanded", "false"); openPop = null; }

  function refresh(sel) {
    const btn = sel._zvBtn; if (!btn) return;
    const o = sel.options[sel.selectedIndex];
    const lbl = btn.querySelector(".lbl");
    const txt = o ? o.text : "";
    const ph = !o || (o.value === "" && /בחר|^—|^-/.test(txt));
    lbl.textContent = txt || "בחר…"; lbl.classList.toggle("ph", ph);
    btn.disabled = sel.disabled;
    const hidden = sel.hidden || sel.style.display === "none";
    btn.style.display = hidden ? "none" : "";
  }

  function openFor(sel) {
    const btn = sel._zvBtn; if (openPop && openPop.sel === sel) { closePop(); return; }
    closePop();
    const items = Array.from(sel.options).map((o, i) => ({ i, text: o.text, value: o.value, dis: o.disabled }));
    const pop = document.createElement("div"); pop.className = "zv-pop"; pop.setAttribute("role", "listbox");
    pop.innerHTML = (items.length > 10 ? '<div class="q"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#8e8e93" stroke-width="2.2"><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/></svg><input placeholder="חיפוש…"></div>' : "") + '<div class="list"></div>';
    const list = pop.querySelector(".list");
    const draw = q => {
      const t = (q || "").trim().toLowerCase();
      const shown = t ? items.filter(x => x.text.toLowerCase().includes(t)) : items;
      list.innerHTML = shown.length ? shown.map(x => `<div class="it${x.i === sel.selectedIndex ? " on" : ""}${x.dis ? " dis" : ""}" data-i="${x.i}" role="option"><span>${esc(x.text)}</span>${x.i === sel.selectedIndex ? '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#5e5ce6" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>' : ""}</div>`).join("")
                                  : '<div class="none">אין תוצאות</div>';
    };
    draw("");
    list.addEventListener("click", e => {
      const it = e.target.closest(".it"); if (!it) return;
      const i = +it.dataset.i; closePop();
      if (i !== sel.selectedIndex) {
        sel.selectedIndex = i;
        sel.dispatchEvent(new Event("input", { bubbles: true }));
        sel.dispatchEvent(new Event("change", { bubbles: true }));
      }
      refresh(sel); btn.focus();
    });
    const q = pop.querySelector(".q input"); if (q) q.addEventListener("input", () => draw(q.value));
    document.body.appendChild(pop);
    const place = () => {
      const r = btn.getBoundingClientRect(); const below = innerHeight - r.bottom;
      const up = below < 260 && r.top > below;
      const maxH = Math.max(160, Math.min(340, (up ? r.top : below) - 14));
      Object.assign(pop.style, { left: Math.max(8, r.left) + "px", width: Math.min(r.width, innerWidth - 16) + "px", maxHeight: maxH + "px",
        top: up ? "" : (r.bottom + 6) + "px", bottom: up ? (innerHeight - r.top + 6) + "px" : "" });
    };
    place();
    btn.classList.add("open"); btn.setAttribute("aria-expanded", "true");
    openPop = { sel, btn, pop, place };
    const on = list.querySelector(".it.on"); if (on) on.scrollIntoView({ block: "nearest" });
    if (q) setTimeout(() => q.focus(), 20);
  }

  function enhance(sel) {
    if (sel._zvBtn || sel.multiple || sel.size > 1 || sel.closest(".zv-pop")) return;
    const btn = document.createElement("button"); btn.type = "button"; btn.className = "zv-sel";
    btn.setAttribute("aria-haspopup", "listbox"); btn.setAttribute("aria-expanded", "false");
    btn.innerHTML = '<span class="lbl"></span>' + CHEV;
    // הכפתור יורש את המידות והשוליים שה-select קיבל ב-style
    ["width", "maxWidth", "minWidth", "flex", "margin", "marginTop", "marginBottom", "marginInlineStart", "marginInlineEnd"].forEach(k => { if (sel.style[k]) btn.style[k] = sel.style[k]; });
    if (sel.id) btn.id = "zvsel_" + sel.id;
    sel.parentNode.insertBefore(btn, sel.nextSibling);
    sel.classList.add("zv-sel-native"); sel.tabIndex = -1;
    sel._zvBtn = btn;
    btn.addEventListener("click", () => openFor(sel));
    new MutationObserver(() => refresh(sel)).observe(sel, { childList: true, subtree: true, attributes: true, attributeFilter: ["disabled", "hidden", "style"] });
    refresh(sel);
  }

  // ‎sel.value = …‎ בקוד הקיים לא מפעיל אירוע — עוטפים את ה-setters כדי שהתווית תתעדכן
  [["value", HTMLSelectElement], ["selectedIndex", HTMLSelectElement], ["selected", HTMLOptionElement]].forEach(([prop, C]) => {
    const d = Object.getOwnPropertyDescriptor(C.prototype, prop); if (!d || !d.set) return;
    Object.defineProperty(C.prototype, prop, { configurable: true, enumerable: d.enumerable, get: d.get,
      set(v) { d.set.call(this, v); const s = this instanceof HTMLSelectElement ? this : this.parentElement && this.closest("select"); if (s && s._zvBtn) refresh(s); } });
  });

  function scan(root) { (root.querySelectorAll ? root.querySelectorAll("select") : []).forEach(enhance); if (root.tagName === "SELECT") enhance(root); }
  function start() {
    scan(document);
    new MutationObserver(ms => { for (const m of ms) m.addedNodes.forEach(n => { if (n.nodeType === 1) scan(n); }); })
      .observe(document.body, { childList: true, subtree: true });
    document.addEventListener("mousedown", e => { if (openPop && !openPop.pop.contains(e.target) && !openPop.btn.contains(e.target)) closePop(); }, true);
    document.addEventListener("touchstart", e => { if (openPop && !openPop.pop.contains(e.target) && !openPop.btn.contains(e.target)) closePop(); }, { capture: true, passive: true });
    document.addEventListener("keydown", e => { if (e.key === "Escape" && openPop) closePop(); });
    window.addEventListener("resize", () => openPop && openPop.place());
    window.addEventListener("scroll", e => { if (openPop && !openPop.pop.contains(e.target)) openPop.place(); }, true);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
