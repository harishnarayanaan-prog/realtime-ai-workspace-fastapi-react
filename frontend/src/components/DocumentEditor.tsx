import { useRef } from "react";
import { Lock, RefreshCw, Wifi, WifiOff } from "lucide-react";
import { computeTextDiff, type LocalOpInput } from "../diffOp";
import type { ConnectionStatus, PresenceUser, WorkspaceRole } from "../types";
import { PresenceBar } from "./PresenceBar";

interface DocumentEditorProps {
  title: string;
  content: string;
  version: number;
  role: WorkspaceRole;
  status: ConnectionStatus;
  reconnectAttempt: number;
  errorMessage: string | null;
  presence: PresenceUser[];
  onLocalChange: (nextContent: string, ops: LocalOpInput[]) => void;
  onReconnect: () => void;
  onSelectionChange?: (selection: string) => void;
}

export function DocumentEditor({
  title,
  content,
  version,
  role,
  status,
  reconnectAttempt,
  errorMessage,
  presence,
  onLocalChange,
  onReconnect,
  onSelectionChange,
}: DocumentEditorProps) {
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const readOnly = role === "viewer";

  function handleChange(e: React.ChangeEvent<HTMLTextAreaElement>) {
    if (readOnly) return;
    const next = e.target.value;
    const ops = computeTextDiff(content, next);
    onLocalChange(next, ops);
  }

  function handleSelect() {
    const el = textareaRef.current;
    if (!el || !onSelectionChange) return;
    onSelectionChange(el.value.slice(el.selectionStart, el.selectionEnd));
  }

  return (
    <div className="flex-1 flex flex-col min-w-0">
      <header className="border-b border-slate-800 bg-slate-900/50 px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <h2 className="text-sm font-semibold text-white truncate">{title || "Document"}</h2>
          <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">
            v{version}
          </span>
          {readOnly && (
            <span
              data-testid="readonly-badge"
              className="inline-flex items-center gap-1 rounded bg-amber-950/60 border border-amber-700/50 px-2 py-0.5 text-[11px] text-amber-200"
            >
              <Lock className="h-3 w-3" />
              Read-only (Viewer)
            </span>
          )}
        </div>

        <div className="flex items-center gap-4">
          <PresenceBar presence={presence} />
          <div className="flex items-center gap-2 text-xs" data-testid="connection-status">
            {status === "connected" ? (
              <span className="inline-flex items-center gap-1 text-emerald-400">
                <Wifi className="h-3.5 w-3.5" />
                Connected
              </span>
            ) : status === "connecting" ? (
              <span className="inline-flex items-center gap-1 text-amber-300">
                <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                Connecting...
              </span>
            ) : (
              <span className="inline-flex items-center gap-2 text-rose-400">
                <WifiOff className="h-3.5 w-3.5" />
                {status === "error"
                  ? "Error"
                  : `Disconnected${reconnectAttempt > 0 ? ` (retry #${reconnectAttempt})` : ""}`}
                <button
                  type="button"
                  onClick={onReconnect}
                  className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-200 hover:bg-slate-700"
                >
                  Retry
                </button>
              </span>
            )}
          </div>
        </div>
      </header>

      {errorMessage && (
        <div role="alert" className="bg-rose-950/60 border-b border-rose-800 px-4 py-1.5 text-xs text-rose-200">
          {errorMessage}
        </div>
      )}

      <div className="flex-1 p-4 flex flex-col min-h-0">
        <textarea
          ref={textareaRef}
          aria-label="Document editor"
          value={content}
          readOnly={readOnly}
          disabled={readOnly}
          onChange={handleChange}
          onSelect={handleSelect}
          placeholder={
            readOnly
              ? "You have read-only viewer access to this document."
              : "Start typing collaboratively..."
          }
          className="flex-1 w-full resize-none rounded-xl border border-slate-800 bg-slate-900/60 p-4 font-mono text-sm text-slate-100 focus:border-indigo-500 focus:outline-none disabled:opacity-80"
        />
      </div>
    </div>
  );
}
