/* ZOVEX · zv-guard — צד-הלקוח של ההגנה על המדיה.
 *
 * מה קורה כאן:
 *   1. פותחים סשן-ניגון מול ‎/px/open‎ (הבקשה נחתמת ע"י zv-auth).
 *   2. גוזרים את מפתח-המדיה מתוך מפתח-הסשן של ה-handshake:
 *        K_media = HMAC(מפתח-הסשן, "zvx-media/v1/" + ps)
 *      מפתח-הסשן הוא CryptoKey שנולד non-extractable ולא יוצא מהדפדפן אף
 *      פעם, ולכן גם K_media לא ניתן לחילוץ — לא מ-DevTools ולא מתוסף.
 *   3. מתקינים response filter על Shaka: כל מקטע מפוענח (AES-256-CTR) רגע
 *      לפני שהוא נכנס ל-MediaSource. ל-‎<video>‎ יש blob בלבד — אין כתובת
 *      לשמור-בשם, ואין קובץ שלם בשום שלב.
 *   4. שולחים דופק עם מיקום הניגון, כדי שהשרת יידע לפתוח את החלון קדימה
 *      כשהצופה קופץ באמת.
 *
 * אם השרת מחזיר 404/401 (הגארד כבוי או אין אימות מכשיר) — מחזירים null
 * והנגן ממשיך בדיוק כמו קודם. זה מה שמאפשר הטמעה הדרגתית בלי לשבור כלום.
 */
(function () {
  if (window.__zvGuard) return; window.__zvGuard = true;
  const enc = new TextEncoder();
  const SRC_RE = /\/(vh|vt)\/(-?\d+)\/(\d+)\/index\.m3u8/;

  function parse(src) {
    const m = SRC_RE.exec(src || "");
    if (!m) return null;
    let exp = 0, sig = "";
    try {
      const q = new URL(src, location.href).searchParams;
      exp = parseInt(q.get("exp") || "0", 10) || 0;
      sig = q.get("sig") || "";
    } catch { /* כתובת יחסית בלי query — תקין */ }
    return { route: m[1], chat: parseInt(m[2], 10), msg: parseInt(m[3], 10), exp, sig };
  }

  async function derive(ps) {
    // zv-auth מחזיק את מפתח ה-HMAC של הסשן. ממנו — ובלי אף סיבוב רשת —
    // נגזר מפתח המדיה. אותה נוסחה בדיוק רצה בשרת (zv_guard._media_key).
    const s = await window.zvAuth.session();
    const bits = await crypto.subtle.sign("HMAC", s.key, enc.encode("zvx-media/v1/" + ps));
    const aes = await crypto.subtle.importKey("raw", bits, "AES-CTR", false, ["decrypt"]);
    const mac = await crypto.subtle.importKey(
      "raw", bits, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
    return { aes, mac };
  }

  async function ivFor(mac, name) {
    const full = await crypto.subtle.sign("HMAC", mac, enc.encode("zvx-iv/v1/" + name));
    return new Uint8Array(full).slice(0, 16);
  }

  /** פותח סשן ניגון. מחזיר null כשאין הגנה — ואז מנגנים את src כרגיל. */
  async function open(src) {
    const p = parse(src);
    if (!p || !window.zvAuth) return null;
    let d;
    try {
      const r = await fetch("/px/open", {
        method: "POST", cache: "no-store",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(p),
      });
      if (!r.ok) return null;          // 404 = הגארד כבוי, 401 = אין מכשיר
      d = await r.json();
    } catch { return null; }
    if (!d || !d.ps || !d.url) return null;

    const ps = d.ps;
    const keys = d.enc === "zvx-ctr-v1" ? await derive(ps).catch(() => null) : null;
    if (d.enc === "zvx-ctr-v1" && !keys) return null;   // בלי מפתח אין ניגון

    let beatTimer = 0, closed = false;
    const mine = new RegExp("/px/" + ps.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "/");

    return {
      ps,
      url: d.url,
      encrypted: !!keys,

      /** מתקין את מסנן הפענוח על נגן Shaka. */
      install(player) {
        if (!keys) return;
        const NE = player.getNetworkingEngine();
        const SEG = window.shaka.net.NetworkingEngine.RequestType.SEGMENT;
        NE.registerResponseFilter(async (type, response) => {
          if (type !== SEG || !response.data) return;
          const uri = response.uri || "";
          if (!mine.test(uri)) return;
          const name = uri.split("?")[0].split("#")[0].split("/").pop();
          const iv = await ivFor(keys.mac, name);
          // CTR: אותו אורך בדיוק, בלי ריפוד. length:128 = כל הבלוק הוא
          // המונה — זהה ל-modes.CTR של OpenSSL בצד השרת (נבדק מול וקטור).
          response.data = await crypto.subtle.decrypt(
            { name: "AES-CTR", counter: iv, length: 128 }, keys.aes, response.data);
        });
      },

      /** דופק: מדווח מיקום ניגון כדי שהשרת יפתח את החלון בקפיצה אמיתית. */
      startBeat(getTime) {
        const send = () => {
          if (closed) return;
          const t = Number(getTime && getTime()) || 0;
          fetch("/px/beat", {
            method: "POST", cache: "no-store", keepalive: true,
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ps, t }),
          }).catch(() => {});
        };
        send();
        beatTimer = setInterval(send, 10000);
      },

      /** קפיצה מיידית: שולחים דופק עכשיו ולא מחכים לטיימר. */
      seeked(t) {
        if (closed) return;
        fetch("/px/beat", {
          method: "POST", cache: "no-store", keepalive: true,
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ps, t: Number(t) || 0 }),
        }).catch(() => {});
      },

      close() {
        if (closed) return;
        closed = true;
        if (beatTimer) clearInterval(beatTimer);
        // keepalive כדי שהסגירה תצא גם כשהטאב נסגר — אחרת הסשן נשאר
        // תפוס עד ה-reaper ומגבלת-המקביליות נאכלת לחינם.
        fetch("/px/close", {
          method: "POST", keepalive: true,
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ps, t: 0 }),
        }).catch(() => {});
      },
    };
  }

  window.zvGuard = { open, parse };
})();
