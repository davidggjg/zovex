// הבורר באתר הבנוי, בדפדפן: node scripts/test-dubs-browser.mjs <dist> <קטלוג.json> [תיקיית תמונות]
import fs from "fs"; import http from "http"; import path from "path";
import { createRequire } from "module";
const { chromium } = createRequire(import.meta.url)("playwright");
const [, , DIST, CAT, OUT] = process.argv;
let failed = 0;
const check = (n, c, e = "") => { console.log(`  ${c ? "✅" : "❌"} ${n}${e ? "  " + e : ""}`); if (!c) failed++; };
const all = JSON.parse(fs.readFileSync(CAT, "utf8")), full = JSON.stringify(all), first = JSON.stringify(all.slice(0, 800));
const T = { ".js": "text/javascript", ".css": "text/css", ".html": "text/html; charset=utf-8", ".png": "image/png", ".json": "application/json" };
const srv = http.createServer((q, r) => {
  const u = new URL(q.url, "http://x"), pth = decodeURIComponent(u.pathname), J = s => { r.setHeader("content-type", "application/json"); r.end(s); };
  if (pth === "/content/lite") return J(u.searchParams.get("limit") ? first : full);
  if (pth === "/api/history") return J(JSON.stringify([{ media_id: "7081147b-1f17-4380-8d66-b8ddddbeaaaf", position: 900, duration: 5000 }]));
  if (pth === "/api/favorites") return J("[]");
  if (/^\/(content|api|feedback)/.test(pth)) return J("{}");
  let f = path.join(DIST, pth); if (!fs.existsSync(f) || fs.statSync(f).isDirectory()) f = path.join(DIST, "index.html");
  r.setHeader("content-type", T[path.extname(f)] || "application/octet-stream"); r.end(fs.readFileSync(f));
}).listen(0); await new Promise(r => srv.on("listening", r)); const O = `http://127.0.0.1:${srv.address().port}`;
const b = await chromium.launch(); const errs = [];
async function open(p, url) { await p.goto(O + url, { waitUntil: "domcontentloaded" }); }
async function page(user) {
  const c = await b.newContext({ viewport: { width: 412, height: 900 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
  await c.addInitScript(u => { if (window.top !== window) return; localStorage.setItem("zovex_skipped", "1"); if (u) localStorage.setItem("zovex_user", JSON.stringify({ id: "t", name: "t", email: "t@example.com" })); }, user);
  await c.route(u => u.hostname !== "127.0.0.1", r => r.abort());
  const p = await c.newPage(); p.setDefaultTimeout(15000); p.on("pageerror", e => errs.push(e.message)); return p;
}
const tab = (p, n) => p.locator(".zv-dub button", { hasText: n }), on = (p, n) => tab(p, n).getAttribute("aria-checked");
const eps = p => p.locator(".zv-page .zv-lift").count(), pathOf = p => decodeURIComponent(new URL(p.url()).pathname);
async function series() {
  const p = await page(); await open(p, "/HarryPottertv2026"); await p.waitForSelector(".zv-dub");
  check("סדרה: בורר, מתורגם נבחר", await on(p, "מתורגם") === "true" && await eps(p) === 2);
  if (OUT) await p.screenshot({ path: OUT + "/series.png" });
  await tab(p, "מדובב").click(); await p.waitForFunction(() => location.pathname === "/HarryPotterHebrew");
  check("סדרה: מעבר למדובב, הכתובת מתחלפת, בלי פתיח מחדש", await on(p, "מדובב") === "true" && await p.locator("h1").textContent() === "הארי פוטר");
  await p.locator(".zv-page .zv-lift").first().click(); await p.waitForFunction(() => /episode-1/.test(location.pathname));
  check("סדרה: מתנגן הפרק המדובב", pathOf(p) === "/HarryPotterHebrew/season-1-episode-1", pathOf(p));
  const q = await page(); await open(q, "/HarryPotterHebrew"); await q.waitForSelector(".zv-dub");
  check("קישור ישן למדובב נפתח על מדובב", await on(q, "מדובב") === "true");
}
async function movie() {
  const p = await page(true); await open(p, "/kung-fu-panda"); await p.waitForSelector(".zv-dub");
  check("סרט: בורר, מתורגם נבחר", await on(p, "מתורגם") === "true");
  await tab(p, "מדובב").click(); await p.waitForFunction(() => location.pathname === "/kungfupanda1dubbedinhebrew");
  check("סרט: הדף נשאר של המקור", await p.locator("h1").textContent() === "קונג פו פנדה" && await on(p, "מדובב") === "true");
  if (OUT) await p.screenshot({ path: OUT + "/movie.png" });
  await p.waitForTimeout(500); await p.getByText("לצפייה עכשיו").click();
  await p.waitForFunction(() => /להמשיך מאיפה/.test(document.body.innerText) || /watch/.test(location.pathname));
  check("סרט: 'המשך צפייה' שייך לגרסה המדובבת", (await p.locator("body").innerText()).includes("מדובב לעברית"));
  await p.getByText("התחל מההתחלה").click(); await p.waitForFunction(() => /watch/.test(location.pathname));
  check("סרט: מתנגן המדובב", pathOf(p) === "/kungfupanda1dubbedinhebrew/watch", pathOf(p));
}
async function plain() {
  const p = await page();
  for (const s of ["kung-fu-panda-2", "zootropolishebrewdubbed"]) { await open(p, "/" + s); await p.waitForSelector(".zv-page h1"); check(`בלי בורר: ${s}`, await p.locator(".zv-dub").count() === 0); }
}
async function search() {
  const p = await page(); await open(p, "/search"); const i = p.locator("input").first(); await i.waitFor({ timeout: 30000 });
  await p.waitForTimeout(1500);
  const names = async q => { await i.fill(q); await p.waitForTimeout(600); return (await p.locator("body").innerText()).split("\n").map(s => s.trim()); };
  let n = await names("הארי פוטר"); check("חיפוש: הסדרה פעם אחת", !n.includes("הארי פוטר מדובב לעברית") && n.includes("הארי פוטר"));
  n = await names("קונג פו פנדה 1 מדובב"); check("חיפוש 'מדובב' מוצא את הכרטיס המאוחד", n.includes("קונג פו פנדה"), n.filter(x => /קונג/.test(x)).join("|"));
}
for (const r of await Promise.allSettled([series(), movie(), plain(), search()])) if (r.status === "rejected") check("ריצה", false, String(r.reason).slice(0, 300));
check("אין שגיאות בדף", !errs.length, [...new Set(errs)].join(" | ").slice(0, 300));
await b.close(); srv.close();
console.log(failed ? `\n❌ ${failed} נכשלו` : "\n✅ הכל עבר"); process.exit(failed ? 1 : 0);
