import type { ReactNode } from "react";
import "./states.css";

export function Skeleton({ rows = 4, label }: { rows?: number; label: string }) {
  return (
    <div className="skeleton" role="status" aria-label={label}>
      {Array.from({ length: rows }, (_, i) => (
        <div key={`row-${i}`} className="skeleton-row" style={{ width: `${92 - i * 9}%` }} />
      ))}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="state state-error" role="alert">
      <p>
        {message} Run <code>ssp dev</code> or <code>ssp heldout</code> to write <code>web/public/data</code>.
      </p>
      <button type="button" onClick={onRetry}>
        Load again
      </button>
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="state state-empty">
      <p className="state-title">{title}</p>
      <p>{children}</p>
    </div>
  );
}
