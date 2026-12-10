export type WorkspaceRole = "owner" | "editor" | "viewer";

export interface User {
  id: number;
  email: string;
  username: string;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface Workspace {
  id: number;
  name: string;
  created_by: number;
  role: WorkspaceRole;
  created_at: string;
}

export interface DocumentItem {
  id: number;
  workspace_id: number;
  title: string;
  content: string;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface TextOperation {
  id?: number;
  document_id?: number;
  user_id?: number;
  version: number;
  op_type: "insert" | "delete";
  pos: number;
  text?: string | null;
  length?: number | null;
}

export interface PresenceUser {
  user_id: number;
  username: string;
  role: WorkspaceRole;
}

export interface ChatMessageItem {
  id: number;
  document_id: number;
  user_id: number;
  username: string;
  content: string;
  created_at: string;
}

export type AIAction = "summarise" | "rewrite-selection" | "suggest-title";

export interface AISuggestion {
  action: AIAction;
  suggestion: string;
  provider: string;
  is_mock: boolean;
}

export type ConnectionStatus = "connecting" | "connected" | "disconnected" | "error";
