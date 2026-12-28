// בודק בדפדפן את בחירת הגרסה בפאנל: node scripts/test-panel-dub.mjs <admin.html מתוקן> [קטלוג.json] [תמונה.png]
import fs from "fs";
import { createRequire } from "module";
import { isDubName, dubKey, buildDubs } from "../src/components/home/dubs.js";
const { chromium } = createRequire(import.meta.url)("playwright");
const [, , file, cat, shot] = process.argv;
let failed = 0;
const check = (n, c, e = "") => { console.log(`  ${c ? "✅" : "❌"} ${n}${e ? "  " + e : ""}`); if (!c) failed++; };

let db = [
  { id: "s1", title: "הארי פוטר", series_name: "הארי פוטר", season_number: 1, episode_number: 1, custom_slug: "hp", category: "סדרות", thumbnail_url: "http://x/p.jpg", video_url: "http://x/1.mp4", tmdb_id: 224377 },
  { id: "s2", title: "הארי פוטר", series_name: "הארי פוטר", season_number: 1, episode_number: 2, custom_slug: "hp", category: "סדרות", video_url: "http://x/2.mp4" },
  { id: "k4", title: "מלך האריות", year: "2019", custom_slug: "lion-king", category: "סרטים", video_url: "http://x/3.mp4", tmdb_id: 420818 },
  { id: "d9", title: "שרק מדובב לעברית", year: "2001", custom_slug: "shrek-he", category: "סרטים", video_url: "http://x/9.mp4" },
];
const uploads = [1, 2].map(i => ({ channel_msg_id: i, media_kind: "tv", series_name: "הארי פוטר", title: "הארי פוטר", season_number: 1, episode_number: i, video_url: `http://x/u${i}.mp4` }));
const last = { mutate: null, save: null };

const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 420, height: 900 }, deviceScaleFactor: 2 });
p.setDefaultTimeout(5000);
const errs = []; p.on("pageerror", e => errs.push(e.message));
const dialogs = []; let accept = true; p.on("dialog", d => { dialogs.push(d.message()); accept ? d.accept() : d.dismiss(); });
await p.route("**/*", r => {
  const u = new URL(r.request().url()), J = o => r.fulfill({ contentType: "application/json", body: JSON.stringify(o) });
  if (u.pathname === "/admin") return r.fulfill({ contentType: "text/html; charset=utf-8", body: fs.readFileSync(file, "utf8") });
  if (u.pathname === "/content") return J(db);
  if (u.pathname === "/uploads/new") return J({ items: uploads });
  if (u.pathname === "/admin/tmdb") return J({ results: [{ title: "מלך האריות", year: "2019", type: "movie", tmdb_id: 420818, poster: "" }] });
  if (u.pathname === "/content/mutate") { last.mutate = r.request().postDataJSON();
    for (const x of last.mutate.upsert || []) { const o = db.find(m => m.id === x.id); o ? Object.assign(o, x) : db.push(x); } return J({ ok: true }); }
  if (u.pathname === "/content/save") { last.save = r.request().postDataJSON(); db = last.save.movies; return J({ ok: true, count: db.length }); }
  if (u.pathname.startsWith("/panel") || u.pathname.startsWith("/uploads")) return J({ ok: true, role: "owner", items: [], admins: [] });
  return r.abort();
});
await p.goto("http://localhost/admin");
await p.evaluate(async () => { PASS = "x"; document.getElementById("login").classList.add("hidden"); document.getElementById("app").classList.remove("hidden"); await loadContent(); openAdd(); });
const val = id => p.inputValue("#" + id), dub = () => p.click('#dubBox button[data-v="1"]'), sub = () => p.click('#dubBox button[data-v="0"]');
const hint = () => p.textContent("#dubHint"), dup = () => p.textContent("#dupHint").catch(() => ""), pressed = () => p.getAttribute('#dubBox button[data-v="1"]', "aria-pressed");

const yes = async f => { const run = p.evaluate(f); for (let i = 0; i < 60; i++) { const k = p.locator(".zv-dlg .row button").first(); if (await k.count()) { dialogs.push(await p.locator(".zv-dlg .msg").first().textContent()); await p.locator(accept ? ".zv-dlg .ok" : ".zv-dlg .cancel").first().click(); await p.waitForTimeout(250); } else if (await Promise.race([run.then(() => 1), p.waitForTimeout(40)]) === 1) break; } return run; };
const smart = await p.evaluate(() => !!window.__zvSmartUploads);
check("פתיחה: ברירת המחדל מתורגם", await pressed() === "false");
// סרט דרך TMDB: בחירה → מדובב
await p.fill("#tmdbq", "מלך"); await p.evaluate(() => doTmdb()); await p.evaluate(() => pickTmdb(0));
await p.waitForTimeout(50);
check("בלי בחירה: השם לא משתנה", await val("f_title") === "מלך האריות");
await dub(); await p.waitForTimeout(50);
check("מדובב: השם מתעדכן", await val("f_title") === "מלך האריות מדובב לעברית", await val("f_title"));
check("מדובב: רואים למה יתחבר", (await hint()).includes("יתחבר ל«מלך האריות»"), await hint());
check("אין אזהרת כפילות על הזוג", !(await dup()).includes("כבר קיים"));
if (shot) { await p.waitForTimeout(100); await p.screenshot({ path: shot }); }
await p.evaluate(() => document.querySelectorAll("details").forEach(d => { d.open = true; }));
await p.fill("#f_year", "1994");
check("שנה אחרת ובלי TMDB זהה: מוסבר למה לא יתחבר", await p.evaluate(() => { const k = window.buildEntry; window.buildEntry = () => ({ year: 1994 }); dubShow(); window.buildEntry = k; return document.getElementById("dubHint").textContent; }).then(t => t.includes("השנה שונה")));
await sub(); check("חזרה למתורגם מנקה את השם", await val("f_title") === "מלך האריות"); await dub(); await p.fill("#f_year", "2019");
await p.fill("#f_video", "http://x/new.mp4"); await p.evaluate(() => setCategory("סרטים"));
await yes(() => saveItem()); await p.waitForTimeout(50);
let it = last.mutate.upsert[0];
check("נשמר בשם מדובב, בלי שאלת כפילות", it.title === "מלך האריות מדובב לעברית" && !dialogs.length, JSON.stringify(dialogs));
check("הטופס חוזר למתורגם אחרי שמירה", await pressed() === "false");
check("האתר מחבר את מה שנשמר", buildDubs(db).pairOf.get("m:k4")?.dub.id === it.id);

// קודם מדובב, אחר כך מקלידים שם
await dub(); await p.fill("#f_title", "סרט חדש"); await p.fill("#f_video", "http://x/n2.mp4");
check("בלי מקור: הסבר", (await hint()).includes("אין עדיין"));
await yes(() => saveItem()); await p.waitForTimeout(50);
check("הסימון נוסף גם כשהשם הוקלד אחרי הבחירה", last.mutate.upsert[0].title === "סרט חדש מדובב לעברית");

// פרק שכבר קיים כרגיל → כפתור אחד הופך לדיבוב
await p.evaluate(() => openAdd()); await p.selectOption("#f_kind", "series", { force: true }); await p.selectOption("#f_existing", "הארי פוטר", { force: true });
await p.fill("#f_episode", "1"); await p.fill("#f_title", "הארי פוטר"); await p.fill("#f_video", "http://x/dd.mp4");
if (await p.locator("#dupHint").count()) {
  check("פרק קיים: אזהרה עם כפתור 'זה הדיבוב שלו'", (await dup()).includes("אותו פרק") && await p.locator("#dubFromDup").count() === 1);
  if (shot) await p.screenshot({ path: shot.replace(".png", "-dup.png"), fullPage: true });
  await p.click("#dubFromDup"); await p.waitForTimeout(50);
  check("אחרי הלחיצה: אין אזהרה, הפרק נשאר 1", !(await dup()).includes("כבר קיים") && await val("f_episode") === "1" && await val("f_series") === "הארי פוטר מדובב לעברית", await dup());
}
await p.evaluate(() => openAdd());
// בחירה מהרשימה כשמדובב כבר מסומן ואין עדיין סדרה מדובבת, בלחיצות אמיתיות
if (await p.locator("#zvsel_f_existing").count()) {
  const choose = async (id, t) => { await p.click("#zvsel_" + id); await p.locator(".zv-pop .it", { hasText: t }).first().click(); await p.waitForTimeout(80); };
  await p.click("#tab-add"); await p.evaluate(() => openAdd()); await choose("f_kind", "פרק בסדרה"); await dub();
  if (await p.locator("#f_existing_q").count()) await p.fill("#f_existing_q", "פוטר");
  await choose("f_existing", "הארי פוטר");
  check("הבחירה נשארת על הסדרה ולא קופצת ל'סדרה חדשה'", (await p.textContent("#zvsel_f_existing")).trim() === "הארי פוטר" && await val("f_series") === "הארי פוטר מדובב לעברית" && await val("f_episode") === "1", await p.textContent("#zvsel_f_existing"));
  if (shot) await p.screenshot({ path: shot.replace(".png", "-pick.png") });
  await sub(); check("חזרה לרגיל: הסדרה עדיין נבחרת", await val("f_existing") === "הארי פוטר" && await val("f_series") === "הארי פוטר" && await val("f_slug") === "hp");
  await p.evaluate(() => openAdd());
}
// סדרה קיימת → מדובב
await p.selectOption("#f_kind", "series", { force: true }); await p.selectOption("#f_existing", "הארי פוטר", { force: true });
check("סדרה: פרק הבא של המקור", await val("f_episode") === "3");
await dub();
check("סדרה: שם, כותרת, כתובת ופרק של הגרסה המדובבת",
  [await val("f_series"), await val("f_title"), await val("f_slug"), await val("f_episode")].join("|") === "הארי פוטר מדובב לעברית||hp-hebrew-dubbed|1",
  [await val("f_series"), await val("f_title"), await val("f_slug"), await val("f_episode")].join("|"));
await p.fill("#f_title", "הארי פוטר"); await p.fill("#f_video", "http://x/d1.mp4");
await yes(() => saveItem()); await p.waitForTimeout(50);
check("סדרה: פרקי המקור לא השתנו", db.filter(m => m.series_name === "הארי פוטר").length === 2 && db.find(m => m.id === "s1").custom_slug === "hp" && last.mutate.upsert.length === 1);
await p.selectOption("#f_kind", "series", { force: true }); await dub(); await p.selectOption("#f_existing", "הארי פוטר", { force: true });
check("סדרה שנייה: נכנס לסדרה המדובבת שכבר קיימת", await val("f_series") === "הארי פוטר מדובב לעברית" && await val("f_existing") === "הארי פוטר מדובב לעברית" && await val("f_episode") === "2" && await val("f_slug") === "hp-hebrew-dubbed", await val("f_episode"));

// עריכה
await p.evaluate(() => startEdit("d9"));
check("עריכת מדובב: הבחירה מסומנת, הכתובת לא זזה", await pressed() === "true" && await val("f_slug") === "shrek-he");
await p.evaluate(() => startEdit("k4"));
check("עריכת מקור: מתורגם מסומן ושום שדה לא השתנה", await pressed() === "false" && await val("f_title") === "מלך האריות" && await val("f_slug") === "lion-king");

// אחרי עריכה של מדובב, ההוספה הבאה מתחילה נקייה
await p.evaluate(() => startEdit("d9")); await yes(() => saveItem()); await p.waitForTimeout(1300); await p.evaluate(() => showTab("add"));
check("אחרי עריכת מדובב: ההוספה ריקה ועל מתורגם", await pressed() === "false" && await val("f_title") === "" && await val("f_video") === "");
await p.evaluate(() => { startEdit("d9"); showTab("manage"); }); await p.click("#tab-add");
check("לשונית הוספה פותחת הוספה חדשה", await pressed() === "false" && await p.evaluate(() => editingId === null) && await val("f_title") === "");

// העלאות: סדרה שלמה
const group = () => p.evaluate(async () => { showTab("uploads"); await loadUploads(); });
await group();
check("כפתור הוסף כמדובב מופיע פעם אחת", await p.locator(".dubUp").count() === 1);
if (smart) {
  const card = () => p.locator('.zvov [data-k="ex"] .zvcard:visible .n').allTextContents();
  await p.evaluate(() => addSeriesUploads(0)); await p.waitForSelector(".zvov");
  const on = () => p.getAttribute('.dubDlg button[data-v="1"]', "aria-pressed");
  check("חלון העלאות: ברירת מחדל רגיל, מוצגת רק הסדרה הרגילה", await on() === "false" && (await card()).join() === "הארי פוטר", (await card()).join());
  await p.click("#zvCancel");
  await p.evaluate(() => addSeriesDub(0)); await p.waitForSelector(".zvov");
  check("הוסף כמדובב: נפתח על מדובב, הסדרה פעם אחת", await on() === "true" && (await card()).length === 1, (await card()).join());
  if (shot) await p.screenshot({ path: shot.replace(".png", "-dlg.png") });
  await p.locator('.zvov [data-k="ex"] .zvcard:visible').first().click(); await p.waitForFunction(() => !document.querySelector(".zvov"));
} else {
  accept = false; await yes(() => addSeriesDub(0)); check("ביטול לא מוסיף כלום", !db.some(m => /u\d\.mp4/.test(m.video_url)));
  accept = true; await yes(() => addSeriesDub(0));
}
await p.waitForTimeout(100);
const added = db.filter(m => /u\d\.mp4/.test(m.video_url));
check("כל הפרקים נכנסו לסדרה המדובבת", added.length === 2 && added.every(m => m.series_name === "הארי פוטר מדובב לעברית" && m.custom_slug === "hp-hebrew-dubbed"), JSON.stringify(added.map(m => [m.series_name, m.custom_slug])));
if (smart) {
  if (await p.locator(".zv-dlg .ok").count()) await p.locator(".zv-dlg .ok").first().click();
  await p.waitForTimeout(250); await group(); await p.evaluate(() => addSeriesDub(0)); await p.waitForSelector(".zvov"); await p.waitForTimeout(100);
  await p.fill("#zvName", "סדרה אחרת"); await p.click("#zvNew"); await p.waitForFunction(() => !document.querySelector(".zvov"));
  check("סדרה חדשה מהחלון כמדובב מקבלת את הסימון", db.filter(m => m.series_name === "סדרה אחרת מדובב לעברית").length === 2);
}

// ניהול: סדרה עם דיבוב היא כרטיס אחד
await p.evaluate(async () => { document.querySelectorAll(".zv-dlg-bg").forEach(x => x.remove()); await loadContent(); showTab("manage"); document.getElementById("mq").value = "הארי"; renderManage(); });
const top = p.locator("#manageList > .ser");
check("ניהול: הארי פוטר מופיע פעם אחת, עם מספר הפרקים בכל גרסה", await top.count() === 1 && /מתורגם 2 · מדובב \d+/.test(await top.first().textContent()), await top.first().locator(".pill").first().textContent());
await top.first().locator(".head").first().click();
check("ניהול: בפנים יש את המדובב, סגור", await top.locator(".ser").isVisible() && await top.locator(".ser .item").first().isHidden());
await top.locator(".ser .head .t").click();
check("ניהול: פרקי הדיבוב נפתחים", await top.locator(".ser .item").first().isVisible());
if (shot) await p.screenshot({ path: shot.replace(".png", "-manage.png") });
await top.locator(".ser .item button").first().click();
check("ניהול: עריכת פרק מדובב", await val("f_series") === "הארי פוטר מדובב לעברית" && await pressed() === "true");
await p.evaluate(() => { openAdd(); showTab("manage"); document.getElementById("mq").value = "מדובב"; renderManage(); });
check("ניהול: מדובב שהמקור שלו לא בחיפוש נשאר כרטיס רגיל", (await p.locator("#manageList > .ser .head .t").allTextContents()).includes("הארי פוטר מדובב לעברית"));

// הכלל בפאנל = הכלל באתר
const names = [...new Set((cat ? JSON.parse(fs.readFileSync(cat, "utf8")) : db).map(m => m.series_name || m.title || ""))]
  .concat(["שרק (מדובב)", "שרק - מדובב", "שרק בדיבוב עברי", "שרק (לא מדובב)", "שרק מתורגם 1", "המדובבים"]);
const panel = await p.evaluate(ns => ns.map(n => [dubIs(n), dubKey(n)]), names);
const diff = names.filter((n, i) => panel[i][0] !== isDubName(n) || panel[i][1] !== dubKey(n));
check(`הפאנל והאתר מזהים אותו דבר (${names.length} שמות)`, !diff.length, diff.slice(0, 3).join(" | "));
check("אין שגיאות בדף", !errs.length, errs.join(" | "));
await b.close();
console.log(failed ? `\n❌ ${failed} נכשלו` : "\n✅ הכל עבר"); process.exit(failed ? 1 : 0);
