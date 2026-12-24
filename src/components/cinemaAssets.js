// הקבצים של קיר הקולנוע באתר, ותמונות היום מהקטלוג. ראה cinema.js.
import { pickDaily, wallDay } from "./cinema";

const B = import.meta.env.BASE_URL;
export const WALL_ART = Array.from({ length: 12 }, (_, i) => `${B}cinema/w${i}.webp`);
export const WALL_LOGO = `${B}cinema/logo.webp`;
export const WALL_FONT = `${B}fonts/OpenSans-var.woff`;

const KEY = "zovex_wall_tmdb";
const saved = () => { try { return JSON.parse(localStorage.getItem(KEY)) || null; } catch { return null; } };

/** כתובות התמונות השמורות. הקבצים עצמם נשמרים במטמון של הדפדפן. */
export const loadWall = () => (Array.isArray(saved()?.list) ? saved().list : []);

/** תמונות היום מ-TMDB, דרך השרת (המפתח נשאר בשרת). אם אין — תחילת הקטלוג. */
export async function fetchWall() {
  const old = saved();
  if (old?.day === wallDay() && old.list?.length) return old.list;
  const get = (u) => fetch(u).then(r => (r.ok ? r.json() : [])).catch(() => []);
  const wall = await get("/content/wall");
  return refreshWall(Array.isArray(wall) && wall.length >= 8 ? wall : await get("/content/lite?limit=800"));
}

// תמונות שכבר ירדו לדפדפן. כשיש מספיק מהן הקיר נבנה כולו מפוסטרים מהרגע הראשון,
// כמו באפליקציה; אחרת הוא מתחיל באיורים והפוסטרים מחליפים אותם.
const ENOUGH = 20;
const ready = [];
export const wallArt = () => (ready.length >= ENOUGH ? ready.slice() : WALL_ART);

/** מביא את תמונות היום ומוריד אותן מראש. לא מעכב יותר מ-ms. */
export function prepareWall(ms) {
  return new Promise(resolve => {
    const timer = setTimeout(() => resolve([]), ms);
    fetchWall().then(list => list.forEach(url => {
      const img = new Image();
      img.onload = () => {
        ready.push(url);
        if (ready.length === ENOUGH) { clearTimeout(timer); resolve(list); }
      };
      img.src = url;
    }));
  });
}

/** מוסיף תמונות לקיר שכבר מוצג. */
export function pushWall(frame, list, tries = 20) {
  if (!frame.current || !list.length) return;
  const add = frame.current.contentWindow?.zvPosters;
  if (add) add(list); else if (tries > 0) setTimeout(() => pushWall(frame, list, tries - 1), 100);
}

/** בוחר תמונות חדשות פעם ביום. */
export function refreshWall(movies) {
  const old = saved();
  if (old?.day === wallDay() && old.list?.length) return old.list;
  const list = pickDaily(movies);
  if (list.length < 8) return old?.list || list;
  try { localStorage.setItem(KEY, JSON.stringify({ day: wallDay(), list })); } catch { /* מצב פרטי */ }
  return list;
}
