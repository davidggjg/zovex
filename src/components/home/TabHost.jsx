import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createSwipeTabs } from "./swipeTabs";

// מחזיק את הלשוניות טעונות זו לצד זו (ראו swipeTabs.js). הנוכחית נבנית מיד;
// השאר נבנות ברקע אחת־אחת אחרי שהקטלוג הגיע, כדי לא להאט את הפתיחה.
export default function TabHost({ order, tab, ready, panes, onSwipe, apiRef }) {
  const rootRef = useRef(null);
  const engine = useRef(null);
  const latest = useRef({}); latest.current = { order, onSwipe };
  const refs = useRef({});
  const [built, setBuilt] = useState(() => ({ [tab]: true }));
  if (!built[tab]) built[tab] = true;      // לחיצה על לשונית שעוד לא נבנתה: נבנית עכשיו

  useLayoutEffect(() => {
    const e = createSwipeTabs(rootRef.current, {
      getOrder: () => latest.current.order,
      onSwipe: (t) => latest.current.onSwipe(t),
    });
    engine.current = e; if (apiRef) apiRef.current = e;
    return () => { e.destroy(); engine.current = null; if (apiRef) apiRef.current = null; };
  }, []);

  useLayoutEffect(() => {
    for (const t of order) engine.current.attach(t, refs.current[t] || null);
    engine.current.show(tab);
  });

  useEffect(() => {
    if (!ready) return;
    const next = order.find((t) => !built[t]);
    if (!next) return;
    const id = setTimeout(() => setBuilt((b) => ({ ...b, [next]: true })), 350);
    return () => clearTimeout(id);
  }, [ready, built, order]);

  return (
    <div ref={rootRef} className="zv-tabs">
      {order.map((t) => built[t] && (
        <div key={t} ref={(el) => { refs.current[t] = el; }} className="zv-tab" data-tab={t}>
          <div>{panes[t]()}</div>
        </div>
      ))}
    </div>
  );
}
