import { X, Play, Pause, Volume2, VolumeX, Maximize, Minimize, Share2, PictureInPicture2, SkipForward, Settings} from "lucide-react";
import { useEffect, useRef, useState, useCallback } from "react";
import { iosEnterFullscreen } from "./videoFullscreen";
import { bestVariant } from "./videoQuality";
import { t } from "../../i18n";
import { webLiveSources } from "./liveSources";
import { detectTvFromWindow } from "@/theme/tvMode";

// [desk] מחשב עם עכבר: לחיצה על הסרט עוצרת, לחיצה כפולה היא מסך מלא, ויש
// קיצורי מקלדת. בטלפון, בטלוויזיה ובתוך האפליקציה הכול נשאר כמו שהיה.
const IS_TV = (() => { try { return detectTvFromWindow(); } catch { return false; } })();
const DESK = (() => {
  try {
    return !IS_TV && !window.ReactNativeWebView
      && window.matchMedia("(hover: hover) and (pointer: fine)").matches;
  } catch { return false; }
})();
const CTL = "button, [data-ctl]";   // לחיצה כאן שייכת לפקד ולא לסרט
const VOL_KEY = "zv-volume";

// אורך הדילוג, בשניות. היה מוטבע בארבעה מקומות — שני הנגנים, הכיתוב על
// הכפתור והאנימציה — ולכן השאלה "אצלנו זה 10 או 30" לא הייתה ניתנת
// לתשובה בלי לקרוא את כולם. עכשיו יש מקום אחד.
export const SKIP_SECONDS = 10;

// ──────────────────────────────────────────────────────────────
// Native bridge helpers (used when running inside the Android app)
// ──────────────────────────────────────────────────────────────
function postNative(msg) {
  try { window.ReactNativeWebView?.postMessage(JSON.stringify(msg)); } catch {}
}

function setupMediaSession(videoEl, movie) {
  // כל הבלוק ב-try: ב-WebView של חלק מהטלוויזיות ה-API קיים חלקית
  // (למשל בלי MediaMetadata) וזריקה כאן הייתה מפילה את הנגן.
  try {
    if (!("mediaSession" in navigator) || typeof MediaMetadata === "undefined") return;
    const artwork = movie.poster_url
      ? [{ src: movie.poster_url, sizes: "512x512", type: "image/jpeg" }]
      : [];
    navigator.mediaSession.metadata = new MediaMetadata({
      title: movie.title || "ZOVEX",
      artist: movie.year ? String(movie.year) : "",
      artwork,
    });
    const seek = (s) => { try { videoEl.currentTime = Math.max(0, videoEl.currentTime + s); } catch {} };
    navigator.mediaSession.setActionHandler("play", () => videoEl.play().catch?.(() => {}));
    navigator.mediaSession.setActionHandler("pause", () => videoEl.pause());
    navigator.mediaSession.setActionHandler("seekbackward", (d) => seek(-(d?.seekOffset ?? 10)));
    navigator.mediaSession.setActionHandler("seekforward", (d) => seek(d?.seekOffset ?? 10));
    navigator.mediaSession.setActionHandler("stop", () => { videoEl.pause(); videoEl.currentTime = 0; });
    navigator.mediaSession.playbackState = "playing";

    // [ms_state] המצב מתעדכן לאורך הצפייה, לא רק בהתחלה.
    //
    // ‎playbackState‎ נקבע כאן פעם אחת ל-"playing" ולא נגע בו שוב. לכן
    // אחרי עצירה מתוך הנגן, החלון הצף, מגירת ההתראות ובקרת המדיה
    // במסך הנעילה המשיכו להציג "מנגן" — והכפתור שם כבר לא תאם למה
    // שקורה בפועל.
    //
    // ‎setPositionState‎ מזין את סרגל ההתקדמות באותן בקרות; בלעדיו הוא
    // נשאר קפוא גם כשהמצב מתוקן.
    const sync = () => {
      try {
        navigator.mediaSession.playbackState = videoEl.paused ? "paused" : "playing";
      } catch {}
    };
    const syncPos = () => {
      try {
        if (!navigator.mediaSession.setPositionState) return;
        const d = videoEl.duration;
        if (!Number.isFinite(d) || d <= 0) return;   // שידור חי — אין משך
        navigator.mediaSession.setPositionState({
          duration: d,
          playbackRate: videoEl.playbackRate || 1,
          position: Math.min(Math.max(0, videoEl.currentTime || 0), d),
        });
      } catch {}
    };
    videoEl.addEventListener("play", sync);
    videoEl.addEventListener("pause", sync);
    videoEl.addEventListener("ratechange", syncPos);
    videoEl.addEventListener("loadedmetadata", syncPos);
    // לא על כל timeupdate: הוא נורה ארבע פעמים בשנייה, וזו עבודה מיותרת
    // על כל פריים. פעם בשתי שניות מספיק לסרגל שמתעדכן בשניות.
    const posTimer = setInterval(syncPos, 2000);
    videoEl._msCleanup = () => {
      clearInterval(posTimer);
      videoEl.removeEventListener("play", sync);
      videoEl.removeEventListener("pause", sync);
      videoEl.removeEventListener("ratechange", syncPos);
      videoEl.removeEventListener("loadedmetadata", syncPos);
    };
    sync(); syncPos();
  } catch {}
}

function clearMediaSession(videoEl) {
  // [ms_state] מסירים גם את המאזינים שנרשמו, אחרת כל פתיחה של נגן
  // מוסיפה עוד זוג על אותו אלמנט.
  try { videoEl && videoEl._msCleanup && videoEl._msCleanup(); } catch {}
  if (!("mediaSession" in navigator)) return;
  navigator.mediaSession.metadata = null;
  ["play","pause","seekbackward","seekforward","stop"].forEach(a => {
    try { navigator.mediaSession.setActionHandler(a, null); } catch {}
  });
  navigator.mediaSession.playbackState = "none";
}

const spinStyle = `
@keyframes spin { to { transform: rotate(360deg); } }
@keyframes fadeInOut { 0%{opacity:0;transform:translateY(-50%) scale(0.7)} 25%{opacity:1;transform:translateY(-50%) scale(1.1)} 70%{opacity:1} 100%{opacity:0} }
@keyframes fadeUp { from{opacity:0;transform:translateY(10px)} to{opacity:1;transform:translateY(0)} }
@keyframes livePulseDot { 0%,100%{box-shadow:0 0 0 0 rgba(229,9,20,.6)} 50%{box-shadow:0 0 0 6px rgba(229,9,20,0)} }
`;


// ─── helpers ────────────────────────────────────────────────
// שתי צורות שבורות שקיימות בקטלוג בפועל, ושתיהן ניתנות לשחזור ודאי:
//
//   <iframe src="https://…"></iframe>   הודבק קוד ההטמעה במקום הכתובת.
//                                       ב"פאוור קאפל" 7 פרקים שמורים כתובת
//                                       נקייה ו-3 כ-iframe שלם — אותו יעד
//                                       בדיוק, ולכן החילוץ אינו ניחוש.
//   ttps://…                            נבלעה ה-h הראשונה (9 פרקים ב"הכבוד
//                                       של אשרף"). שם זה ניצל במקרה כי זיהוי
//                                       dailymotion מסתכל על הדומיין, אבל
//                                       באותה תקלה בכתובת ישירה אין הצלה.
//
// מנקים בכניסה, כדי שכל ענפי הזיהוי שלמטה יקבלו כתובת אמיתית.
function cleanVideoRef(raw) {
  let v = (raw || "").trim();
  if (!v) return "";
  const iframe = v.match(/<iframe[^>]*\ssrc=["']([^"']+)["']/i);
  if (iframe) v = iframe[1].trim();
  v = v.replace(/^(?:ttps?):\/\//i, m => (m.toLowerCase().startsWith("ttps") ? "https://" : "http://"));
  return v.replace(/&amp;/g, "&");
}

function buildSrc(movie, startTime = 0) {
  const vid = cleanVideoRef(movie.video_id || movie.video_url || "");
  const type = movie.type || "direct";
  const t = Math.max(0, Math.floor(startTime || 0));
  if (!vid) return null;
  if (vid.includes("kaltura.com")) return vid;
  const kalturaMatch = vid.match(/^(\d+)\/(\d+)\/([a-zA-Z0-9_]+)$/);
  if (type === "kaltura" || kalturaMatch) {
    const parts = vid.split("/");
    if (parts.length >= 3)
      return `https://cdnapisec.kaltura.com/p/${parts[0]}/embedPlaykitJs/uiconf_id/${parts[1]}?iframeembed=true&entry_id=${parts[2]}`;
    return null;
  }
  if (type === "youtube" || vid.includes("youtube.com") || vid.includes("youtu.be")) {
    const m = vid.match(/(?:v=|youtu\.be\/)([^&/?]+)/);
    const base = `https://www.youtube.com/embed/${m ? m[1] : vid}?autoplay=1`;
    return t > 0 ? `${base}&start=${t}` : base;
  }
  if (type === "drive" || vid.includes("drive.google.com")) {
    const m = vid.match(/\/d\/([^/?]+)/);
    return `https://drive.google.com/file/d/${m ? m[1] : vid}/preview`;
  }
  if (type === "vimeo" || vid.includes("vimeo.com")) {
    const m = vid.match(/vimeo\.com\/(\d+)/);
    const base = `https://player.vimeo.com/video/${m ? m[1] : vid}?autoplay=1`;
    return t > 0 ? `${base}#t=${t}s` : base;
  }
  if (type === "dailymotion" || vid.includes("dailymotion.com")) {
    const m = vid.match(/(?:video\/|dai\.ly\/)([a-zA-Z0-9]+)/);
    return `https://www.dailymotion.com/embed/video/${m ? m[1] : vid}?autoplay=1`;
  }
  if (type === "streamable" || vid.includes("streamable.com")) {
    const m = vid.match(/streamable\.com\/([a-zA-Z0-9]+)/);
    return `https://streamable.com/e/${m ? m[1] : vid}?autoplay=1`;
  }
  if (type === "rumble" || vid.includes("rumble.com")) {
    const m = vid.match(/(?:embed\/|video\/)([a-zA-Z0-9]+)/);
    return `https://rumble.com/embed/${m ? m[1] : vid}/`;
  }
  if (type === "archive" || vid.includes("archive.org")) {
    const m = vid.match(/archive\.org\/(?:embed|details)\/([^/?]+)/);
    return `https://archive.org/embed/${m ? m[1] : vid}`;
  }
  if (type === "kan" || vid.includes("kan.org.il"))
    return `https://www.kan.org.il/General/Embed.aspx?id=${vid}`;
  if (type === "okru" || vid.includes("ok.ru")) {
    const m = vid.match(/ok\.ru\/video\/(\d+)/);
    return `https://ok.ru/videoembed/${m ? m[1] : vid}`;
  }
  if (type === "telegram" || vid.includes("t.me")) {
    // כל פריט מסוג telegram בקטלוג כבר מגיע עם video_url פתור-מראש (כתובת
    // stream חתומה מהשרת), לא קישור t.me גולמי - אז זה כמעט תמיד מה שקורה כאן.
    if (vid.startsWith("http") && !vid.includes("t.me")) return vid;
    // קישור t.me גולמי (לא אמור לקרות בקטלוג הנוכחי, אבל נשאר כרשת ביטחון):
    // אין יותר בוט-פרוקסי חיצוני שפותר אותו, אז מוצג כ-iframe ישיר של טלגרם.
    const tgId = vid.replace(/^https?:\/\/t\.me\//, "");
    return `https://t.me/${tgId}?embed=1&mode=tme`;
  }
  if (type === "jellyfin") {
    const server = (movie.jellyfin_server || "").replace(/\/$/, "");
    const apiKey = movie.jellyfin_api_key || "";
    return server && vid ? `${server}/web/index.html#!/video?id=${vid}&api_key=${apiKey}` : null;
  }
  return vid.startsWith("http") ? vid : null;
}

function isHlsUrl(src) {
  return src?.includes(".m3u8") || src?.includes("Manifest.ism");
}

// זרם MPEG-TS גולמי של שידור חי: נתיב בלי סיומת (פאנלי IPTV מסוג Xtream:
// ‎/user/pass/12345‎) או ‎.ts‎. דפדפן לא מנגן אותו ב-<video> ו-Shaka לא קורא
// אותו — mpegts.js מפענח אותו בדפדפן של הצופה. רק לשידור חי: קישורי הסרטים
// שלנו (‎/stream/<ערוץ>/<הודעה>‎) גם הם בלי סיומת, והם MP4 רגיל.
export function isRawTsUrl(src) {
  if (!src || isHlsUrl(src)) return false;
  let path;
  try { path = new URL(src, "https://x/").pathname; } catch { return false; }
  const last = path.split("/").filter(Boolean).pop() || "";
  if (/\.ts$/i.test(last)) return true;
  return last !== "" && !last.includes(".");
}

// ── קבצים שהדפדפן לא יודע לפענח את הקול שלהם ────────────────────────────────
//
// חלק מהתוכן מקודד ב-Dolby Digital Plus (ec-3). דפדפנים מסירים בכוונה את
// המפענח של AC-3/E-AC-3 מטעמי רישוי — והם **זורקים את הרצועה בשקט**: הווידאו
// מנגן, אין קול, ואין שום שגיאה. נמדד: 16 מתוך 16 פרקי ונסדיי כאלה.
//
// VLC מנגן אותם כי הוא מביא מפענח Dolby משלו, ולכן בדיקה שם מטעה — הוא ניגן
// אותם כל הזמן, גם כשבאתר לא נשמע כלום.
//
// הפתרון: נתיב /vh/ בשרת, שמגיש HLS עם הווידאו כמו שהוא (`-c:v copy`, אפס
// עומס) והאודיו מומר ל-AAC תוך כדי. אותה גישה שבה נוקטים Jellyfin ו-Plex.
// החתימה זהה (_stream_sig על אותם chat/msg/exp), ולכן ה-?exp=&sig= שכבר
// יש בקישור עובר כמו שהוא.
function audioFixSrc(src) {
  if (!src) return null;
  const m = String(src).match(/^(.*)\/stream\/(-?\d+)\/(\d+)(\?.*)?$/);
  if (!m) return null;                       // לא קישור /stream שלנו
  return `${m[1]}/vh/${m[2]}/${m[3]}/index.m3u8${m[4] || ""}`;
}

// זוכרים לכל פריט שהתגלה כאילם, כדי שבצפייה הבאה נלך ישר ל-HLS ולא נשלם
// שוב את שלוש השניות של הזיהוי.
const SILENT_KEY = "zovex_silent_items";

function loadSilentSet() {
  try { return new Set(JSON.parse(localStorage.getItem(SILENT_KEY) || "[]")); }
  catch { return new Set(); }
}

function rememberSilent(id) {
  if (!id) return;
  try {
    const s = loadSilentSet();
    if (s.has(id)) return;
    s.add(id);
    // תקרה, כדי שהרשימה לא תתפח לאורך שנים
    localStorage.setItem(SILENT_KEY, JSON.stringify([...s].slice(-500)));
  } catch {}
}

// ── קבצים שהדפדפן לא יודע לפענח בכלל (AVI וכו') ─────────────────────────────
//
// חלק מהקטלוג הוא AVI (video/x-msvideo, מכולת RIFF). שום דפדפן לא מנגן AVI
// ב-HTML5 — הוא זורק שגיאת מדיה עם code 4 (MEDIA_ERR_SRC_NOT_SUPPORTED)
// והסרט מת לגמרי ("direct 4"). זה שונה מ"אילם": שם הווידאו כן מנגן. כאן
// הקובץ בכלל לא נפתח, ולכן טעינה חוזרת של אותו קישור תיכשל שוב לנצח.
//
// הפתרון: נתיב /vt/ בשרת, שממיר את הקובץ ל-HLS עם ffmpeg (וידאו+אודיו
// מקודדים ל-H.264/AAC) וה-hls.js שכבר בשימוש מנגן. אותה חתימה בדיוק
// (_stream_sig על אותם chat/msg/exp), ולכן ה-?exp=&sig= עובר כמו שהוא.
function transcodeFixSrc(src) {
  if (!src) return null;
  const m = String(src).match(/^(.*)\/stream\/(-?\d+)\/(\d+)(\?.*)?$/);
  if (!m) return null;                       // לא קישור /stream שלנו
  return `${m[1]}/vt/${m[2]}/${m[3]}/index.m3u8${m[4] || ""}`;
}

// ── מה יש בקובץ, לפי השרת ───────────────────────────────────────────────────
// אותה חתימה של /stream עוברת כמו שהיא, ולכן ה-?exp=&sig= שבקישור תקף גם
// כאן. התשובה נשמרת בשרת ל-6 שעות, כך שהצופה השני של אותו פריט מקבל
// אותה מיד.
// ── למה שואלים יותר מפעם אחת ─────────────────────────────────────────────
//
// נמדד מול השרת החי, על מדגם אקראי מהקטלוג: חלק מהקריאות ל-/vodinfo
// נופלות ב-"Connection reset by peer" אחרי 11.1 שניות — עקבי, אותו זמן
// בדיוק — ואותם פריטים עונים תוך 2-4 שניות בניסיון חוזר. בקרה של ארבע
// משיכות מקטע גדולות במקביל עברה במלואה, כלומר זו לא הרשת ולא העומס.
//
// כשזה נפל, הנגן נפל אחורה ל-/vh בניחוש — ול-AVI ול-MKV בלי Cues זה
// נתיב שאינו יכול לנגן. כלומר תקלת רשת חולפת הפכה פריט תקין ל"לא ניתן
// לנגן". שלושה ניסיונות לפני שמוותרים.
const VODINFO_TRIES = 3;

async function fetchVodInfo(url) {
  for (let i = 0; i < VODINFO_TRIES; i++) {
    try {
      const r = await fetch(url);
      if (r.ok) return await r.json();
      if (r.status >= 400 && r.status < 500) return null;   // תשובה, לא תקלה
    } catch (_) { /* ניתוק — מנסים שוב */ }
    if (i < VODINFO_TRIES - 1) {
      await new Promise(res => setTimeout(res, 700 * (i + 1)));
    }
  }
  return null;
}

function vodInfoSrc(src) {
  if (!src) return null;
  const m = String(src).match(/^(.*)\/stream\/(-?\d+)\/(\d+)(\?.*)?$/);
  if (!m) return null;
  return `${m[1]}/vodinfo/${m[2]}/${m[3]}${m[4] || ""}`;
}

// זוכרים פריט שהתגלה כלא-נתמך, כדי שבצפייה הבאה נלך ישר ל-/vt.
const UNSUPPORTED_KEY = "zovex_unsupported_items";

function loadUnsupportedSet() {
  try { return new Set(JSON.parse(localStorage.getItem(UNSUPPORTED_KEY) || "[]")); }
  catch { return new Set(); }
}

function rememberUnsupported(id) {
  if (!id) return;
  try {
    const s = loadUnsupportedSet();
    if (s.has(id)) return;
    s.add(id);
    localStorage.setItem(UNSUPPORTED_KEY, JSON.stringify([...s].slice(-500)));
  } catch {}
}

function isIframeUrl(src, type) {
  if (!src) return false;
  // "telegram" is intentionally absent: buildSrc routes telegram URLs to either
  // the proxy bot (→ native <video>) or a t.me embed widget (→ iframe via domain check).
  const iframeTypes = ["youtube","drive","vimeo","dailymotion","streamable","rumble","archive","kan","okru","kaltura","jellyfin"];
  if (iframeTypes.includes(type)) return true;
  return ["youtube.com","youtu.be","drive.google.com","vimeo.com","dailymotion.com","streamable.com","rumble.com","archive.org","kan.org.il","ok.ru","t.me","kaltura.com"].some(d => src.includes(d));
}

// ─── "סיום צפייה" ────────────────────────────────────────────
// אם נשארה פחות מדקה עד הסוף (או שנצפו 95%+), נחשב כמי שסיים לצפות —
// גם אם יצא רגע לפני הסוף (כותרות סיום וכו'). במקרה כזה משמרים מיקום 0
// (בלי "המשך צפייה") כדי שהפריט ייחשב כצפייה שהושלמה, לא כצפייה באמצע.
const NEAR_END_SECONDS = 60;
const NEAR_END_RATIO = 0.95;
function reportProgress(onProgressRef, currentTime, duration) {
  if (!duration || !Number.isFinite(duration)) return;
  const finished = (duration - currentTime) <= NEAR_END_SECONDS || (currentTime / duration) >= NEAR_END_RATIO;
  onProgressRef.current?.(finished ? 0 : currentTime, duration);
}

function formatTime(secs) {
  if (!secs || isNaN(secs) || !isFinite(secs)) return "0:00";
  const m = Math.floor(secs / 60);
  const s = Math.floor(secs % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

// כשהשרת המקור (למשל פרוקסי טלגרם) לא שולח Content-Length תקין, הדפדפן
// מדווח duration=Infinity ולא NaN/0 — ואז שורת ההתקדמות "תקועה" על 0/0
// ולא נשמרת התקדמות בכלל. הפונקציה הזו מנסה למצוא משך זמן שמיש גם במקרה כזה,
// דרך טווח ה-seekable שכן מתעדכן תוך כדי הזרמה.
// כשה-moov (טבלת האינדקס של MP4) יושב בסוף הקובץ, הדפדפן חייב למשוך אותו
// מהסוף לפני שהוא יודע את אורך הסרט. בטלפון על רשת איטית זה לוקח זמן, ועד
// שזה קורה `v.currentTime = X` פשוט לא נתפס — הסרט "נשאר איפה שהוא".
// לכן זוכרים את היעד ומחילים אותו ברגע שהנגן מסוגל לקפוץ.
function canSeekNow(v) {
  if (!v || v.readyState < 1) return false;
  try {
    if (v.seekable && v.seekable.length > 0) return true;
  } catch {}
  return Number.isFinite(v.duration) && v.duration > 0;
}

export function seekTo(v, target) {
  if (!v || !Number.isFinite(target) || target < 0) return false;
  if (canSeekNow(v)) {
    try { v.currentTime = target; return true; } catch {}
    return false;
  }
  // עוד לא אפשר — נזכור ונבצע כשאפשר, ולא נשתוק
  const apply = () => {
    if (!canSeekNow(v)) return;
    try { v.currentTime = target; } catch {}
    v.removeEventListener("loadedmetadata", apply);
    v.removeEventListener("durationchange", apply);
    v.removeEventListener("canplay", apply);
    v.removeEventListener("progress", apply);
  };
  v.addEventListener("loadedmetadata", apply);
  v.addEventListener("durationchange", apply);
  v.addEventListener("canplay", apply);
  v.addEventListener("progress", apply);
  return false;
}

function getUsableDuration(v) {
  if (!v) return 0;
  if (Number.isFinite(v.duration) && v.duration > 0) return v.duration;
  try {
    if (v.seekable && v.seekable.length > 0) {
      const end = v.seekable.end(v.seekable.length - 1);
      if (Number.isFinite(end) && end > 0) return end;
    }
  } catch {}
  return 0;
}

// video.js ו-shaka-player מוגשים כקבצים סטטיים מהאתר שלנו עצמו (public/vendor)
// ולא מ-CDN חיצוני (unpkg/cdnjs) - כי אם ה-CDN החיצוני איטי/חסום ברשת של
// המשתמש, הנגן היה נתקע על "טוען..." לנצח בלי שום הודעת שגיאה, גם כשקישור
// השידור עצמו עולה מיידית בכל מקום אחר. VENDOR_BASE מצביע לתיקייה הזו.
const VENDOR_BASE = (import.meta.env.BASE_URL || "/") + "vendor/";

function loadScripts(urls) {
  return Promise.all(urls.map(url => new Promise((resolve, reject) => {
    if (document.querySelector(`script[src="${url}"]`)) { resolve(); return; }
    const s = document.createElement("script");
    let done = false;
    const finish = ok => { if (done) return; done = true; ok ? resolve() : reject(new Error("script load failed: " + url)); };
    // בלי timeout, כישלון רשת שקט (לא onerror, סתם תקוע) היה תוקע את הנגן
    // לצמיתות בלי שום משוב למשתמש - 8 שניות מספיק נדיב לקובץ סטטי מהשרת שלנו.
    const timer = setTimeout(() => finish(false), 8000);
    s.src = url;
    s.onload = () => { clearTimeout(timer); finish(true); };
    s.onerror = () => { clearTimeout(timer); finish(false); };
    document.head.appendChild(s);
  })));
}

function loadStyles(urls) {
  urls.forEach(url => {
    if (!document.querySelector(`link[href="${url}"]`)) {
      const l = document.createElement("link");
      l.rel = "stylesheet"; l.href = url;
      document.head.appendChild(l);
    }
  });
}

// ─── Skip animation ───────────────────────────────────────────
function SkipAnim({ side }) {
  if (!side) return null;
  return (
    <div style={{
      position: "absolute", top: "40%",
      [side === "forward" ? "right" : "left"]: "6%",
      transform: "translateY(-50%)", pointerEvents: "none", zIndex: 20,
      animation: "fadeInOut 0.7s ease forwards"
    }}>
      <div style={{
        background: "rgba(0,0,0,0.55)", backdropFilter: "blur(8px)",
        borderRadius: 30, padding: "16px 26px",
        display: "flex", flexDirection: "column", alignItems: "center", gap: 4,
        border: "1px solid rgba(255,255,255,0.18)"
      }}>
        <span style={{ fontSize: 26, color: "#fff" }}>{side === "forward" ? "▶▶" : "◀◀"}</span>
        <span style={{ fontSize: 13, color: "#fff", fontWeight: 700 }}>
          {side === "forward" ? `+${SKIP_SECONDS}` : `-${SKIP_SECONDS}`} שניות
        </span>
      </div>
    </div>
  );
}

// ─── Top bar (X + title + share) ─────────────────────────────
function TopBar({ title, episode, onClose, visible }) {
  const handleShare = () => {
    try { navigator.share?.({ title, url: window.location.href }); } catch {}
  };
  return (
    <div style={{
      position: "absolute", top: 0, left: 0, right: 0, zIndex: 30,
      padding: "14px 16px 40px",
      background: "linear-gradient(to bottom, rgba(0,0,0,0.82) 0%, transparent 100%)",
      display: "flex", alignItems: "flex-start", justifyContent: "space-between",
      direction: "rtl",
      opacity: visible ? 1 : 0,
      transition: "opacity 0.3s",
      pointerEvents: visible ? "auto" : "none",
    }}>
      {/* X button — right side (RTL) */}
      <button
        onClick={(e) => { e.stopPropagation(); onClose(); }}
        title={DESK ? "סגירה" : undefined}
        style={{
          background: "rgba(18,19,23,0.6)", border: "1px solid rgba(255,255,255,0.13)", color: "#fff",
          width: 46, height: 46, borderRadius: "50%",
          cursor: "pointer", padding: 0, lineHeight: 1,
          display: "flex", alignItems: "center", justifyContent: "center",
          WebkitTapHighlightColor: "transparent", outline: "none",
        }}
      >
        <X size={23} strokeWidth={2.4} />
      </button>

      {/* title — center */}
      <div style={{ flex: 1, textAlign: "center", paddingTop: 2 }}>
        <div style={{ color: "#fff", fontSize: 18, fontWeight: 700, textShadow: "0 1px 6px rgba(0,0,0,0.9)" }}>
          {title}
        </div>
        {episode && (
          <div style={{ color: "rgba(255,255,255,0.7)", fontSize: 13.5, marginTop: 2 }}>
            {episode}
          </div>
        )}
      </div>

      {/* share — left side */}
      <button
        onClick={handleShare}
        style={{
          background: "rgba(18,19,23,0.6)", border: "1px solid rgba(255,255,255,0.13)", color: "#fff",
          width: 46, height: 46, borderRadius: "50%",
          cursor: "pointer", padding: 0, lineHeight: 1,
          display: "flex", alignItems: "center", justifyContent: "center",
          WebkitTapHighlightColor: "transparent", outline: "none",
        }}
      >
        <Share2 size={20} strokeWidth={2} />
      </button>
    </div>
  );
}

// ─── Bottom controls bar ──────────────────────────────────────
function BottomBar({ videoRef, onSkip, visible, isLive = false, videoReady, menuOpen, setMenuOpen, knownDuration = 0, fsRef }) {
  const [volume, setVolume] = useState(1);
  const [hover, setHover] = useState(null);   // [desk] הזמן שמתחת לעכבר
  const [playing, setPlaying] = useState(true);
  const [muted, setMuted] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [dragging, setDragging] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [pipSupported, setPipSupported] = useState(false);
  const progressRef = useRef(null);
  // סיבת הכישלון של מסך מלא, מוצגת למשתמש. קודם כל כשל נבלע ב-catch
  // ריק, וזה בדיוק מה שנראה כמו "הכפתור לא עושה כלום".
  const [fsError, setFsError] = useState("");
  const fsBusy = useRef(0);
  const wasPlayingRef = useRef(true);
  // הטיימרים נשמרים כדי לבטל אותם: בלעדיהם טיימר של כישלון קודם היה
  // מוחק הודעה חדשה שנכתבה שנייה לפניו, והמשתמש היה רואה הבהוב ותו לא.
  const fsMsgTimer = useRef(null);
  const fsCheckTimer = useRef(null);
  // נדלק מ-webkitbeginfullscreen. בלעדיו בדיקת "המכשיר דחה" הייתה נורית
  // גם כשהמשתמש נכנס ויצא בתוך שנייה וחצי, ומאשימה את המכשיר לשווא.
  const fsEntered = useRef(false);
  // נגיעה בפס לפני שהאורך ידוע — נשמרת כאן ומוחלת כשהאורך מגיע
  const pendingRatio = useRef(null);

  useEffect(() => {
    setPipSupported(!!(document.pictureInPictureEnabled || document.webkitSupportsPresentationMode));
    // webkitFullscreenElement נבדק גם הוא: באייפד ובספארי במק אין
    // document.fullscreenElement, ובלעדיו הכפתור נשאר על "הגדל" גם
    // כשהנגן כבר במסך מלא.
    const onFs = () => setIsFullscreen(
      !!(document.fullscreenElement || document.webkitFullscreenElement));
    document.addEventListener("fullscreenchange", onFs);
    document.addEventListener("webkitfullscreenchange", onFs);
    return () => {
      document.removeEventListener("fullscreenchange", onFs);
      document.removeEventListener("webkitfullscreenchange", onFs);
    };
  }, []);

  // ── מצב מסך מלא באייפון ───────────────────────────────────────────────
  //
  // באייפון המצב מדווח **על אלמנט הווידאו** ולא על המסמך:
  // ‎webkitDisplayingFullscreen‎ עם האירועים ‎webkitbeginfullscreen‎ ו-
  // ‎webkitendfullscreen‎. ‎document.fullscreenElement‎ ו-
  // ‎fullscreenchange‎ לעולם אינם נורים שם, ולכן ה-state היה נשאר false
  // והכפתור הציג "הגדל" גם בזמן שהסרט רץ במסך מלא.
  //
  // ביציאה ממסך מלא iOS עוצר לפעמים את הווידאו. אם הוא ניגן קודם —
  // ממשיכים. זה "הנגן נתקע אחרי יציאה ממסך מלא".
  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;
    const onBegin = () => { fsEntered.current = true; setIsFullscreen(true); };
    const onEnd = () => {
      setIsFullscreen(false);
      if (!v.paused) return;
      if (wasPlayingRef.current) v.play().catch(() => {});
    };
    v.addEventListener("webkitbeginfullscreen", onBegin);
    v.addEventListener("webkitendfullscreen", onEnd);
    return () => {
      v.removeEventListener("webkitbeginfullscreen", onBegin);
      v.removeEventListener("webkitendfullscreen", onEnd);
    };
    // videoReady הוא הטריגר: ה-<video> נוצר ב-createElement אחרי הרנדר,
    // ובלעדיו האפקט היה רץ כשעוד אין למה להאזין.
  }, [videoRef, videoReady]);

  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;
    // סנכרון מיידי — אם המטא-דאטה כבר נטענה עד שהגענו לכאן (למשל וידאו שנטען
    // מהר), נקבל את הערכים הנוכחיים במקום לחכות לאירוע שכבר לא יקרה שוב
    // knownDuration = האורך האמיתי של הסרט, כפי שהשרת קרא אותו מהקובץ.
    //
    // בהמרה זורמת (/vt) הרשימה גדלה תוך כדי, ולכן הנגן יודע רק כמה כבר
    // הומר — ומציג 0:00 / 0:00 בהתחלה ואז אורך שמטפס. זה מה שדוד ראה.
    // כשיש אורך אמיתי הוא מנצח, כי הוא נכון מהשנייה הראשונה.
    const syncDuration = () => {
      const d = Math.max(getUsableDuration(v), knownDuration || 0);
      if (d > 0) setDuration(d);
    };
    syncDuration();
    if (v.currentTime) setCurrentTime(v.currentTime);
    setPlaying(!v.paused);
    const onTime = () => { if (!dragging) setCurrentTime(v.currentTime); syncDuration(); };
    const onMeta = () => syncDuration();
    const onPlay = () => setPlaying(true);
    const onPause = () => setPlaying(false);
    const onVol = () => { setMuted(v.muted); setVolume(v.volume); };
    onVol();
    v.addEventListener("volumechange", onVol);
    v.addEventListener("timeupdate", onTime);
    v.addEventListener("loadedmetadata", onMeta);
    v.addEventListener("durationchange", onMeta);
    v.addEventListener("progress", onMeta);
    v.addEventListener("play", onPlay);
    v.addEventListener("pause", onPause);
    // גיבוי: כמה שרתי הזרמה (למשל פרוקסי טלגרם) לא שולחים Content-Length
    // ולכן loadedmetadata/durationchange לא תמיד מגיעים בזמן — פולינג קצר
    // כרשת ביטחון עד שיש משך זמן שמיש.
    const poll = duration > 0 ? null : setInterval(syncDuration, 500);
    return () => {
      v.removeEventListener("volumechange", onVol);
      v.removeEventListener("timeupdate", onTime);
      v.removeEventListener("loadedmetadata", onMeta);
      v.removeEventListener("durationchange", onMeta);
      v.removeEventListener("progress", onMeta);
      v.removeEventListener("play", onPlay);
      v.removeEventListener("pause", onPause);
      if (poll) clearInterval(poll);
    };
    // videoReady משמש כטריגר: הוא הופך ל-true בדיוק כשה-<video> האמיתי נוצר
    // ונשמר ב-ref — כך שהאפקט הזה רץ שוב ברגע שיש בפועל מה להאזין לו, ולא
    // "מפספס" את האירועים כי הוא רץ מוקדם מדי (לפני שהאלמנט קיים).
  }, [videoRef, dragging, videoReady, duration, knownDuration]);

  const togglePlay = () => {
    const v = videoRef.current;
    if (!v) return;
    v.paused ? v.play() : v.pause();
  };

  const toggleMute = () => {
    const v = videoRef.current;
    if (!v) return;
    v.muted = !v.muted;
    setMuted(v.muted);
  };

  const seek = useCallback((e, commit = true) => {
    const v = videoRef.current;
    const bar = progressRef.current;
    if (!v || !bar) return;
    const rect = bar.getBoundingClientRect();
    const raw = (e.clientX ?? e.touches?.[0]?.clientX ?? e.changedTouches?.[0]?.clientX);
    if (!Number.isFinite(raw)) return;
    const ratio = Math.max(0, Math.min(1, (raw - rect.left) / rect.width));
    // כאן נבלעה הנגיעה: כל עוד האורך אינו ידוע (‎moov בסוף קובץ גדול על רשת
    // איטית — בטלפון זה שניות ארוכות) התנאי הקודם עשה return, והמשתמש נגע
    // בפס ושום דבר לא קרה. עכשיו זוכרים את היחס ומחילים אותו ברגע שהאורך
    // מגיע, אז הנגיעה אף פעם לא הולכת לאיבוד.
    if (!duration) {
      pendingRatio.current = ratio;
      return;
    }
    pendingRatio.current = null;
    const target = ratio * duration;
    if (commit) seekTo(v, target);
    setCurrentTime(target);
  }, [videoRef, duration]);

  // היחס שנשמר בזמן שהאורך לא היה ידוע — מוחל ברגע שהוא נודע
  useEffect(() => {
    if (!duration || pendingRatio.current == null) return;
    const v = videoRef.current;
    const target = pendingRatio.current * duration;
    pendingRatio.current = null;
    if (v) { seekTo(v, target); setCurrentTime(target); }
  }, [duration, videoRef]);

  // שחרור הגרירה חייב להיות על החלון ולא על הפס: מי שמתחיל לגרור ומרים את
  // האצבע מחוץ לפס לא מפעיל onMouseUp/onTouchEnd של הפס, dragging נשאר
  // true — ואז הפס מפסיק לעקוב אחרי הסרט ונראה תקוע.
  useEffect(() => {
    if (!dragging) return;
    // [desk] בעכבר גוררים גם מחוץ לפס, והסרט קופץ פעם אחת — בשחרור.
    const move = (e) => seek(e, false);
    const stop = (e) => {
      if (DESK && e.type === "mouseup") seek(e);
      setDragging(false);
    };
    if (DESK) window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", stop);
    window.addEventListener("touchend", stop);
    window.addEventListener("touchcancel", stop);
    return () => {
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", stop);
      window.removeEventListener("touchend", stop);
      window.removeEventListener("touchcancel", stop);
    };
  }, [dragging, seek]);

  // ── מסך מלא ───────────────────────────────────────────────────────────
  //
  // ההסבר המלא ובחירת המסלולים — ב-videoFullscreen.js. כאן רק השימוש:
  // כל כישלון מדווח למשתמש ולקונסול, ואינו נבלע.
  const showFsError = (why) => {
    if (!why) return;
    console.warn("[zovex][fullscreen]", why);
    setFsError(why);
    if (fsMsgTimer.current) clearTimeout(fsMsgTimer.current);
    fsMsgTimer.current = setTimeout(() => setFsError(""), 4000);
  };

  const goFullscreen = () => {
    // הגנה מלחיצה כפולה: שתי כניסות רצופות למסך מלא באייפון משאירות
    // את הנגן במצב ביניים שממנו הוא לא יוצא.
    const now = Date.now();
    if (now - fsBusy.current < 600) return;
    fsBusy.current = now;

    const v = videoRef.current;
    if (v) wasPlayingRef.current = !v.paused;
    const inApp = !!window.ReactNativeWebView;
    const docFs = !!(document.fullscreenElement || document.webkitFullscreenElement);
    const iosFs = !!(v && v.webkitDisplayingFullscreen);
    const currentlyFs = docFs || iosFs || (inApp && isFullscreen);

    if (currentlyFs) {
      if (docFs) (document.exitFullscreen || document.webkitExitFullscreen)?.call(document);
      // יציאה באייפון היא על הווידאו, לא על המסמך.
      if (iosFs && typeof v.webkitExitFullscreen === "function") {
        try { v.webkitExitFullscreen(); } catch {}
      }
      setIsFullscreen(false);
      postNative({ type: "fullscreen", enter: false });
      return;
    }

    postNative({ type: "fullscreen", enter: true });
    if (inApp) {
      setIsFullscreen(true);
      return;
    }

    // מסך מלא על המיכל שלנו ולא על הווידאו — כך הפקדים שלנו נשארים
    // גלויים. זה המסלול של אנדרואיד, דסקטופ ואייפד, והוא לא משתנה.
    const el = v?.closest("[data-cvp]") || document.documentElement;
    const req = el.requestFullscreen || el.webkitRequestFullscreen;
    if (req) {
      let p;
      try {
        p = req.call(el);
      } catch (e) {
        showFsError(iosEnterFullscreen(v) || "");
        return;
      }
      // Promise שנדחה בלי catch אינו מגיע לשום מקום, וזה היה חלק
      // מהשקט. אם הבקשה נדחתה — מנסים את מסלול הווידאו לפני שמוותרים.
      if (p && typeof p.catch === "function") {
        p.catch((e) => {
          console.warn("[zovex][fullscreen] requestFullscreen נדחה:", e?.name || e);
          showFsError(iosEnterFullscreen(v) || "");
        });
      }
      return;
    }

    // אין Fullscreen API על אלמנטים: אייפון.
    const why = iosEnterFullscreen(v);
    if (why) {
      showFsError(why);
      return;
    }
    // הכניסה היא אסינכרונית. אם אחרי שנייה וחצי הווידאו עדיין אינו
    // במסך מלא, הבקשה נדחתה בשקט ועדיף לומר זאת מאשר להשאיר את
    // המשתמש מול כפתור שלא עשה כלום. הבדיקה הזו אינה הפעולה עצמה
    // ולכן אינה תלויה בהרשאת הלחיצה.
    fsEntered.current = false;
    if (fsCheckTimer.current) clearTimeout(fsCheckTimer.current);
    fsCheckTimer.current = setTimeout(() => {
      // fsEntered מכסה את המקרה שבו המשתמש נכנס ויצא בתוך שנייה וחצי:
      // בלעדיו הבדיקה הייתה מאשימה את המכשיר בדחייה שלא קרתה.
      if (fsEntered.current) return;
      if (videoRef.current && !videoRef.current.webkitDisplayingFullscreen) {
        showFsError("המכשיר דחה את הבקשה למסך מלא");
      }
    }, 1500);
  };

  // [desk] שכבת הפקדים מפעילה את אותו מסך מלא בלחיצה כפולה ובמקש F
  if (fsRef) fsRef.current = goFullscreen;

  const goPip = async () => {
    const v = videoRef.current;
    if (!v) return;
    try {
      if (document.pictureInPictureElement) {
        await document.exitPictureInPicture();
      } else {
        await v.requestPictureInPicture();
      }
    } catch {}
  };

  // ── מהירות הפעלה ──────────────────────────────────────────────────────
  // מוחלת ישירות על אלמנט הווידאו. נשמרת ב-state כדי שהחלון יסמן את
  // הנבחרת, ומוחלת מחדש כש-videoReady משתנה — מעבר לפרק הבא יוצר אלמנט
  // חדש שה-playbackRate שלו מתאפס לאחד.
  const RATES = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2];
  const [rate, setRate] = useState(1);
  // מצב התפריט מוחזק בשכבת הפקדים, כדי שהיא תדע לא להסתיר את הסרגל.
  const rateOpen = !!menuOpen;
  const setRateOpen = v => setMenuOpen(typeof v === 'function' ? v(rateOpen) : v);
  useEffect(() => {
    const v = videoRef.current;
    if (v) { try { v.playbackRate = rate; } catch {} }
  }, [rate, videoRef, videoReady]);

  // ניקוי הטיימרים בפירוק הרכיב: מעבר לפרק הבא מפרק את הסרגל, וטיימר
  // ששורד אותו קורא ל-setState על רכיב שכבר אינו קיים.
  useEffect(() => () => {
    if (fsMsgTimer.current) clearTimeout(fsMsgTimer.current);
    if (fsCheckTimer.current) clearTimeout(fsCheckTimer.current);
  }, []);

  const progress = duration ? (currentTime / duration) * 100 : 0;

  return (
    <div style={{
      position: "absolute", bottom: 0, left: 0, right: 0, zIndex: 30,
      padding: "40px 20px 20px",
      background: "linear-gradient(to top, rgba(0,0,0,0.55) 0%, transparent 100%)",
      transition: "opacity 0.3s",
      opacity: visible ? 1 : 0,
      pointerEvents: visible ? "auto" : "none",
      // כיוון קבוע ולא יורש מהדף: מעבר לאנגלית הופך את כיוון הפריסה
      // ומזיז פקדים שמוקמו בהנחת ימין-לשמאל. הנגן לא אמור להשתנות עם השפה.
      direction: "ltr",
    }}>
      {/* הודעת כישלון של מסך מלא. בלעדיה הכישלון נראה כמו כפתור מת:
          המשתמש לוחץ, כלום לא קורה, ואין שום רמז למה. */}
      {fsError && (
        <div style={{ direction: "rtl", textAlign: "center", marginBottom: 8,
                      background: "rgba(0,0,0,0.75)", color: "#ffd9d9",
                      border: "1px solid rgba(224,16,25,0.55)", borderRadius: 99,
                      padding: "7px 12px", fontSize: 13 }}>
          {fsError}
        </div>
      )}

      {/* progress bar — לא רלוונטי בשידור חי */}
      {!isLive && (
        <div style={{ marginBottom: 8, padding: "16px 0", cursor: "pointer",
                      touchAction: "none" }}
          ref={progressRef}
          data-ctl
          onClick={DESK ? undefined : (e) => seek(e)}
          onMouseDown={(e) => { if (DESK && e.button) return; setDragging(true); seek(e, !DESK); }}
          onMouseMove={(e) => {
            if (!DESK) { if (dragging) seek(e); return; }
            const r = e.currentTarget.getBoundingClientRect();
            setHover(Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)));
          }}
          onMouseLeave={() => setHover(null)}
          onMouseUp={DESK ? undefined : () => setDragging(false)}
          onTouchStart={(e) => { setDragging(true); seek(e); }}
          onTouchMove={(e) => { if (dragging) seek(e); }}
          onTouchEnd={() => setDragging(false)}
        >
          <div style={{ width: "100%", height: 7, background: "rgba(255,255,255,0.27)", borderRadius: 9, position: "relative" }}>
            {DESK && hover !== null && duration > 0 && (
              <span style={{ position: "absolute", bottom: 18, left: `${hover * 100}%`, transform: "translateX(-50%)",
                             background: "rgba(18,19,23,0.95)", color: "#fff", fontSize: 13, fontWeight: 700,
                             padding: "4px 10px", borderRadius: 99, whiteSpace: "nowrap", pointerEvents: "none" }}>
                {formatTime(hover * duration)}
              </span>
            )}
            <div style={{ position: "absolute", top: 0, left: 0, height: "100%", width: `${progress}%`, background: "#E01019", borderRadius: 9 }} />
            <div style={{ position: "absolute", top: "50%", left: `${progress}%`, transform: "translate(-50%,-50%)", width: 19, height: 19, borderRadius: "50%", background: "#fff", boxShadow: "0 0 0 3px rgba(224,16,25,0.45)" }} />
          </div>
        </div>
      )}

      {/* bottom row: mute + time/LIVE + fullscreen */}
      <div data-ctl style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div style={{ display: "flex", alignItems: "center", gap: DESK ? 12 : 16 }}>
          {DESK && (
            <button onClick={togglePlay} style={iconBtn} title={playing ? "עצירה (רווח)" : "ניגון (רווח)"}>
              {playing ? <Pause size={19} fill="#fff" /> : <Play size={19} fill="#fff" />}
            </button>
          )}
          <button onClick={toggleMute} style={iconBtn} title={DESK ? (muted ? "החזרת הקול (M)" : "השתקה (M)") : undefined}>
            {muted ? <VolumeX size={19} /> : <Volume2 size={19} />}
          </button>
          {DESK && (
            <input type="range" min="0" max="100" value={muted ? 0 : Math.round(volume * 100)} tabIndex={-1}
              aria-label="עוצמת הקול"
              onChange={(e) => changeVolume(videoRef.current, e.target.value / 100)}
              style={{ width: 92, accentColor: "#E01019", cursor: "pointer" }} />
          )}
          {isLive ? (
            <span style={{ display: "flex", alignItems: "center", gap: 6, color: "#fff", fontSize: 12, fontWeight: 900 }}>
              <span style={{ width: 8, height: 8, borderRadius: "50%", background: "#e50914", display: "inline-block", animation: "livePulseDot 1.5s ease-in-out infinite" }} />
              LIVE
            </span>
          ) : (
            <span style={{ color: "rgba(255,255,255,0.9)", fontSize: 14, fontWeight: 600, whiteSpace: "nowrap" }}>
              {formatTime(currentTime)} / {formatTime(duration)}
            </span>
          )}
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8, position: "relative" }}>
          {!isLive && (
            <button onClick={e => { e.stopPropagation(); setRateOpen(o => !o); }} style={iconBtn} title={t("player.speed")}>
              <Settings size={19} />
              {rate !== 1 && (
                <span style={{ position: "absolute", bottom: 1, left: "50%", transform: "translateX(-50%)",
                               fontSize: 9, fontWeight: 800, color: "#FF6A6B", letterSpacing: -0.3 }}>
                  {rate}x
                </span>
              )}
            </button>
          )}
          {rateOpen && !isLive && (
            <div style={{ position: "absolute", bottom: 50, right: 0, zIndex: 60, minWidth: 170,
                          background: "rgba(18,19,23,0.97)", borderRadius: 26, padding: "14px 10px",
                          border: "1px solid rgba(255,255,255,0.13)", boxShadow: "0 24px 50px -10px #000", direction: "rtl" }}>
              <div style={{ color: "#9aa0a6", fontSize: 12, padding: "2px 10px 8px", textAlign: "right" }}>
                {t("player.speed")}
              </div>
              {RATES.map(r => (
                <div key={r} onClick={e => { e.stopPropagation(); setRate(r); setRateOpen(false); }}
                  style={{ display: "flex", alignItems: "center", justifyContent: "space-between",
                           gap: 10, padding: "9px 14px", borderRadius: 99, cursor: "pointer",
                           fontSize: 15, color: r === rate ? "#FF6A6B" : "#e8eaed",
                           fontWeight: r === rate ? 700 : 400,
                           background: r === rate ? "rgba(224,16,25,.2)" : "transparent" }}>
                  <span>{r === 1 ? t("player.speedNormal") : r + "x"}</span>
                  <span>{r === rate ? "✓" : ""}</span>
                </div>
              ))}
            </div>
          )}
          {pipSupported && (
            <button onClick={goPip} style={iconBtn} title={DESK ? "חלון צף" : "Picture in Picture"}>
              <PictureInPicture2 size={19} />
            </button>
          )}
          <button onClick={goFullscreen} style={iconBtn}
            title={DESK ? (isFullscreen ? "יציאה ממסך מלא (F)" : "מסך מלא (F)") : undefined}>
            {isFullscreen ? <Minimize size={19} /> : <Maximize size={19} />}
          </button>
        </div>
      </div>
    </div>
  );
}

// [desk] עוצמה נשמרת בין סרטים. מעל אפס היא גם מבטלת השתקה.
function changeVolume(v, val) {
  if (!v) return 0;
  const x = Math.round(Math.max(0, Math.min(1, val)) * 100) / 100;
  v.volume = x;
  v.muted = x === 0;
  try { if (x > 0) localStorage.setItem(VOL_KEY, String(x)); } catch {}
  return x;
}

const iconBtn = {
  background: "rgba(18,19,23,0.6)", border: "1px solid rgba(255,255,255,0.13)", color: "#fff",
  width: 44, height: 44, borderRadius: "50%", cursor: "pointer",
  display: "flex", alignItems: "center", justifyContent: "center",
  position: "relative", flexShrink: 0,
  WebkitTapHighlightColor: "transparent",
};

// [player_skin] כפתורי המרכז — עיגול כהה שקוף במקום אייקון עירום.
//
// קודם הם היו ‎background: none‎, כלומר אייקון לבן ישירות על הווידאו.
// בסצנה בהירה הוא נבלע, ובסצנה כהה הוא נראה מרחף בלי גבול. עיגול כהה
// עם טשטוש נותן ניגוד קבוע בלי קשר למה שמתנגן מאחור — זה מה שנגני
// הסטרימינג הגדולים עושים, ומאותה סיבה.
//
// הטשטוש עם נפילה חזרה: ‎backdrop-filter‎ אינו נתמך בכל מנוע, ואז
// נשאר רקע כהה אטום למחצה שעדיין עושה את העבודה.
const centerBtn = {
  background: "rgba(18,19,23,0.6)",
  backdropFilter: "blur(10px) saturate(140%)",
  WebkitBackdropFilter: "blur(10px) saturate(140%)",
  border: "1px solid rgba(255,255,255,0.14)",
  color: "#fff",
  width: 56, height: 56, borderRadius: "50%", cursor: "pointer",
  display: "flex", alignItems: "center", justifyContent: "center",
  position: "relative", flexShrink: 0,
  transition: "transform .15s ease, background .2s ease",
  WebkitTapHighlightColor: "transparent",
  outline: "none",
};

// כפתור הנגינה גדול יותר ונושא את צבע ההדגשה — הוא הפעולה הראשית,
// ושאר הכפתורים משניים לו.
const playBtn = {
  ...centerBtn,
  width: 84, height: 84,
  // כמו משולש הנגינה בלוגו: שחור עם טבעת אור אדומה
  background: "rgba(8,8,10,0.72)",
  border: "2px solid #F0242B",
  boxShadow: "0 0 24px -4px rgba(224,16,25,0.55)",
};

// ─── אייקון הדילוג ─────────────────────────────────────────────
//
// המספר יושב **בתוך אותו SVG** ולא כ-span ממוקם מעליו. הגרסה הקודמת
// הייתה אייקון Lucide בעובי 1.8 עם <span> ב-top:54% ובגודל 10px, וזה
// נראה רע משתי סיבות שאפשר למדוד: המספר לא היה במרכז (54% אינו מרכז
// המעגל של האייקון, שמצויר סביב 12,12 ב-viewBox של 24), והוא היה קטן
// מדי ביחס לקו הדק. כאן שניהם באותה מערכת קואורדינטות, ולכן המרכוז
// מדויק בכל גודל.
//
// הגאומטריה: מעגל ברדיוס 16 סביב (24,24), עם פער של 60° בחלק העליון.
// הקשת נמשכת 300° ומסתיימת בדיוק בראש המעגל (24,8), ושם — כי המשיק
// שלה שם אופקי — מונח ראש החץ. כיוון "אחורה" הוא שיקוף אופקי של אותה
// צורה, כך שאין שתי גאומטריות שיכולות להיפרד זו מזו.
function SkipIcon({ dir = "forward", seconds = 10, size = 44 }) {
  const arrow = (
    <g>
      <path d="M 37.86 16 A 16 16 0 1 1 24 8" stroke="currentColor"
            strokeWidth="3" strokeLinecap="round" fill="none" />
      <path d="M 24 3.5 L 30.5 8 L 24 12.5 Z" fill="currentColor" />
    </g>
  );
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none"
         color="#fff" aria-hidden="true">
      {dir === "back"
        ? <g transform="scale(-1,1) translate(-48,0)">{arrow}</g>
        : arrow}
      {/* dominantBaseline אינו אחיד בין דפדפנים, ולכן המרכוז האנכי נעשה
          ב-y מחושב ולא בתכונה — 27.5 ב-viewBox של 48 הוא מרכז אופטי
          למשפחת הגופנים הזו. */}
      <text x="24" y="27.5" textAnchor="middle" fill="currentColor"
            fontFamily="Arial, Helvetica, sans-serif"
            fontSize="13" fontWeight="700">{seconds}</text>
    </svg>
  );
}

// ─── כפתור "הפרק הבא" ──────────────────────────────────────────
// מופיע כש-5 דקות או פחות נשארו לסוף הפרק, ונעלם אם חוזרים אחורה מעבר לזה.
// לא עובר אוטומטית - רק מציג כפתור, הצפייה בפרק הבא היא בחירה של הצופה.
const NEXT_EPISODE_THRESHOLD_SECS = 300;
function NextEpisodeButton({ videoRef, onNext, label, videoReady }) {
  const [show, setShow] = useState(false);

  useEffect(() => {
    const v = videoRef.current;
    if (!v || !onNext) return;
    const check = () => {
      const dur = getUsableDuration(v);
      const remaining = dur - v.currentTime;
      setShow(dur > 0 && remaining > 0 && remaining <= NEXT_EPISODE_THRESHOLD_SECS);
    };
    check();
    v.addEventListener("timeupdate", check);
    return () => v.removeEventListener("timeupdate", check);
    // videoReady משמש כטריגר: הופך ל-true בדיוק כשה-<video> האמיתי נוצר ונשמר
    // ב-ref, כך שהאפקט הזה לא "מפספס" לרוץ לפני שיש בכלל למה להאזין (אותה
    // בעיה שכבר נפתרה ב-BottomBar/ControlsLayer עם אותו pattern בדיוק).
  }, [videoRef, onNext, videoReady]);

  if (!onNext || !show) return null;

  return (
    <button
      onClick={(e) => { e.stopPropagation(); onNext(); }}
      style={{
        position: "absolute", bottom: 96, right: 16, zIndex: 30,
        background: "linear-gradient(168deg,#FAFBFC 0%,#CDD0D7 38%,#A8ABB4 62%,#DFE1E6 100%)", color: "#0C0C0E", border: "none",
        borderRadius: 999, padding: "14px 24px", fontSize: 15, fontWeight: 800,
        cursor: "pointer", display: "flex", alignItems: "center", gap: 8,
        backdropFilter: "blur(6px)", fontFamily: "inherit",
      }}
    >
      <SkipForward size={18} fill="#D40C16" color="#D40C16" />
      {label ? `הפרק הבא: ${label}` : "הפרק הבא"}
    </button>
  );
}

// ─── Controls wrapper (auto-hide) ─────────────────────────────
// FIX: לחיצה על כל מקום במסך (לא רק ה-div) מפעילה/מעצירה + מציגה כפתורים
function ControlsLayer({ videoRef, title, episode, onClose, onSkip, skipAnim, isLive = false, videoReady, onNextEpisode, nextEpisodeLabel, knownDuration = 0, loading = false }) {
  const [visible, setVisible] = useState(true);
  // תפריט פתוח (מהירות הפעלה) מחזיק את הפקדים על המסך. בלעדיו הטיימר
  // של 3.5 שניות היה מכבה את הסרגל בדיוק כשפותחים את ההגדרות, והיה צריך
  // ללחוץ שוב על המסך רק כדי לראות אותן.
  const [menuOpen, setMenuOpen] = useState(false);
  const timer = useRef(null);
  // [desk] בעצירה הפקדים נשארים על המסך עד שממשיכים
  const pausedRef = useRef(false);
  const fsRef = useRef(null);
  const press = useRef({ touch: false, surface: false });
  const [note, setNote] = useState("");
  const noteTimer = useRef(null);
  const lastSkip = useRef(0);

  const show = useCallback((hold = false) => {
    setVisible(true);
    clearTimeout(timer.current);
    if (!hold && !(DESK && pausedRef.current)) timer.current = setTimeout(() => setVisible(false), 3500);
  }, []);

  useEffect(() => {
    if (!menuOpen) return;
    clearTimeout(timer.current);
    setVisible(true);
  }, [menuOpen]);

  useEffect(() => { show(); return () => clearTimeout(timer.current); }, [show]);

  const [playing, setPlaying] = useState(true);

  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;
    setPlaying(!v.paused);
    const onPlay = () => setPlaying(true);
    const onPause = () => setPlaying(false);
    v.addEventListener("play", onPlay);
    v.addEventListener("pause", onPause);
    return () => { v.removeEventListener("play", onPlay); v.removeEventListener("pause", onPause); };
  }, [videoRef, videoReady]);

  const togglePlay = useCallback((e) => {
    e?.stopPropagation();
    const v = videoRef.current;
    if (v) v.paused ? v.play()?.catch?.(() => {}) : v.pause();
  }, [videoRef]);

  useEffect(() => {
    if (!DESK) return;
    pausedRef.current = !playing;
    show();
  }, [playing, show]);

  useEffect(() => {
    const v = videoRef.current;
    if (!DESK || !v) return;
    try {
      const x = parseFloat(localStorage.getItem(VOL_KEY));
      if (x > 0 && x <= 1) v.volume = x;
    } catch {}
  }, [videoRef, videoReady]);

  // [desk] קיצורי מקלדת. e.code ולא e.key, כדי שיעבדו גם כשהמקלדת בעברית.
  //
  // בלי זה רווח הפעיל את הכפתור האחרון שנלחץ: אחרי כניסה למסך מלא הוא
  // הוציא ממסך מלא במקום לעצור את הסרט.
  const onKeyRef = useRef(null);
  onKeyRef.current = (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.target?.closest?.('input:not([type="range"]), textarea, select, [contenteditable="true"]')) return;
    const v = videoRef.current;
    if (!v) return;
    const say = (txt) => {
      setNote(txt);
      clearTimeout(noteTimer.current);
      noteTimer.current = setTimeout(() => setNote(""), 900);
    };
    const skip = (side) => {
      const now = Date.now();
      if (isLive || now - lastSkip.current < 150) return;   // החזקת המקש
      lastSkip.current = now;
      onSkip(side);
    };
    const vol = (d) => say(`עוצמה ${Math.round(changeVolume(v, (v.muted ? 0 : v.volume) + d) * 100)}%`);
    switch (e.code) {
      case "Space": {
        // מי שהגיע לכפתור עם Tab מפעיל אותו ברווח, כמו בכל אתר
        const a = document.activeElement;
        if (a?.tagName === "BUTTON" && a.closest("[data-cvp]") && a.matches(":focus-visible")) return;
        if (!e.repeat) togglePlay();
        break;
      }
      case "KeyK": if (!e.repeat) togglePlay(); break;
      case "ArrowRight": case "KeyL": skip("forward"); break;
      case "ArrowLeft": case "KeyJ": skip("back"); break;
      case "ArrowUp": vol(0.05); break;
      case "ArrowDown": vol(-0.05); break;
      case "KeyM": if (!e.repeat) { v.muted = !v.muted; say(v.muted ? "מושתק" : "הקול חזר"); } break;
      case "KeyF": if (!e.repeat) fsRef.current?.(); break;
      case "Escape": if (!menuOpen) return; setMenuOpen(false); break;
      default: return;
    }
    e.preventDefault();
    e.stopPropagation();
    show();
  };
  useEffect(() => {
    if (!DESK) return;
    // מה שנלחץ כדי לפתוח את הסרט נשאר מסומן מתחת לנגן
    const a = document.activeElement;
    if (a && a !== document.body && !a.closest?.("[data-cvp]")) a.blur?.();
    const down = (e) => onKeyRef.current(e);
    // בפיירפוקס הכפתור המסומן נלחץ בשחרור הרווח
    const up = (e) => {
      const f = document.activeElement;
      if (e.code === "Space" && f?.tagName === "BUTTON" && !f.matches(":focus-visible")) e.preventDefault();
    };
    window.addEventListener("keydown", down, true);
    window.addEventListener("keyup", up, true);
    return () => {
      window.removeEventListener("keydown", down, true);
      window.removeEventListener("keyup", up, true);
      clearTimeout(noteTimer.current);
    };
  }, []);

  // לחיצה בכל מקום על המסך — Toggle: אם מוצג מסתיר, אם מוסתר מציג
  const handleOverlayClick = useCallback((e) => {
    // [desk] בעכבר: לחיצה על הסרט עוצרת או ממשיכה. לחיצה שהתחילה על פקד
    // (למשל גרירת הפס ששוחררה מעל הסרט) אינה לחיצה על הסרט.
    if (DESK && !press.current.touch) {
      if (!press.current.surface || e.target.closest(CTL)) return;
      if (menuOpen) { setMenuOpen(false); show(); return; }
      togglePlay();
      return;
    }
    // תפריט פתוח: הלחיצה סוגרת אותו ולא מכבה את הפקדים.
    if (menuOpen) { setMenuOpen(false); show(); return; }
    if (visible) {
      clearTimeout(timer.current);
      setVisible(false);
    } else {
      show();
    }
  }, [visible, show, menuOpen, togglePlay]);

  return (
    <div
      style={{ position: "absolute", inset: 0, zIndex: 10,
               ...(DESK ? { cursor: visible ? "default" : "none", userSelect: "none" } : null) }}
      onClick={handleOverlayClick}
      onDoubleClick={(e) => {
        e.stopPropagation();
        if (DESK && !press.current.touch && press.current.surface && !e.target.closest(CTL)) fsRef.current?.();
      }}
      {...(DESK ? {
        onPointerDownCapture: (e) => {
          press.current = { touch: e.pointerType === "touch", surface: !e.target.closest(CTL) };
        },
        // כפתור שנלחץ בעכבר לא נשאר מסומן, אחרת הרווח הבא ילחץ עליו שוב
        onMouseDown: (e) => { if (e.target.closest("button")) e.preventDefault(); },
        onPointerMove: (e) => { if (e.pointerType === "mouse" && !menuOpen) show(!!e.target.closest(CTL)); },
        onPointerLeave: () => { if (!menuOpen) show(); },
      } : null)}
    >
      {note && (
        <div role="status" style={{ position: "absolute", top: 84, left: "50%", transform: "translateX(-50%)", zIndex: 40,
          background: "rgba(18,19,23,0.88)", color: "#fff", padding: "9px 18px", borderRadius: 99, fontSize: 15,
          fontWeight: 700, direction: "rtl", border: "1px solid rgba(255,255,255,0.14)", pointerEvents: "none" }}>
          {note}
        </div>
      )}
      {/* TopBar — נעלם/מופיע עם הכפתורים */}
      <TopBar title={title} episode={episode} onClose={onClose} visible={visible} />

      {/* כפתורי skip + play צפים באמצע המסך (skip מוסתר בשידור חי) */}
      <div style={{
        position: "absolute", top: "50%", left: "50%",
        transform: "translate(-50%, -50%)",
        display: "flex", alignItems: "center", gap: 32,
        // [ctl_dir] כיוון מפורש. המכולה יורשת direction: rtl משאר האתר,
        // ולכן הסדר ב-DOM (אחורה → נגן → קדימה) צויר הפוך: אחורה מימין
        // וקדימה משמאל. זה מנוגד לכל נגן וידאו, ולמה שהיד מצפה לו.
        direction: "ltr",
        opacity: visible ? 1 : 0,
        transition: "opacity 0.3s",
        pointerEvents: visible ? "auto" : "none",
        zIndex: 20,
      }}>
        {/* דילוג אחורה */}
        {!isLive && (
          <button onClick={(e) => { e.stopPropagation(); onSkip("back"); }} style={centerBtn}>
            <SkipIcon dir="back" seconds={SKIP_SECONDS} />
          </button>
        )}
        {/* play/pause */}
        {/* [one_spinner] בזמן טעינה הגלגל תופס את מקום הכפתור — לא שניהם יחד */}
        <button onClick={togglePlay} style={{ ...playBtn, visibility: loading ? "hidden" : "visible" }}>
          {playing
            ? <svg width="34" height="34" viewBox="0 0 28 28" fill="white"><rect x="3" y="3" width="8" height="22" rx="2"/><rect x="17" y="3" width="8" height="22" rx="2"/></svg>
            : <svg width="34" height="34" viewBox="0 0 28 28" fill="white"><polygon points="5,2 26,14 5,26"/></svg>
          }
        </button>
        {/* דילוג קדימה */}
        {!isLive && (
          <button onClick={(e) => { e.stopPropagation(); onSkip("forward"); }} style={centerBtn}>
            <SkipIcon dir="forward" seconds={SKIP_SECONDS} />
          </button>
        )}
      </div>
      {loading && (
        <div style={{ position: "absolute", top: "50%", left: "50%", width: 56, height: 56, margin: "-28px 0 0 -28px", zIndex: 21, pointerEvents: "none" }}>
          <div style={{ width: 56, height: 56, boxSizing: "border-box", border: "4px solid rgba(255,255,255,0.2)", borderTop: "4px solid #E01019", borderRadius: "50%", animation: "spin 1s linear infinite" }} />
        </div>
      )}

      <BottomBar videoRef={videoRef} onSkip={onSkip} visible={visible} isLive={isLive} videoReady={videoReady}
        menuOpen={menuOpen} setMenuOpen={setMenuOpen} knownDuration={knownDuration} fsRef={fsRef} />
      {!isLive && <NextEpisodeButton videoRef={videoRef} onNext={onNextEpisode} label={nextEpisodeLabel} videoReady={videoReady} />}
      <SkipAnim side={skipAnim} />
    </div>
  );
}

// ─── Direct video player ────────────────────────────────────────
// Plays any direct video URL (MP4, WebM, Telegram proxy streams, etc.)
// Uses the exact same TopBar/ControlsLayer/BottomBar as HlsPlayer —
// this is what keeps the design 100% identical across every link type.
// The `src` value is resolved from the movie record in movies.json via buildSrc().
//
// URL sources by example:
//   Direct MP4 → "https://example.com/video.mp4"
//   Telegram   → "https://zovex.duckdns.org/stream/{channelId}/{msgId}?exp=...&sig=..."
//                (already resolved by the server - buildSrc() just passes it through)
function DirectVideoPlayer({ src, movie, onClose, startTime = 0, onProgress, onNextEpisode, nextEpisodeLabel, onSilent, onUnsupported }) {
  const containerRef = useRef(null);
  const videoElRef = useRef(null);
  // [resume] "כבר דילגנו למיקום השמור עבור המקור הזה" ו-"המשתמש בחר מקום
  // בעצמו". השומר הקודם היה ‎currentTime < 2‎ בלבד, כלומר ההמשכה הייתה
  // תלויה בזמן תגובה של הרשת: תשובה אחרי שתי שניות נזרקה בשקט והסרט
  // המשיך מההתחלה. זה בדיוק מה שדווח מהשטח.
  const resumedForRef = useRef(null);
  const userSeekedRef = useRef(false);
  const [loading, setLoading] = useState(true);
  const [skipAnim, setSkipAnim] = useState(null);
  // videoReady: הופך ל-true ברגע שהאלמנט <video> האמיתי נוצר ונשמר ב-ref —
  // זה מה שמאפשר ל-ControlsLayer/BottomBar (שרוצים להאזין לאירועים שלו:
  // duration, timeupdate וכו') לדעת מתי בדיוק יש למה להאזין, במקום להחמיץ
  // את האירועים כי הם ניסו להאזין לפני שהאלמנט בכלל היה קיים.
  const [videoReady, setVideoReady] = useState(false);
  // ref כדי שה-interval/cleanup תמיד יקראו את ה-callback העדכני בלי לגרום ל-re-init של הנגן
  const onProgressRef = useRef(onProgress);
  onProgressRef.current = onProgress;

  useEffect(() => {
    if (!containerRef.current || !src) return;
    let destroyed = false;
    setVideoReady(false);

    const video = document.createElement("video");
    video.setAttribute("playsinline", "");
    video.setAttribute("autoplay", "");
    video.style.cssText = "width:100%;height:100%;position:absolute;inset:0;background:#000;object-fit:contain;";
    // src comes from buildSrc(movie) which reads video_url / video_id from movies.json
    video.src = src;
    containerRef.current.appendChild(video);
    videoElRef.current = video;
    setVideoReady(true);

    const onLoaded = () => {
      if (destroyed) return;
      if (startTime > 1) { try { video.currentTime = startTime; } catch {} }
      video.play().catch(() => {});
      setLoading(false);
    };
    const onWaiting = () => setLoading(true);

    // ── זיהוי קול שנזרק ────────────────────────────────────────────────────
    // כשהדפדפן לא יודע לפענח את רצועת הקול (ec-3 / Dolby) הוא משמיט אותה
    // בשקט — בלי אירוע error ובלי שום סימן אחר. webkitAudioDecodedByteCount
    // הוא הדרך היחידה לדעת: הוא נשאר 0 בזמן שהווידאו מתקדם.
    //
    // דפדפן שלא מדווח על השדה הזה (פיירפוקס) פשוט לא מפעיל את המסלול —
    // עדיף לא לגעת מאשר לנחש.
    //
    // קודם זו הייתה בדיקה **אחת** 3.5 שניות אחרי 'playing', בתנאי
    // currentTime > 1. זה מרוץ שהבדיקה מפסידה בו: משיכה מטלגרם מתחילה
    // איטי (נמדד TTFB של 6 עד 15 שניות) והניגון בהתחלה מקרטע. אם באותה
    // שנייה הזמן עוד לא עבר 1 או שהנגן ממתין — probed כבר דלוק, והסרט
    // כולו מתנגן בלי קול בלי שאיש יידע.
    //
    // עכשיו דוגמים כל שנייה עד לתשובה חד-משמעית, ומוסיפים תנאי:
    // webkitVideoDecodedByteCount > 0, כלומר הפענוח באמת עובד. זו
    // ההבחנה שמפרידה "אין קול" מ"עוד לא התחיל", והיא נכונה גם כשההתחלה
    // מקרטעת — בלי להישען על הרגע המדויק שבו נדגם.
    let audioProbe = null, probeDone = false;
    const probeAudio = () => {
      if (audioProbe || probeDone || !onSilent) return;
      let ticks = 0;
      audioProbe = setInterval(() => {
        if (destroyed) { clearInterval(audioProbe); return; }
        ticks += 1;
        const a = video.webkitAudioDecodedByteCount;
        const v = video.webkitVideoDecodedByteCount;
        if (a === undefined || a > 0) {          // אין מדידה, או שיש קול
          probeDone = true; clearInterval(audioProbe); audioProbe = null;
          return;
        }
        if (v > 0 && video.currentTime > 1.5 && !video.paused) {
          probeDone = true; clearInterval(audioProbe); audioProbe = null;
          onSilent(video.currentTime);
          return;
        }
        if (ticks > 90) {                        // תקרה — לא מסיקים כלום
          probeDone = true; clearInterval(audioProbe); audioProbe = null;
        }
      }, 1000);
    };

    const onPlaying = () => {
      setLoading(false);
      setupMediaSession(video, movie);
      postNative({ type: "video_playing", value: true });
      probeAudio();
    };
    const onPause = () => postNative({ type: "video_playing", value: false });
    const onEnded = () => postNative({ type: "video_playing", value: false });
    video.addEventListener("loadedmetadata", onLoaded);
    video.addEventListener("waiting", onWaiting);
    video.addEventListener("playing", onPlaying);
    video.addEventListener("pause", onPause);
    video.addEventListener("ended", onEnded);

    // ── שומר-סף לתקיעה ────────────────────────────────────────────────────
    // כשחלון לא מסתיים בזמן, השרת מסיים את התשובה באמצע *במכוון*. ההערה
    // בקוד השרת אומרת "הנגן לא שורד שתיקה ארוכה, אבל כן מתאושש מתשובה
    // קטועה" — וזה נכון ל-ExoPlayer שבאפליקציה, שמבקש את הטווח שוב מעצמו.
    // דפדפן על MP4 רגיל אינו עושה זאת: הוא יורה waiting, מציג ספינר, ונשאר
    // שם. זה ההסבר לכך שאותו סרט נתקע באתר ולא באפליקציה.
    //
    // נמדד בשרת: חלון או חוזר תוך שנייה-שתיים, או נזנח אחרי 30. אין אמצע.
    // לכן חוסר התקדמות של 8 שניות פירושו כמעט תמיד שהבקשה הנוכחית אבודה,
    // ובקשה חדשה תחסוך לצופה את 22 השניות הנותרות.
    const bufferAhead = (v) => {
      try {
        for (let i = 0; i < v.buffered.length; i++) {
          if (v.buffered.start(i) <= v.currentTime + 0.1 &&
              v.buffered.end(i) > v.currentTime) {
            return v.buffered.end(i) - v.currentTime;
          }
        }
      } catch {}
      return 0;
    };

    // טעינה מחדש מאותה נקודה בדיוק. אחרון במדרג — הוא עולה שנייה-שתיים.
    const reloadAt = (pos) => {
      try {
        video.src = src;
        video.load();
        const resume = () => {
          video.removeEventListener("loadedmetadata", resume);
          try { video.currentTime = pos; } catch {}
          video.play().catch(() => {});
        };
        video.addEventListener("loadedmetadata", resume);
      } catch {}
    };

    const onError = () => {
      if (destroyed) return;
      // code 4 = MEDIA_ERR_SRC_NOT_SUPPORTED: הדפדפן לא יודע לפענח את
      // המכולה/הקודק (AVI וכו'). טעינה חוזרת של אותו קישור תיכשל שוב לנצח,
      // ולכן במקרה הזה עוברים למסלול ההמרה בשרת (/vt) אם הוא זמין. שאר
      // השגיאות (רשת/תשובה קטועה) — טעינה חוזרת מאותה נקודה כמקודם.
      if (video.error?.code === 4 && onUnsupported) {
        onUnsupported(video.currentTime || startTime || 0);
        return;
      }
      reloadAt(video.currentTime || startTime || 0);
    };
    video.addEventListener("error", onError);

    let lastT = -1, stuckSince = 0, nudges = 0, lastAhead = -1;
    let everAdvanced = false, escalated = false, deadMs = 0, askedInfo = false;
    const stallWatch = setInterval(() => {
      if (destroyed) return;

      // ── מעולם לא התחיל לנגן ──────────────────────────────────────────
      // קובץ MKV (ואודיו AC-3/DTS בתוכו) נטען בדפדפן ופשוט לא נפתח: אין
      // שגיאה שאנחנו מקבלים, ה-currentTime נשאר על אפס, והצופה רואה
      // "נטען ונתקע". שני המנגנונים שהיו כאן שותקים בדיוק במקרה הזה —
      // error.code 4 לא נורה, והמשמר יוצא מוקדם כי *יש* באפר.
      //
      // צילום מהמכשיר של דוד: 0:00 / 0:00, כפתור הפעלה מוצג, כלומר
      // **paused=true** ו-readyState=0 — הדפדפן לא הצליח לקרוא אפילו את
      // המטא-דאטה, ואז חדל. לכן שני מצבים נפרדים:
      //
      //   readyState === 0   הדפדפן לא פתח את הקובץ בכלל. paused כאן הוא
      //                      תוצאה של הכשל, לא בחירה של הצופה, ולכן
      //                      **אסור** לתלות את הבדיקה ב-paused.
      //   readyState >= 1    יש מטא-דאטה אבל הזמן לא זז. כאן כן נספרות
      //                      רק שניות שבהן הנגן מנסה, אחרת autoplay חסום
      //                      או עצירה על הפריים הראשון ייקראו "לא נתמך".
      //
      // החלון הארוך (25ש) הוא בכוונה: משיכה מטלגרם מתחילה איטי — נמדד
      // TTFB של 6 עד 15 שניות — ו-readyState הוא 0 כל אותו זמן. חלון
      // קצר יותר היה שולח להמרה קבצים תקינים שרק נטענים לאט.
      if (!everAdvanced && !escalated && onUnsupported) {
        if (video.readyState === 0) {
          deadMs += 1000;
        } else if (video.paused || video.ended) {
          deadMs = 0;
        } else if (video.currentTime < 0.3) {
          deadMs += 1000;
        }

        // אחרי 4 שניות שבהן שום דבר לא קרה — שואלים את השרת מה בכלל יש
        // בקובץ. ‎/vodinfo יודע לענות מ-16 בתים (ראה
        // fix_vodinfo_container.py), וזו תשובה ודאית במקום ניחוש לפי
        // שעון. כך הקובץ השבור מזוהה תוך שניות במקום 25.
        //
        // דווקא **לא** שואלים מיד עם פתיחת הנגן: התשובה הראשונה לפריט
        // עולה לשרת משיכה של 2MB מטלגרם, וזה בדיוק המשאב שהצופה מחכה
        // לו באותן שניות. בקובץ תקין הזמן מתקדם, deadMs לא מגיע ל-4,
        // והשאלה לא נשאלת בכלל.
        if (deadMs >= 4000 && !askedInfo) {
          askedInfo = true;
          const infoUrl = vodInfoSrc(src);
          if (infoUrl) {
            fetch(infoUrl)
              .then(r => (r.ok ? r.json() : null))
              .then(d => {
                if (destroyed || escalated || everAdvanced) return;
                if (!d || d.browser_ok !== false) return;
                escalated = true;
                onUnsupported(startTime || 0);
              })
              .catch(() => {});   // אין תשובה — השעון למטה נשאר כרשת ביטחון
          }
        }

        // רשת הביטחון, לכשהשרת לא ענה. החלון ארוך בכוונה: משיכה מטלגרם
        // מתחילה איטי — נמדד TTFB של 6 עד 15 שניות — ו-readyState הוא 0
        // כל אותו זמן. חלון קצר יותר היה שולח להמרה קבצים תקינים.
        const limit = video.readyState === 0 ? 25000 : 12000;
        if (deadMs >= limit) {
          escalated = true;
          onUnsupported(startTime || 0);
          return;
        }
      }

      if (video.paused || video.ended || video.seeking) {
        lastT = -1; stuckSince = 0;
        return;
      }
      const t = video.currentTime;
      if (t > 0.3) everAdvanced = true;
      if (Math.abs(t - lastT) > 0.05) {         // הזמן מתקדם — הכול תקין
        lastT = t; stuckSince = 0; nudges = 0;
        return;
      }
      // תקוע *ויש* עוד באפר פירושו תקלת פענוח רגעית, לא רעב נתונים.
      // נגיעה כזאת רק תזרוק באפר תקין, ולכן לא נוגעים. חל רק אחרי
      // שהניגון באמת התחיל — לפני כן "יש באפר" הוא הסימן לתקלה, לא
      // הוכחה שהכול בסדר.
      // ── באפר שגדל = נתונים זורמים, גם אם הזמן עוד לא זז ─────────────
      // זו ההבחנה שחסרה כאן, וזה מה שהפך את המשמר לבעיה: קובץ שמתחיל
      // לאט ממלא באפר בשקט, ‎currentTime‎ עומד על 0, והמשמר קרא לזה
      // "תקוע". הטיפול למטה — קפיצה של 0.001 או טעינה מחדש — **זורק
      // את הבאפר שנצבר**, ואז זה מתחיל מאפס. נפעל שנייה, נתקע, נזרק,
      // מהתחלה. לופ שמונע מהקובץ להתחיל לנצח.
      //
      // דווח מהמכשיר: "נפעל ונתקע, נפעל ונתקע, נשאר תקוע על אפס."
      // אותו קישור ב-VLC ובכרום עובד — שם אין משמר שיפריע.
      const ahead = bufferAhead(video);
      if (ahead > lastAhead + 0.05) {        // התקדם מאז הבדיקה הקודמת
        lastAhead = ahead; stuckSince = 0; nudges = 0;
        return;
      }
      lastAhead = ahead;

      if (everAdvanced && ahead > 0.5) return;

      // ── לפני שהניגון התחיל בכלל — לא נוגעים ─────────────────────────
      // בשלב הזה כל נגיעה היא הרסנית ואין לה מה לתקן: אין מה "לשחרר",
      // יש רק באפר שנבנה. ההסלמה היחידה שמותרת בשלב הזה היא המסלול
      // של onUnsupported שכבר טופל למעלה, והוא מבוסס על תשובת השרת
      // (/vodinfo) ולא על ניחוש לפי שעון.
      if (!everAdvanced) return;

      if (!stuckSince) { stuckSince = Date.now(); return; }
      if (Date.now() - stuckSince < 8000) return;

      stuckSince = 0;
      nudges += 1;
      const pos = video.currentTime;
      if (nudges <= 2) {
        // קפיצה זעירה לאותו מקום מכריחה את הדפדפן לפתוח בקשת טווח חדשה.
        try {
          video.currentTime = pos + 0.001;
          video.play().catch(() => {});
        } catch {}
      } else {
        nudges = 0;
        reloadAt(pos);
      }
    }, 1000);

    // שמירת התקדמות תקופתית (כל 5 שניות בזמן צפייה)
    const reportInterval = setInterval(() => {
      if (!video.paused && !video.ended) {
        const dur = getUsableDuration(video);
        if (dur > 0) reportProgress(onProgressRef, video.currentTime, dur);
      }
    }, 5000);

    return () => {
      destroyed = true;
      clearInterval(reportInterval);
      clearInterval(stallWatch);
      clearInterval(audioProbe);   // setInterval עכשיו, לא setTimeout
      { const dur = getUsableDuration(video); if (dur > 0) reportProgress(onProgressRef, video.currentTime, dur); }
      video.removeEventListener("error", onError);
      video.removeEventListener("loadedmetadata", onLoaded);
      video.removeEventListener("waiting", onWaiting);
      video.removeEventListener("playing", onPlaying);
      video.removeEventListener("pause", onPause);
      video.removeEventListener("ended", onEnded);
      clearMediaSession(video);
      postNative({ type: "video_playing", value: false });
      video.pause();
      video.src = "";
      videoElRef.current = null;
      setVideoReady(false);
      if (containerRef.current) containerRef.current.innerHTML = "";
    };
  }, [src]);

  // אם המיקום השמור ("המשך צפייה") מגיע רק אחרי שהנגן כבר נפתח והתחיל לטעון
  // (כי אנחנו כבר לא מחכים לו לפני הפתיחה - ראה usePlayback.js), נדלג אליו
  // כאן ברגע שהוא מגיע. הבדיקה על currentTime<2 מונעת "קפיצה" מפתיעה אם
  // המשתמש כבר הספיק לצפות רגע לפני שהתשובה חזרה מהשרת.
  useEffect(() => {
    const v = videoElRef.current;
    if (!v || startTime <= 1) return;
    if (resumedForRef.current === src) return;   // דילגנו כבר עבור המקור הזה
    if (userSeekedRef.current) return;            // המשתמש בחר מקום בעצמו
    // 30 שניות ולא 2: החלון הקודם היה קצר מזמן תגובה של רשת איטית, ולכן
    // ההמשכה "עבדה באתר" רק כשהשרת הספיק לענות בזמן. מי שכבר צפה יותר
    // מחצי דקה — לא נזיז אותו.
    if (v.currentTime > 30) return;
    try { v.currentTime = startTime; resumedForRef.current = src; } catch {}
  }, [startTime, src]);

  const handleSkip = useCallback((side) => {
    const v = videoElRef.current;
    userSeekedRef.current = true;   // [resume] בחירה יזומה גוברת על השמור
    // seekTo ולא השמה ישירה: כשהנגן עוד לא יודע את אורך הסרט (moov בסוף
    // הקובץ, רשת איטית) השמה ישירה נבלעת בשקט והדילוג פשוט לא קורה.
    if (v) seekTo(v, Math.max(0, v.currentTime + (side === "forward" ? SKIP_SECONDS : -SKIP_SECONDS)));
    setSkipAnim(side);
    setTimeout(() => setSkipAnim(null), 700);
  }, []);

  return (
    <div style={{ flex: 1, position: "relative", background: "#000", minHeight: 0 }}>
      {loading && (
        <div style={{ position: "absolute", inset: 0, zIndex: 5, display: "flex", alignItems: "center", justifyContent: "center", background: "#000" }}>
        </div>
      )}
      <div ref={containerRef} style={{ position: "absolute", inset: 0 }} />
      <ControlsLayer videoRef={videoElRef} title={movie.title} episode={movie.episode_title ? `פרק ${movie.episode_number} - ${movie.episode_title}` : movie.episode_number ? `פרק ${movie.episode_number}` : null} onClose={onClose} onSkip={handleSkip} skipAnim={skipAnim} videoReady={videoReady} onNextEpisode={onNextEpisode} nextEpisodeLabel={nextEpisodeLabel} loading={loading} />
    </div>
  );
}

// ─── MPEG-TS player (שידור חי, פענוח בדפדפן) ─────────────────
// mpegts.js (Apache-2.0) נטען רק כשצריך, מ-public/vendor כמו Shaka.
// מגבלת דפדפן שאין לעקוף: דף https לא מורשה למשוך http ("mixed content").
// לכן קישור http מקבל הודעה ברורה ולא מסך שחור — עבורו יש את ההמרה בשרת.
function TsPlayer({ src, movie, onClose }) {
  const containerRef = useRef(null);
  const videoElRef = useRef(null);
  const [loading, setLoading] = useState(true);
  const [videoReady, setVideoReady] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!containerRef.current || !src) return;
    let destroyed = false, player = null;
    if (typeof window !== "undefined" && window.location.protocol === "https:" && /^http:\/\//i.test(src)) {
      setError("הקישור של השידור הוא http, והדפדפן חוסם אותו באתר מאובטח. בפאנל: 'המר לרלֵיי' כדי שהשרת יגיש אותו.");
      setLoading(false);
      return;
    }
    const video = document.createElement("video");
    video.setAttribute("playsinline", "");
    video.setAttribute("autoplay", "");
    video.muted = false;
    video.style.cssText = "width:100%;height:100%;position:absolute;inset:0;background:#000;object-fit:contain;";
    containerRef.current.appendChild(video);
    videoElRef.current = video;
    setVideoReady(true);
    const onPlaying = () => setLoading(false);
    const onWaiting = () => setLoading(true);
    video.addEventListener("playing", onPlaying);
    video.addEventListener("waiting", onWaiting);

    (async () => {
      try {
        await loadScripts([VENDOR_BASE + "mpegts.js"]);
      } catch {
        if (!destroyed) { setError("טעינת נגן ה-TS נכשלה"); setLoading(false); }
        return;
      }
      if (destroyed) return;
      const m = window.mpegts;
      if (!m || !m.getFeatureList().mseLivePlayback) {
        setError("המכשיר הזה לא תומך בניגון זרם TS בדפדפן (למשל אייפון ישן). נסה דרך האפליקציה, או המרה בשרת.");
        setLoading(false);
        return;
      }
      player = m.createPlayer(
        { type: "mpegts", isLive: true, url: src },
        { enableWorker: true, liveBufferLatencyChasing: true,
          liveBufferLatencyMaxLatency: 8, liveBufferLatencyMinRemain: 2,
          lazyLoad: false, autoCleanupSourceBuffer: true });
      player.on(m.Events.ERROR, (type, detail) => {
        if (destroyed) return;
        setError(`השידור לא נטען (${type}${detail ? " · " + detail : ""})`);
        setLoading(false);
      });
      player.attachMediaElement(video);
      player.load();
      try { await player.play(); } catch {}
    })();

    return () => {
      destroyed = true;
      video.removeEventListener("playing", onPlaying);
      video.removeEventListener("waiting", onWaiting);
      try { player?.pause(); player?.unload(); player?.detachMediaElement(); player?.destroy(); } catch {}
      if (containerRef.current) containerRef.current.innerHTML = "";
    };
  }, [src]);

  return (
    <div style={{ flex: 1, position: "relative", background: "#000", minHeight: 0 }}>
      {loading && !error && (
        <div style={{ position: "absolute", inset: 0, zIndex: 5, display: "flex", alignItems: "center", justifyContent: "center", background: "#000" }}>
        </div>
      )}
      {error && (
        <div data-ts-error style={{ position: "absolute", inset: 0, zIndex: 6, display: "flex", alignItems: "center", justifyContent: "center", padding: 24, textAlign: "center", color: "#ddd", fontSize: 15, lineHeight: 1.6, direction: "rtl" }}>
          {error}
        </div>
      )}
      <div ref={containerRef} style={{ position: "absolute", inset: 0 }} />
      <ControlsLayer videoRef={videoElRef} title={movie.title} episode={null} onClose={onClose} onSkip={() => {}} skipAnim={null} isLive videoReady={videoReady} loading={loading && !error} />
    </div>
  );
}

// ─── HLS player ───────────────────────────────────────────────
function HlsPlayer({ src, movie, onClose, startTime = 0, onProgress, isLive = false, onNextEpisode, nextEpisodeLabel, knownDuration = 0 }) {
  const containerRef = useRef(null);
  const videoElRef = useRef(null);
  // [resume] "כבר דילגנו למיקום השמור עבור המקור הזה" ו-"המשתמש בחר מקום
  // בעצמו". השומר הקודם היה ‎currentTime < 2‎ בלבד, כלומר ההמשכה הייתה
  // תלויה בזמן תגובה של הרשת: תשובה אחרי שתי שניות נזרקה בשקט והסרט
  // המשיך מההתחלה. זה בדיוק מה שדווח מהשטח.
  const resumedForRef = useRef(null);
  const userSeekedRef = useRef(false);
  const playerRef = useRef(null);
  const [loading, setLoading] = useState(true);
  const [skipAnim, setSkipAnim] = useState(null);
  const [videoReady, setVideoReady] = useState(false);
  const onProgressRef = useRef(onProgress);
  onProgressRef.current = onProgress;

  // מנקה את שומר-הסף של "נטען אבל תקוע" (ראו armStall למטה) בעת פירוק הנגן
  const stallTimerRef = useRef(null);

  useEffect(() => {
    if (!src || !containerRef.current) return;
    let destroyed = false;
    setVideoReady(false);
    const inApp = !!window.ReactNativeWebView;   // בתוך אפליקציית ה-WebView (כולל Smart TV)
    const init = async () => {
      // טוענים *רק* את Shaka. video.js נטען כנגן-גיבוי בלבד ורק אם Shaka נכשל.
      // קודם הרצנו את שניהם על אותו אלמנט וידאו בו-זמנית — כבד ומתנגש, וזה
      // הפיל את ה-WebView (במיוחד בטלוויזיות חכמות חלשות: קריסה ויציאה מהאפליקציה).
      // [fix_vt_start] Shaka 4.16.59. גרסה 4.7.11 קרסה ("this.g is not a function")
      // על HLS מסוג fMP4 בלי CODECS — בדיוק מה שההמרה בשרת (/vt) מגישה — ונפלה
      // לנגן המובנה של הדפדפן, שמתייחס לסרט שעוד מומר כשידור חי: מתחיל מהקצה
      // ואי אפשר לחזור אחורה. שם הקובץ כולל גרסה כדי לעקוף מטמון ישן.
      await loadScripts([VENDOR_BASE + "shaka-player-4.16.59.compiled.js"]);
      if (destroyed) return;
      window.shaka.polyfill.installAll();
      const videoEl = document.createElement("video");
      videoEl.setAttribute("playsinline", "");
      videoEl.setAttribute("autoplay", "");
      videoEl.style.cssText = "width:100%;height:100%;position:absolute;inset:0;background:#000;";
      containerRef.current.appendChild(videoEl);
      videoElRef.current = videoEl;
      setVideoReady(true);
      const shaka = new window.shaka.Player();
      // buffer: לשידור חי חלון גדול נגד קפיצות ברשת (ראו הסבר בהיסטוריה);
      // בתוך האפליקציה מקטינים את חלון ה-buffer כדי לצמצם זיכרון ולמנוע קריסה.
      const cfg = {};
      if (isLive) {
        // [live_recover] שידור חי נתקע אחרי כ-10 דקות — בלי מנגנון התאוששות.
        //
        // נמדד: אותו שידור רץ שעתיים רצוף בדפדפן מחוץ לאתר, ונתקע אצלנו
        // תוך עשר דקות. ההגדרה הקודמת נתנה חלון buffer ונסיונות חוזרים,
        // אבל שום דבר שמחזיר את הנגן למסלול כשהוא כבר נתקע או נגרר אחורה.
        //
        // שלוש תוספות, וכל אחת עונה על כשל אחר:
        //
        //   stallEnabled — הנגן תקוע למרות שיש בייטים בבאפר. קורה כשה-
        //     video element "נתקע" על פריים; דחיפה של 0.1 שנייה משחררת.
        //   gapDetectionThreshold — חור בציר הזמן. בזרם מרולה חורים כאלה
        //     נוצרים כשסגמנט חסר, והנגן ממתין שם לנצח במקום לדלג.
        //   liveSync — הנגן נגרר אחורה מקצה השידור. אחרי מספיק זמן הוא
        //     נופל מחוץ לחלון ה-DVR של הספק, והסגמנטים שהוא מבקש כבר לא
        //     קיימים. זה מסביר למה זה קורה דווקא *אחרי* כמה דקות.
        //
        // liveSyncMaxLatency הוא 1 כברירת מחדל, ועם bufferingGoal של 20
        // הנגן יושב ~20 שניות מאחור מעצם התכנון — הדלקה בלי כיוון הייתה
        // מריצה אותו ב-1.1x ברציפות. 40 שניות הוא סף שמופעל רק על סחיפה
        // אמיתית.
        cfg.streaming = {
          bufferingGoal: 20, rebufferingGoal: 4,
          stallEnabled: true, stallThreshold: 1, stallSkip: 0.1,
          gapDetectionThreshold: 0.5,
          // 4.16: liveSync הוא אובייקט. היעד+סובלנות = האצה רק מעל 40 שניות פיגור.
          liveSync: { enabled: true, targetLatency: 20, targetLatencyTolerance: 20 },
          retryParameters: { maxAttempts: 8, baseDelay: 400,
                             backoffFactor: 1.8, timeout: 20000 } };
      } else if (inApp) {
        cfg.streaming = { bufferingGoal: 20, rebufferingGoal: 3 };
      } else {
        // [vod_buffer] סרטים/פרקים בדפדפן. ברירת המחדל של Shaka היא 10 שניות
        // קדימה בלבד — כל עיכוב של השרת מעבר לזה הקפיא את הצפייה (נמדד: בלוק
        // שחיכה 40 שניות בניתוק של DC4). 90 שניות קדימה בולעות עיכובים כאלה
        // בלי שהצופה מרגיש. retry עם timeout כדי שבקשה תקועה תנוסה שוב.
        cfg.streaming = {
          bufferingGoal: 90, rebufferingGoal: 2, bufferBehind: 30,
          stallEnabled: true, stallThreshold: 1, stallSkip: 0.1,
          retryParameters: { maxAttempts: 6, baseDelay: 500,
                             backoffFactor: 1.6, timeout: 30000 } };
      }
      // ── איכות: להתחיל בגבוהה ביותר ──────────────────────────────────
      //
      // לא הייתה כאן שום הגדרת ABR, ולכן Shaka השתמש בברירת המחדל שלו:
      // הערכת רוחב פס התחלתית נמוכה, בחירת וריאנט נמוך, וטיפוס הדרגתי.
      // בזרם עם 1080p זה אומר שהצופה רואה איכות נמוכה בשניות הראשונות,
      // ולפעמים נתקע שם אם ההערכה לא מספיקה לעלות.
      //
      // ההערכה ההתחלתית מורמת ל-8Mb/s כדי שהבחירה הראשונה תהיה הגבוהה,
      // ומיד אחרי הטעינה נבחר במפורש הווריאנט הטוב ביותר.
      cfg.abr = { ...(cfg.abr || {}), defaultBandwidthEstimate: 8000000 };
      if (Object.keys(cfg).length) shaka.configure(cfg);
      await shaka.attach(videoEl);
      playerRef.current = { shaka };

      // נגן-גיבוי: נטען *רק* אם Shaka נכשל (רשת/קודק לא נתמך).
      const startFallback = async () => {
        try {
          loadStyles([VENDOR_BASE + "video-js.min.css"]);
          await loadScripts([VENDOR_BASE + "video.min.js"]);
          if (destroyed) return;
          const vjs = window.videojs(videoEl, { controls: false, autoplay: true, fill: true });
          playerRef.current = { ...(playerRef.current || {}), vjs };
          vjs.src({ src, type: "application/x-mpegURL" });
          if (!isLive) { try { vjs.currentTime(startTime > 1 ? startTime : 0); } catch {} }
          vjs.play().catch(() => {});
          setLoading(false);
          setupMediaSession(videoEl, movie);
          postNative({ type: "video_playing", value: true });
        } catch { if (!destroyed) setLoading(false); }
      };

      // נגן נייטיב: מפענח המערכת (Android/iOS) מנגן HLS ישירות, והוא סלחן
      // לזרמים ב-open-GOP — כאלה שיש בהם I-slices אבל אף IDR. Shaka/MSE
      // דורשים IDR כדי להתחיל להזרים לבאפר, ולכן נתקעים על ערוצים כאלה
      // (למשל ספורט 5 סטארס) בלי לזרוק שגיאה בכלל: ה-manifest נטען "בהצלחה",
      // אבל אף פריים לא מגיע. אותה כתובת בדיוק מנוגנת מצוין ישירות בדפדפן.
      const startNative = async () => {
        try {
          try { await playerRef.current?.shaka?.destroy(); } catch {}
          playerRef.current = {};
          if (destroyed) return false;
          videoEl.srcObject = null;
          videoEl.src = src;
          if (!isLive) {          // [fix_vt_start] גם בנגן הנייטיב — לא מהקצה
            videoEl.addEventListener("loadedmetadata", () => {
              try { videoEl.currentTime = startTime > 1 ? startTime : 0; } catch {}
            }, { once: true });
          }
          videoEl.load();
          videoEl.play().catch(() => {});
          setLoading(false);
          setupMediaSession(videoEl, movie);
          postNative({ type: "video_playing", value: true });
          return true;
        } catch { return false; }
      };

      // שומר-סף נגד "נטען אבל תקוע": Shaka עלול להצליח ב-load ואז לא להוציא
      // שום פריים לנצח, ואז ה-catch למטה לעולם לא רץ ונגן הגיבוי לא מופעל -
      // המשתמש נשאר על ספינר אינסופי. אם אחרי STALL_MS עדיין לא זזנו, עוברים
      // לנייטיב, ואם גם הוא לא זז - ל-video.js.
      const STALL_MS = 12000;
      let stallTimer = null;
      const clearStall = () => { if (stallTimer) { clearTimeout(stallTimer); stallTimer = null; } };
      const isMoving = () => videoEl.currentTime > 0.1 && videoEl.readyState >= 2;
      const armStall = (onStall) => {
        clearStall();
        stallTimer = setTimeout(() => { if (!destroyed && !isMoving()) onStall(); }, STALL_MS);
      };
      videoEl.addEventListener("timeupdate", function onMove() {
        if (isMoving()) { clearStall(); videoEl.removeEventListener("timeupdate", onMove); }
      });
      stallTimerRef.current = clearStall;

      // בוחר את הווריאנט הגבוה ביותר ומכבה ABR, עם רשת ביטחון: אם
      // הרשת באמת לא עומדת בזה — שלוש הפסקות באגירה בתוך דקה — ABR
      // חוזר ומחליט לבד. בלי זה צופה בחיבור חלש היה נתקע לנצח על
      // איכות שהקו שלו לא יכול לשאת.
      const pickBest = () => {
        try {
          const tracks = shaka.getVariantTracks();
          if (!tracks || tracks.length < 2) return;
          const best = bestVariant(tracks);
          if (!best) return;
          shaka.configure({ abr: { enabled: false } });
          shaka.selectVariantTrack(best, true);
          let rebuffers = 0;
          const since = Date.now();
          shaka.addEventListener("buffering", (e) => {
            if (!e.buffering) return;
            if (Date.now() - since > 60000) return;
            if (++rebuffers >= 3) {
              // הקו לא עומד בזה. מחזירים את ההחלטה ל-ABR.
              shaka.configure({ abr: { enabled: true } });
            }
          });
        } catch {
          /* זרם בלי וריאנטים, או גרסת Shaka אחרת — ממשיכים כרגיל */
        }
      };

      try {
        // [fix_vt_start] סרט (לא שידור חי) מתחיל תמיד מההתחלה או מנקודת ההמשך.
        // ההמרה בשרת (/vt) מגישה playlist מסוג EVENT שגדל תוך כדי — ו-Shaka
        // מתייחס אליו כשידור חי ומתחיל מ"הקצה": מאמצע הסרט, בלי אפשרות
        // לחזור אחורה, וכל כניסה מחדש מתחילה עוד יותר רחוק.
        await shaka.load(src, isLive ? undefined : Math.max(0, startTime > 1 ? startTime : 0));
        pickBest();
        if (!destroyed) {
          if (!isLive && startTime > 1) { try { videoEl.currentTime = startTime; } catch {} }
          videoEl.play().catch(() => {});
          setLoading(false);
          setupMediaSession(videoEl, movie);
          postNative({ type: "video_playing", value: true });
          armStall(async () => {
            if (await startNative()) armStall(() => { if (!destroyed) startFallback(); });
            else if (!destroyed) await startFallback();
          });
        }
      } catch {
        if (!destroyed) {
          const canNative = !!videoEl.canPlayType("application/vnd.apple.mpegurl");
          if (canNative && await startNative()) armStall(() => { if (!destroyed) startFallback(); });
          else await startFallback();
        }
      }
    };
    // loadScripts יכולה להיכשל (רשת/timeout) - בלי catch כאן זה היה משאיר
    // את הנגן תקוע לנצח על ה-loading spinner בלי שום משוב.
    init().catch(() => { if (!destroyed) setLoading(false); });
    const reportInterval = !isLive ? setInterval(() => {
      const v = videoElRef.current;
      if (v && !v.paused && !v.ended) {
        const dur = getUsableDuration(v);
        if (dur > 0) reportProgress(onProgressRef, v.currentTime, dur);
      }
    }, 5000) : null;
    return () => {
      destroyed = true;
      if (reportInterval) clearInterval(reportInterval);
      if (stallTimerRef.current) { stallTimerRef.current(); stallTimerRef.current = null; }
      const v = videoElRef.current;
      if (!isLive && v) { const dur = getUsableDuration(v); if (dur > 0) reportProgress(onProgressRef, v.currentTime, dur); }
      clearMediaSession(v);
      postNative({ type: "video_playing", value: false });
      playerRef.current?.shaka?.destroy();
      playerRef.current?.vjs?.dispose();
      playerRef.current = null; videoElRef.current = null;
      setVideoReady(false);
    };
  }, [src]);

  // ראו הערה מקבילה ב-DirectVideoPlayer: מדלגים למיקום השמור גם אם הוא
  // מגיע רק אחרי שהנגן כבר התחיל לטעון, כל עוד המשתמש עדיין ממש בהתחלה.
  useEffect(() => {
    const v = videoElRef.current;
    if (isLive || !v || startTime <= 1) return;
    if (resumedForRef.current === src) return;
    if (userSeekedRef.current) return;
    if (v.currentTime > 30) return;
    try { v.currentTime = startTime; resumedForRef.current = src; } catch {}
  }, [startTime, isLive, src]);

  const handleSkip = useCallback((side) => {
    const v = videoElRef.current;
    userSeekedRef.current = true;   // [resume] בחירה יזומה גוברת על השמור
    // seekTo ולא השמה ישירה: כשהנגן עוד לא יודע את אורך הסרט (moov בסוף
    // הקובץ, רשת איטית) השמה ישירה נבלעת בשקט והדילוג פשוט לא קורה.
    if (v) seekTo(v, Math.max(0, v.currentTime + (side === "forward" ? SKIP_SECONDS : -SKIP_SECONDS)));
    setSkipAnim(side);
    setTimeout(() => setSkipAnim(null), 700);
  }, []);

  return (
    <div style={{ flex: 1, position: "relative", background: "#000", minHeight: 0 }}>
      {loading && (
        <div style={{ position: "absolute", inset: 0, zIndex: 5, display: "flex", alignItems: "center", justifyContent: "center", background: "#000" }}>
        </div>
      )}
      <div ref={containerRef} style={{ position: "absolute", inset: 0 }} />
      <ControlsLayer videoRef={videoElRef} title={movie.title} episode={movie.episode_title ? `פרק ${movie.episode_number} - ${movie.episode_title}` : movie.episode_number ? `פרק ${movie.episode_number}` : null} onClose={onClose} onSkip={handleSkip} skipAnim={skipAnim} isLive={isLive} videoReady={videoReady} onNextEpisode={onNextEpisode} nextEpisodeLabel={nextEpisodeLabel} knownDuration={knownDuration} loading={loading} />
    </div>
  );
}

// ─── Iframe player with X always on top ──────────────────────
function IframePlayer({ src, movie, onClose }) {
  const [loaded, setLoaded] = useState(false);
  const TOP_BAR_HEIGHT = 64;

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", background: "#000", overflow: "hidden" }}>
      {/* X + title bar */}
      <div style={{
        height: TOP_BAR_HEIGHT, flexShrink: 0,
        padding: "12px 16px",
        background: "rgba(0,0,0,0.85)",
        display: "flex", alignItems: "center", justifyContent: "space-between",
        direction: "rtl",
      }}>
        <button
          onClick={onClose}
          style={{
            background: "rgba(18,19,23,0.8)", border: "1px solid rgba(255,255,255,0.13)", color: "#fff",
            borderRadius: "50%", width: 42, height: 42,
            display: "flex", alignItems: "center", justifyContent: "center",
            cursor: "pointer", WebkitTapHighlightColor: "transparent", outline: "none", flexShrink: 0,
          }}
        >
          <X size={21} strokeWidth={2.4} />
        </button>
        <div style={{ flex: 1, textAlign: "center" }}>
          <div style={{ color: "#fff", fontSize: 15, fontWeight: 700 }}>{movie.title}</div>
          {movie.episode_number && (
            <div style={{ color: "rgba(255,255,255,0.65)", fontSize: 12, marginTop: 2 }}>
              פרק {movie.episode_number}{movie.episode_title ? ` - ${movie.episode_title}` : ""}
            </div>
          )}
        </div>
        <div style={{ width: 42, flexShrink: 0 }} />
      </div>

      {/* loading spinner */}
      {!loaded && (
        <div style={{ position: "absolute", inset: 0, zIndex: 10, background: "#000", display: "flex", alignItems: "center", justifyContent: "center" }}>
          <div style={{ width: 48, height: 48, border: "4px solid rgba(255,255,255,0.2)", borderTop: "4px solid #E01019", borderRadius: "50%", animation: "spin 1s linear infinite" }} />
        </div>
      )}

      {/* iframe תופס את כל השטח שנשאר מתחת לכותרת */}
      <iframe
        key={src}
        src={src}
        onLoad={(e) => { setLoaded(true); if (DESK) e.currentTarget.focus(); }}
        style={{ flex: 1, width: "100%", border: "none", display: "block", minHeight: 0 }}
        allowFullScreen
        allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
      />
    </div>
  );
}

// ─── Main export ──────────────────────────────────────────────
export default function CustomVideoPlayer({ movie, onClose, startTime = 0, onProgress, onNextEpisode, nextEpisodeLabel }) {
  const isLive = !!movie.is_live;
  // ── שידור חי עם מקורות גיבוי ────────────────────────────────────────────
  // liveIdx בוחר את המקור הנוכחי. משמר הגיבוי (למטה) מקדם אותו כשהמקור לא
  // עולה, נתקע או נכשל. עם מקור אחד בלבד — הכל כמו קודם.
  const liveSrcs = isLive ? (movie._sources || webLiveSources(movie)) : null;
  const [liveIdx, setLiveIdx] = useState(0);
  const [liveNote, setLiveNote] = useState("");
  const rootRef = useRef(null);
  const liveCur = liveSrcs && liveSrcs.length ? liveSrcs[liveIdx % liveSrcs.length] : null;
  const playMovie = liveCur ? { ...movie, video_url: liveCur, video_id: liveCur } : movie;
  const rawSrc = buildSrc(playMovie, isLive ? 0 : startTime);
  const type = movie.type || "direct";

  // מסלול תיקון-הקול. מתחילים בו מיד אם כבר גילינו בעבר שהפריט הזה אילם;
  // אחרת מנגנים רגיל, ועוברים רק אם הדפדפן באמת לא פענח אודיו. כך שאר
  // הקטלוג — שרובו תקין — לא משלם שום מחיר.
  const fixedSrc = isLive ? null : audioFixSrc(rawSrc);
  const transcodeSrc = isLive ? null : transcodeFixSrc(rawSrc);
  const [useAudioFix, setUseAudioFix] = useState(false);
  // הכתובת שהשרת החזיר למסלול תיקון-הקול. ראה goAudioFix.
  const [fixUrl, setFixUrl] = useState(null);
  // אורך הסרט כפי שהשרת קרא אותו מהקובץ עצמו. ראה השימוש ב-BottomBar:
  // בהמרה זורמת הנגן לבדו לא יודע כמה זמן הסרט, ומציג 0:00 / 0:00.
  const [knownDuration, setKnownDuration] = useState(0);
  // פריט שכבר התגלה כלא-נתמך — ישר ל-/vt, בלי לשלם שוב את כשל הנגינה.
  const [useTranscode, setUseTranscode] = useState(
    () => !!transcodeSrc && loadUnsupportedSet().has(movie.id));
  // לאן ההמרה הולכת בפועל. null = עוד שואלים את השרת. ראה האפקט למטה.
  const [convUrl, setConvUrl] = useState(null);
  const [resumeAt, setResumeAt] = useState(startTime);

  // ההמרה (/vt) מנצחת: קובץ לא-נתמך בכלל לא נפתח, ולכן תיקון-הקול לא רלוונטי לו.
  const src = useTranscode && transcodeSrc ? convUrl
            : useAudioFix && (fixUrl || fixedSrc) ? (fixUrl || fixedSrc)
            : rawSrc;

  // ── מעבר למסלול תיקון-הקול, מהמקום שבו הצופה נמצא ──────────────────────
  //
  // קודם זה הלך ישר ל-/vh, ועל הקובץ של דוד זה היה מסלול ללא מוצא:
  //
  //     GET /vh/-1003936100530/7170/index.m3u8  →  415
  //     {"detail":"אין ftyp — לא קובץ MP4"}
  //
  // ‎/vh בונה את נקודות החיתוך מה-moov של MP4, ולכן הוא מסרב ל-MKV —
  // כלומר דווקא לקבצים שהכי צריכים אותו. זה, ולא הזיהוי, מה שהשאיר את
  // הסרט בלי קול **בכל** דפדפן: הזיהוי עבד, היעד היה שבור.
  //
  // לכן שואלים את השרת לאן ללכת. ‎/vodinfo מחזיר ‎/vh לקובץ MP4 (בדיוק
  // מה שהיה כאן קודם, בלי שינוי) ו-‎/vt לקובץ שאינו MP4. אם אין תשובה —
  // נשארים על ‎/vh, שזו ההתנהגות הישנה.
  const goAudioFix = (at) => {
    rememberSilent(movie.id);
    const apply = (url, dur) => {
      if (url) setFixUrl(url);
      if (dur) setKnownDuration(dur);
      setResumeAt(Math.max(0, at || 0));
      setUseAudioFix(true);
    };
    const info = vodInfoSrc(rawSrc);
    if (!info) return apply(null);
    // ממתינים לתשובה ולא מחליפים פעמיים: החלפה ל-/vh ואז ל-/vt הייתה
    // מקפיצה את הצופה פעמיים, והראשונה ממילא נכשלת על הקבצים האלה.
    fetchVodInfo(info)
      .then(d => apply(d && d.url ? d.url : null, d && d.duration))
      .catch(() => apply(null));
  };
  const switchToAudioFix = goAudioFix;

  // פריט שכבר ידוע כאילם: פותרים מיד עם פתיחת הנגן, בלי לשלם שוב את
  // שלוש השניות של הזיהוי.
  useEffect(() => {
    if (isLive || !fixedSrc) return;
    if (loadSilentSet().has(movie.id)) goAudioFix(startTime || 0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ── איזו המרה ───────────────────────────────────────────────────────────
  // ‎/vt ממיר מההתחלה ברצף, ולכן אי אפשר להריץ קדימה מעבר למה שכבר הומר:
  // לוחצים על הפס והסרט נשאר במקומו. ‎/vh נותן רשימה שלמה מראש ומריצים בו
  // לכל נקודה. השרת יודע אם הקובץ מתאים ל-‎/vh (‎/vodinfo); אם לא, או אם אין
  // תשובה — ‎/vt, כמו קודם.
  useEffect(() => {
    if (!useTranscode || convUrl || !transcodeSrc) return;
    const info = vodInfoSrc(rawSrc);
    let done = false;
    const pick = (d) => {
      if (done) return;
      done = true;
      if (d && d.duration) setKnownDuration(d.duration);
      setConvUrl(d && /\/vh\/-?\d+\/\d+\//.test(d.url || "") ? d.url : transcodeSrc);
    };
    const t = setTimeout(() => pick(null), 20000);
    fetchVodInfo(info).then(d => {
      // תשובה אחרי שכבר התחלנו: לא מחליפים, אבל האורך עדיין שימושי
      if (done && d && d.duration) setKnownDuration(d.duration);
      pick(d);
    }).catch(() => pick(null));
    return () => { done = true; clearTimeout(t); };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [useTranscode]);

  // ‎/vh מעתיק וידאו h264 כמו שהוא, ויש כאלה (10 סיביות) שהדפדפן לא מנגן גם
  // כך. לא זז כלום אחרי 45 שניות → ‎/vt, שמקודד הכול מחדש.
  useEffect(() => {
    if (!useTranscode || !convUrl || convUrl === transcodeSrc) return;
    let sec = 0, from = null;
    const iv = setInterval(() => {
      const v = rootRef.current && rootRef.current.querySelector("video");
      if (v && v.readyState >= 2) {
        if (from === null) from = v.currentTime;
        if (v.paused || Math.abs(v.currentTime - from) > 0.5) { clearInterval(iv); return; }
      }
      if (++sec >= 45) { clearInterval(iv); setConvUrl(transcodeSrc); }
    }, 1000);
    return () => clearInterval(iv);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [useTranscode, convUrl]);

  // מעבר למסלול ההמרה כשהדפדפן לא יודע לפענח את הקובץ בכלל (AVI, code 4).
  const switchToTranscode = (at) => {
    rememberUnsupported(movie.id);
    setResumeAt(Math.max(0, at || 0));
    setUseTranscode(true);
  };

  // ── משמר גיבוי לשידור חי ────────────────────────────────────────────────
  // לא תלוי בנגן הספציפי (HLS / TS / ישיר): מסתכל על ה-<video> שבתוך הנגן.
  //   • לא התחיל לזוז תוך 25 שניות            → המקור הבא
  //   • ניגן ונתקע 20 שניות (לא בהשהיה יזומה)  → המקור הבא
  //   • שגיאת וידאו, או שהנגן הסיר את ה-<video> → המקור הבא
  // iframe אי אפשר לבדוק, ולכן עליו המשמר לא פועל. אחרי שני סבבים מלאים בלי
  // הצלחה מפסיקים להחליף, כדי לא להקפיץ את הצופה בלי סוף.
  useEffect(() => {
    if (!isLive || !liveSrcs || liveSrcs.length < 2 || !src) return;
    if (isIframeUrl(src, type)) return;
    if (liveIdx >= liveSrcs.length * 2) return;
    const started = Date.now();
    let lastT = null, lastMove = started, ever = false, hadVideo = false, badSince = 0, done = false;
    const next = (why) => {
      if (done) return; done = true;
      const n = liveIdx + 1;
      const total = liveSrcs.length;
      setLiveNote(n >= total * 2 ? "אף מקור לא עונה כרגע"
        : `${why} — עובר למקור ${(n % total) + 1} מתוך ${total}`);
      setLiveIdx(n);
    };
    const iv = setInterval(() => {
      const v = rootRef.current && rootRef.current.querySelector("video");
      const now = Date.now();
      if (!v) {
        if ((hadVideo && now - lastMove > 4000) || now - started > 25000) next("המקור לא עונה");
        return;
      }
      hadVideo = true;
      if (v.error) {
        if (!badSince) badSince = now;
        if (now - badSince > 3000) next("המקור נכשל");
        return;
      }
      badSince = 0;
      if (lastT === null) lastT = v.currentTime;
      else if (v.currentTime > lastT + 0.1) { lastT = v.currentTime; lastMove = now; ever = true; return; }
      if (ever && v.paused) { lastMove = now; return; }
      if (now - lastMove > (ever ? 20000 : 25000)) next(ever ? "השידור נתקע" : "המקור לא עונה");
    }, 2000);
    return () => clearInterval(iv);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isLive, src, liveIdx]);

  useEffect(() => {
    if (!liveNote) return;
    const t = setTimeout(() => setLiveNote(""), 5000);
    return () => clearTimeout(t);
  }, [liveNote]);

  useEffect(() => {
    postNative({ type: "player_open", value: true });
    return () => postNative({ type: "player_open", value: false });
  }, []);

  return (
    <div data-cvp ref={rootRef} style={{ position: "fixed", inset: 0, background: "#000", zIndex: 9999, display: "flex", flexDirection: "column" }}>
      <style>{spinStyle}</style>
      {liveNote && (
        <div role="status" style={{ position: "absolute", top: 18, left: "50%", transform: "translateX(-50%)", zIndex: 10001,
          background: "rgba(18,19,23,.94)", color: "#fff", padding: "9px 16px", borderRadius: 999, fontSize: 14,
          direction: "rtl", border: "1px solid rgba(255,255,255,.14)", whiteSpace: "nowrap" }}>
          {liveNote}
        </div>
      )}
      {useTranscode && transcodeSrc && !convUrl ? (
        <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center" }}>
          <button onClick={onClose} aria-label="סגור" style={{ position: "absolute", top: 16, right: 16, background: "rgba(255,255,255,0.1)", border: "none", color: "#fff", borderRadius: "50%", width: 42, height: 42, cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center" }}>
            <X size={22} />
          </button>
          <div style={{ width: 56, height: 56, boxSizing: "border-box", border: "4px solid rgba(255,255,255,0.2)", borderTop: "4px solid #E01019", borderRadius: "50%", animation: "spin 1s linear infinite" }} />
        </div>
      ) : !src ? (
        <div style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 16 }}>
          <button onClick={onClose} style={{ position: "absolute", top: 16, right: 16, background: "rgba(255,255,255,0.1)", border: "none", color: "#fff", borderRadius: "50%", width: 42, height: 42, cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center" }}>
            <X size={22} />
          </button>
          <span style={{ fontSize: 40 }}>🎬</span>
          <p style={{ color: "#888", fontSize: 15 }}>אין קישור וידאו זמין</p>
        </div>
      ) : isLive && isRawTsUrl(src) ? (
        <TsPlayer key={src} src={src} movie={movie} onClose={onClose} />
      ) : isHlsUrl(src) ? (
        <HlsPlayer key={src} src={src} movie={movie} onClose={onClose} startTime={resumeAt} onProgress={onProgress} isLive={isLive} onNextEpisode={onNextEpisode} nextEpisodeLabel={nextEpisodeLabel} knownDuration={knownDuration} />
      ) : isIframeUrl(src, type) ? (
        <IframePlayer src={src} movie={movie} onClose={onClose} />
      ) : (
        <DirectVideoPlayer src={src} movie={movie} onClose={onClose} startTime={resumeAt} onProgress={onProgress} onNextEpisode={onNextEpisode} nextEpisodeLabel={nextEpisodeLabel} onSilent={fixedSrc ? switchToAudioFix : null} onUnsupported={transcodeSrc ? switchToTranscode : null} />
      )}
    </div>
  );
}
