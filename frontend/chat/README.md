# @helloq/chat

The one HelloQ chat for React. The dashboard's test chat and your website's chat button are both this code, so they always look and behave the same.

```jsx
import { ChatWidget } from "@helloq/chat";
import "@helloq/chat/style.css";

<ChatWidget apiBase="https://chat.thehelloq.com" />
```

Full guide: [`docs/widget.md`](../../docs/widget.md).

- `ChatWidget`: floating button + panel (open/close). For the website.
- `ChatPanel`: the chat filling its parent box. For the dashboard or a "Help" page.
- `Markdown`, `createChatClient`: used by the above; exported for the dashboard's transcript view.

Develop: `npm test` (no install needed). Build for other apps: `npm install && npm run build`, then `npm pack` makes `helloq-chat-1.0.0.tgz`.
