import { useEffect, useState } from "react";
import { api, Message } from "../api/client";
import { MessageList } from "./MessageList";
import { MessageInput } from "./MessageInput";

interface Props {
  conversationId: string;
  onTurnComplete: () => void;
}

export function ChatWindow({ conversationId, onTurnComplete }: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [streamingContent, setStreamingContent] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setStreamingContent(null);
    api
      .listMessages(conversationId)
      .then((msgs) => {
        if (!cancelled) setMessages(msgs);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [conversationId]);

  async function handleSend(content: string) {
    setError(null);
    const optimisticUser: Message = {
      id: `pending-${Date.now()}`,
      role: "user",
      content,
      seq: -1,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUser]);
    setStreamingContent("");

    try {
      let assembled = "";
      for await (const delta of api.streamChat(conversationId, content)) {
        assembled += delta;
        setStreamingContent(assembled);
      }
      setMessages((prev) => [
        ...prev,
        {
          id: `local-${Date.now()}`,
          role: "assistant",
          content: assembled,
          seq: -1,
          created_at: new Date().toISOString(),
        },
      ]);
      onTurnComplete();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setStreamingContent(null);
    }
  }

  if (loading) return <div className="chat-window loading">Loading conversation...</div>;

  return (
    <div className="chat-window">
      <MessageList messages={messages} streamingContent={streamingContent} />
      {error && <div className="error">{error}</div>}
      <MessageInput onSend={handleSend} disabled={streamingContent !== null} />
    </div>
  );
}
