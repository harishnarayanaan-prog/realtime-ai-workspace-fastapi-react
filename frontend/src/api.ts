import type {
  ChatMessageItem,
  DocumentItem,
  TextOperation,
  TokenResponse,
  User,
  Workspace,
  WorkspaceRole,
} from "./types";

const API_BASE = "";

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const resp = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({ detail: resp.statusText }));
    throw new Error(body.detail || `Request failed with status ${resp.status}`);
  }
  return (await resp.json()) as T;
}

export const api = {
  register(email: string, username: string, password: string): Promise<TokenResponse> {
    return request<TokenResponse>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, username, password }),
    });
  },
  login(email: string, password: string): Promise<TokenResponse> {
    return request<TokenResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  },
  me(token: string): Promise<User> {
    return request<User>("/api/auth/me", {}, token);
  },
  listWorkspaces(token: string): Promise<Workspace[]> {
    return request<Workspace[]>("/api/workspaces", {}, token);
  },
  createWorkspace(token: string, name: string): Promise<Workspace> {
    return request<Workspace>(
      "/api/workspaces",
      { method: "POST", body: JSON.stringify({ name }) },
      token
    );
  },
  addMember(
    token: string,
    workspaceId: number,
    email: string,
    role: WorkspaceRole
  ): Promise<unknown> {
    return request(
      `/api/workspaces/${workspaceId}/members`,
      { method: "POST", body: JSON.stringify({ email, role }) },
      token
    );
  },
  listDocuments(token: string, workspaceId: number): Promise<DocumentItem[]> {
    return request<DocumentItem[]>(`/api/workspaces/${workspaceId}/documents`, {}, token);
  },
  createDocument(
    token: string,
    workspaceId: number,
    title: string,
    content = ""
  ): Promise<DocumentItem> {
    return request<DocumentItem>(
      `/api/workspaces/${workspaceId}/documents`,
      { method: "POST", body: JSON.stringify({ title, content }) },
      token
    );
  },
  getDocument(token: string, documentId: number): Promise<DocumentItem> {
    return request<DocumentItem>(`/api/documents/${documentId}`, {}, token);
  },
  getOpsSince(token: string, documentId: number, since: number): Promise<TextOperation[]> {
    return request<TextOperation[]>(
      `/api/documents/${documentId}/ops?since=${since}`,
      {},
      token
    );
  },
  getChatHistory(token: string, documentId: number): Promise<ChatMessageItem[]> {
    return request<ChatMessageItem[]>(`/api/documents/${documentId}/chat`, {}, token);
  },
};
