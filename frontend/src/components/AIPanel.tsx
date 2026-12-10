import { Check, Sparkles, X } from "lucide-react";
import type { AIAction, AISuggestion } from "../types";

interface AIPanelProps {
  suggestion: AISuggestion | null;
  onRequest: (action: AIAction) => void;
  onApply: (suggestion: AISuggestion) => void;
  onDismiss: () => void;
  readOnly: boolean;
  connected: boolean;
}

export function AIPanel({
  suggestion,
  onRequest,
  onApply,
  onDismiss,
  readOnly,
  connected,
}: AIPanelProps) {
  return (
    <section className="flex flex-col h-1/2 min-h-0">
      <div className="flex items-center gap-2 px-3 py-2 border-b border-slate-800 bg-slate-900/50">
        <Sparkles className="h-4 w-4 text-amber-400" />
        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
          AI Assistant
        </h3>
      </div>

      <div className="p-3 space-y-2 border-b border-slate-800">
        <div className="grid grid-cols-1 gap-1.5">
          <button
            type="button"
            disabled={!connected}
            onClick={() => onRequest("summarise")}
            className="rounded-md bg-slate-800 px-2.5 py-1.5 text-left text-xs text-slate-200 hover:bg-slate-700 disabled:opacity-40"
          >
            Summarise document
          </button>
          <button
            type="button"
            disabled={!connected}
            onClick={() => onRequest("rewrite-selection")}
            className="rounded-md bg-slate-800 px-2.5 py-1.5 text-left text-xs text-slate-200 hover:bg-slate-700 disabled:opacity-40"
          >
            Rewrite selection
          </button>
          <button
            type="button"
            disabled={!connected}
            onClick={() => onRequest("suggest-title")}
            className="rounded-md bg-slate-800 px-2.5 py-1.5 text-left text-xs text-slate-200 hover:bg-slate-700 disabled:opacity-40"
          >
            Suggest title
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-3">
        {!suggestion ? (
          <p className="text-xs text-slate-500">
            Run an AI action above to preview a suggestion. Applying is always explicit.
          </p>
        ) : (
          <div className="rounded-lg border border-amber-500/30 bg-slate-900 p-3 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-medium uppercase text-amber-300">
                {suggestion.action}
              </span>
              <span
                data-testid="ai-provider-label"
                className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300"
              >
                Provider: {suggestion.provider}
              </span>
            </div>
            <p className="text-xs text-slate-100 whitespace-pre-wrap break-words">
              {suggestion.suggestion}
            </p>
            <div className="flex gap-2 pt-1">
              <button
                type="button"
                disabled={readOnly}
                onClick={() => onApply(suggestion)}
                className="flex items-center gap-1 rounded-md bg-emerald-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-40"
              >
                <Check className="h-3.5 w-3.5" />
                Apply
              </button>
              <button
                type="button"
                onClick={onDismiss}
                className="flex items-center gap-1 rounded-md bg-slate-800 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-700"
              >
                <X className="h-3.5 w-3.5" />
                Dismiss
              </button>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
