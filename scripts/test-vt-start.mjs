// ─────────────────────────────────────────────────────────────────────────────
// סרט שמגיע כ-HLS מסוג EVENT (ההמרה בשרת, /vt) חייב להתחיל מההתחלה.
//
// הבאג (סופר מריו גלקסי): ה-playlist גדל תוך כדי ההמרה ואין בו ENDLIST,
// ולכן Shaka התייחס אליו כשידור חי והתחיל מהקצה — מאמצע הסרט, בלי
// אפשרות לחזור אחורה. כאן ה-playlist מכיל 40 שניות "מומרות" בלי ENDLIST.
//   node scripts/test-vt-start.mjs
// ─────────────────────────────────────────────────────────────────────────────
import { createRequire } from 'node:module';
const { chromium } = createRequire(import.meta.url)('playwright');
import { readFile, stat, mkdtemp } from 'node:fs/promises';
import { join, extname } from 'node:path';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';

const O = 'https://zv.test';
const HLS = await mkdtemp(join(tmpdir(), 'zv-vt-'));
execFileSync('ffmpeg', ['-y','-loglevel','error','-f','lavfi','-i','testsrc=size=480x270:rate=25',
  '-f','lavfi','-i','sine=f=440','-t','40','-c:v','libx264','-g','50','-pix_fmt','yuv420p','-c:a','aac',
  '-f','hls','-hls_time','4','-hls_list_size','0','-hls_playlist_type','event',
  '-hls_segment_type','fmp4','-hls_fmp4_init_filename','init.mp4', join(HLS, 'index.m3u8')]);
// כמו בשרת: ההמרה עדיין רצה, ולכן אין ENDLIST
const PL = (await readFile(join(HLS, 'index.m3u8'), 'utf8')).replace('#EXT-X-ENDLIST', '');
const CATALOG = [{ id: 'mario', title: 'סופר מריו', category: 'סרטים', custom_slug: 'mario', year: 2026,
  thumbnail_url: '', video_url: `${O}/vt/1/2/index.m3u8`, created_date: '2026-01-02T00:00:00Z' }];
const T = {'.html':'text/html','.js':'text/javascript','.css':'text/css','.json':'application/json',
           '.m3u8':'application/vnd.apple.mpegurl','.m4s':'video/iso.segment','.mp4':'video/mp4'};
const br = await chromium.launch();
const ctx = await br.newContext();
await ctx.route('**/*', async route => {
  const u = new URL(route.request().url());
  if (u.origin !== O) return route.abort();
  const p0 = decodeURIComponent(u.pathname);
  if (p0.startsWith('/vt/')) {
    const n = p0.split('/').pop();
    if (n === 'index.m3u8') return route.fulfill({ status: 200, body: PL, headers: {'Content-Type': T['.m3u8']} });
    try { return route.fulfill({ status: 200, body: await readFile(join(HLS, n)), headers: {'Content-Type': T[extname(n)] || 'application/octet-stream'} }); }
    catch { return route.fulfill({ status: 404, body: 'x' }); }
  }
  if (/^\/(content|feedback|api|movies\.json|reviews|vodinfo)/.test(p0)) {
    const data = p0.startsWith('/content/item') ? CATALOG[0] : p0.startsWith('/content/live') ? []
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
const errs = []; pg.on('pageerror', e => errs.push(e.message)); pg.on('console', m => { if (process.env.DEBUG) console.log('C:', m.type(), m.text().slice(0,160)); });
await pg.goto(`${O}/mario`, { waitUntil: 'domcontentloaded' });
await pg.getByText('דלג', { exact: false }).first().click({ timeout: 8000 }).catch(() => {});
await pg.waitForTimeout(2500);
await pg.getByRole('button', { name: /לצפייה עכשיו|צפה|הפעל/ }).first().click({ timeout: 8000 }).catch(() => {});
let st = { t: -1 };
for (let i = 0; i < 12; i++) {
  await pg.waitForTimeout(1000);
  st = await pg.evaluate(() => { const v = document.querySelector('[data-cvp] video');
    return { t: v ? v.currentTime : -1, has: !!v }; });
  if (st.t > 1) break;
}
check('הנגן נפתח ומתנגן', st.has && st.t > 0.5, `currentTime=${st.t.toFixed(2)}`);
check('התחיל מההתחלה ולא מהקצה (40ש׳)', st.t >= 0 && st.t < 15, `currentTime=${st.t.toFixed(2)}`);
const back = await pg.evaluate(async () => { const v = document.querySelector('[data-cvp] video');
  const t0 = Date.now(); while (v.currentTime < 6 && Date.now() - t0 < 15000) await new Promise(r => setTimeout(r, 300));
  const before = v.currentTime; v.currentTime = 1; await new Promise(r => setTimeout(r, 1200));
  return { src: (v.currentSrc||'').slice(0,40), shaka: !!window.shaka, vjs: !!window.videojs, before, after: v.currentTime, seek: Array.from({length:v.seekable.length},(_,i)=>[v.seekable.start(i),v.seekable.end(i)]), dur: v.duration }; });
check('אפשר לחזור אחורה', back.before > 5 && back.after < 3.5, `לפני: ${back.before.toFixed(2)} אחרי: ${back.after.toFixed(2)}`);
check('אין שגיאות JS בדף', errs.length === 0, errs.slice(0, 2).join(' | '));
await br.close();
console.log(failed ? `\n❌ ${failed} נכשלו` : '\n✅ הכל עבר');
process.exit(failed ? 1 : 0);
