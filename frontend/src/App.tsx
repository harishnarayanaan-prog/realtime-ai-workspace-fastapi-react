import { useCallback, useEffect, useState } from "react";
import { LogOut } from "lucide-react";
import { api } from "./api";
import { AIPanel } from "./components/AIPanel";
import { AuthForm } from "./components/AuthForm";
import { ChatPanel } from "./components/ChatPanel";
import { DocumentEditor } from "./components/DocumentEditor";
import { WorkspaceSidebar } from "./components/WorkspaceSidebar";
import { applyTextOp, type LocalOpInput } from "./diffOp";
import type {
  AIAction,
  AISuggestion,
  ChatMessageItem,
  DocumentItem,
  User,
  Workspace,
  WorkspaceRole,
} from "./types";
import { useDocumentSocket } from "./useDocumentSocket";

export function App() {
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem("rtw_token"));
  const [user, setUser] = useState<User | null>(null);
  const [authLoading, setAuthLoading] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);

  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [selectedWorkspaceId, setSelectedWorkspaceId] = useState<number | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDocumentId, setSelectedDocumentId] = useState<number | null>(null);
  const [initialChat, setInitialChat] = useState<ChatMessageItem[]>([]);
  const [selection, setSelection] = useState<string>("");
  const [appError, setAppError] = useState<string | null>(null);

  const socket = useDocumentSocket({
    documentId: selectedDocumentId,
    token,
    initialChat,
  });

  const loadWorkspaces = useCallback(async (authToken: string) => {
    const wsList = await api.listWorkspaces(authToken);
    setWorkspaces(wsList);
    setSelectedWorkspaceId((prev) => prev ?? wsList[0]?.id ?? null);
  }, []);

  useEffect(() => {
    if (!token) return;
    let active = true;
    (async () => {
      try {
        const me = await api.me(token);
        if (!active) return;
        setUser(me);
        await loadWorkspaces(token);
      } catch {
        if (!active) return;
        sessionStorage.removeItem("rtw_token");
        setToken(null);
        setUser(null);
      }
    })();
    return () => {
      active = false;
    };
  }, [token, loadWorkspaces]);

  useEffect(() => {
    if (!token || selectedWorkspaceId === null) {
      setDocuments([]);
      setSelectedDocumentId(null);
      return;
    }
    let active = true;
    api
      .listDocuments(token, selectedWorkspaceId)
      .then((docs) => {
        if (!active) return;
        setDocuments(docs);
        setSelectedDocumentId((prev) =>
          docs.some((d) => d.id === prev) ? prev : (docs[0]?.id ?? null)
        );
      })
      .catch((err: Error) => {
        if (active) setAppError(err.message);
      });
    return () => {
      active = false;
    };
  }, [token, selectedWorkspaceId]);

  useEffect(() => {
    if (!token || selectedDocumentId === null) {
      setInitialChat([]);
      return;
    }
    let active = true;
    api
      .getChatHistory(token, selectedDocumentId)
      .then((msgs) => {
        if (active) setInitialChat(msgs);
      })
      .catch(() => {
        if (active) setInitialChat([]);
      });
    return () => {
      active = false;
    };
  }, [token, selectedDocumentId]);

  async function handleLogin(email: string, password: string) {
    setAuthLoading(true);
    setAuthError(null);
    try {
      const res = await api.login(email, password);
      sessionStorage.setItem("rtw_token", res.access_token);
      setToken(res.access_token);
      setUser(res.user);
    } catch (err) {
      setAuthError((err as Error).message);
    } finally {
      setAuthLoading(false);
    }
  }

  async function handleRegister(email: string, username: string, password: string) {
    setAuthLoading(true);
    setAuthError(null);
    try {
      const res = await api.register(email, username, password);
      sessionStorage.setItem("rtw_token", res.access_token);
      setToken(res.access_token);
      setUser(res.user);
    } catch (err) {
      setAuthError((err as Error).message);
    } finally {
      setAuthLoading(false);
    }
  }

  function handleLogout() {
    sessionStorage.removeItem("rtw_token");
    setToken(null);
    setUser(null);
    setWorkspaces([]);
    setSelectedWorkspaceId(null);
    setSelectedDocumentId(null);
  }

  function handleLocalChange(nextContent: string, ops: LocalOpInput[]) {
    socket.setContent(nextContent);
    for (const op of ops) {
      socket.sendOp(op);
    }
  }

  function handleApplyAiSuggestion(suggestion: AISuggestion) {
    if (socket.role === "viewer") return;
    const prefix = socket.content.length > 0 ? "\n\n" : "";
    const textToInsert = `${prefix}${suggestion.suggestion}`;
    const op: LocalOpInput = {
      op_type: "insert",
      pos: socket.content.length,
      text: textToInsert,
    };
    socket.setContent(applyTextOp(socket.content, op));
    socket.sendOp(op);
    socket.clearAiSuggestion();
  }

  if (!token || !user) {
    return (
      <AuthForm
        onLogin={handleLogin}
        onRegister={handleRegister}
        loading={authLoading}
        error={authError}
      />
    );
  }

  const readOnly = socket.role === "viewer";

  return (
    <div className="h-screen flex flex-col bg-slate-950 text-slate-100">
      <nav className="h-12 border-b border-slate-800 bg-slate-900 px-4 flex items-center justify-between">
        <span className="text-sm font-semibold text-white">Real-Time AI Workspace</span>
        <div className="flex items-center gap-3 text-xs">
          <span className="text-slate-300">Signed in as {user.username}</span>
          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1 rounded-md bg-slate-800 px-2.5 py-1 text-slate-200 hover:bg-slate-700"
          >
            <LogOut className="h-3.5 w-3.5" />
            Logout
          </button>
        </div>
      </nav>

      {appError && (
        <div role="alert" className="bg-rose-950/60 border-b border-rose-800 px-4 py-1.5 text-xs text-rose-200">
          {appError}
        </div>
      )}

      <div className="flex-1 flex min-h-0">
        <WorkspaceSidebar
          workspaces={workspaces}
          selectedWorkspaceId={selectedWorkspaceId}
          onSelectWorkspace={(id) => setSelectedWorkspaceId(id)}
          onCreateWorkspace={async (name) => {
            const ws = await api.createWorkspace(token, name);
            setWorkspaces((prev) => [...prev, ws]);
            setSelectedWorkspaceId(ws.id);
          }}
          onAddMember={async (email: string, role: WorkspaceRole) => {
            if (selectedWorkspaceId === null) return;
            await api.addMember(token, selectedWorkspaceId, email, role);
          }}
          documents={documents}
          selectedDocumentId={selectedDocumentId}
          onSelectDocument={(id) => setSelectedDocumentId(id)}
          onCreateDocument={async (title) => {
            if (selectedWorkspaceId === null) return;
            const doc = await api.createDocument(token, selectedWorkspaceId, title);
            setDocuments((prev) => [...prev, doc]);
            setSelectedDocumentId(doc.id);
          }}
        />

        {selectedDocumentId === null ? (
          <main className="flex-1 flex items-center justify-center text-sm text-slate-500">
            Select or create a document to begin collaborating.
          </main>
        ) : (
          <>
            <DocumentEditor
              title={socket.title}
              content={socket.content}
              version={socket.version}
              role={socket.role}
              status={socket.status}
              reconnectAttempt={socket.reconnectAttempt}
              errorMessage={socket.errorMessage}
              presence={socket.presence}
              onLocalChange={handleLocalChange}
              onReconnect={socket.reconnectNow}
              onSelectionChange={setSelection}
            />
            <aside className="w-80 border-l border-slate-800 bg-slate-900/50 flex flex-col min-h-0">
              <ChatPanel
                messages={socket.chatMessages}
                onSend={(text) => socket.sendChat(text)}
                readOnly={readOnly}
              />
              <AIPanel
                suggestion={socket.aiSuggestion}
                onRequest={(action: AIAction) => socket.requestAI(action, selection)}
                onApply={handleApplyAiSuggestion}
                onDismiss={socket.clearAiSuggestion}
                readOnly={readOnly}
                connected={socket.status === "connected"}
              />
            </aside>
          </>
        )}
      </div>
    </div>
  );
}

export default App;
