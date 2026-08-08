import { useEffect, useRef } from "react";
import { Message } from "../api/client";

interface Props {
  messages: Message[];
  streamingContent: string | null;
}

export function MessageList({ messages, streamingContent }: Props) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streamingContent]);

  return (
    <div className="message-list">
      {messages.map((m) => (
        <div key={m.id} className={`message message-${m.role}`}>
          <div className="message-role">{m.role === "user" ? "You" : "Assistant"}</div>
          <div className="message-content">{m.content}</div>
        </div>
      ))}
      {streamingContent !== null && (
        <div className="message message-assistant">
          <div className="message-role">Assistant</div>
          <div className="message-content">
            {streamingContent}
            <span className="cursor">▍</span>
          </div>
        </div>
      )}
      <div ref={bottomRef} />
    </div>
  );
}
