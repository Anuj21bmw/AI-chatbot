import { useCallback, useEffect, useState } from "react";
import { api, Conversation, UsageSummary } from "../api/client";
import { ConversationSidebar } from "../components/ConversationSidebar";
import { ChatWindow } from "../components/ChatWindow";
import { useAuth } from "../state/AuthContext";

export function Chat() {
  const { logout } = useAuth();
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [usage, setUsage] = useState<UsageSummary | null>(null);

  const refreshConversations = useCallback(async () => {
    const list = await api.listConversations();
    setConversations(list);
    return list;
  }, []);

  const refreshUsage = useCallback(async () => {
    setUsage(await api.getUsage());
  }, []);

  useEffect(() => {
    refreshConversations().then((list) => {
      if (list.length > 0) setActiveId(list[0].id);
    });
    refreshUsage();
  }, [refreshConversations, refreshUsage]);

  async function handleCreate() {
    const conversation = await api.createConversation();
    setConversations((prev) => [conversation, ...prev]);
    setActiveId(conversation.id);
  }

  async function handleDelete(id: string) {
    await api.deleteConversation(id);
    setConversations((prev) => prev.filter((c) => c.id !== id));
    if (activeId === id) setActiveId(null);
  }

  async function handleTurnComplete() {
    refreshConversations();
    refreshUsage();
  }

  return (
    <div className="chat-page">
      <ConversationSidebar
        conversations={conversations}
        activeId={activeId}
        onSelect={setActiveId}
        onCreate={handleCreate}
        onDelete={handleDelete}
        usage={usage}
        onLogout={logout}
      />
      {activeId ? (
        <ChatWindow key={activeId} conversationId={activeId} onTurnComplete={handleTurnComplete} />
      ) : (
        <div className="chat-window empty-state">
          <p>Select a conversation or start a new one.</p>
        </div>
      )}
    </div>
  );
}
