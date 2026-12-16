// ── מקורות לשידור חי: ראשי + גיבויים ───────────────────────────────────────
//
// בפאנל אפשר לתת לכל ערוץ כמה קישורים (video_url + backup_urls). הנגן מתחיל
// בראשון, ואם הוא לא עולה או נתקע — עובר לבא אחריו.
//
// קישור http:// לא יכול לרוץ באתר: הדף מוגש ב-https, והדפדפן חוסם תוכן
// לא-מאובטח בתוך דף מאובטח (mixed content). לכן באתר מסננים אותם, וערוץ
// שכל הקישורים שלו http לא מוצג באתר בכלל — הוא קיים רק באפליקציה, שבה
// http עובד.

export function allLiveSources(m) {
  const out = [];
  const list = [m && (m.video_url || m.video_id),
                ...(m && Array.isArray(m.backup_urls) ? m.backup_urls : [])];
  for (const u of list) {
    const s = String(u || "").trim();
    if (s && !out.includes(s)) out.push(s);
  }
  return out;
}

export function isHttpOnlySource(s) {
  const v = String(s || "").trim();
  return /^http:\/\//i.test(v) || /<iframe[^>]*\ssrc=["']http:\/\//i.test(v);
}

export function webLiveSources(m) {
  const all = allLiveSources(m);
  const secure = typeof location !== "undefined" && location.protocol === "https:";
  return secure ? all.filter(s => !isHttpOnlySource(s)) : all;
}

// מחזיר את הערוצים שאפשר להציג באתר, כשהמקור הראשון שעובד באתר הוא ה-video_url
// שלהם — כך שכל שאר הקוד (כרטיסים, קישור ישיר, נגן) ממשיך לעבוד בלי שינוי.
export function forWeb(list) {
  const out = [];
  for (const m of list || []) {
    const s = webLiveSources(m);
    if (!s.length) continue;
    out.push({ ...m, video_url: s[0], video_id: s[0], _sources: s });
  }
  return out;
}
