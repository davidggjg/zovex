import { useEffect, useRef, useState } from "react";
import { cinemaHtml } from "./cinema";
import { WALL_ART, loadWall, refreshWall } from "./cinemaAssets";

// קיר התמונות הקעור מאחורי מסך הכניסה. ראה cinema.js.
export default function CinemaWall({ center = 0.3 }) {
  const frame = useRef(null);
  const [first] = useState(loadWall);
  const [html] = useState(() => cinemaHtml({ mode: "login", posters: first, art: WALL_ART, center }));

  // ביקור ראשון: עוד אין תמונות שמורות, ולכן מביאים את תחילת הקטלוג —
  // אותה קריאה קלה שדף הבית עושה ממילא — ומחליפים את האיורים.
  useEffect(() => {
    if (first.length) return undefined;
    let alive = true;
    fetch("/content/lite?limit=800").then(r => (r.ok ? r.json() : [])).then(movies => {
      const list = refreshWall(movies);
      const push = (tries) => {
        if (!alive || !list.length) return;
        const add = frame.current?.contentWindow?.zvPosters;
        if (add) add(list); else if (tries > 0) setTimeout(() => push(tries - 1), 250);
      };
      push(20);
    }).catch(() => {});
    return () => { alive = false; };
  }, [first]);

  return (
    <iframe ref={frame} title="" aria-hidden="true" tabIndex={-1} srcDoc={html}
      style={{ position: "fixed", inset: 0, width: "100%", height: "100%", border: "none",
               pointerEvents: "none", background: "#050506" }} />
  );
}
