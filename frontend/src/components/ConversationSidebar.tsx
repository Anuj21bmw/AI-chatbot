import { Conversation, UsageSummary } from "../api/client";

interface Props {
  conversations: Conversation[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onCreate: () => void;
  onDelete: (id: string) => void;
  usage: UsageSummary | null;
  onLogout: () => void;
}

export function ConversationSidebar({ conversations, activeId, onSelect, onCreate, onDelete, usage, onLogout }: Props) {
  return (
    <aside className="sidebar">
      <button className="new-chat-btn" onClick={onCreate}>
        + New chat
      </button>
      <ul className="conversation-list">
        {conversations.map((c) => (
          <li key={c.id} className={c.id === activeId ? "active" : ""}>
            <button className="conversation-item" onClick={() => onSelect(c.id)}>
              {c.title}
            </button>
            <button
              className="delete-btn"
              onClick={(e) => {
                e.stopPropagation();
                onDelete(c.id);
              }}
              aria-label="Delete conversation"
            >
              &times;
            </button>
          </li>
        ))}
      </ul>
      <div className="sidebar-footer">
        {usage && (
          <div className="usage-indicator">
            <div>{usage.total_input_tokens + usage.total_output_tokens} tokens</div>
            <div>${usage.total_estimated_cost_usd.toFixed(4)}</div>
          </div>
        )}
        <button className="logout-btn" onClick={onLogout}>
          Log out
        </button>
      </div>
    </aside>
  );
}
