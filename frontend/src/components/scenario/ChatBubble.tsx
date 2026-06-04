interface ChatBubbleProps {
  role: 'user' | 'ai';
  content: string;
}

export function ChatBubble({ role, content }: ChatBubbleProps) {
  const isUser = role === 'user';
  return (
    <div className={`chat-message ${isUser ? 'chat-message--user' : 'chat-message--ai'}`}>
      {!isUser && (
        <div className="chat-avatar chat-avatar--ai" aria-hidden="true">
          <span />
          <span />
        </div>
      )}
      <div className="chat-bubble">
        {content}
      </div>
      {isUser && (
        <div className="chat-avatar chat-avatar--user" aria-hidden="true">
          <span />
          <span />
        </div>
      )}
    </div>
  );
}
