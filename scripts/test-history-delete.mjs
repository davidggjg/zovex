// מחיקת היסטוריה באתר הבנוי: node scripts/test-history-delete.mjs <dist> [תיקיית תמונות]
import fs from "fs"; import http from "http"; import path from "path";
import { createRequire } from "module";
const { chromium } = createRequire(import.meta.url)("playwright");
const [, , DIST, OUT] = process.argv;
let failed = 0;
const check = (n, c, e = "") => { console.log(`  ${c ? "✅" : "❌"} ${n}${e ? "  " + e : ""}`); if (!c) failed++; };
const cat = []; const mk = (i, x) => cat.push({ id: `id-${i}`, title: `סרט ${i}`, category: "אקשן", video_url: "https://x/a.mp4", thumbnail_url: `/p/${i}.svg`, year: 2000 + i, ...x });
for (let i = 1; i <= 12; i++) mk(i); mk(20, { title: "פרק 3", series_name: "הסדרה", season_number: 1, episode_number: 3 });
const HIST = [["id-1", 900], ["id-20", 1500], ["id-2", 0], ["id-3", 700], ["id-4", 0], ["gone", 50]].map(([media_id, position]) => ({ media_id, title: "x", position, duration: 5000 }));
const T = { ".js": "text/javascript", ".css": "text/css", ".html": "text/html; charset=utf-8", ".svg": "image/svg+xml" };
async function open(opt) {
  let hist = structuredClone(HIST), calls = [], st = { fail: false };
  const srv = http.createServer((q, r) => {
    const p = decodeURIComponent(new URL(q.url, "http://x").pathname), J = (s, c = 200) => { r.writeHead(c, { "content-type": "application/json" }); r.end(JSON.stringify(s)); };
    if (p === "/content/lite") return J(cat);
    if (q.method === "DELETE") {
      calls.push(`${p} ${q.headers["x-user-id"]}`);
      if (st.fail) return J({}, 500);
      if (p === "/api/history") hist = []; else if (p.startsWith("/api/history/")) hist = hist.filter(h => h.media_id !== p.slice(13));
      return J({ ok: true });
    }
    if (p === "/api/history") return J(hist);
    if (p === "/api/favorites") return J([]);
    if (/^\/(content|api|feedback|reviews|tmdb)/.test(p)) return J({});
    if (p.startsWith("/p/")) { r.writeHead(200, { "content-type": T[".svg"] }); const n = +p.slice(3).replace(".svg", ""); return r.end(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2 3"><rect width="2" height="3" fill="hsl(${n * 37},45%,38%)"/></svg>`); }
    let f = path.join(DIST, p); if (!fs.existsSync(f) || fs.statSync(f).isDirectory()) f = path.join(DIST, "index.html");
    r.writeHead(200, { "content-type": T[path.extname(f)] || "application/octet-stream" }); r.end(fs.readFileSync(f));
  }).listen(0); await new Promise(r => srv.on("listening", r)); const O = `http://127.0.0.1:${srv.address().port}`;
  const c = await b.newContext(opt.ctx);
  await c.addInitScript(u => { localStorage.setItem("zovex_skipped", "1"); if (u) localStorage.setItem("zovex_user", JSON.stringify({ id: "u7", name: "דוגמה", email: "demo@example.com" })); }, opt.user !== false);
  await c.route(u => u.hostname !== "127.0.0.1", r => r.abort());
  const p = await c.newPage(); p.setDefaultTimeout(12000); p.on("pageerror", e => errs.push(e.message));
  await p.goto(O + "/", { waitUntil: "domcontentloaded" }); await p.locator(".zv-card").first().waitFor();
  return { p, calls, st, hist: () => hist, O };
}
const cards = (p, title) => p.evaluate(t => { const h = [...document.querySelectorAll("h2.zv-row__title")].find(x => x.textContent === t); return h ? h.parentElement.parentElement.parentElement.querySelectorAll(".zv-card").length : 0; }, title);
const goProfile = p => p.getByRole("button", { name: "פרופיל" }).filter({ visible: true }).first().click();
const dlg = p => p.getByRole("alertdialog");
const shot = (p, n) => OUT ? p.waitForTimeout(350).then(() => p.screenshot({ path: `${OUT}/${n}.png` })) : null;
const phone = { viewport: { width: 412, height: 900 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true }, desk = { viewport: { width: 1366, height: 820 } };
const b = await chromium.launch(), errs = [];

async function flow(name, ctx) {
  const { p, calls, st, hist } = await open({ ctx });
  check(`${name}: "המשך צפייה" בבית`, await cards(p, "המשך צפייה") === 3, String(await cards(p, "המשך צפייה")));
  await shot(p, name + "-home");
  const url0 = p.url();
  const rm = p.locator(".zv-cardx__rm");
  const hit = await rm.first().evaluate(e => { const r = e.getBoundingClientRect(); return e.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)) && r.width >= 44; });
  check(`${name}: ה-✕ לחיץ`, hit);
  await rm.first().click(); await dlg(p).waitFor(); await shot(p, name + "-ask1");
  await dlg(p).getByText("ביטול").click();
  check(`${name}: ביטול לא מוחק`, calls.length === 0 && await cards(p, "המשך צפייה") === 3 && p.url() === url0);
  await rm.first().click(); await p.keyboard.press("Enter");
  check(`${name}: Enter מיד אחרי הפתיחה לא מוחק`, calls.length === 0 && await dlg(p).count() === 0);
  await rm.first().click(); await dlg(p).getByRole("button", { name: "הסר" }).click(); await p.waitForTimeout(400);
  check(`${name}: פריט אחד נמחק, כולל המיקום שלו`, calls.join() === "/api/history/id-1 u7,/api/progress/id-1 u7" && await cards(p, "המשך צפייה") === 2, calls.join());
  st.fail = true; await rm.first().click(); await dlg(p).getByRole("button", { name: "הסר" }).click(); await p.getByText("המחיקה לא הצליחה").waitFor();
  check(`${name}: שרת שנכשל — הפריט חוזר`, await cards(p, "המשך צפייה") === 2); await dlg(p).getByText("הבנתי").click(); st.fail = false;
  await goProfile(p); 
  const clr = p.getByText("נקה היסטוריית צפייה"); await clr.waitFor(); await clr.scrollIntoViewIfNeeded(); await shot(p, name + "-profile");
  await p.locator(".zv-tile", { hasText: "היסטוריית צפייה" }).click(); await p.locator(".zv-row__clear").waitFor();
  check(`${name}: עמוד ההיסטוריה`, await cards(p, "היסטוריית צפייה") === 4, String(await cards(p, "היסטוריית צפייה"))); await shot(p, name + "-history");
  await p.locator(".zv-row__clear").click(); await shot(p, name + "-ask2"); await dlg(p).getByRole("button", { name: "נקה הכול" }).click();
  await p.getByText("עדיין לא צפית בשום דבר").waitFor(); await p.waitForTimeout(400);
  check(`${name}: נקה הכול`, calls.at(-1) === "/api/history u7" && hist().length === 0);
  await p.reload(); await p.locator(".zv-card").first().waitFor(); await p.waitForTimeout(600);
  check(`${name}: נשאר ריק אחרי רענון, והקטלוג שלם`, await cards(p, "המשך צפייה") === 0 && await p.locator(".zv-card").count() > 5);
}
async function guest() {
  const { p } = await open({ ctx: phone, user: false });
  check("אורח: אין כפתורי מחיקה", await p.locator(".zv-cardx__rm").count() === 0);
  await goProfile(p); await p.getByText("יציאה ממצב אורח").waitFor();
  check("אורח: אין ניקוי בפרופיל", await p.getByText("נקה היסטוריית צפייה").count() === 0);
}
async function tv() {
  const { p, calls } = await open({ ctx: { viewport: { width: 1280, height: 720 }, userAgent: "Mozilla/5.0 (SMART-TV; Linux; Tizen 6.0) AppleWebKit/537.36 Chrome/76 TV Safari/537.36" } });
  check("טלוויזיה: בלי ✕ בין הכרטיסים", await p.locator(".zv-cardx__rm").count() === 3 && !await p.locator(".zv-cardx__rm").first().isVisible());
}
const res = await Promise.allSettled([flow("phone", phone), flow("desktop", desk), guest(), tv()]);
for (const r of res) if (r.status === "rejected") check("הרצה", false, String(r.reason).slice(0, 400));
check("אין שגיאות בדף", errs.length === 0, errs.slice(0, 2).join(" | "));
await b.close(); console.log(failed ? `\n${failed} נכשלו` : "\nהכול עבר"); process.exit(failed ? 1 : 0);
