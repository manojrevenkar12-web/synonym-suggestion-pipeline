import { type ReactNode, useId, useState } from "react";
import "./tip.css";

/** A hover and focus tooltip. The trigger stays readable without it; the tip adds detail. */
export function Tip({ tip, children, className = "" }: { tip: ReactNode; children: ReactNode; className?: string }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <div
      className={`tip-anchor ${className}`}
      tabIndex={0}
      aria-describedby={open ? id : undefined}
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)}
      onBlur={() => setOpen(false)}
    >
      {children}
      {open && (
        <div role="tooltip" id={id} className="tip">
          {tip}
        </div>
      )}
    </div>
  );
}
