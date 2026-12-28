// בדיקות לחיבור מתורגם/מדובב. הסכנה כאן כפולה: זוג שגוי מסתיר סרט אחר
// מהאתר, וזוג שפוספס משאיר שני כרטיסים. שתיהן נבדקות.
//   node scripts/test-dubs.mjs [קטלוג.json]
import fs from "fs";
import { buildDubs, isDubName, dubKey } from "../src/components/home/dubs.js";

let failed = 0;
const check = (n, c, e = "") => { console.log(`  ${c ? "✅" : "❌"} ${n}${e ? "  " + e : ""}`); if (!c) failed++; };
let n = 0;
const mv = (title, o = {}) => ({ id: "m" + ++n, title, ...o });
const ep = (series_name, s, e, o = {}) => ({ id: "e" + ++n, title: series_name, series_name, season_number: s, episode_number: e, ...o });

for (const t of ["הארי פוטר מדובב לעברית", "שרק (מדובב)", "שרק - מדובב", "זוטרופוליס 2 מדובב לעברית🇮🇱🇮🇱", "שרק דיבוב עברי", "סדרה מדובבת", "שרק בדיבוב עברי"])
  check(`מזוהה כדיבוב: ${t}`, isDubName(t));
for (const t of ["הארי פוטר", "שוסטר ושוסטר", "ספריה, דיבוב ומהדורת חדשות", "שרק (לא מדובב)", "המדובבים", "", null])
  check(`לא דיבוב: ${t}`, !isDubName(t));
check("שם בסיס זהה לכל הצורות", new Set(["שרק", "שרק (מדובב)", "שרק - מדובב לעברית 🇮🇱", "שרק מתורגם", "שרק 1", "שרק דיבוב עברי"].map(dubKey)).size === 1);
check("סרט המשך אינו הסרט הראשון", dubKey("שרק 2 מדובב") !== dubKey("שרק"));

{ // סרטים
  const a = mv("מלך האריות", { year: 1994 }), b = mv("מלך האריות", { year: "2019" }),
        d = mv("מלך האריות מדובב לעברית", { year: "2019" }), x = mv("אחר");
  const r = buildDubs([x, d, a, b]);
  check("רימייק: הדיבוב הולך לשנה הנכונה", r.pairOf.get("m:" + b.id)?.dub === d && !r.pairOf.has("m:" + a.id));
  check("כרטיס אחד לזוג, במקום הגבוה מבין השניים", r.movies.map(m => m.id).join() === [x.id, b.id, a.id].join());
  check("שם הדיבוב נשמר לחיפוש", r.movies[1]._dub === d.title && r.movies[1]._dubId === d.id);
  check("הפריט המקורי לא השתנה", !("_dub" in b));
}
{ const s = mv("קונג פו פנדה", { tmdb_id: 9502, year: 2008 }), d = mv("קונג פו פנדה 1 מדובב לעברית", { year: "2008" });
  check('"1" בשם המדובב', buildDubs([s, d]).pairOf.size === 2); }
{ const s = mv("Shrek", { tmdb_id: 808 }), d = mv("שרק מדובב", { tmdb_id: "808" });
  check("שם שונה, אותו TMDB", buildDubs([s, d]).pairOf.size === 2); }
{ const s = mv("שרק", { tmdb_id: 1 }), d = mv("שרק מדובב", { tmdb_id: 2 });
  const l = [s, d], r = buildDubs(l);
  check("TMDB שונה — לא מחברים, ושום דבר לא נעלם", r.pairOf.size === 0 && r.movies.length === 2); }
{ const d = mv("זוטרופוליס מדובב לעברית"), r = buildDubs([d]);
  check("רק דיבוב: נשאר כרטיס רגיל, בלי בורר", r.pairOf.size === 0 && r.movies.length === 1); }
{ const r = buildDubs([mv("🎬"), mv("מדובב")]);
  check("שם ריק אחרי ניקוי לא מתחבר לכלום", r.pairOf.size === 0 && r.movies.length === 2); }
{ // סדרות
  const l = [ep("הארי פוטר מדובב לעברית", 1, 2), ep("אחרת", 1, 1), ep("הארי פוטר", 1, 2), ep("הארי פוטר", 1, 1), ep("הארי פוטר מדובב לעברית", 1, 1), mv("הארי פוטר")];
  const r = buildDubs(l), p = r.pairOf.get("s:הארי פוטר");
  check("סדרה: זוג לפי שם", p?.dub === "הארי פוטר מדובב לעברית" && r.pairOf.get("s:" + p.dub) === p);
  check("סדרה: פרקי הדיבוב לא ברשימה, פרקי המקור כולם", r.movies.filter(m => m.series_name === "הארי פוטר").length === 2 && !r.movies.some(m => m.series_name === p.dub));
  check("סדרה: הזוג במקום הראשון", r.movies[0].series_name === "הארי פוטר");
  check("סדרה לא מתחברת לסרט באותו שם", r.movies.some(m => !m.series_name && m.title === "הארי פוטר" && !m._dub));
}
check("אין דיבובים: אותה רשימה בדיוק", (l => buildDubs(l).movies === l)([mv("א"), ep("ב", 1, 1)]));

if (process.argv[2]) {
  const all = JSON.parse(fs.readFileSync(process.argv[2], "utf8")).filter(m => !m.is_live);
  const t = performance.now(), r = buildDubs(all), ms = performance.now() - t;
  const pairs = new Set(r.pairOf.values());
  const hidden = [...pairs].reduce((s, p) => s + (typeof p.dub === "string" ? all.filter(m => m.series_name === p.dub).length : 1), 0);
  check("קטלוג אמיתי: חסר ברשימה רק מה שאוחד", r.movies.length === all.length - hidden, `${all.length} → ${r.movies.length}, ${ms.toFixed(0)}ms`);
  for (const p of pairs) console.log("     זוג:", p.sub.title || p.sub, "|", p.dub.title || p.dub);
}
console.log(failed ? `\n❌ ${failed} נכשלו` : "\n✅ הכל עבר");
process.exit(failed ? 1 : 0);
