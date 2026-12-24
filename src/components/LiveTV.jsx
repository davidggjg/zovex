import { ArrowRight, Play, Bell, BellRing } from "lucide-react";
import { useEffect, useState } from "react";
import { colors, btnMetal, btnGhost, roundBtn } from "@/theme/tokens";

// ── דף ערוץ שידור חי ─────────────────────────────────────────────────────
// אותו מבנה כמו דף סרט: תמונה למעלה, שם, כפתור צפייה — ומתחת לוח השידורים
// של *הערוץ הזה בלבד*: מה משודר עכשיו, ומה עומד לשדר.
//
// הלוח נמשך מ-/epg.json (נבנה בשרת כל שעתיים). לא לכל ערוץ יש לוח — ערוצי
// VOD וסרטים רצופים אין להם לוח לינארי מטבעם — ובמקרה כזה הדף פשוט מציג
// את הערוץ בלי החלק התחתון, במקום להציג "אין מידע" מיותר.

const fmt = (ep) =>
  new Date(ep * 1000).toLocaleTimeString("he-IL", { hour: "2-digit", minute: "2-digit" });

const chSlug = (ch) =>
  (ch && (ch.custom_slug ||
    encodeURIComponent((ch.title || ch.name || "").replace(/ /g, "-")))) || "";

// "הזכר לי" קיים רק באפליקציה. באתר ההתראה הייתה מתוזמנת בתוך הלשונית
// ומתה ברגע שסוגרים אותה — כלומר כפתור שמבטיח משהו שלא יקרה. באפליקציה
// הבקשה עוברת לצד הנייטיב, שמתזמן התראת מערכת אמיתית.
const inApp = () =>
  typeof window !== "undefined" &&
  !!(window.ReactNativeWebView && window.ReactNativeWebView.postMessage);

function remind(program, channelTitle) {
  if (program.start * 1000 <= Date.now() || !inApp()) return false;
  window.ReactNativeWebView.postMessage(JSON.stringify({
    type: "remind", at: program.start,
    channel: channelTitle, program: program.title,
  }));
  return true;
}

export default function LiveTV({ channel, onPlay, onClose }) {
  const [programs, setPrograms] = useState(null);   // null = עדיין טוען
  const [reminded, setReminded] = useState({});
  const [, tick] = useState(0);

  useEffect(() => {
    let alive = true;
    const slug = chSlug(channel);
    // הקובץ לערוץ בודד הוא ~3KB; epg.json המלא הוא 2.4MB — פי 800. השרת
    // כותב את שניהם (ר' write_per_channel ב-epg_build.py), וזו בדיוק
    // הסיבה שהוא עושה זאת. הקובץ המלא נשאר כנפילה אחורה, למקרה ש-slug
    // מכיל תווים שלא שרדו את סינון שם הקובץ בשרת.
    const small = `/epg/${encodeURIComponent(slug)}.json`;
    fetch(small)
      .then(r => (r.ok ? r.json() : Promise.reject()))
      .then(d => { if (alive) setPrograms(d.programs || []); })
      .catch(() =>
        fetch("/epg.json")
          .then(r => (r.ok ? r.json() : null))
          .then(d => {
            if (!alive) return;
            const entry = d && d.channels && d.channels[slug];
            setPrograms((entry && entry.programs) || []);
          })
          .catch(() => alive && setPrograms([])));
    return () => { alive = false; };
  }, [channel]);

  // מרענן "עכשיו/הבא" בלי למשוך שוב
  useEffect(() => {
    const id = setInterval(() => tick(x => x + 1), 60000);
    return () => clearInterval(id);
  }, []);

  const now = Date.now() / 1000;
  const list = programs || [];
  const current = list.find(p => p.start <= now && now < p.end);
  const upcoming = list.filter(p => p.end > now);
  const title = channel?.title || channel?.name || "שידור חי";

  return (
    <div className="zv-page" style={{ background: colors.bg, minHeight: "100vh", direction: "rtl", color: colors.text, position: "relative" }}>
      <button onClick={onClose} aria-label="חזרה" style={{ ...roundBtn, position: "fixed", top: 16, right: 16, zIndex: 100 }}>
        <ArrowRight size={22} />
      </button>

      {/* תמונת הערוץ */}
      <div style={{ position: "relative", height: "min(62vw, 340px)", overflow: "hidden", display: "flex", alignItems: "center", justifyContent: "center",
                    background: "radial-gradient(90% 90% at 50% 0%, rgba(194,10,18,0.32), transparent 72%)" }}>
        {channel?.thumbnail_url && <>
          <img src={channel.thumbnail_url} alt="" aria-hidden="true" onError={e => { e.target.style.display = "none"; }}
              style={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover", filter: "blur(40px)", transform: "scale(1.3)", opacity: 0.35 }} />
          {/* הלוגו שלם, על אריח מעוגל: לוגו של ערוץ אינו תמונת רקע */}
          <img src={channel.thumbnail_url} alt="" onError={e => { e.target.style.display = "none"; }}
              style={{ position: "relative", height: "58%", width: "auto", maxWidth: "62%", objectFit: "contain", display: "block", borderRadius: 30, marginTop: 20, boxShadow: "0 24px 44px -14px #000" }} />
        </>}
        <div style={{ position: "absolute", bottom: 0, left: 0, right: 0, height: 110, background: `linear-gradient(transparent, ${colors.bg})` }} />
      </div>

      <div style={{ position: "relative", padding: "0 20px 40px", maxWidth: 820, margin: "0 auto" }}>
        <h1 style={{ fontSize: "clamp(30px, 8vw, 46px)", fontWeight: 800, lineHeight: 1.12, letterSpacing: "-0.02em", margin: "0 0 10px" }}>{title}</h1>

        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 14, alignItems: "center" }}>
          <span style={{ background: colors.primary, color: "#fff", padding: "5px 14px", borderRadius: 99, fontSize: 13, fontWeight: 700, display: "inline-flex", alignItems: "center", gap: 6 }}>
            <span style={{ width: 7, height: 7, borderRadius: "50%", background: "#fff", display: "inline-block" }} />
            שידור חי
          </span>
        </div>

        {/* מה משודר עכשיו */}
        {current && (
          <div style={{ margin: "0 0 18px", background: colors.surface, border: `1px solid ${colors.border}`, borderRadius: 26, padding: "16px 20px" }}>
            <div style={{ fontSize: 13, fontWeight: 600, color: colors.textSecondary, marginBottom: 4 }}>עכשיו משודר</div>
            <div style={{ fontSize: 19, fontWeight: 800, color: colors.text }}>{current.title}</div>
            <div style={{ fontSize: 14, fontWeight: 700, color: colors.primaryHi, marginTop: 3 }}>
              {fmt(current.start)} – {fmt(current.end)}
            </div>
            {current.desc && <p style={{ fontSize: 14.5, lineHeight: 1.7, color: colors.textSecondary, margin: "8px 0 0" }}>{current.desc}</p>}
          </div>
        )}

        <button onClick={() => onPlay(channel)}
          style={{ ...btnMetal, width: "100%", padding: 17, fontSize: 17, display: "flex", alignItems: "center", justifyContent: "center", gap: 10, cursor: "pointer" }}>
          <Play fill={colors.playRed} color={colors.playRed} size={20} /> צפה בשידור החי
        </button>

        {/* לוח השידורים של הערוץ — רק אם יש */}
        {upcoming.length > 0 && (
          <div style={{ marginTop: 26 }}>
            <div style={{ fontSize: 19, fontWeight: 700, marginBottom: 12 }}>לוח שידורים</div>
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {upcoming.slice(0, 40).map((p, i) => {
                const isNow = current && p.start === current.start;
                const key = p.start + "_" + i;
                const done = reminded[key];
                return (
                  <div key={key}
                    style={{ display: "flex", gap: 12, alignItems: "center", background: isNow ? "rgba(224,16,25,0.12)" : colors.surface, borderRadius: 24, padding: "12px 18px", border: "1px solid " + (isNow ? "rgba(224,16,25,0.7)" : colors.border) }}>
                    <span style={{ fontVariantNumeric: "tabular-nums", color: isNow ? colors.primaryHi : colors.silver, fontWeight: 800, fontSize: 15, width: 48, flexShrink: 0, textAlign: "center" }}>
                      {fmt(p.start)}
                    </span>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontSize: 15, fontWeight: isNow ? 800 : 700, color: colors.text }}>{p.title || "—"}</div>
                      {p.desc && <div style={{ fontSize: 13, color: colors.textMuted, marginTop: 2, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{p.desc}</div>}
                    </div>
                    {isNow
                      ? <span style={{ color: colors.primaryHi, fontSize: 13, fontWeight: 800, flexShrink: 0 }}>● עכשיו</span>
                      : !inApp() ? null
                      : <button
                          onClick={() => { if (remind(p, title)) setReminded(s => ({ ...s, [key]: true })); }}
                          title="הזכר לי כשמתחיל"
                          style={{ ...btnGhost, background: done ? colors.primary : "transparent", color: "#fff", border: "1px solid " + (done ? colors.primary : colors.glassBorder), padding: "8px 14px", fontSize: 13, cursor: "pointer", display: "flex", alignItems: "center", gap: 5, flexShrink: 0 }}>
                          {done ? <BellRing size={13} /> : <Bell size={13} />}
                          {done ? "יזכיר" : "הזכר לי"}
                        </button>}
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
