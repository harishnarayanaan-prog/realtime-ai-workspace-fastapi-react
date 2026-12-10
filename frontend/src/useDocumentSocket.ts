import { useCallback, useEffect, useRef, useState } from "react";
import { applyTextOp, type LocalOpInput } from "./diffOp";
import type {
  AIAction,
  AISuggestion,
  ChatMessageItem,
  ConnectionStatus,
  PresenceUser,
  TextOperation,
  WorkspaceRole,
} from "./types";

export interface UseDocumentSocketOptions {
  documentId: number | null;
  token: string | null;
  initialChat?: ChatMessageItem[];
  wsFactory?: (url: string) => WebSocket;
  baseBackoffMs?: number;
  maxBackoffMs?: number;
}

const EMPTY_CHAT: ChatMessageItem[] = [];

export function computeBackoffDelay(
  attempt: number,
  baseMs = 1000,
  maxMs = 30000
): number {
  return Math.min(baseMs * 2 ** attempt, maxMs);
}

export function useDocumentSocket({
  documentId,
  token,
  initialChat = EMPTY_CHAT,
  wsFactory,
  baseBackoffMs = 1000,
  maxBackoffMs = 30000,
}: UseDocumentSocketOptions) {
  const [status, setStatus] = useState<ConnectionStatus>("disconnected");
  const [content, setContent] = useState<string>("");
  const [title, setTitle] = useState<string>("");
  const [version, setVersion] = useState<number>(0);
  const [role, setRole] = useState<WorkspaceRole>("viewer");
  const [presence, setPresence] = useState<PresenceUser[]>([]);
  const [chatMessages, setChatMessages] = useState<ChatMessageItem[]>(initialChat);
  const [aiSuggestion, setAiSuggestion] = useState<AISuggestion | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [reconnectAttempt, setReconnectAttempt] = useState<number>(0);

  const wsRef = useRef<WebSocket | null>(null);
  const wsFactoryRef = useRef(wsFactory);
  wsFactoryRef.current = wsFactory;
  const versionRef = useRef<number>(0);
  const attemptRef = useRef<number>(0);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const intentionalCloseRef = useRef<boolean>(false);

  useEffect(() => {
    setChatMessages(initialChat);
  }, [initialChat]);

  useEffect(() => {
    versionRef.current = version;
  }, [version]);

  const clearTimer = useCallback(() => {
    if (timerRef.current !== null) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const connect = useCallback(() => {
    if (documentId === null || !token) {
      setStatus("disconnected");
      return;
    }

    clearTimer();
    intentionalCloseRef.current = false;
    setStatus("connecting");
    setErrorMessage(null);

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${protocol}//${window.location.host}/ws/documents/${documentId}`;
    const socket = wsFactoryRef.current ? wsFactoryRef.current(url) : new WebSocket(url);
    wsRef.current = socket;

    socket.onopen = () => {
      attemptRef.current = 0;
      setReconnectAttempt(0);
      socket.send(JSON.stringify({ type: "auth", token }));
    };

    socket.onmessage = (event: MessageEvent) => {
      try {
        const msg = JSON.parse(String(event.data));
        if (msg.type === "welcome") {
          setTitle(msg.document.title);
          setContent(msg.document.content);
          setVersion(msg.document.version);
          versionRef.current = msg.document.version;
          setRole(msg.document.role);
          setPresence(msg.presence ?? []);
          setStatus("connected");
          setErrorMessage(null);
        } else if (msg.type === "presence") {
          setPresence(msg.presence ?? []);
        } else if (msg.type === "op") {
          const op: TextOperation = msg.operation;
          if (op.version > versionRef.current) {
            setContent((prev) => applyTextOp(prev, op));
            versionRef.current = op.version;
            setVersion(op.version);
          }
        } else if (msg.type === "chat") {
          setChatMessages((prev) => [...prev, msg.message as ChatMessageItem]);
        } else if (msg.type === "ai_response") {
          setAiSuggestion({
            action: msg.action,
            suggestion: msg.suggestion,
            provider: msg.provider,
            is_mock: Boolean(msg.is_mock),
          });
        } else if (msg.type === "error") {
          setErrorMessage(msg.detail || msg.code || "WebSocket error");
          if (msg.code === "AUTH_FAILED" || msg.code === "AUTH_TIMEOUT") {
            setStatus("error");
          }
        }
      } catch {
        setErrorMessage("Received malformed server message");
      }
    };

    socket.onerror = () => {
      setStatus("error");
      setErrorMessage("WebSocket connection error");
    };

    socket.onclose = () => {
      wsRef.current = null;
      if (intentionalCloseRef.current) {
        setStatus("disconnected");
        return;
      }
      setStatus("disconnected");
      const delay = computeBackoffDelay(attemptRef.current, baseBackoffMs, maxBackoffMs);
      attemptRef.current += 1;
      setReconnectAttempt(attemptRef.current);
      timerRef.current = setTimeout(() => {
        connect();
      }, delay);
    };
  }, [baseBackoffMs, clearTimer, documentId, maxBackoffMs, token]);

  useEffect(() => {
    connect();
    return () => {
      intentionalCloseRef.current = true;
      clearTimer();
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [connect, clearTimer]);

  const sendOp = useCallback((op: LocalOpInput) => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== 1) return false;
    ws.send(
      JSON.stringify({
        type: "op",
        op_type: op.op_type,
        pos: op.pos,
        text: op.text,
        length: op.length,
        base_version: versionRef.current,
      })
    );
    return true;
  }, []);

  const sendChat = useCallback((text: string) => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== 1 || !text.trim()) return false;
    ws.send(JSON.stringify({ type: "chat", content: text.trim() }));
    return true;
  }, []);

  const requestAI = useCallback((action: AIAction, selection = "", instruction = "") => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== 1) return false;
    ws.send(JSON.stringify({ type: "ai_request", action, selection, instruction }));
    return true;
  }, []);

  const clearAiSuggestion = useCallback(() => setAiSuggestion(null), []);

  return {
    status,
    title,
    content,
    setContent,
    version,
    role,
    presence,
    chatMessages,
    aiSuggestion,
    clearAiSuggestion,
    errorMessage,
    reconnectAttempt,
    sendOp,
    sendChat,
    requestAI,
    reconnectNow: connect,
  };
}
