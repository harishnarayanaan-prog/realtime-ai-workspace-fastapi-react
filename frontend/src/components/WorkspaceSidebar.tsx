import { useState } from "react";
import { FileText, FolderPlus, Plus, UserPlus } from "lucide-react";
import type { DocumentItem, Workspace, WorkspaceRole } from "../types";

interface WorkspaceSidebarProps {
  workspaces: Workspace[];
  selectedWorkspaceId: number | null;
  onSelectWorkspace: (id: number) => void;
  onCreateWorkspace: (name: string) => Promise<void>;
  onAddMember: (email: string, role: WorkspaceRole) => Promise<void>;
  documents: DocumentItem[];
  selectedDocumentId: number | null;
  onSelectDocument: (id: number) => void;
  onCreateDocument: (title: string) => Promise<void>;
}

export function WorkspaceSidebar({
  workspaces,
  selectedWorkspaceId,
  onSelectWorkspace,
  onCreateWorkspace,
  onAddMember,
  documents,
  selectedDocumentId,
  onSelectDocument,
  onCreateDocument,
}: WorkspaceSidebarProps) {
  const [wsName, setWsName] = useState("");
  const [docTitle, setDocTitle] = useState("");
  const [memberEmail, setMemberEmail] = useState("");
  const [memberRole, setMemberRole] = useState<WorkspaceRole>("editor");

  const activeWorkspace = workspaces.find((w) => w.id === selectedWorkspaceId) ?? null;
  const canWrite = activeWorkspace !== null && activeWorkspace.role !== "viewer";
  const isOwner = activeWorkspace?.role === "owner";

  return (
    <aside className="w-72 border-r border-slate-800 bg-slate-900/70 flex flex-col p-3 gap-4 overflow-y-auto">
      <div>
        <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
          Workspaces
        </h2>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (!wsName.trim()) return;
            await onCreateWorkspace(wsName.trim());
            setWsName("");
          }}
          className="mt-2 flex gap-1.5"
        >
          <input
            type="text"
            value={wsName}
            onChange={(e) => setWsName(e.target.value)}
            placeholder="New workspace..."
            className="flex-1 min-w-0 rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
          />
          <button
            type="submit"
            aria-label="Create workspace"
            className="rounded-md bg-indigo-600 px-2.5 py-1.5 text-white hover:bg-indigo-500"
          >
            <FolderPlus className="h-4 w-4" />
          </button>
        </form>

        {workspaces.length === 0 ? (
          <p className="mt-2 text-xs text-slate-500">No workspaces yet.</p>
        ) : (
          <ul className="mt-2 space-y-1">
            {workspaces.map((ws) => (
              <li key={ws.id}>
                <button
                  type="button"
                  onClick={() => onSelectWorkspace(ws.id)}
                  className={`w-full flex items-center justify-between rounded-md px-2.5 py-1.5 text-left text-xs ${
                    ws.id === selectedWorkspaceId
                      ? "bg-indigo-600/20 text-indigo-300 border border-indigo-500/40"
                      : "text-slate-300 hover:bg-slate-800"
                  }`}
                >
                  <span className="truncate">{ws.name}</span>
                  <span className="ml-2 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] uppercase text-slate-400">
                    {ws.role}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {activeWorkspace && (
        <div>
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Documents
          </h2>
          {canWrite && (
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                if (!docTitle.trim()) return;
                await onCreateDocument(docTitle.trim());
                setDocTitle("");
              }}
              className="mt-2 flex gap-1.5"
            >
              <input
                type="text"
                value={docTitle}
                onChange={(e) => setDocTitle(e.target.value)}
                placeholder="New document..."
                className="flex-1 min-w-0 rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
              />
              <button
                type="submit"
                aria-label="Create document"
                className="rounded-md bg-emerald-600 px-2.5 py-1.5 text-white hover:bg-emerald-500"
              >
                <Plus className="h-4 w-4" />
              </button>
            </form>
          )}

          {documents.length === 0 ? (
            <p className="mt-2 text-xs text-slate-500">No documents in this workspace.</p>
          ) : (
            <ul className="mt-2 space-y-1">
              {documents.map((doc) => (
                <li key={doc.id}>
                  <button
                    type="button"
                    onClick={() => onSelectDocument(doc.id)}
                    className={`w-full flex items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-xs ${
                      doc.id === selectedDocumentId
                        ? "bg-slate-800 text-white border border-slate-700"
                        : "text-slate-300 hover:bg-slate-800/60"
                    }`}
                  >
                    <FileText className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                    <span className="truncate">{doc.title}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {isOwner && (
        <div className="border-t border-slate-800 pt-3">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Invite Member
          </h2>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (!memberEmail.trim()) return;
              await onAddMember(memberEmail.trim(), memberRole);
              setMemberEmail("");
            }}
            className="mt-2 space-y-1.5"
          >
            <input
              type="email"
              value={memberEmail}
              onChange={(e) => setMemberEmail(e.target.value)}
              placeholder="teammate@example.com"
              className="w-full rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            />
            <div className="flex gap-1.5">
              <select
                value={memberRole}
                onChange={(e) => setMemberRole(e.target.value as WorkspaceRole)}
                className="flex-1 rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
              >
                <option value="editor">Editor</option>
                <option value="viewer">Viewer</option>
                <option value="owner">Owner</option>
              </select>
              <button
                type="submit"
                className="flex items-center gap-1 rounded-md bg-slate-800 px-2.5 py-1 text-xs text-white hover:bg-slate-700"
              >
                <UserPlus className="h-3.5 w-3.5" />
                Add
              </button>
            </div>
          </form>
        </div>
      )}
    </aside>
  );
}
