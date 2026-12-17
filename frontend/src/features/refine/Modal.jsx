import { useEffect, useRef } from "react";
import { X } from "lucide-react";
import { ui } from "../../ui.js";

/** A native modal dialog in the app's dialog style; Escape and the close button call onClose. */
export default function Modal({ open, title, onClose, className = "", children }) {
  const ref = useRef(null);
  useEffect(() => {
    const dialog = ref.current;
    if (open && !dialog.open) dialog.showModal();
    else if (!open && dialog.open) dialog.close();
  }, [open]);
  return <dialog ref={ref} className={`app-dialog ${className}`} aria-label={title}
    onCancel={(event) => { event.preventDefault(); onClose(); }}>
    {open && <div className="flex flex-col gap-4 p-6">
      <div className="flex items-center justify-between gap-3">
        <h2 className="font-display text-[22px] font-extrabold tracking-tight">{title}</h2>
        <button type="button" className={ui.iconButton} aria-label={`Close ${title}`} onClick={onClose}><X size={19} /></button>
      </div>
      {children}
    </div>}
  </dialog>;
}
