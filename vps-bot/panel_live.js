/* ZOVEX · ניהול שידורים חיים ערוץ-ערוץ (טאב "שידורים חיים").
   כל ערוץ כבוי כברירת מחדל ולא מוצג לציבור; מפעילים אחד-אחד אחרי בדיקה.
   live_enabled נשמר בתוכן בשרת (mutate) — משפיע מיד על האתר ועל האפליקציה. */
(function () {
  if (window.__zvLive) return; window.__zvLive = true;
  const ask = m => window.zvConfirm ? window.zvConfirm(m) : Promise.resolve(confirm(m));
  const st = document.createElement("style"); st.textContent = `
  .zvl-bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 10px}
  .zvl-bar .chip{border:1px solid rgba(60,60,67,.18)!important;background:rgba(255,255,255,.75)!important;color:#1d1d1f!important;border-radius:999px!important;padding:6px 12px!important;font:inherit;font-size:13px!important;font-weight:600;cursor:pointer;min-height:0!important;width:auto!important;box-shadow:none!important}
  .zvl-bar .chip.on{background:#1d1d1f!important;color:#fff!important;border-color:#1d1d1f!important}
  .zvl-sum{font-size:13px;color:#6e6e73;margin-inline-start:auto}
  .zvl-sw{position:relative;width:46px!important;height:28px!important;min-height:0!important;padding:0!important;flex:none;border-radius:999px!important;border:0!important;cursor:pointer;background:#d1d1d6!important;box-shadow:none!important;transition:background .18s}
  .zvl-sw::after{content:"";position:absolute;top:3px;right:3px;width:22px;height:22px;border-radius:50%;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.25);transition:transform .18s}
  .zvl-sw.on{background:#34c759!important}
  .zvl-sw.on::after{transform:translateX(-18px)}
  .zvl-sw:disabled{opacity:.5}
  .zvl-st{font-size:12px;font-weight:700;padding:3px 8px;border-radius:8px;white-space:nowrap}
  .zvl-st.ok{background:rgba(52,199,89,.14);color:#1f8a3d}
  .zvl-st.bad{background:rgba(255,59,48,.12);color:#c4291f}
  .zvl-st.wait{background:rgba(0,0,0,.06);color:#6e6e73}
  .zvl-off{opacity:.62}`;
  document.head.appendChild(st);

  let filter = "all";
  const probes = {};                         // id → {ok, detail}

  async function probe(id) {
    const m = movies.find(x => x.id === id); if (!m) return;
    probes[id] = { wait: true }; window.renderLive();
    try {
      const r = await fetch("/admin/live-probe", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password: PASS, url: m.video_url || "" }) });
      const d = await r.json().catch(() => ({}));
      probes[id] = r.ok ? d : { ok: false, detail: d.detail || ("שגיאה " + r.status) };
    } catch (e) { probes[id] = { ok: false, detail: "שגיאת רשת" }; }
    window.renderLive();
  }
  async function toggle(id) {
    const m = movies.find(x => x.id === id); if (!m) return;
    const on = m.live_enabled === true;
    if (await mutate({ upsert: [{ id, live_enabled: !on }] })) window.renderLive();
  }
  async function allOff() {
    const ids = movies.filter(isLive).filter(m => m.live_enabled === true).map(m => m.id);
    if (!ids.length) return;
    if (!(await ask(`לכבות את כל ${ids.length} הערוצים הפעילים? הם ייעלמו מהאתר ומהאפליקציה (שום דבר לא נמחק).`))) return;
    if (await mutate({ upsert: ids.map(id => ({ id, live_enabled: false })) })) window.renderLive();
  }
  async function del(id) {                   // [live_del] מחיקה לצמיתות
    const m = movies.find(x => x.id === id); if (!m) return;
    if (!(await ask(`למחוק לצמיתות את «${m.title || id}»? הוא ייעלם מהאתר ומהאפליקציה ואי אפשר להחזיר.`))) return;
    if (await mutate({ delete_ids: [id] })) {
      delete probes[id];
      try { if (typeof liveEditId !== "undefined" && liveEditId === id && window.liveReset) window.liveReset(); } catch (e) {}
      window.renderLive();
    }
  }
  async function probeAll() {
    const list = movies.filter(isLive);
    for (const m of list) { await probe(m.id); }
  }
  const isLive = m => m.is_live === true || m.category === "שידורים חיים";

  window.renderLive = function () {
    if (window.fillLiveGroups && $("l_group") && !$("l_group").options.length) window.fillLiveGroups("");
    const all = movies.filter(isLive);
    const nOn = all.filter(m => m.live_enabled === true).length;
    const q = (($("liveSearch") || {}).value || "").trim().toLowerCase();
    let live = q ? all.filter(ch => [ch.title, ch.custom_slug, ch.video_url].some(v => (v || "").toLowerCase().includes(q))) : all;
    if (filter === "on") live = live.filter(m => m.live_enabled === true);
    if (filter === "off") live = live.filter(m => m.live_enabled !== true);
    const cnt = $("liveCount"); if (cnt) cnt.textContent = `(${all.length})`;
    let bar = document.getElementById("zvlBar");
    if (!bar) {
      bar = document.createElement("div"); bar.id = "zvlBar"; bar.className = "zvl-bar";
      $("liveList").parentNode.insertBefore(bar, $("liveList"));
    }
    bar.innerHTML = `${[["all", "הכל"], ["on", "🟢 מופעלים"], ["off", "⚪ כבויים"]].map(([k, l]) => `<button class="chip${filter === k ? " on" : ""}" data-f="${k}">${l}</button>`).join("")}
      <button class="chip" data-a="probe">🔎 בדוק את כולם</button><button class="chip" data-a="off">כבה הכל</button>
      <span class="zvl-sum">מוצגים לציבור: <b>${nOn}</b> מתוך ${all.length}</span>`;
    bar.querySelectorAll("[data-f]").forEach(b => b.onclick = () => { filter = b.dataset.f; window.renderLive(); });
    bar.querySelector('[data-a="probe"]').onclick = probeAll;
    bar.querySelector('[data-a="off"]').onclick = allOff;
    $("liveList").innerHTML = live.map(ch => {
      const on = ch.live_enabled === true, p = probes[ch.id];
      const pst = !p ? "" : p.wait ? '<span class="zvl-st wait">בודק…</span>'
        : `<span class="zvl-st ${p.ok ? "ok" : "bad"}" title="${esc(p.detail || "")}">${p.ok ? "✓ עובד" : "✗ " + esc((p.detail || "לא עובד").slice(0, 26))}</span>`;
      return `<div class="item${on ? "" : " zvl-off"}">
        <img src="${ch.thumbnail_url || ''}" onerror="this.style.visibility='hidden'">
        <div class="meta"><div class="t">${esc(ch.title || "—")}${ch.live_group ? ` <span class="zvl-st wait">${esc(ch.live_group)}</span>` : ""}</div><div class="s" dir="ltr" style="text-align:right">${esc((ch.video_url || "").slice(0, 48))}…</div></div>
        ${pst}
        <button class="mini sec" data-probe="${ch.id}" title="בדוק אם השידור עונה">🔎</button>
        <button class="mini sec" onclick="editLive('${ch.id}')" title="עריכה">✏️</button>
        <button class="mini gray" data-del="${ch.id}" title="מחיקה לצמיתות">🗑</button>
        <button class="zvl-sw${on ? " on" : ""}" data-tog="${ch.id}" title="${on ? "מוצג לציבור — לחץ לכיבוי" : "כבוי — לחץ להפעלה"}" aria-label="${on ? "כבה" : "הפעל"}"></button>
      </div>`;
    }).join("") || (q ? `<div class="muted">לא נמצא ערוץ בשם "${esc(q)}".</div>` : '<div class="muted">אין שידורים.</div>');
    $("liveList").querySelectorAll("[data-tog]").forEach(b => b.onclick = async () => { b.disabled = true; await toggle(b.dataset.tog); });
    $("liveList").querySelectorAll("[data-probe]").forEach(b => b.onclick = () => probe(b.dataset.probe));
    $("liveList").querySelectorAll("[data-del]").forEach(b => b.onclick = () => del(b.dataset.del));
  };
})();
