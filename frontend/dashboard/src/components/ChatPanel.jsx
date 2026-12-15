import { ChatPanel } from "@helloq/chat";

// The same chat component the website uses (see frontend/chat), so what you test here is exactly
// what visitors see. It talks to the same server as the dashboard, so no apiBase is needed.
export default function DashboardChat() {
  return (
    <div className="chat-frame">
      <ChatPanel
        logoUrl="/helloq-logo.png"
        subtitle="Test chat · acts like a website visitor"
        welcome="Hello! Ask me anything about HelloQ, exactly as a visitor would. This chat uses the same server as your website, so what you see here is what visitors get. Test chats appear in the conversation list too."
        notice={false}
      />
    </div>
  );
}
