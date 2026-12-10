import { useState } from "react";
import { MessageSquare, Send } from "lucide-react";
import type { ChatMessageItem } from "../types";

interface ChatPanelProps {
  messages: ChatMessageItem[];
  onSend: (text: string) => void;
  readOnly: boolean;
}

export function ChatPanel({ messages, onSend, readOnly }: ChatPanelProps) {
  const [draft, setDraft] = useState("");

  return (
    <section className="flex flex-col border-b border-slate-800 h-1/2 min-h-0">
      <div className="flex items-center gap-2 px-3 py-2 border-b border-slate-800 bg-slate-900/50">
        <MessageSquare className="h-4 w-4 text-indigo-400" />
        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
          Room Chat
        </h3>
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-2" data-testid="chat-messages">
        {messages.length === 0 ? (
          <p className="text-xs text-slate-500">No messages yet.</p>
        ) : (
          messages.map((m) => (
            <div key={m.id} className="rounded-lg bg-slate-900 border border-slate-800 px-2.5 py-1.5 text-xs">
              <span className="font-semibold text-indigo-300">{m.username}: </span>
              <span className="text-slate-200 whitespace-pre-wrap break-words">{m.content}</span>
            </div>
          ))
        )}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!draft.trim() || readOnly) return;
          onSend(draft);
          setDraft("");
        }}
        className="p-2 border-t border-slate-800 flex gap-1.5"
      >
        <input
          type="text"
          value={draft}
          disabled={readOnly}
          onChange={(e) => setDraft(e.target.value)}
          placeholder={readOnly ? "Viewers cannot chat" : "Send a message..."}
          className="flex-1 min-w-0 rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white disabled:opacity-50"
        />
        <button
          type="submit"
          disabled={readOnly || !draft.trim()}
          aria-label="Send chat"
          className="rounded-md bg-indigo-600 px-2.5 py-1.5 text-white hover:bg-indigo-500 disabled:opacity-40"
        >
          <Send className="h-3.5 w-3.5" />
        </button>
      </form>
    </section>
  );
}
