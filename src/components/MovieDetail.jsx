import { useState } from "react";
import { useDescription } from "./home/useDescription";
import { ArrowRight, Play, Heart, X, Volume2, VolumeX } from "lucide-react";
import { useTrailer } from "./home/useFavorites";
import DubToggle from "./home/DubToggle.jsx";
import { colors, glass, btnMetal, btnGhost, roundBtn } from "@/theme/tokens";
import { t } from "../i18n";

// מזהה "שם בסיס" של סרט כדי לאתר סרטי המשך - מסיר מספר עוקב בסוף השם, כולל
// כשהוא מגיע אחרי מילת חיבור כמו "חלק"/"פרק"/"Part" (לדוגמה "המדרון 1" ו"המדרון
// חלק 2" צריכים לזהות אותו שם בסיס "המדרון", לא רק "Title N" ו-"Title N" זהים)
function baseTitle(title) {
  return (title || "").replace(/\s*(חלק|פרק|part|chapter)?\s*\d+$/i, "").trim();
}

// מסך הפרטים של סרט בודד — פוסטר, תיאור, כפתור צפייה וסרטי המשך
export default function MovieDetail({ movie, movies, onPlay, onClose, onSelectMovie,
                                     isFavorite, onToggleFavorite,
                                     hasDub, dubbed, onSelectVersion }) {
  // הטריילר מחליף את הפוסטר כשיש. הפוסטר נשאר ברירת המחדל ולא מוחלף עד
  // שהמפתח חוזר בפועל — פריט בלי טריילר נראה בדיוק כמו קודם, בלי הבהוב.
  const trailerKey = useTrailer(movie);
  // התיאור אינו חלק מהקטלוג המהיר — הוא נמשך לפריט הזה בלבד.
  const description = useDescription(movie);
  const [trailerOff, setTrailerOff] = useState(false);
  // מושתק בהתחלה: זה התנאי של הדפדפנים להפעלה אוטומטית.
  const [heroMuted, setHeroMuted] = useState(true);
  const baseName = baseTitle(movie.title);
  // חלק מסרטי ההמשך לא נקראים "שם 2" (למשל "ראלף ההורס" -> "ראלף שובר את
  // האינטרנט") - אז אי אפשר לזהות אותם לפי מספר בסוף השם. במקרים כאלה
  // מסמנים ידנית באדמין את אותו franchise על שני הסרטים, וכך הם מתקשרים
  // גם בלי כותרת דומה.
  const sequels = movies.filter(m => {
    if (m.series_name || m.id === movie.id) return false;
    if (movie.franchise && m.franchise) return m.franchise === movie.franchise;
    return baseTitle(m.title) === baseName;
  }).sort((a, b) => (a.year || 0) - (b.year || 0));
  return (
    <div className="zv-page" style={{ background: colors.bg, minHeight: "100vh", direction: "rtl", color: colors.text }}>
      <button onClick={onClose} style={{ ...roundBtn, position: "fixed", top: 16, right: 16, zIndex: 100 }}>
        <ArrowRight size={22} />
      </button>
      {/* ── הכותר: טריילר אם יש, אחרת התמונה ────────────────────────────
          התמונה היא פוסטר לאורך, ו-objectFit: cover בתוך מלבן רחב
          ונמוך חתך ממנו פס מהאמצע — הראש והכיתוב נעלמו. זה מה
          שנראה "לחוץ".

          כשיש טריילר הוא עולה לכאן ומתנגן מיד. מושתק, כי זה התנאי
          של כל הדפדפנים להפעלה אוטומטית — וידאו עם קול אינו מורשה
          להתחיל לבד, והניסיון פשוט נדחה. יש כפתור קול, וכיבוי
          הטריילר מחזיר את התמונה.

          היחס הוא 16:9 האמיתי של הסרטון ולא גובה קבוע, אחרת נחזור
          בדיוק לחיתוך שממנו ברחנו. */}
      <div style={{ position: "relative", background: colors.bg }}>
        {trailerKey && !trailerOff ? (
          <div style={{ position: "relative", width: "100%", paddingTop: "56.25%" }}>
            <iframe
              src={`https://www.youtube-nocookie.com/embed/${trailerKey}?autoplay=1&mute=${heroMuted ? 1 : 0}&playsinline=1&rel=0&modestbranding=1&controls=0&loop=1&playlist=${trailerKey}`}
              title={t("detail.trailer")}
              allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
              referrerPolicy="strict-origin-when-cross-origin"
              style={{ position: "absolute", inset: 0, width: "100%", height: "100%", border: "none" }}
            />
            <div style={{ position: "absolute", bottom: 10, insetInlineStart: 12,
                          display: "flex", gap: 8, zIndex: 3 }}>
              <button onClick={() => setHeroMuted(m => !m)}
                aria-label={heroMuted ? "הפעל קול" : "השתק"}
                style={{ ...glass("chip"), borderRadius: 999, width: 38, height: 38,
                         display: "flex", alignItems: "center", justifyContent: "center",
                         color: "#fff", cursor: "pointer" }}>
                {heroMuted ? <VolumeX size={17} /> : <Volume2 size={17} />}
              </button>
              <button onClick={() => setTrailerOff(true)}
                style={{ ...glass("chip"), borderRadius: 999, height: 38, padding: "0 14px",
                         color: "#fff", cursor: "pointer", fontSize: 12.5, fontWeight: 700,
                         fontFamily: "inherit" }}>
                {t("common.close")}
              </button>
            </div>
          </div>
        ) : (
          movie.thumbnail_url && (
            <div style={{ position: "relative", width: "100%", height: "min(118vw, 58vh)", overflow: "hidden", background: colors.bg }}>
              {/* אותה תמונה פעמיים: מטושטשת ב-cover כדי למלא את
                  המסגרת, ושלמה ב-contain מלפנים — כך הפוסטר נראה
                  בשלמותו ולא נחתך. */}
              <img src={movie.thumbnail_url} alt="" aria-hidden="true"
                style={{ position: "absolute", inset: 0, width: "100%", height: "100%",
                         objectFit: "cover", filter: "blur(34px) saturate(125%)",
                         transform: "scale(1.25)", opacity: 0.72 }} />
              <img src={movie.thumbnail_url} alt=""
                style={{ position: "absolute", inset: 0, width: "100%", height: "100%",
                         objectFit: "contain",
                         WebkitMaskImage: "linear-gradient(#000 70%, transparent)", maskImage: "linear-gradient(#000 70%, transparent)" }}
                onError={e => (e.target.style.display = "none")} />
            </div>
          )
        )}
        <div style={{ position: "absolute", bottom: 0, left: 0, right: 0, height: "46%",
                      pointerEvents: "none",
                      background: `linear-gradient(transparent, rgba(10,10,12,0.86) 58%, ${colors.bg})` }} />
      </div>
      <div style={{ padding: "0 20px 40px", maxWidth: 760, margin: trailerKey && !trailerOff ? "18px auto 0" : "-38px auto 0", position: "relative", zIndex: 2 }}>
        <h1 style={{ fontSize: "clamp(30px, 8.4vw, 50px)", fontWeight: 800, lineHeight: 1.12, letterSpacing: "-0.02em", margin: "0 0 12px", color: colors.text, textShadow: "0 2px 16px rgba(0,0,0,0.6)" }}>{movie.title}</h1>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 14 }}>
          {movie.category && <span style={{ background: "rgba(224,16,25,0.2)", border: "1px solid rgba(224,16,25,0.55)", color: "#FFD9D9", padding: "5px 14px", borderRadius: 99, fontSize: 13, fontWeight: 700 }}>{movie.category}</span>}
          {movie.year && <span style={{ background: "rgba(255,255,255,0.07)", border: "1px solid rgba(255,255,255,0.08)", color: colors.textSecondary, padding: "5px 14px", borderRadius: 99, fontSize: 13, fontWeight: 600 }}>{movie.year}</span>}
        </div>
        {description && <div style={{ margin: "0 0 20px" }}><div style={{ fontSize: 16, fontWeight: 700, color: colors.text, marginBottom: 6 }}>תיאור הסרט</div><p style={{ fontSize: 15, lineHeight: 1.75, color: colors.textSecondary, margin: 0 }}>{description}</p></div>}
        {hasDub && <DubToggle dubbed={dubbed} onChange={onSelectVersion} style={{ marginBottom: 14 }} />}
        <div style={{ display: "flex", gap: 10 }}>
          <button onClick={onPlay} style={{ ...btnMetal, flex: 1, padding: 17, fontSize: 17, display: "flex", alignItems: "center", justifyContent: "center", gap: 10, cursor: "pointer" }}>
            <Play fill={colors.playRed} color={colors.playRed} size={20} /> לצפייה עכשיו
          </button>
          {onToggleFavorite && (
            <button onClick={() => onToggleFavorite(movie)}
              title={isFavorite ? "הסר מהמועדפים" : "הוסף למועדפים"}
              style={{ ...btnGhost, width: 60, height: 60, borderRadius: "50%", flexShrink: 0,
                       border: `1px solid ${isFavorite ? "rgba(224,16,25,0.7)" : colors.glassBorder}`,
                       background: isFavorite ? "rgba(224,16,25,0.2)" : "rgba(26,27,32,0.9)",
                       color: isFavorite ? colors.primaryHi : colors.text,
                       display: "flex", alignItems: "center", justifyContent: "center" }}>
              <Heart size={22} fill={isFavorite ? colors.primaryHi : "none"} />
            </button>
          )}
        </div>
        {/* הטריילר עבר לראש העמוד ומתנגן שם מיד. */}

        {sequels.length > 0 && (
          <div style={{ marginTop: 24 }}>
            <div style={{ fontSize: 19, fontWeight: 700, color: colors.text, marginBottom: 12 }}>סרטי המשך</div>
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {sequels.map(s => (
                <div key={s.id} onClick={() => onSelectMovie(s)} className="zv-lift" style={{ display: "flex", gap: 14, alignItems: "center", background: colors.surface, borderRadius: 26, padding: "9px 9px 9px 20px", cursor: "pointer", border: `1px solid ${colors.border}` }}>
                  {s.thumbnail_url ? <img src={s.thumbnail_url} style={{ width: 54, height: 78, borderRadius: 18, objectFit: "cover", flexShrink: 0 }} alt="" onError={e => e.target.style.display = "none"} /> : <div style={{ width: 54, height: 78, borderRadius: 18, background: colors.surfaceElevated, flexShrink: 0 }} />}
                  <div style={{ flex: 1 }}><div style={{ fontSize: 15.5, fontWeight: 700, color: colors.text }}>{s.title}</div>{s.year && <div style={{ fontSize: 13, color: colors.textMuted, marginTop: 3 }}>{s.year}</div>}</div>
                  <Play size={18} fill={colors.primary} color={colors.primary} />
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
