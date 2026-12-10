import { Users } from "lucide-react";
import type { PresenceUser } from "../types";

interface PresenceBarProps {
  presence: PresenceUser[];
}

export function PresenceBar({ presence }: PresenceBarProps) {
  return (
    <div className="flex items-center gap-2 text-xs text-slate-300" data-testid="presence-bar">
      <Users className="h-3.5 w-3.5 text-slate-400" />
      <span>Online ({presence.length}):</span>
      {presence.length === 0 ? (
        <span className="text-slate-500">none</span>
      ) : (
        <div className="flex flex-wrap gap-1.5">
          {presence.map((u) => (
            <span
              key={u.user_id}
              className="rounded-full bg-slate-800 border border-slate-700 px-2 py-0.5 text-[11px]"
            >
              {u.username} ({u.role})
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
