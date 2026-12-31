// סדרות במועדפים, באתר הבנוי: node scripts/test-series-fav.mjs <dist> [תיקיית תמונות]
import fs from "fs"; import http from "http"; import path from "path";
import { createRequire } from "module";
const { chromium } = createRequire(import.meta.url)("playwright");
const [, , DIST, OUT] = process.argv;
let failed = 0;
const check = (n, c, e = "") => { console.log(`  ${c ? "✅" : "❌"} ${n}${e ? "  " + e : ""}`); if (!c) failed++; };
const cat = []; const mk = (i, x) => cat.push({ id: `id-${i}`, title: `סרט ${i}`, category: "אקשן", video_url: "https://x/a.mp4", thumbnail_url: `/p/${i}.svg`, ...x });
for (let i = 1; i <= 6; i++) mk(i, { custom_slug: "film" + i });
const ser = (from, name, n, slug) => { for (let i = 1; i <= n; i++) mk(from + i, { title: `${name} פרק ${i}`, series_name: name, season_number: 1 + (i > 2), episode_number: i, custom_slug: slug, category: "סדרות" }); };
ser(20, "מה אם...?", 4, "WhatIf"); ser(30, "הארי פוטר", 3, "HP"); ser(40, "הארי פוטר מדובב לעברית", 2, "HPheb"); ser(50, "נשמרה באפליקציה", 2, "App");
const T = { ".js": "text/javascript", ".css": "text/css", ".html": "text/html; charset=utf-8", ".svg": "image/svg+xml" };
const b = await chromium.launch(), errs = [];
async function site(favs, ctx, user = true) {
  const st = { favs: [...favs], calls: [], fail: false };
  const srv = http.createServer((q, r) => {
    const p = decodeURIComponent(new URL(q.url, "http://x").pathname), J = (s, c = 200) => { r.writeHead(c, { "content-type": "application/json" }); r.end(JSON.stringify(s)); };
    if (p === "/content/lite") return J(cat);
    if (p.startsWith("/api/favorites")) {
      if (q.method === "GET") return J(st.favs.map(media_id => ({ media_id })));
      if (st.fail) return J({}, 500);
      if (q.method === "DELETE") { const id = p.slice(15); st.calls.push("-" + id); st.favs = st.favs.filter(f => f !== id); return J({ ok: true }); }
      let t = ""; q.on("data", d => t += d); return q.on("end", () => { const o = JSON.parse(t); st.calls.push("+" + o.media_id); st.body = o; st.favs.unshift(o.media_id); J({ ok: true }); });
    }
    if (p === "/api/history") return J([]);
    if (/^\/(content|api|feedback|reviews|tmdb)/.test(p)) return J({});
    if (p.startsWith("/p/")) { r.writeHead(200, { "content-type": T[".svg"] }); return r.end(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2 3"><rect width="2" height="3" fill="hsl(${parseInt(p.slice(3)) * 37},45%,38%)"/></svg>`); }
    let f = path.join(DIST, p); if (!fs.existsSync(f) || fs.statSync(f).isDirectory()) f = path.join(DIST, "index.html");
    r.writeHead(200, { "content-type": T[path.extname(f)] || "application/octet-stream" }); r.end(fs.readFileSync(f));
  }).listen(0); await new Promise(r => srv.on("listening", r));
  const c = await b.newContext(ctx);
  await c.addInitScript(u => { localStorage.setItem("zovex_skipped", "1"); if (u) localStorage.setItem("zovex_user", JSON.stringify({ id: "u7", name: "דוגמה", email: "demo@example.com" })); }, user);
  await c.route(u => u.hostname !== "127.0.0.1", r => r.abort());
  const p = await c.newPage(); p.setDefaultTimeout(12000); p.on("pageerror", e => errs.push(e.message));
  st.go = async u => { await p.goto(`http://127.0.0.1:${srv.address().port}${u}`, { waitUntil: "domcontentloaded" }); await (u === "/" ? p.locator(".zv-card").first() : p.locator(".zv-page h1")).waitFor(); await p.waitForTimeout(400); };
  st.favTab = async () => { await st.go("/"); const n = p.locator("nav").getByText("מועדפים"); if (await n.count()) await n.first().click();
    else { await p.getByRole("button", { name: "פרופיל" }).filter({ visible: true }).first().click(); await p.locator(".zv-tile", { hasText: "המועדפים שלי" }).click(); }
    await p.waitForTimeout(500);
    return p.evaluate(() => { const h = [...document.querySelectorAll("h2.zv-row__title")].find(x => x.textContent === "המועדפים שלי"); return h ? [...h.parentElement.parentElement.parentElement.querySelectorAll(".zv-card__title")].map(x => x.textContent) : []; }); };
  st.heart = p.locator("button[aria-pressed]"); st.on = () => st.heart.getAttribute("aria-pressed");
  st.shot = n => OUT ? p.screenshot({ path: `${OUT}/${n}.png` }) : null; st.p = p; return st;
}
const phone = { viewport: { width: 412, height: 900 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true }, desk = { viewport: { width: 1366, height: 820 } };
async function flow(n, ctx) {
  const s = await site(["id-2"], ctx); await s.go("/WhatIf");
  check(`${n}: יש לב בדף הסדרה, ריק`, await s.on() === "false");
  const r = await s.heart.boundingBox(); check(`${n}: הלב בתוך המסך`, r.x >= 0 && r.x + r.width <= ctx.viewport.width && r.width >= 44);
  await s.heart.click(); await s.p.waitForTimeout(300); await s.shot(n + "-series");
  check(`${n}: נשמר`, await s.on() === "true" && s.calls.join() === "+series_מה אם...?" && s.body.title === "מה אם...?" && !!s.body.thumbnail_url, s.calls.join());
  let f = await s.favTab(); await s.shot(n + "-favs"); check(`${n}: במועדפים, סדרה אחת וסרט אחד`, f.sort().join() === "מה אם...?,סרט 2", f.join());
  await s.p.locator(".zv-card", { hasText: "מה אם" }).filter({ visible: true }).first().click(); await s.p.getByText("המשך לצפייה").click(); await s.heart.waitFor();
  check(`${n}: לחיצה על הכרטיס פותחת את הסדרה`, decodeURIComponent(s.p.url()).endsWith("/WhatIf"), decodeURIComponent(s.p.url()).slice(-20));
  await s.go("/WhatIf"); check(`${n}: הלב נשאר אחרי רענון`, await s.on() === "true");
  s.fail = true; await s.heart.click(); await s.p.waitForTimeout(400); check(`${n}: שרת שנכשל, הלב חוזר`, await s.on() === "true"); s.fail = false;
  await s.heart.click(); await s.p.waitForTimeout(300); f = await s.favTab(); check(`${n}: הוסר`, f.join() === "סרט 2" && s.favs.join() === "id-2", f.join());
}
async function dub() {
  const s = await site([], desk); await s.go("/HPheb"); await s.heart.click(); await s.p.waitForTimeout(300);
  check("מדובב: נשמר המקור, פעם אחת", s.calls.join() === "+series_הארי פוטר" && (await s.favTab()).join() === "הארי פוטר", s.calls.join());
  const t = await site(["series_הארי פוטר מדובב לעברית"], desk); check("מדובב שנשמר קודם: מופיע", (await t.favTab()).join() === "הארי פוטר");
  await t.go("/HP"); check("והלב מלא", await t.on() === "true"); await t.heart.click(); await t.p.waitForTimeout(300); check("ומוסר בלחיצה", t.favs.length === 0);
}
async function other() {
  const s = await site(["series_נשמרה באפליקציה", "series_לא קיימת", "id-31"], phone), f = await s.favTab();
  check("סדרה שסומנה באפליקציה מופיעה, ופרק ישן נשאר", f.length === 2 && f.includes("נשמרה באפליקציה"), f.join());
  const g = await site([], phone, false); await g.go("/WhatIf"); check("אורח: בלי לב, כמו בסרטים", await g.heart.count() === 0);
  await s.go("/film3"); const h = s.p.locator('button[title="הוסף למועדפים"]'); await h.click(); await s.p.waitForTimeout(300); check("סרט: הלב כמו קודם", s.calls.join() === "+id-3", s.calls.join());
}
for (const r of await Promise.allSettled([flow("phone", phone), flow("desktop", desk), dub(), other()])) if (r.status === "rejected") check("הרצה", false, String(r.reason).slice(0, 400));
check("אין שגיאות בדף", !errs.length, errs.slice(0, 2).join(" | "));
await b.close(); console.log(failed ? `\n${failed} נכשלו` : "\nהכול עבר"); process.exit(failed ? 1 : 0);
