import { useEffect, useRef, useState } from "react";
import { cinemaHtml } from "./cinema";
import { wallArt, loadWall, fetchWall, pushWall } from "./cinemaAssets";

// קיר התמונות הקעור מאחורי מסך הכניסה. ראה cinema.js.
export default function CinemaWall({ center = 0.3 }) {
  const frame = useRef(null);
  const [first] = useState(loadWall);
  const [html] = useState(() => cinemaHtml({ mode: "login", posters: first, art: wallArt(), center }));

  // ביקור ראשון: עוד אין תמונות שמורות — מביאים את תמונות היום ומחליפים את האיורים.
  useEffect(() => {
    if (!first.length) fetchWall().then(list => pushWall(frame, list));
  }, [first]);

  return (
    <iframe ref={frame} title="" aria-hidden="true" tabIndex={-1} srcDoc={html}
      style={{ position: "fixed", inset: 0, width: "100%", height: "100%", border: "none",
               pointerEvents: "none", background: "#050506" }} />
  );
}
