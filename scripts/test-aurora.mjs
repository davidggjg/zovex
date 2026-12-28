// ─────────────────────────────────────────────────────────────────────────────
// רקע האורורה (v17), כמו AuroraBackdrop באפליקציה.
//
// מחליף את test-parallax: הרקע הישן (AmbientGlow, צורות זורמות עם
// פרלקסה) הוסר כשהאתר עבר לעיצוב של האפליקציה. שם הרקע הוא שלושה כתמי
// אור בראש המסך שנגללים עם הדף, ובטלוויזיה הוא כבוי.
//
//   node scripts/test-aurora.mjs
// ─────────────────────────────────────────────────────────────────────────────
import { createRequire } from 'node:module';
const { chromium, devices } = createRequire(import.meta.url)('playwright');
import { createServer } from 'node:http';
import { readFile, stat } from 'node:fs/promises';
import { join, extname } from 'node:path';

// קטלוג מדומה קטן: בלי פריטים דף הבית נשאר על "טוען...".
const CATALOG = Array.from({ length: 8 }, (_, i) => ({
  id: 'm' + i, title: 'סרט ' + i, category: i % 2 ? 'סרטים' : 'אימה', year: 2020 + i,
  thumbnail_url: '', video_url: 'https://x/' + i + '.mp4',
  created_date: `2026-01-0${i + 1}T00:00:00Z`,
}));
const T = {'.html':'text/html','.js':'text/javascript','.css':'text/css','.json':'application/json'};
const BASE = await readFile('dist/index.html', 'utf8')
  .then(h => (h.match(/src="(\/[^"]*?)assets\//) || [, '/'])[1]).catch(() => '/');
const strip = u => (BASE !== '/' && u.startsWith(BASE)) ? '/' + u.slice(BASE.length) : u;
const srv = createServer(async (req, res) => {
  const p0 = strip(decodeURIComponent(req.url.split('?')[0]));
  if (/^\/(content|feedback|api|movies\.json|reviews)/.test(p0)) {
    const body = Buffer.from(JSON.stringify(
      p0.startsWith('/content/live') ? [] :
      p0.startsWith('/content') || p0 === '/movies.json' ? CATALOG : []), 'utf8');
    res.writeHead(200, {'Content-Type':'application/json; charset=utf-8'});
    return res.end(body);
  }
  let p = join('dist', p0);
  try { if ((await stat(p)).isDirectory()) p = join(p, 'index.html'); } catch { p = join('dist', 'index.html'); }
  try { const b = await readFile(p); res.writeHead(200, {'Content-Type': T[extname(p)] || 'application/octet-stream'}); res.end(b); }
  catch { res.writeHead(404); res.end('x'); }
});
await new Promise(r => srv.listen(8853, r));
const br = await chromium.launch();
let failed = 0;
const check = (n,c,e='') => { console.log(`  ${c?'✅':'❌'} ${n}${e?'  '+e:''}`); if(!c) failed++; };

const open = async (opts) => {
  const ctx = await br.newContext(opts);
  const pg = await ctx.newPage();
  await pg.goto(`http://127.0.0.1:8853${BASE}`, { waitUntil: 'domcontentloaded' });
  await pg.getByText('דלג', { exact: false }).first().click({ timeout: 15000 }).catch(()=>{});
  await pg.waitForTimeout(3000);
  return { ctx, pg };
};
{
  const { ctx, pg } = await open({ ...devices['Pixel 7'] });
  const r = await pg.evaluate(async () => {
    const a = document.querySelector('.zv-aurora');
    if (!a) return { exists: false };
    const t0 = a.getBoundingClientRect().top;
    window.scrollTo(0, 400);
    await new Promise(r => setTimeout(r, 300));
    const t1 = a.getBoundingClientRect().top;
    return { exists: true, blobs: a.children.length, scrolls: t1 < t0 - 300,
             bg: getComputedStyle(document.body).backgroundColor };
  });
  check('טלפון: יש אורורה', r.exists === true);
  check('טלפון: שלושה כתמים ודעיכה', r.blobs === 4, String(r.blobs));
  check('טלפון: האורורה נגללת עם הדף (absolute, כמו באפליקציה)', r.scrolls === true);
  check('טלפון: רקע הגוף הוא bg של האפליקציה', r.bg === 'rgb(7, 7, 12)', r.bg);
  await ctx.close();
}
{
  const { ctx, pg } = await open({ viewport: { width: 1920, height: 1080 },
    userAgent: 'Mozilla/5.0 (SMART-TV; LINUX; Tizen 6.0) AppleWebKit/537.36 Chrome/76 Safari/537.36' });
  check('טלוויזיה: אין אורורה', await pg.evaluate(() => !document.querySelector('.zv-aurora')));
  await ctx.close();
}
await br.close(); srv.close();
console.log(failed ? `\n❌ ${failed} נכשלו` : '\n✅ הכל עבר');
process.exit(failed ? 1 : 0);
