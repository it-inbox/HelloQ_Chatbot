// Makes every orb's eyes follow the pointer. One listener for the whole page; the eyes are moved
// with two CSS variables (--look-x / --look-y, each from -1 to 1) so the blink animation is untouched.

let frame = 0;
let point = null;

function update() {
  frame = 0;
  if (!point) return;
  for (const orb of document.querySelectorAll(".orb")) {
    const box = orb.getBoundingClientRect();
    if (!box.width) continue;
    const dx = point.x - (box.left + box.width / 2);
    const dy = point.y - (box.top + box.height / 2);
    const dist = Math.hypot(dx, dy) || 1;
    const pull = Math.min(dist / 160, 1); // close to the ball = small move, far away = full move
    orb.style.setProperty("--look-x", ((dx / dist) * pull).toFixed(3));
    orb.style.setProperty("--look-y", ((dy / dist) * pull).toFixed(3));
  }
}

/** Point the eyes at a spot (viewport coordinates of this document). */
export function lookAt(x, y) {
  point = { x, y };
  if (!frame) frame = requestAnimationFrame(update);
}

/** Follow the mouse or finger. */
export function trackEyes() {
  window.addEventListener("pointermove", (event) => lookAt(event.clientX, event.clientY), { passive: true });
  window.addEventListener("pointerdown", (event) => lookAt(event.clientX, event.clientY), { passive: true });
}
