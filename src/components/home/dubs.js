// ── מתורגם / מדובב ───────────────────────────────────────────────────────────
//
// אין בקטלוג שדה דיבוב. מה שיש הוא השם: הגרסה המדוברת נשמרת כפריט נפרד עם
// "מדובב" בשם ("הארי פוטר מדובב לעברית" ליד "הארי פוטר"). הקובץ הזה הוא
// הכלל היחיד שמחבר בין השניים, ואותו כלל בדיוק כתוב בפרומפט של האפליקציה —
// שינוי כאן בלי שינוי שם יציג זוגות שונים בשני המקומות.
//
// הפריטים עצמם לא משתנים ולא נמחקים: כאן רק מחליטים איזה כרטיס להציג.

const L = "[א-ת]";
const DUB = new RegExp(`(?<!${L})(?:ב?דיבוב(?:\\s+(?:ל|ב)?עברי(?:ת)?)|מדובב(?:ת|ים)?(?:\\s+(?:ל|ב)?עברית)?)(?!${L})`, "g");
const SUB = new RegExp(`(?<!${L})(?:(?:לא|כולל)\\s+)?(?:מתורגמ?ת?|מתורגם|תרגום\\s+מובנה)(?:\\s+(?:ל|ב)?עברית)?(?!${L})`, "g");
const NOT_DUB = new RegExp(`(?<!${L})לא\\s+מדובב(?:ת|ים)?(?!${L})`, "g");

const nameOf = m => String((m.series_name || m.title) || "");

export function isDubName(name) {
  // בדיקה זולה קודם: 30 אלף פריטים, וכמעט אף אחד מהם אינו מדובב
  if (!/דובב|דיבוב/.test(name || "")) return false;
  return String(name).replace(NOT_DUB, " ").search(DUB) !== -1;
}

// שם להשוואה: בלי הסימון, בלי דגלים ואימוג'י, בלי פיסוק וגרשיים.
// "1" בסוף יורד — "קונג פו פנדה 1" הוא "קונג פו פנדה".
export function dubKey(name) {
  return String(name || "")
    .replace(NOT_DUB, " ").replace(DUB, " ").replace(SUB, " ")
    .replace(/["'׳״`’]/g, "")
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim().toLowerCase()
    .replace(/\s+1$/, "");
}

const tmdb = m => { const n = Number(m.tmdb_id); return n > 0 ? n : 0; };
const yearOf = m => Number(String(m.year || "").slice(0, 4)) || 0;

// אותו סרט? שם זהה אינו מספיק: "מלך האריות" קיים מ-1994 ומ-2019. מזהה TMDB
// שונה בשני הצדדים פוסל, והשנה חייבת להתאים (סטייה של שנה מותרת) אם יש.
function sameMovie(a, b) {
  const ta = tmdb(a), tb = tmdb(b);
  if (ta && tb) return ta === tb;
  const ya = yearOf(a), yb = yearOf(b);
  return !(ya && yb) || Math.abs(ya - yb) <= 1;
}

const EMPTY = { movies: [], pairOf: new Map() };

// מחזיר:
//   movies  הרשימה לתצוגה: לכל זוג כרטיס אחד, של המקור, במקום הגבוה מבין השניים
//   pairOf  מזהה סרט / שם סדרה  →  ‎{ sub, dub }‎ (מפתח לשתי הגרסאות)
// פריט מדובב שאין לו מקור נשאר כמו שהוא, ובלי בורר.
export function buildDubs(all) {
  if (!all || !all.length) return EMPTY;
  const dubMovies = [], dubSeries = new Set();
  for (const m of all) {
    if (!isDubName(nameOf(m))) continue;
    if (m.series_name) dubSeries.add(m.series_name); else dubMovies.push(m);
  }
  const pairOf = new Map();
  if (!dubMovies.length && !dubSeries.size) return { movies: all, pairOf };

  // מפתח אחד לכל שם: לסדרה של 200 פרקים אותו שם 200 פעם
  const skip = new Set();
  const wantMovie = new Map(dubMovies.map(d => [dubKey(d.title), []]));
  const wantSeries = new Map([...dubSeries].map(n => [dubKey(n), n]));
  const wantTmdb = new Map(dubMovies.filter(tmdb).map(d => [tmdb(d), []]));
  for (const m of all) {
    const name = nameOf(m);
    if (m.series_name) {
      if (skip.has(name)) continue;
      skip.add(name);
      if (dubSeries.has(name)) continue;
      const dub = wantSeries.get(dubKey(name));
      // שם שהוא *רק* הסימון נותן מפתח ריק, ומפתח ריק מתאים לכל שם בלי אותיות
      if (dub && dubKey(dub) && !pairOf.has("s:" + dub)) {
        const p = { sub: name, dub };
        pairOf.set("s:" + name, p); pairOf.set("s:" + dub, p);
      }
    } else if (!isDubName(name)) {
      wantMovie.get(dubKey(name))?.push(m);
      wantTmdb.get(tmdb(m))?.push(m);
    }
  }
  for (const d of dubMovies) {
    const key = dubKey(d.title);
    const sub = (tmdb(d) && wantTmdb.get(tmdb(d))[0])
      || (key && wantMovie.get(key).find(m => sameMovie(m, d)));
    if (!sub || pairOf.has("m:" + sub.id)) continue;
    const p = { sub, dub: d };
    pairOf.set("m:" + sub.id, p); pairOf.set("m:" + d.id, p);
  }
  if (!pairOf.size) return { movies: all, pairOf };

  // הפרק הראשון של כל סדרת מקור — הוא זה שקובע איפה הסדרה מופיעה
  const firstEp = new Map();
  for (const m of all) {
    if (m.series_name && pairOf.has("s:" + m.series_name) && !firstEp.has(m.series_name))
      firstEp.set(m.series_name, m);
  }
  const out = [], done = new Set();
  const emit = (m, name, dubId) => {
    if (done.has(m.id)) return;
    done.add(m.id);
    // ‎_dub‎: שם הגרסה המדובבת, כדי שחיפוש "מדובב" ימצא את הכרטיס המאוחד.
    // ‎_dubId‎: למי ששמר את הגרסה המדובבת במועדפים לפני האיחוד.
    out.push({ ...m, _dub: name, ...(dubId ? { _dubId: dubId } : {}) });
  };
  for (const m of all) {
    const p = pairOf.get(m.series_name ? "s:" + m.series_name : "m:" + m.id);
    if (!p) { out.push(m); continue; }
    if (!m.series_name) { emit(p.sub, p.dub.title, p.dub.id); continue; }
    if (m.series_name === p.sub) emit(m, p.dub); else emit(firstEp.get(p.sub), p.dub);
  }
  return { movies: out, pairOf };
}
