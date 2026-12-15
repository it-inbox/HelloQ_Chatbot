import { useEffect, useRef } from "react";

/*
 * Qbot's face: a soft gradient ball with two glowing eyes. Pure CSS (no image), so it stays sharp
 * at any size. `size` is a number of pixels or any CSS length. The eyes follow the pointer: one
 * listener for the whole page moves every orb through two CSS variables (--hq-look-x/-y, -1 to 1),
 * which leaves the blink animation alone.
 */
const orbs = new Set();
let frame = 0;
let point = null;

function update() {
  frame = 0;
  if (!point) return;
  for (const el of orbs) {
    const box = el.getBoundingClientRect();
    if (!box.width) continue;
    const dx = point.x - (box.left + box.width / 2);
    const dy = point.y - (box.top + box.height / 2);
    const dist = Math.hypot(dx, dy) || 1;
    const pull = Math.min(dist / 160, 1); // near the ball = small move, far away = full move
    el.style.setProperty("--hq-look-x", ((dx / dist) * pull).toFixed(3));
    el.style.setProperty("--hq-look-y", ((dy / dist) * pull).toFixed(3));
  }
}

function onPointer(event) {
  point = { x: event.clientX, y: event.clientY };
  if (!frame) frame = requestAnimationFrame(update);
}

function register(el) {
  if (orbs.size === 0) {
    window.addEventListener("pointermove", onPointer, { passive: true });
    window.addEventListener("pointerdown", onPointer, { passive: true });
  }
  orbs.add(el);
  return () => {
    orbs.delete(el);
    if (orbs.size === 0) {
      window.removeEventListener("pointermove", onPointer);
      window.removeEventListener("pointerdown", onPointer);
    }
  };
}

export default function Orb({ size = 40, className = "" }) {
  const ref = useRef(null);
  useEffect(() => register(ref.current), []);
  const value = typeof size === "number" ? `${size}px` : size;
  return (
    <span ref={ref} className={`hq-orb ${className}`.trim()} style={{ "--hq-orb-size": value }} aria-hidden="true">
      <i />
      <i />
    </span>
  );
}
