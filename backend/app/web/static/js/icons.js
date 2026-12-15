// Small line icons (24x24, drawn with the current text colour). Built with createElementNS, no innerHTML.

const NS = "http://www.w3.org/2000/svg";

const SHAPES = {
  clip: [["path", { d: "M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" }]],
  mic: [
    ["path", { d: "M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" }],
    ["path", { d: "M19 10v2a7 7 0 0 1-14 0v-2" }],
    ["path", { d: "M12 19v4M8 23h8" }],
  ],
  send: [
    ["path", { d: "M22 2L11 13" }],
    ["path", { d: "M22 2l-7 20-4-9-9-4 20-7z" }],
  ],
  camera: [
    ["path", { d: "M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z" }],
    ["circle", { cx: "12", cy: "13", r: "4" }],
  ],
  speaker: [
    ["path", { d: "M11 5L6 9H2v6h4l5 4V5z" }],
    ["path", { d: "M19.07 4.93a10 10 0 0 1 0 14.14M15.54 8.46a5 5 0 0 1 0 7.07" }],
  ],
  stop: [["rect", { x: "6", y: "6", width: "12", height: "12", rx: "2" }]],
  copy: [
    ["rect", { x: "9", y: "9", width: "13", height: "13", rx: "2" }],
    ["path", { d: "M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" }],
  ],
  check: [["path", { d: "M20 6L9 17l-5-5" }]],
  arrow: [["path", { d: "M5 12h14M13 6l6 6-6 6" }]],
  spinner: [["path", { d: "M21 12a9 9 0 1 1-6.2-8.55" }]],
};

export function icon(name, size = 20) {
  const svg = document.createElementNS(NS, "svg");
  const attrs = {
    width: size, height: size, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor",
    "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true", focusable: "false",
  };
  for (const [key, value] of Object.entries(attrs)) svg.setAttribute(key, String(value));
  if (name === "spinner") svg.setAttribute("class", "spin");
  for (const [tag, props] of SHAPES[name]) {
    const shape = document.createElementNS(NS, tag);
    for (const [key, value] of Object.entries(props)) shape.setAttribute(key, value);
    svg.append(shape);
  }
  return svg;
}

/** Replace a button's icon. */
export function setIcon(button, name, size = 20) {
  button.replaceChildren(icon(name, size));
}
