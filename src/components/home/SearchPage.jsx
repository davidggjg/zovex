import { useEffect, useMemo, useRef, useState } from "react";
import { Search, X, ArrowRight } from "lucide-react";
import { colors, radius, glass, glassFloating, depth } from "@/theme/tokens";
import { NetflixCard } from "./NetflixCard";
import AuroraBackdrop from "./AuroraBackdrop";

// ─────────────────────────────────────────────────────────────────────────────
// דף חיפוש נפרד.
//
// מה שהיה: שכבה צפה מעל דף הבית. בטלפון היא כיסתה את התוצאות, ואחרי
// שתוקנה היא עדיין השאירה את החיפוש "נדבק" על מסך שלא נועד לו — אי
// אפשר לסנן, אי אפשר לראות כמה נמצאו, ואין לאן לחזור.
//
// באפליקציה יש מסך חיפוש משלו, וזה הדבר הנכון. מה שלא נלקח משם הוא
// המראה: שם זה רשת מרובעת של כפתורים. כאן המסננים הם שבבים (chips)
// בשורה נגללת — אותה פעולה, בלי קופסאות.
//
// ## הסינון
//
// שלושה צירים, וכולם עובדים יחד: טקסט חופשי, סוג (סרטים/סדרות), ושנה.
// השנים נבנות מהקטלוג עצמו ולא מרשימה קשיחה — כך אין עשורים ריקים
// ואין שנה חסרה.
//
// פרקים של סדרה מקובצים לשורה אחת לפי שם הסדרה, אחרת חיפוש "החממה"
// מחזיר 167 כרטיסים זהים במקום סדרה אחת.
// ─────────────────────────────────────────────────────────────────────────────

// צ'יפ סינון כמו במסך החיפוש של האפליקציה: גלולה עם קו בצבע border,
// והנבחר מלא באדום המותג עם טקסט לבן.
const CHIP = (on) => ({
  borderRadius: radius.pill, padding: "8px 18px", cursor: "pointer",
  fontFamily: "inherit", fontSize: 14, fontWeight: 700, whiteSpace: "nowrap", flexShrink: 0,
  background: on ? colors.primary : "transparent",
  border: `1px solid ${on ? colors.primary : colors.border}`,
  color: on ? "#fff" : colors.textSecondary,
  transition: "background-color 120ms ease, border-color 120ms ease",
});

// עשורים ולא שנים בודדות, כמו באפליקציה: עשרות צ'יפים של שנה אחת הם
// שורה שאף אחד לא גולל עד סופה.
const DECADES = [
  ["", "הכל"],
  // ‎\u2066…\u2069‎ בידוד LTR: בלעדיו "2010–2019" מוצג הפוך בדף RTL.
  ["2020", "\u20662020+\u2069"], ["2010", "\u20662010–2019\u2069"], ["2000", "\u20662000–2009\u2069"],
  ["1990", "\u20661990–1999\u2069"], ["old", "לפני 1990"],
];
const inDecade = (y, d) => {
  const n = Number(y);
  if (!d) return true;
  if (!n) return false;
  if (d === "old") return n < 1990;
  if (d === "2020") return n >= 2020;
  return n >= Number(d) && n < Number(d) + 10;
};

export default function SearchPage({ movies, seriesMap, liveChannels, onClose,
                                     handleItemClick, initialTerm = "" }) {
  const [term, setTerm] = useState(initialTerm);
  const [kind, setKind] = useState("all");      // all | movie | series | live
  const [year, setYear] = useState("");
  const inputRef = useRef(null);

  useEffect(() => { inputRef.current?.focus(); }, []);

  const years = useMemo(() => {
    const set = new Set();
    for (const m of movies) if (m.year) set.add(String(m.year));
    return [...set].sort((a, b) => b.localeCompare(a));
  }, [movies]);

  const results = useMemo(() => {
    const q = term.trim().toLowerCase();
    const hit = (s) => String(s || "").toLowerCase().includes(q);

    // סדרות: שורה אחת לכל סדרה, לא כרטיס לכל פרק.
    const out = [];
    const seenSeries = new Set();
    // "הכל" חייב לכלול גם שידורים חיים: useMovieLibrary מפריד אותם
    // מ-movies, ובלי האיחוד כאן חיפוש "ספורט 4" לא החזיר כלום.
    const pool = kind === "live" ? liveChannels
               : kind === "all" ? [...movies, ...liveChannels]
               : movies;

    for (const m of pool) {
      if (kind === "movie" && m.series_name) continue;
      if (kind === "series" && !m.series_name) continue;
      if (year && !inDecade(m.year, year)) continue;
      if (q && !(hit(m.title) || hit(m.series_name) || hit(m.en_title))) continue;

      if (m.series_name) {
        if (seenSeries.has(m.series_name)) continue;
        seenSeries.add(m.series_name);
        out.push(seriesMap[m.series_name] || m);
      } else {
        out.push(m);
      }
      if (out.length >= 120) break;
    }
    return out;
  }, [term, kind, year, movies, liveChannels, seriesMap]);

  const empty = !term.trim() && !year && kind === "all";

  return (
    <div dir="rtl" style={{ minHeight: "100vh", background: colors.bg, paddingBottom: 110,
                            position: "relative", isolation: "isolate" }}>
      <AuroraBackdrop height={300} />
      <div style={{ position: "relative", zIndex: 2, padding: "14px 14px 6px", maxWidth: 1400, margin: "0 auto" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <div style={{ flex: 1, display: "flex", alignItems: "center", gap: 9,
                        background: colors.glass, border: `1px solid ${colors.glassBorder}`,
                        borderRadius: radius.pill, padding: "10px 16px" }}>
            <Search size={17} color={colors.textMuted} />
            <input ref={inputRef} value={term} onChange={(e) => setTerm(e.target.value)}
              placeholder="מה בא לך לצפות בו?" aria-label="חיפוש"
              style={{ background: "none", border: "none", outline: "none", width: "100%",
                       fontSize: 16, color: colors.text, fontFamily: "inherit" }} />
            {!!term && (
              <button onClick={() => setTerm("")} aria-label="נקה"
                style={{ background: "none", border: "none", cursor: "pointer", padding: 0, display: "flex" }}>
                <X size={17} color={colors.textMuted} />
              </button>
            )}
          </div>
          <button onClick={onClose} aria-label="סגור"
            style={{ background: "none", border: "none", width: 40, height: 40, cursor: "pointer",
                     color: colors.text, fontSize: 22, fontWeight: 700, flexShrink: 0,
                     display: "flex", alignItems: "center", justifyContent: "center" }}>✕</button>
        </div>

        <div className="zv-chips" style={{ display: "flex", gap: 8, marginTop: 14, overflowX: "auto",
                      paddingBottom: 2, scrollbarWidth: "none" }}>
          {[["all", "הכל"], ["series", "סדרות"], ["movie", "סרטים"],
            ...((liveChannels || []).length ? [["live", "שידורים חיים"]] : [])]
            .map(([k, label]) => (
              <button key={k} onClick={() => setKind(k)} style={CHIP(kind === k)}>{label}</button>
            ))}
        </div>
        <div className="zv-chips" style={{ display: "flex", gap: 8, marginTop: 10, overflowX: "auto",
                      paddingBottom: 2, scrollbarWidth: "none" }}>
          {DECADES.map(([k, label]) => (
            <button key={k || "all"} onClick={() => setYear(k)} style={CHIP(year === k)}>{label}</button>
          ))}
        </div>

        <div style={{ padding: "12px 2px 0", color: colors.textMuted, fontSize: 12.5 }}>
          {empty ? "עיון בכל התוכן" : `${results.length}${results.length >= 120 ? "+" : ""} תוצאות`}
        </div>
      </div>

      <div className="zv-sgrid" style={{ position: "relative", zIndex: 1, display: "grid", columnGap: 10, rowGap: 6,
                    padding: "10px 8px", maxWidth: 1400, margin: "0 auto" }}>
        {results.map((m) => {
          const isSer = !!(m.episodes || m.name);
          return (
            <NetflixCard key={m.id || m.name || m.series_name} item={m}
              isSer={isSer} isLive={!!m.is_live}
              cardW="100%"
              onClick={() => handleItemClick(m, isSer)} />
          );
        })}
      </div>

      {!empty && results.length === 0 && (
        <div style={{ textAlign: "center", color: colors.textMuted, fontSize: 14,
                      padding: "40px 20px", lineHeight: 1.7 }}>
          לא נמצא כלום.<br />נסה שם אחר, או בחר "הכל" בשנים.
        </div>
      )}
      <style>{`.zv-sgrid{grid-template-columns:repeat(3,minmax(0,1fr))}
        @media (min-width:700px){.zv-sgrid{grid-template-columns:repeat(auto-fill,minmax(150px,1fr))}}
        .zv-chips::-webkit-scrollbar{display:none}`}</style>
    </div>
  );
}
