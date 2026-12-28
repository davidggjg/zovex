import { colors } from "@/theme/tokens";

// העיצוב החדש: אותם שלושה כתמי אור, בצבעי הלוגו — אדום עמוק למעלה ונגיעה
// של כחול קר בצד השני.

// ─────────────────────────────────────────────────────────────────────────────
// ה"אורורה" שבראש מסך הבית באפליקציה (theme/components.js → AuroraBackdrop).
//
// שם זה שלושה GlowBlob, וכל אחד הוא שבעה עיגולים שקופים בגדלים יורדים.
// RN אינו יודע לצייר radial-gradient. בדפדפן אותו ענן הוא שיפוע רדיאלי
// אחד לכל כתם, באותם מיקומים ובאותם גדלים: סגול למעלה משמאל, אדום למעלה
// מימין, כחול מתחת לסגול.
//
// הרקע ‎absolute‎ ולא ‎fixed‎, כמו באפליקציה: הוא חלק מראש הדף ונגלל
// החוצה איתו. בטלוויזיה הוא כבוי, כמו שם (‎if (IS_TV) return null‎).
// ─────────────────────────────────────────────────────────────────────────────
const blob = (size, color, pos) => ({
  position: "absolute", width: size, height: size, borderRadius: "50%",
  // שבעה עיגולים של ‎0.045+k·0.012‎ זה ~0.42 במרכז שדועך לאפס בקצה.
  background: `radial-gradient(circle, ${color}73 0%, ${color}3D 38%, ${color}14 66%, ${color}00 100%)`,
  ...pos,
});

export default function AuroraBackdrop({ height = 520 }) {
  if (typeof document !== "undefined" && document.documentElement.hasAttribute("data-tv")) return null;
  return (
    <div aria-hidden="true" className="zv-aurora" style={{ position: "absolute", top: 0, left: 0, right: 0, height,
                                     overflow: "hidden", pointerEvents: "none", zIndex: 0 }}>
      <div style={blob(520, colors.auroraViolet, { top: -200, left: -160 })} />
      <div style={blob(460, colors.auroraRed, { top: -170, right: -190 })} />
      <div style={blob(420, colors.auroraBlue, { top: 120, left: -230 })} />
      {/* דעיכה לרקע בתחתית, שלא יהיה קו חד בגובה 520 */}
      <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 160,
                    background: `linear-gradient(to bottom, ${colors.bg}00, ${colors.bg})` }} />
    </div>
  );
}
