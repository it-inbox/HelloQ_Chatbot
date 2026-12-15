# Chat on your website (open / close button)

Visitors see a round pink-purple chat button in the bottom corner of your site. Clicking it opens the HelloQ chat in the original design (gradient header, soft bubbles, tables, video cards, screenshot, voice, and copy / read-aloud buttons under the newest answer). Clicking again, the **×** in the header, or **Esc** closes it, and the conversation is kept while the page stays open.

There are two ways to get it. **If your website is React, use the first.**

| | React component (recommended) | One script tag |
|---|---|---|
| For | A React website | Any website, or a WebView in the mobile app |
| Code | `frontend/chat/` (`@helloq/chat`) | `backend/app/web/` (plain HTML/JS page in an iframe) |
| Same as the dashboard chat? | **Yes, it is the same code** | Looks the same, but it is a separate copy |

## 1. React website: `@helloq/chat`

The dashboard's test chat and your website's chat button both use `frontend/chat/`. Change the chat there once and both change, so they cannot drift apart.

### Install into your website project

```bash
# in helloq-chatbot/frontend/chat  (once, and again whenever you change the chat)
npm install
npm run build        # creates dist/
npm pack             # creates helloq-chat-1.0.0.tgz

# in your website project
npm install /path/to/helloq-chat-1.0.0.tgz
```

(Install the `.tgz`, not a folder link: a linked folder can load a second copy of React and break hooks. The package lists `react` as a peer dependency, so your site's own React is used.)

### Use it

```jsx
import { ChatWidget } from "@helloq/chat";
import "@helloq/chat/style.css";

export default function App() {
  return (
    <>
      {/* your pages */}
      <ChatWidget apiBase="https://chat.thehelloq.com" />
    </>
  );
}
```

Put it once near the root so it shows on every page.

| Prop | Default | Meaning |
|---|---|---|
| `apiBase` | `""` | Your backend address. Leave empty only if the site and backend share one address |
| `position` | `"right"` | `"left"` puts the button on the left |
| `defaultOpen` | `false` | Open on a visitor's first visit; afterwards it remembers the choice for the tab |
| `logoUrl` | (the orb) | Replaces the assistant's orb logo with your own image |
| `title`, `subtitle`, `welcome`, `notice` | HelloQ texts | Header texts, the line under the orb on the welcome screen, small notice (`false` hides it) |
| `heroTitle` | `Your **Smart Assistant** for HelloQ` | Welcome-screen title; `**bold**` words are coloured |
| `hello` | `Hello!` | The speech bubble next to the orb (`""` hides it) |
| `starters` | 3 HelloQ questions | One-click questions above the message bar (up to 3; `[]` hides them) |
| `camera` | `false` | `true` shows the camera button next to the attach button |
| `showSources` | `false` | `true` lists the knowledge-base sources under each answer. They are hidden by default; the server still sends and logs them |
| `zIndex` | very high | Raise it if something sits on top |

The chat opens on a welcome screen (orb, title, up to 3 starter questions, message bar). After the first message, or a tap on a starter, it becomes the normal chat with the orb as the assistant's avatar. "New chat" returns to the welcome screen. The plain-JS page (`backend/app/web`) has the same screens; its starter questions are the `STARTERS` list in `static/js/main.js`.

`ChatPanel` is the same chat without the button; it fills the box you put it in (the dashboard uses it in its side column, and you can use it on a "Help" page). `Markdown` and `createChatClient` are also exported.

### Server setting

The website talks to your backend from another address, so allow it (comma separated) and restart:

```
ALLOWED_ORIGINS=https://thehelloq.com,https://www.thehelloq.com
```

Production refuses to start if this contains `*`. Your site's own Content-Security-Policy, if it has one, must allow `connect-src` and `img-src` to the backend address.

### Look and isolation

All classes start with `hq-`, so the site's CSS does not clash. Ordinary site styles (a global font, `p`, `button`, `h2`, `table` rules) do not change it; this was tested. A site that puts `!important` on bare tag selectors can still restyle it; if that happens use option 2, which is walled off in an iframe.

### Changing the chat

Edit `frontend/chat/src/` (`ChatPanel.jsx`, `chat.css`, …). The dashboard picks it up immediately (`npm run dev`). For the website, run `npm run build` and `npm pack` again and reinstall the `.tgz`. Colours are at the top of `chat.css` and in the `.hq-header` gradient.

## 2. Any website: one script tag

Add one line to the page:

```html
<script src="https://chat.thehelloq.com/static/js/widget.js" defer></script>
```

and allow the site to frame the chat (comma separated), then restart:

```
EMBED_ALLOWED_ORIGINS=https://thehelloq.com
```

Attributes: `data-position="left"`, `data-open="true"`, `data-chat-url="https://…"`. From your own code: `HelloQChat.open()`, `.close()`, `.toggle()`, `.isOpen()`. Try it at `/static/widget-demo.html` on the backend, and delete that file afterwards.

How it works: `widget.js` adds the button and, on first open, an `<iframe>` with the backend's own chat page (`/?embed=1`). It uses no inline styles or scripts, so the backend's strict CSP is unchanged. The widget and the page talk only through `postMessage`, checked by origin.

**Keep in mind:** this page (`backend/app/web/`) is a plain JavaScript copy of the UI. If you change the design in `frontend/chat`, make the same change in `backend/app/web/static/css/styles.css` (or do not use this option). It is also what you would show in a WebView in the React Native app (`https://chat.thehelloq.com/?embed=1`).

## Tested

Run in headless Chromium, with the real React code bundled by esbuild and the API mocked:

- **Website (installed from the packed `.tgz`, on a different origin from the backend):** closed by default and nothing built until first open; opens and focuses the box; cross-origin session, chat and readiness calls succeed; answer with table and video card; closes from × and Esc; reopening keeps the conversation; New chat resets; full-screen on a 390 px phone; a hostile page stylesheet does not change it.
- **Dashboard:** the whole page renders with the same chat in the side column and the chat works.
- **Script-tag widget:** open/close, focus, message exchange, state across reload, phone layout.
- Node tests: 18 for the shared package (Markdown incl. tables, API client with sessions and retry, helpers), 10 for the plain page's parser, 9 for dashboard helpers.

**Not tested:** against the real FastAPI backend, the Vite dev server and production build (esbuild did the bundling here), the Docker image, camera and microphone (need real devices and permissions), Safari and Firefox, or a website with its own strict CSP.


## Message box and buttons

- Round attach button (opens the image picker), a pill-shaped message box, and a microphone button that turns into **Send** as soon as you type. There is no emoji button.
- The newest answer has two small buttons under it: a speaker (click to read it aloud, click again to stop) and copy. Only the newest answer has them.
- The camera button is hidden. React: pass `camera` to `ChatPanel` / `ChatWidget` (`<ChatWidget camera />`) to show it next to the attach button. Plain page: remove the `hidden` attribute from `#camera` in `index.html`.

## Qbot's look (name, eyes, launcher, title font)

- The assistant is called **Qbot**. Change the name with the `title` prop (React) or `ASSISTANT_NAME` in `static/js/ui.js` (plain page).
- Its eyes follow the pointer. On the plain page `static/js/look.js` does it. In the website widget, `widget.js` also forwards the pointer position into the chat panel, so the eyes keep following the mouse outside the panel.
- The launcher button is the Qbot ball (it turns into a gradient button with × while the chat is open).
- The Welcome title uses a rounded display font with the rainbow gradient. Put the website's heading font at `backend/app/web/static/fonts/display.woff2` (plain page) or set the CSS variable `--hq-display-font` (React package).
- Switching from the Welcome screen to the chat is animated (about 0.3 s) and is switched off for visitors who prefer reduced motion.
