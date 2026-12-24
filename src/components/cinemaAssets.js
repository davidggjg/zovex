// הקבצים של קיר הקולנוע באתר, ותמונות היום מהקטלוג. ראה cinema.js.
import { pickDaily, wallDay } from "./cinema";

const B = import.meta.env.BASE_URL;
export const WALL_ART = Array.from({ length: 12 }, (_, i) => `${B}cinema/w${i}.webp`);
export const WALL_LOGO = `${B}cinema/logo.webp`;
export const WALL_FONT = `${B}fonts/OpenSans-var.woff`;

const KEY = "zovex_wall";
const saved = () => { try { return JSON.parse(localStorage.getItem(KEY)) || null; } catch { return null; } };

/** כתובות התמונות השמורות. הקבצים עצמם נשמרים במטמון של הדפדפן. */
export const loadWall = () => (Array.isArray(saved()?.list) ? saved().list : []);

/** בוחר תמונות חדשות פעם ביום. */
export function refreshWall(movies) {
  const old = saved();
  if (old?.day === wallDay() && old.list?.length) return old.list;
  const list = pickDaily(movies);
  if (list.length < 8) return old?.list || list;
  try { localStorage.setItem(KEY, JSON.stringify({ day: wallDay(), list })); } catch { /* מצב פרטי */ }
  return list;
}
