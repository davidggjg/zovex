import { useState } from "react";
import { useDescription } from "./home/useDescription";
import { ArrowRight, ChevronDown, Heart, Play } from "lucide-react";
import { SPIN } from "./home/helpers";
import DubToggle from "./home/DubToggle.jsx";
import { colors, btnGhost, roundBtn, metal, chip } from "@/theme/tokens";

// תצוגת עונות ופרקים של סדרה.
// ‎pair‎ קיים רק כשלסדרה יש גם גרסה מדובבת: ‎{ sub, dub }‎ הם שמות הסדרות,
// ו-‎seriesName‎ הוא זו שנבחרה. הכותרת והתמונה נשארות של המקור.
export default function SeriesView({ seriesName, seriesMap, pair, onSelectVersion, onEpisodePlay, onClose, isFavorite, onToggleFavorite }) {
  const [openSeasons, setOpenSeasons] = useState({});
  const [seasonLoading, setSeasonLoading] = useState(false);
  const [showSeasonMenu, setShowSeasonMenu] = useState(false);

  const dubbed = !!pair && seriesName === pair.dub;
  const chosen = seriesMap[seriesName];
  const series = (pair && seriesMap[pair.sub]) || chosen;
  // התיאור אינו חלק מהקטלוג המהיר. נמשך לפרק הראשון, שנושא את תיאור
  // הסדרה — כך שאין צורך בבקשה נפרדת לכל פרק.
  const description = useDescription(series?.episodes?.[0] || series);
  const episodes = chosen?.episodes || [];
  const seasonNums = [...new Set(episodes.map(e => e.season_number || 1))].sort((a, b) => a - b);
  // לדיבוב יש לפעמים פחות עונות מלמקור; עונה שלא קיימת בגרסה שנבחרה — חוזרים לראשונה
  const activeSeason = seasonNums.includes(openSeasons._active) ? openSeasons._active : seasonNums[0];
  const activeEps = episodes.filter(e => (e.season_number || 1) === activeSeason).sort((a, b) => (a.episode_number || 0) - (b.episode_number || 0));
  return (
    <div className="zv-page" style={{ background: colors.bg, minHeight: "100vh", direction: "rtl", color: colors.text }}>
      <style>{SPIN}</style>
      <button onClick={onClose} style={{ ...roundBtn, position: "fixed", top: 16, right: 16, zIndex: 100 }}>
        <ArrowRight size={22} />
      </button>
      {/* הילה בצבעי הפוסטר מאחור, והפוסטר עצמו שלם לצד השם */}
      {series?.thumbnail_url && (
        <div aria-hidden="true" style={{ position: "absolute", top: 0, left: 0, right: 0, height: 420, overflow: "hidden", pointerEvents: "none",
               WebkitMaskImage: "linear-gradient(#000 25%, transparent)", maskImage: "linear-gradient(#000 25%, transparent)" }}>
          <img src={series.thumbnail_url} alt="" style={{ width: "100%", height: "100%", objectFit: "cover", filter: "blur(38px) saturate(1.2)", transform: "scale(1.25)", opacity: 0.55 }} />
        </div>
      )}
      <div style={{ position: "relative", padding: "76px 20px 40px", maxWidth: 820, margin: "0 auto" }}>
        <div style={{ display: "flex", gap: 18, alignItems: "center", marginBottom: 16 }}>
        {series?.thumbnail_url && <img src={series.thumbnail_url} alt="" style={{ width: "clamp(120px, 34vw, 190px)", aspectRatio: "1 / 1.48", objectFit: "cover", display: "block", borderRadius: 26, flexShrink: 0, boxShadow: "0 0 0 1px rgba(255,255,255,0.1), 0 20px 36px -14px #000" }} onError={e => e.target.style.display = "none"} />}
        <div style={{ minWidth: 0 }}>
        <h1 style={{ fontSize: "clamp(26px, 7.4vw, 46px)", fontWeight: 800, lineHeight: 1.12, letterSpacing: "-0.02em", margin: "0 0 12px", color: colors.text }}>{pair ? pair.sub : seriesName}</h1>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {series?.category && <span style={{ background: "rgba(224,16,25,0.2)", border: "1px solid rgba(224,16,25,0.55)", color: "#FFD9D9", padding: "5px 14px", borderRadius: 99, fontSize: 13, fontWeight: 700 }}>{series.category}</span>}
          <span style={{ background: "rgba(255,255,255,0.07)", color: colors.textSecondary, border: "1px solid rgba(255,255,255,0.08)", padding: "5px 14px", borderRadius: 99, fontSize: 13, fontWeight: 600 }}>{episodes.length} פרקים</span>
          <span style={{ background: "rgba(255,255,255,0.07)", color: colors.textSecondary, border: "1px solid rgba(255,255,255,0.08)", padding: "5px 14px", borderRadius: 99, fontSize: 13, fontWeight: 600 }}>{seasonNums.length} עונות</span>
        </div>
        </div>
        </div>
        {description && <div style={{ margin: "0 0 20px" }}><div style={{ fontSize: 16, fontWeight: 700, color: colors.text, marginBottom: 6 }}>תיאור הסדרה</div><p style={{ fontSize: 15, lineHeight: 1.75, color: colors.textSecondary, margin: 0 }}>{description}</p></div>}
        {pair && (
          <DubToggle dubbed={dubbed} style={{ marginBottom: 14 }}
            onChange={d => { setShowSeasonMenu(false); onSelectVersion(d ? pair.dub : pair.sub); }} />
        )}
        <div style={{ position: "relative", marginBottom: 18, display: "flex", alignItems: "center", gap: 10 }}>
          <button onClick={() => setShowSeasonMenu(s => !s)} style={{ ...btnGhost, display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, padding: "13px 22px", fontSize: 16, fontWeight: 800, minWidth: 160 }}>
            <span>עונה {activeSeason}</span><ChevronDown size={18} color="#fff" />
          </button>
          {onToggleFavorite && (
            <button type="button" onClick={onToggleFavorite} aria-pressed={isFavorite}
              title={isFavorite ? "הסר מהמועדפים" : "הוסף למועדפים"} aria-label={isFavorite ? "הסר מהמועדפים" : "הוסף למועדפים"}
              style={{ ...btnGhost, width: 52, height: 52, padding: 0, borderRadius: "50%", flexShrink: 0,
                       border: `1px solid ${isFavorite ? "rgba(224,16,25,0.7)" : colors.glassBorder}`,
                       background: isFavorite ? "rgba(224,16,25,0.2)" : "rgba(26,27,32,0.9)",
                       color: isFavorite ? colors.primaryHi : colors.text,
                       display: "flex", alignItems: "center", justifyContent: "center" }}>
              <Heart size={21} fill={isFavorite ? colors.primaryHi : "none"} />
            </button>
          )}
          {showSeasonMenu && (
            <div style={{ position: "absolute", top: "calc(100% + 8px)", right: 0, background: colors.surfaceElevated, borderRadius: 26, padding: 8, boxShadow: "0 24px 50px -10px #000", zIndex: 50, minWidth: 180, maxHeight: 320, overflowY: "auto", border: `1px solid ${colors.glassBorder}` }}>
              {seasonNums.map(s => (
                <div key={s} onClick={() => { setShowSeasonMenu(false); if (s === activeSeason) return; setSeasonLoading(true); setTimeout(() => { setOpenSeasons(p => ({ ...p, _active: s })); setSeasonLoading(false); }, 600); }} style={{ padding: "12px 18px", fontSize: 15, borderRadius: 99, fontWeight: s === activeSeason ? 800 : 600, color: s === activeSeason ? colors.ink : colors.text, cursor: "pointer", background: s === activeSeason ? metal : "transparent" }}>
                  עונה {s}
                </div>
              ))}
            </div>
          )}
        </div>
        {seasonLoading ? (
          <div style={{ display: "flex", justifyContent: "center", padding: "40px 0" }}>
            <div style={{ width: 40, height: 40, border: "4px solid rgba(255,255,255,0.14)", borderTop: `4px solid ${colors.primary}`, borderRadius: "50%", animation: "spin 0.7s linear infinite" }} />
          </div>
        ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 9 }}>
          {activeEps.map((ep, i) => (
            <div key={ep.id} onClick={() => onEpisodePlay(ep)} className="zv-lift" style={{ display: "flex", gap: 14, padding: "10px 10px 10px 18px", borderRadius: 26, background: colors.surface, border: `1px solid ${colors.border}`, cursor: "pointer", alignItems: "center" }}>
              <div style={{ width: 48, height: 48, borderRadius: "50%", background: "rgba(8,8,10,0.85)", border: `1.5px solid ${colors.primary}`, display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0 }}>
                <Play size={18} fill={colors.primaryHi} color={colors.primaryHi} />
              </div>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 15.5, fontWeight: 700, color: colors.text }}>פרק {ep.episode_number || i + 1}{ep.episode_title ? " - " + ep.episode_title : ""}</div>
                <div style={{ fontSize: 13, color: colors.textMuted, marginTop: 2 }}>{ep.title}</div>
              </div>
            </div>
          ))}
        </div>
        )}
      </div>
    </div>
  );
}
