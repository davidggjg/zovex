// השם כמו בלוגו: Z גדולה ו-ovex קטן, נטוי, בכסף מוברש. הצבע והגופן ב-index.css.
export default function Logo({ size = 24, style }) {
  return (
    <span className="zv-mark" aria-label="ZOVEX" style={{ fontSize: size, ...style }}>
      <b>Z</b>ovex
    </span>
  );
}
