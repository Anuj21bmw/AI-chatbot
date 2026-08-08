const API_BASE_URL = import.meta.env.VITE_API_BASE_URL;

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  seq: number;
  created_at: string;
}

export interface UsageSummary {
  total_input_tokens: number;
  total_output_tokens: number;
  total_estimated_cost_usd: number;
  request_count: number;
}

let accessToken: string | null = localStorage.getItem("access_token");
let refreshToken: string | null = localStorage.getItem("refresh_token");

export function setTokens(tokens: TokenResponse | null) {
  if (tokens === null) {
    accessToken = null;
    refreshToken = null;
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    return;
  }
  accessToken = tokens.access_token;
  refreshToken = tokens.refresh_token;
  localStorage.setItem("access_token", tokens.access_token);
  localStorage.setItem("refresh_token", tokens.refresh_token);
}

export function isAuthenticated(): boolean {
  return accessToken !== null;
}

class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, options: RequestInit = {}, retry = true): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Content-Type", "application/json");
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);

  const res = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });

  if (res.status === 401 && retry && refreshToken) {
    const refreshed = await tryRefresh();
    if (refreshed) return request<T>(path, options, false);
  }

  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: res.statusText }));
    throw new ApiError(res.status, body.detail ?? "Request failed");
  }

  if (res.status === 204) return undefined as T;
  return res.json();
}

async function tryRefresh(): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE_URL}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (!res.ok) {
      setTokens(null);
      return false;
    }
    const tokens: TokenResponse = await res.json();
    setTokens(tokens);
    return true;
  } catch {
    setTokens(null);
    return false;
  }
}

export const api = {
  register: (email: string, password: string) =>
    request<TokenResponse>("/auth/register", { method: "POST", body: JSON.stringify({ email, password }) }),

  login: (email: string, password: string) =>
    request<TokenResponse>("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),

  listConversations: () => request<Conversation[]>("/conversations"),

  createConversation: (title?: string) =>
    request<Conversation>("/conversations", { method: "POST", body: JSON.stringify({ title: title ?? null }) }),

  deleteConversation: (id: string) => request<void>(`/conversations/${id}`, { method: "DELETE" }),

  listMessages: (conversationId: string) => request<Message[]>(`/conversations/${conversationId}/messages`),

  getUsage: () => request<UsageSummary>("/usage/me"),

  async *streamChat(conversationId: string, content: string): AsyncGenerator<string> {
    const headers = new Headers({ "Content-Type": "application/json" });
    if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);

    const res = await fetch(`${API_BASE_URL}/chat/${conversationId}/stream`, {
      method: "POST",
      headers,
      body: JSON.stringify({ content }),
    });

    if (res.status === 401 && refreshToken) {
      const refreshed = await tryRefresh();
      if (refreshed) {
        yield* api.streamChat(conversationId, content);
        return;
      }
    }

    if (!res.ok || !res.body) {
      throw new ApiError(res.status, "Failed to start chat stream");
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const lines = buffer.split("\n\n");
      buffer = lines.pop() ?? "";

      for (const line of lines) {
        if (!line.startsWith("data: ")) continue;
        const data = line.slice(6);
        if (data === "[DONE]") return;
        const parsed = JSON.parse(data);
        if (parsed.error) throw new Error(parsed.error);
        if (parsed.delta) yield parsed.delta;
      }
    }
  },
};

export { ApiError };
