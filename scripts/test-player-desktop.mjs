// הנגן במחשב, בדפדפן אמיתי: רווח ולחיצה עוצרים (ולא מוציאים ממסך מלא),
// בעצירה הפקדים נשארים, והטלפון והטלוויזיה לא השתנו.
//   node scripts/test-player-desktop.mjs
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const { chromium, devices } = require('playwright');
const { createServer } = await import('vite');

let failed = 0;
const check = (name, cond, extra = '') => {
  console.log(`  ${cond ? '✅' : '❌'} ${name}${extra !== '' ? '  ' + extra : ''}`);
  if (!cond) failed++;
};
const vite = await createServer({ root: process.cwd(), base: '/', server: { port: 8897, strictPort: true }, logLevel: 'error' });
await vite.listen();
const browser = await chromium.launch();
const errors = [];

async function open(opts) {
  const ctx = await browser.newContext(opts);
  const p = await ctx.newPage();
  p.on('pageerror', e => errors.push(String(e).slice(0, 200)));
  await p.goto('http://127.0.0.1:8897/scripts/iostest/harness.html', { waitUntil: 'load' });
  await p.waitForSelector('[data-cvp] video', { timeout: 20000 });
  // הדגימה קצרה: חוזרים עליה כדי שהבדיקה לא תיתקל בסוף הסרט
  await p.evaluate(async () => {
    const v = document.querySelector('video'); v.loop = true; v.muted = true;
    await v.play().catch(() => {});
  });
  await p.waitForTimeout(500);
  return p;
}
const paused = p => p.evaluate(() => document.querySelector('video').paused);
const fs = p => p.evaluate(() => !!document.fullscreenElement);
const shown = p => p.evaluate(() => {
  const b = [...document.querySelectorAll('[data-cvp] button')].find(x => x.offsetWidth === 84);
  return getComputedStyle(b.parentElement).opacity > 0.9;
});
const FS = '[data-cvp] button >> nth=-1';

async function desktop() {
  const p = await open({ viewport: { width: 1366, height: 768 } });
  const surf = [300, 300];

  // התקלה שדווחה: מסך מלא בעכבר, ואז רווח
  await p.mouse.move(...surf); await p.click(FS); await p.waitForTimeout(400);
  check('כפתור מסך מלא נכנס', await fs(p));
  await p.keyboard.press('Space'); await p.waitForTimeout(300);
  check('רווח במסך מלא עוצר', await paused(p));
  check('ונשאר במסך מלא', await fs(p));
  await p.waitForTimeout(4300);
  check('בעצירה הכפתורים נשארים', await shown(p));
  await p.keyboard.press('Space'); await p.waitForTimeout(200);
  check('רווח ממשיך', !(await paused(p)));
  await p.waitForTimeout(4200);
  check('בניגון הכפתורים נעלמים', !(await shown(p)));
  check('והעכבר נעלם איתם', await p.evaluate(() => getComputedStyle(document.elementFromPoint(300, 300)).cursor) === 'none');
  await p.mouse.move(320, 320); await p.waitForTimeout(400);
  check('הזזת העכבר מחזירה אותם', await shown(p));

  await p.mouse.click(...surf); await p.waitForTimeout(200);
  check('לחיצה על הסרט עוצרת', await paused(p) && await fs(p));
  await p.mouse.click(...surf); await p.waitForTimeout(200);
  check('לחיצה נוספת ממשיכה', !(await paused(p)));
  await p.waitForTimeout(500);
  await p.mouse.dblclick(...surf); await p.waitForTimeout(500);
  check('לחיצה כפולה יוצאת ממסך מלא והסרט ממשיך', !(await fs(p)) && !(await paused(p)));

  // מקלדת בעברית: המקש הפיזי F מדווח "כ"
  const heb = (code, key) => p.evaluate(([code, key]) => {
    const e = new KeyboardEvent('keydown', { code, key, bubbles: true, cancelable: true });
    window.dispatchEvent(e); return e.defaultPrevented;
  }, [code, key]);
  await heb('KeyK', 'ל'); await p.waitForTimeout(150);
  check('מקש K במקלדת עברית עוצר', await paused(p));
  await p.keyboard.press('KeyF'); await p.waitForTimeout(750);   // יש הגנה של 600ms מלחיצה כפולה
  check('F נכנס למסך מלא', await fs(p));
  await p.keyboard.press('KeyF'); await p.waitForTimeout(700);
  check('F יוצא', !(await fs(p)));

  // כל הכפתורים בעכבר: אחריהם רווח תמיד שולט בסרט
  const spd = p.locator('[data-cvp] button[title="מהירות הפעלה"]');
  await spd.click(); check('תפריט מהירות נפתח', await p.getByText('1.5x', { exact: true }).isVisible());
  await p.mouse.click(...surf); await p.waitForTimeout(150);
  check('לחיצה בצד סוגרת את התפריט ולא נוגעת בסרט',
    !(await p.getByText('1.5x', { exact: true }).isVisible()) && await paused(p));
  await p.locator('[data-cvp] button[title^="ניגון"]').click(); await p.waitForTimeout(200);
  check('כפתור הניגון שבסרגל פועל פעם אחת', !(await paused(p)));
  await p.keyboard.press('Space'); await p.waitForTimeout(200);
  check('ורווח אחריו עוצר', await paused(p));

  // חיצים ופס
  const t = () => p.evaluate(() => document.querySelector('video').currentTime);
  const dur = await p.evaluate(() => document.querySelector('video').duration);
  await p.evaluate(() => { document.querySelector('video').currentTime = 0; }); await p.waitForTimeout(200);
  await p.keyboard.press('ArrowRight'); await p.waitForTimeout(400);
  const fwd = await t();
  check('חץ ימינה מדלג קדימה', fwd > Math.min(9, dur * 0.8), `${fwd.toFixed(1)} מתוך ${dur.toFixed(1)}`);
  await p.keyboard.press('ArrowLeft'); await p.waitForTimeout(400);
  check('חץ שמאלה חוזר', (await t()) < 1);
  const bar = await p.locator('[data-cvp] div[data-ctl]').first().boundingBox();
  await p.mouse.move(bar.x + bar.width * 0.2, bar.y + bar.height / 2); await p.mouse.down();
  await p.mouse.move(bar.x + bar.width * 0.4, 300); await p.mouse.move(bar.x + bar.width * 0.5, 300);
  await p.waitForTimeout(150);
  check('בזמן גרירה הסרט עוד לא קופץ', (await t()) < 1);
  await p.mouse.up(); await p.waitForTimeout(400);
  const mid = await t();
  check('שחרור מעל הסרט קופץ לנקודה ולא מפעיל', Math.abs(mid - dur / 2) < dur * 0.08 && await paused(p), mid.toFixed(1));

  // עוצמה
  await p.evaluate(() => { const v = document.querySelector('video'); v.muted = false; v.volume = 1; });
  await p.keyboard.press('ArrowDown'); await p.keyboard.press('ArrowDown');
  check('חץ למטה מנמיך', Math.abs(await p.evaluate(() => document.querySelector('video').volume) - 0.9) < 0.001);
  await p.keyboard.press('KeyM');
  check('M משתיק', await p.evaluate(() => document.querySelector('video').muted));
  await p.keyboard.press('KeyM');
  await p.locator('input[type=range]').fill('40'); await p.waitForTimeout(100);
  check('מחוון העוצמה', Math.abs(await p.evaluate(() => document.querySelector('video').volume) - 0.4) < 0.001);
  await p.locator('input[type=range]').click(); const was = await paused(p);
  await p.keyboard.press('Space'); await p.waitForTimeout(200);
  check('רווח אחרי המחוון שולט בסרט', (await paused(p)) !== was);

  // נגישות: מי שמנווט עם Tab מפעיל את הכפתור שעליו הוא עומד
  await p.evaluate(() => document.body.focus()); const b4 = await paused(p);
  await p.keyboard.press('Tab');
  await p.evaluate(() => { window.__share = 0; });
  await p.keyboard.press('Tab');
  const onBtn = await p.evaluate(() => document.activeElement.tagName === 'BUTTON');
  await p.keyboard.press('Space'); await p.waitForTimeout(150);
  check('Tab ואז רווח מפעיל את הכפתור ולא את הסרט', onBtn && (await paused(p)) === b4);
  if (process.env.SHOT) { if (!(await paused(p))) await p.keyboard.press('KeyK'); await p.mouse.move(700, 690); await p.waitForTimeout(400); await p.screenshot({ path: process.env.SHOT }); }
}

async function phone() {
  const p = await open({ ...devices['Pixel 7'] });
  check('טלפון: בלי מחוון עוצמה', await p.locator('input[type=range]').count() === 0);
  const was = await shown(p);
  await p.touchscreen.tap(60, 250); await p.waitForTimeout(450);
  check('טלפון: נגיעה מציגה/מסתירה ולא עוצרת', (await shown(p)) !== was && !(await paused(p)));
}
async function tv() {
  const p = await open({ viewport: { width: 1920, height: 1080 },
    userAgent: 'Mozilla/5.0 (Linux; Android 12; BRAVIA 4K) AppleWebKit/537.36 Chrome/110 Safari/537.36 Android TV' });
  check('טלוויזיה: בלי מחוון ובלי קיצורים', await p.locator('input[type=range]').count() === 0);
  await p.evaluate(() => document.body.focus()); await p.keyboard.press('KeyK'); await p.waitForTimeout(150);
  check('טלוויזיה: הסרט ממשיך', !(await paused(p)));
}
const r = await Promise.allSettled([desktop(), phone(), tv()]);
for (const x of r) if (x.status === 'rejected') check('הבדיקה הסתיימה', false, String(x.reason).slice(0, 400));
check('אין שגיאות JavaScript', errors.length === 0, errors.join(' | '));
await browser.close(); await vite.close();
console.log(failed ? `\n❌ ${failed} נכשלו` : '\n✅ הכל עבר');
process.exit(failed ? 1 : 0);
