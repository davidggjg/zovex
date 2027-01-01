// שם באנגלית לסדרות בפאנל: node scripts/test-panel-series-en.mjs <admin.html אחרי fix_panel_en_slug.py> [תיקיית תמונות]
import fs from "fs"; import http from "http"; import { createRequire } from "module";
const { chromium } = createRequire(import.meta.url)("playwright");
const [, , HTML, OUT] = process.argv; let bad = 0;
const is = (n, a, b) => { const k = JSON.stringify(a) === JSON.stringify(b); console.log(`  ${k ? "✅" : "❌"} ${n}  ${JSON.stringify(a)}${k ? "" : "  ציפיתי: " + JSON.stringify(b)}`); if (!k) bad++; };
const tv = (tmdb_id, title, en_title, year, type = "tv") => ({ tmdb_id, type, title, en_title, original: en_title, year: String(year), poster: "", backdrop: "https://image.tmdb.org/t/p/w780/b.jpg" });
const TM = { "אמילי בפריז": [tv(82596, "אמילי בפריז", "Emily in Paris", 2020), tv(9, "אמילי בפריז: הסרט", "Emily Movie", 2026, "movie")],
  "הארי פוטר": [tv(224377, "הארי פוטר", "Harry Potter", 2026), tv(5, "הארי פוטר", "Harry Potter Old", 2001), tv(6, "הארי פוטר והקוסמים", "Wizards of Baking", 2024)],
  "הכלה": [tv(7, "הכלה", "Yalı Gelini", 2022)], "קוריאני": [tv(8, "קוריאני", "가능한", 2026)], "המחתרת": [tv(1, "המחתרת", "Underground", 1995, "movie")], "דומה": [tv(3, "דומה מאוד", "Look Alike", 2020)] };
const HE = Object.fromEntries([..."אבגדהוזחטיכךלמםנןסעפףצץקרשת"].map((c, i) => [c, ["", "b", "g", "d", "h", "v", "z", "ch", "t", "y", "k", "k", "l", "m", "m", "n", "n", "s", "", "p", "p", "tz", "tz", "k", "r", "sh", "t"][i]]));
const translit = s => [...s].map(c => HE[c] ?? c).join("").replace(/[^a-zA-Z0-9]+/g, "-").replace(/^-|-$/g, "").toLowerCase();
const ep = (id, n, e, x = {}) => ({ id, title: n, series_name: n, season_number: 1, episode_number: e, category: "סדרות", video_url: "https://x/v.mp4", ...x });
const up = (c, n, e, x = {}) => ({ id: "up" + c, channel_msg_id: c, media_kind: "tv", title: n, series_name: n, season_number: 1, episode_number: e, video_url: "https://x/" + c + ".mp4", custom_slug: translit(n), ...x });
let db, ups, mut;
const SEED = { id: "seed", title: "סרט", category: "סרטים", video_url: "https://x/s.mp4" };      // קטלוג ריק = לא נטען, והפאנל לא נוגע
const reset = (d = [], u = []) => { db = [SEED, ...d]; ups = u; mut = []; };
const srv = http.createServer((q, r) => { const u = new URL(q.url, "http://x"); let b = ""; q.on("data", d => b += d).on("end", () => {
  const j = o => { r.setHeader("content-type", "application/json"); r.setHeader("X-Content-Version", "1"); r.end(JSON.stringify(o)); }; const o = b && b[0] === "{" ? JSON.parse(b) : {};
  if (u.pathname === "/admin") { r.setHeader("content-type", "text/html; charset=utf-8"); return r.end(fs.readFileSync(HTML)); }
  if (u.pathname === "/content") return j(db);
  if (u.pathname === "/admin/tmdb") return j({ results: TM[u.searchParams.get("q")] || [] });
  if (u.pathname === "/content/save") { db = o.movies; return j({ ok: true, version: 1 }); }
  if (u.pathname === "/content/mutate") { mut.push(o.upsert); for (const x of o.upsert) { const i = db.findIndex(m => String(m.id) === String(x.id)); if (i < 0) db.unshift(x); else db[i] = { ...db[i], ...x }; } return j({ ok: true }); }
  if (u.pathname === "/uploads/new") return j({ items: ups });
  if (u.pathname === "/uploads/clear") { ups = ups.filter(x => !o.channel_msg_ids.includes(x.channel_msg_id)); return j({ ok: true }); }
  if (u.pathname === "/uploads/merge") { const n = o.series_name; for (const x of ups) db.push({ ...x, series_name: n, title: n, custom_slug: translit(n), category: o.category }); const k = ups.length; ups = []; return j({ ok: true, merged: k, series: n }); }
  if (u.pathname === "/panel/role") return j({ role: "admin" }); j({}); }); }).listen(0);
await new Promise(r => srv.on("listening", r));
const b = await chromium.launch(), errs = [], says = [];
async function page(w = 420) { const p = await b.newPage({ viewport: { width: w, height: 820 } }); p.setDefaultTimeout(6000); p.on("pageerror", e => errs.push(e.message)); p.on("dialog", d => { if (d.type() === "alert") says.push(d.message()); d.accept(); });
  await p.goto(`http://127.0.0.1:${srv.address().port}/admin`); await p.evaluate(async () => { PASS = "x"; await loadContent(); await loadUploads(); }); return p; }
const S1 = () => db.find(m => m.series_name);
const slugs = n => [...new Set(db.filter(m => m.series_name === n).map(m => m.custom_slug))];
const form = (p, o) => p.evaluate(async o => { openAdd(); const s = (i, v) => { document.getElementById(i).value = v; }; s("f_kind", o.kind || "series"); toggleSeries(); if (o.pick) { s("tmdbq", o.pick); await doTmdb(); pickTmdb(0); }
  s("f_title", o.title || o.series); if (o.series) s("f_series", o.series); if (o.year) s("f_year", o.year); if (o.slug) s("f_slug", o.slug); s("f_season", 1); s("f_episode", o.ep || 9); s("f_video", "https://x/n" + Math.random() + ".mp4"); await saveItem(); }, o);
const dlg = p => p.locator("#enPick"); let p;
// כפתורי ההעלאות
const E = "אמילי בפריז";
for (const [n, fn] of [["אחד הכל", `document.getElementById("mrg_name").value="${E}"; await mergeUploads()`], ["הוסף סדרה שלמה", "await addSeriesUploads(0)"], ["הוסף הכל", "await addAllUploads()"],
  ["איחוד נבחרים", `document.getElementById("mrg_name").value="${E}"; toggleSelUpload(0,true); toggleSelUpload(1,true); await mergeUploads()`]]) {
  reset([], [up(1, E, 1, { year: 2025 }), up(2, E, 2)]); p = await page(); await p.evaluate(`(async()=>{${fn}})()`);
  is(n + ": סדרה חדשה", [slugs(E), db.length, S1().tmdb_id, S1().en_title, mut.length], [["emily-in-paris"], 3, 82596, "Emily in Paris", 1]); await p.close(); }
reset([ep("a", "דקסטר", 1, { custom_slug: "Dexter" })], [up(3, "דקסטר", 2)]); p = await page(); await p.evaluate(`(async()=>{document.getElementById("mrg_name").value="דקסטר"; await mergeUploads()})()`);
is("סדרה קיימת: נשארת הכתובת שלה, גם לפרק החדש", slugs("דקסטר"), ["Dexter"]); await p.close();
reset([ep("a", E, 1, { custom_slug: "myly-bpryz" })], [up(3, E, 2)]); p = await page(); await p.evaluate("addSeriesUploads(0)"); is("קיימת עם כתובת ישנה: הקישור לא נשבר", slugs(E), ["myly-bpryz"]); await p.close();
// כמה אפשרויות: חלון
reset([], [up(4, "הארי פוטר", 1)]); p = await page(); let w = p.evaluate("addSeriesUploads(0)"); await dlg(p).waitFor(); if (OUT) await p.screenshot({ path: OUT + "/pick-phone.png" });
is("כמה סדרות באותו שם: שואל", await dlg(p).locator(".opt b").allTextContents(), ["Harry Potter", "Harry Potter Old", "Wizards of Baking"]); await dlg(p).locator(".opt").nth(0).click(); await w; is("הבחירה נשמרת", [slugs("הארי פוטר"), S1().tmdb_id], [["harry-potter"], 224377]); await p.close();
reset([], [up(4, "הארי פוטר", 1)]); p = await page(1200); w = p.evaluate("addSeriesUploads(0)"); await dlg(p).waitFor(); if (OUT) await p.screenshot({ path: OUT + "/pick-desk.png" }); await p.keyboard.press("Escape"); await w;
is("דילוג: הפרק נוסף ושום דבר לא נחסם", [db.length, mut.length, await dlg(p).count()], [2, 0, 0]); await p.close();
// הטופס
reset([ep("x", "אחר", 1, { custom_slug: "underground" })]); p = await page();
await form(p, { series: E, year: 2025 }); is("טופס: שנה של עונה ולא של הסדרה", slugs(E), ["emily-in-paris"]);
await form(p, { series: E + " מדובב לעברית" }); is("טופס: מדובבת", slugs(E + " מדובב לעברית"), ["emily-in-paris-dubbed"]);
await form(p, { series: "הכלה", pick: "הכלה" }); is("טופס: שם טורקי", slugs("הכלה"), ["yali-gelini"]);
w = form(p, { series: "הארי פוטר", year: 2026 }); await w; is("טופס: השנה מכריעה בין שתיים, בלי לשאול", slugs("הארי פוטר"), ["harry-potter"]);
w = form(p, { series: "דומה" }); await dlg(p).waitFor(); await dlg(p).locator("input").fill("My Show"); await dlg(p).locator(".sv").click(); await w; is("טופס: שם שכתבת ידנית", slugs("דומה"), ["my-show"]);
w = form(p, { series: "קוריאני", pick: "קוריאני" }); await dlg(p).waitFor(); await dlg(p).locator(".no").click(); await w; is("טופס: אין שם באנגלית, דילוג", slugs("קוריאני"), [null]);
await form(p, { series: "קוריאני", ep: 2 }); is("ולא שואל שוב בפרק הבא", db.filter(m => m.series_name === "קוריאני").length, 2);
await form(p, { series: "לא קיים" }); is("טופס: לא נמצא, נשמר כרגיל", slugs("לא קיים"), [null]);
await form(p, { series: "שלי", slug: "My-Own" }); is("טופס: כתובת ידנית נשמרת", slugs("שלי"), ["My-Own"]);
await form(p, { kind: "movie", title: "המחתרת", year: 1995 }); is("סרט: כמו קודם", db.find(m => m.title === "המחתרת").custom_slug, "underground-1995");
is("אין שגיאות", errs, []); await b.close(); srv.close(); console.log(bad ? `\n${bad} נכשלו` : "\nהכול עבר"); process.exit(bad ? 1 : 0);
