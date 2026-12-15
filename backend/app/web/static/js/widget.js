/*
 * HelloQ chat widget loader. Add ONE line to any page of your website:
 *
 *   <script src="https://YOUR-CHAT-SERVER/static/js/widget.js" defer></script>
 *
 * It adds a round chat button in the bottom corner. Clicking it opens the HelloQ chat in a
 * panel; clicking again (or the x, or Esc) closes it. The chat itself runs in an <iframe> from
 * your chat server, so the website's CSS and scripts cannot touch it.
 *
 * Optional attributes on the <script> tag:
 *   data-position="left"      put the button on the left (default: right)
 *   data-open="true"          open on first visit (default: closed)
 *   data-chat-url="https://…" chat server, if it differs from where widget.js is loaded
 *
 * Page API:  HelloQChat.open() · .close() · .toggle() · .isOpen()
 *
 * Needs on the server:  EMBED_ALLOWED_ORIGINS=https://your-website.com
 * Styles are set from script (not a <style> tag or inline attribute), so strict page CSPs
 * that allow this script and the iframe will work.
 */
(function () {
  "use strict";
  if (window.HelloQChat) return;

  var script = document.currentScript;
  var data = (script && script.dataset) || {};

  function originOf(value) {
    try {
      var url = new URL(value, location.href);
      return url.protocol === "https:" || url.protocol === "http:" ? url.origin : "";
    } catch (e) {
      return "";
    }
  }

  var chatOrigin = originOf(data.chatUrl || (script && script.src) || "");
  if (!chatOrigin) {
    if (window.console) console.error("[HelloQ] widget.js could not work out the chat server address.");
    return;
  }

  var STORE_KEY = "helloq-chat-open";
  var Z = 2147483000;
  var GRADIENT = "linear-gradient(110deg, #ee48b6, #fa8b9c 52%, #8c62f4)";
  var onLeft = data.position === "left";
  var reduceMotion = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var phone = window.matchMedia ? matchMedia("(max-width: 480px)") : { matches: false };

  var open = false;
  var iframe = null;
  var panel;
  var launcher;
  var iconClose;
  var ball;
  var eyes = [];
  var lookFrame = 0;
  var lookPoint = null;

  function style(el, rules) {
    for (var name in rules) el.style.setProperty(name, rules[name]);
  }

  function svg(pathData) {
    var ns = "http://www.w3.org/2000/svg";
    var el = document.createElementNS(ns, "svg");
    el.setAttribute("viewBox", "0 0 24 24");
    el.setAttribute("width", "28");
    el.setAttribute("height", "28");
    el.setAttribute("fill", "none");
    el.setAttribute("stroke", "#fff");
    el.setAttribute("stroke-width", "2");
    el.setAttribute("stroke-linecap", "round");
    el.setAttribute("stroke-linejoin", "round");
    el.setAttribute("aria-hidden", "true");
    var path = document.createElementNS(ns, "path");
    path.setAttribute("d", pathData);
    el.appendChild(path);
    return el;
  }

  function remember(value) {
    try {
      sessionStorage.setItem(STORE_KEY, value ? "1" : "0");
    } catch (e) {
      /* private mode: the widget still works, it just forgets */
    }
  }

  function wasOpen() {
    try {
      var saved = sessionStorage.getItem(STORE_KEY);
      if (saved !== null) return saved === "1";
    } catch (e) {
      /* ignore */
    }
    return data.open === "true";
  }

  function layout() {
    var side = onLeft ? "left" : "right";
    var other = onLeft ? "right" : "left";
    var transition = reduceMotion
      ? "none"
      : open
        ? "opacity .18s ease, transform .18s ease, visibility 0s"
        : "opacity .18s ease, transform .18s ease, visibility 0s linear .18s";

    if (phone.matches) {
      style(panel, {
        top: "0", right: "0", bottom: "0", left: "0",
        width: "100%", height: "100%", "border-radius": "0",
      });
      panel.style.setProperty("height", "100dvh"); // ignored by browsers without dvh
    } else {
      style(panel, {
        top: "auto", bottom: "92px", width: "min(400px, calc(100vw - 24px))",
        height: "min(680px, calc(100vh - 116px))", "border-radius": "20px",
      });
      panel.style.setProperty("height", "min(680px, calc(100dvh - 116px))");
      panel.style.setProperty(side, "20px");
      panel.style.setProperty(other, "auto");
    }
    style(panel, {
      opacity: open ? "1" : "0",
      visibility: open ? "visible" : "hidden",
      transform: open ? "none" : "translateY(12px) scale(.98)",
      transition: transition,
    });
    // On a phone the open panel covers the screen and has its own close button.
    launcher.style.setProperty("display", open && phone.matches ? "none" : "flex");
    launcher.setAttribute("aria-expanded", open ? "true" : "false");
    launcher.setAttribute("aria-label", open ? "Close Qbot chat" : "Open Qbot chat");
    ball.style.setProperty("display", open ? "none" : "block");
    launcher.style.setProperty("background", open ? GRADIENT : "transparent");
    iconClose.style.setProperty("display", open ? "block" : "none");
  }

  // The launcher's ball: gradient layers and two eyes, all styled from script (strict page CSPs).
  function makeBall() {
    var size = 60;
    ball = document.createElement("span");
    ball.setAttribute("aria-hidden", "true");
    style(ball, {
      position: "relative", display: "block", width: size + "px", height: size + "px", "border-radius": "50%",
      background:
        "radial-gradient(circle at 80% 18%, #5a63e0 0, transparent 46%)," +
        "radial-gradient(circle at 18% 22%, #ff8bd8 0, transparent 52%)," +
        "radial-gradient(circle at 24% 84%, #ff9650 0, transparent 54%)," +
        "radial-gradient(circle at 80% 80%, #c58bff 0, transparent 52%)," +
        "radial-gradient(circle at 50% 52%, #cf3fa0 0, #a23fb9 75%)",
      "box-shadow": "inset -4px -6px 14px rgba(120, 40, 170, .35), inset 4px 4px 11px rgba(255, 255, 255, .6)",
    });
    ["31%", "55%"].forEach(function (left) {
      var eye = document.createElement("i");
      style(eye, {
        position: "absolute", top: "31%", left: left, width: "14%", height: "24%", background: "#fff",
        "border-radius": "50% 50% 32% 32% / 85% 85% 18% 18%", "transform-origin": "50% 70%",
        "box-shadow": "0 0 5px rgba(255, 255, 255, .95)",
      });
      if (!reduceMotion && eye.animate) {
        eye.animate(
          [{ transform: "scaleY(1)", offset: 0 }, { transform: "scaleY(1)", offset: 0.94 },
           { transform: "scaleY(.1)", offset: 0.97 }, { transform: "scaleY(1)", offset: 1 }],
          { duration: 5500, iterations: Infinity }
        );
      }
      eyes.push(eye);
      ball.appendChild(eye);
    });
  }

  // Eyes follow the pointer anywhere on the page, and the same position goes into the chat panel.
  function lookTick() {
    lookFrame = 0;
    if (!lookPoint) return;
    var box = launcher.getBoundingClientRect();
    var dx = lookPoint.x - (box.left + box.width / 2);
    var dy = lookPoint.y - (box.top + box.height / 2);
    var dist = Math.hypot(dx, dy) || 1;
    var pull = Math.min(dist / 160, 1);
    var x = (dx / dist) * pull * 4;
    var y = (dy / dist) * pull * 3;
    eyes.forEach(function (eye) { eye.style.setProperty("translate", x.toFixed(2) + "px " + y.toFixed(2) + "px"); });
    if (open && iframe && iframe.contentWindow) {
      var frameBox = iframe.getBoundingClientRect();
      iframe.contentWindow.postMessage(
        { source: "helloq-widget", type: "look", x: lookPoint.x - frameBox.left, y: lookPoint.y - frameBox.top },
        chatOrigin
      );
    }
  }

  function onPointer(event) {
    lookPoint = { x: event.clientX, y: event.clientY };
    if (!lookFrame) lookFrame = requestAnimationFrame(lookTick);
  }

  function tellChat(type) {
    if (iframe && iframe.contentWindow) {
      iframe.contentWindow.postMessage({ source: "helloq-widget", type: type }, chatOrigin);
    }
  }

  function ensureFrame() {
    if (iframe) return;
    iframe = document.createElement("iframe");
    iframe.src = chatOrigin + "/?embed=1&parent=" + encodeURIComponent(location.origin);
    iframe.title = "Qbot, HelloQ support chat";
    iframe.setAttribute("allow", "microphone; camera; clipboard-write");
    iframe.setAttribute("referrerpolicy", "no-referrer");
    style(iframe, { width: "100%", height: "100%", border: "0", display: "block", background: "#fff" });
    iframe.addEventListener("load", function () {
      if (open) tellChat("focus");
    });
    panel.appendChild(iframe);
  }

  function setOpen(value) {
    if (value === open) return;
    open = value;
    if (open) ensureFrame();
    layout();
    remember(open);
    if (open) tellChat("focus");
    else if (document.activeElement === iframe) launcher.focus();
  }

  function build() {
    panel = document.createElement("div");
    panel.id = "helloq-chat-panel";
    panel.setAttribute("role", "dialog");
    panel.setAttribute("aria-label", "Qbot, HelloQ support chat");
    style(panel, {
      position: "fixed", "z-index": String(Z), overflow: "hidden", background: "#fff",
      "box-shadow": "0 18px 60px rgba(48, 43, 105, .32)", "max-width": "100vw",
    });

    launcher = document.createElement("button");
    launcher.type = "button";
    launcher.id = "helloq-chat-launcher";
    launcher.setAttribute("aria-controls", panel.id);
    makeBall();
    iconClose = svg("M6 6l12 12M18 6L6 18");
    style(launcher, {
      position: "fixed", bottom: "20px", "z-index": String(Z),
      width: "60px", height: "60px", padding: "0", margin: "0",
      display: "flex", "align-items": "center", "justify-content": "center",
      border: "0", "border-radius": "50%", background: "transparent", cursor: "pointer",
      "box-shadow": "0 8px 24px rgba(168, 82, 205, .42)",
      transition: reduceMotion ? "none" : "transform .15s ease, box-shadow .15s ease",
    });
    launcher.style.setProperty(onLeft ? "left" : "right", "20px");
    launcher.append(ball, iconClose);
    launcher.addEventListener("click", function () { setOpen(!open); });
    launcher.addEventListener("mouseenter", function () { launcher.style.setProperty("transform", "scale(1.06)"); });
    launcher.addEventListener("mouseleave", function () { launcher.style.setProperty("transform", "none"); });

    document.body.append(panel, launcher);
    layout();

    window.addEventListener("pointermove", onPointer, { passive: true });
    if (phone.addEventListener) phone.addEventListener("change", layout);
    if (wasOpen()) setOpen(true);
  }

  window.addEventListener("message", function (event) {
    if (event.origin !== chatOrigin || !iframe || event.source !== iframe.contentWindow) return;
    var msg = event.data;
    if (msg && msg.source === "helloq-chat" && msg.type === "close") setOpen(false);
  });

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && open) setOpen(false);
  });

  window.HelloQChat = {
    open: function () { setOpen(true); },
    close: function () { setOpen(false); },
    toggle: function () { setOpen(!open); },
    isOpen: function () { return open; },
  };

  if (document.body) build();
  else document.addEventListener("DOMContentLoaded", build);
})();
