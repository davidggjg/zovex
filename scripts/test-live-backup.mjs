// ─────────────────────────────────────────────────────────────────────────────
// שידור חי עם מקורות גיבוי + קישורי http שמוצגים רק באפליקציה.
//
//   • ערוץ שהמקור הראשי שלו מת עובר לבד לגיבוי ומתנגן
//   • קישור http:// מדולג באתר (הדף ב-https חוסם אותו)
//   • ערוץ שכל הקישורים שלו http לא מוצג באתר בכלל
//
// הדף מוגש מ-https://zv.test (ניתוב Playwright), כי הסינון תלוי ב-https.
//   node scripts/test-live-backup.mjs
// ─────────────────────────────────────────────────────────────────────────────
import { createRequire } from 'node:module';
const { chromium } = createRequire(import.meta.url)('playwright');
import { readFile, stat, mkdtemp, readdir } from 'node:fs/promises';
import { join, extname } from 'node:path';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';

const O = 'https://zv.test';
const HLS = await mkdtemp(join(tmpdir(), 'zv-hls-'));
execFileSync('ffmpeg', ['-y','-loglevel','error','-f','lavfi','-i','testsrc=size=480x270:rate=25',
  '-f','lavfi','-i','sine=f=440','-t','40','-c:v','libx264','-g','50','-pix_fmt','yuv420p','-c:a','aac',
  '-f','hls','-hls_time','2','-hls_list_size','0', join(HLS, 'index.m3u8')]);
const CATALOG = [
  { id: 'c1', title: 'ערוץ גיבוי', category: 'שידורים חיים', is_live: true, custom_slug: 'bk',
    thumbnail_url: '', video_url: `${O}/bad/index.m3u8`,
    backup_urls: ['http://insecure.test/x/index.m3u8', `${O}/good/index.m3u8`],
    created_date: '2026-01-02T00:00:00Z' },
  { id: 'c2', title: 'ערוץ HTTP בלבד', category: 'שידורים חיים', is_live: true, custom_slug: 'httponly',
    thumbnail_url: '', video_url: 'http://insecure.test/y/index.m3u8', backup_urls: [],
    created_date: '2026-01-01T00:00:00Z' },
  { id: 'm1', title: 'סרט רגיל', category: 'סרטים', thumbnail_url: '', video_url: `${O}/m.mp4`,
    created_date: '2026-01-03T00:00:00Z' },
];
const T = {'.html':'text/html','.js':'text/javascript','.css':'text/css','.json':'application/json',
           '.m3u8':'application/vnd.apple.mpegurl','.ts':'video/mp2t'};
let good = 0, bad = 0, insecure = 0;
const br = await chromium.launch();
const ctx = await br.newContext({ ignoreHTTPSErrors: true });
await ctx.route('**/*', async route => {
  const u = new URL(route.request().url());
  if (u.hostname === 'insecure.test') { insecure++; return route.abort(); }
  if (u.origin !== O) return route.abort();
  const p0 = decodeURIComponent(u.pathname);
  if (p0.startsWith('/bad/')) { bad++; return route.fulfill({ status: 404, body: 'x' }); }
  if (p0.startsWith('/good/')) {
    good++;
    const f = join(HLS, p0.slice(6));
    try { return route.fulfill({ status: 200, body: await readFile(f), headers: {'Content-Type': T[extname(f)] || 'application/octet-stream'} }); }
    catch { return route.fulfill({ status: 404, body: 'x' }); }
  }
  if (/^\/(content|feedback|api|movies\.json|reviews)/.test(p0)) {
    const data = p0.startsWith('/content/live') ? CATALOG.filter(c => c.is_live)
               : (p0.startsWith('/content') || p0 === '/movies.json') ? CATALOG : [];
    return route.fulfill({ status: 200, body: JSON.stringify(data), headers: {'Content-Type':'application/json; charset=utf-8'} });
  }
  let p = join('dist', p0);
  try { if ((await stat(p)).isDirectory()) p = join(p, 'index.html'); } catch { p = join('dist', 'index.html'); }
  try { return route.fulfill({ status: 200, body: await readFile(p), headers: {'Content-Type': T[extname(p)] || 'application/octet-stream'} }); }
  catch { return route.fulfill({ status: 404, body: 'x' }); }
});

let failed = 0;
const check = (n, c, e='') => { console.log(`  ${c?'✅':'❌'} ${n}${e?'  '+e:''}`); if (!c) failed++; };
const pg = await ctx.newPage();
const errs = []; pg.on('pageerror', e => errs.push(e.message));

// ── ערוץ http בלבד לא מוצג באתר ──
await pg.goto(`${O}/`, { waitUntil: 'domcontentloaded' });
await pg.getByText('דלג', { exact: false }).first().click({ timeout: 8000 }).catch(() => {});
await pg.waitForTimeout(3500);
const body = await pg.$eval('body', e => e.innerText);
check('ערוץ עם גיבוי https מוצג באתר', body.includes('ערוץ גיבוי'));
check('ערוץ שכולו http לא מוצג באתר', !body.includes('ערוץ HTTP בלבד'));

// ── מעבר אוטומטי לגיבוי ──
await pg.goto(`${O}/live/bk`, { waitUntil: 'domcontentloaded' });
await pg.getByText('דלג', { exact: false }).first().click({ timeout: 8000 }).catch(() => {});
await pg.waitForTimeout(2500);
await pg.getByRole('button', { name: /צפה בשידור/ }).first().click({ timeout: 8000 }).catch(() => {});
const cont = pg.getByText('המשך לצפייה', { exact: false });
if (await cont.count()) await cont.first().click().catch(() => {});
let note = '', t = 0;
for (let i = 0; i < 25 && t < 2; i++) {
  await pg.waitForTimeout(2000);
  const st = await pg.evaluate(() => ({
    note: document.querySelector('[data-cvp] [role=status]')?.textContent || '',
    t: document.querySelector('[data-cvp] video')?.currentTime || 0 }));
  if (st.note) note = st.note;
  t = st.t;
}
check('המקור הראשי נוסה', bad > 0, `בקשות: ${bad}`);
check('הקישור ה-http לא נוסה באתר', insecure === 0, `בקשות: ${insecure}`);
check('הוצגה הודעת מעבר לגיבוי', /מקור 2 מתוך 2/.test(note), note);
check('הגיבוי מתנגן בפועל', good > 0 && t > 1, `currentTime=${t.toFixed(2)} בקשות=${good}`);
check('אין שגיאות JS בדף', errs.length === 0, errs.slice(0, 2).join(' | '));

await br.close();
console.log(failed ? `\n❌ ${failed} נכשלו` : '\n✅ הכל עבר');
process.exit(failed ? 1 : 0);
