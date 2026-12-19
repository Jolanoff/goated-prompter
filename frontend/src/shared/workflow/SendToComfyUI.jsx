import { LoaderCircle, Send, X } from "lucide-react";
import { ui } from "../../ui.js";
import { activeJobStatuses } from "../../useJobPolling.js";

/** Sends finished prompts to the owner's ComfyUI as one job and shows that job until it ends. Any tab can use it. */
export default function SendToComfyUI({ prompts, job, disabled, actionBusy, onSend, onCancel }) {
  const own = job?.kind === "comfyui";
  const running = own && activeJobStatuses.includes(job.status);
  const ready = prompts.filter((prompt) => prompt.trim());
  return (
    <div className={ui.docToolbar} aria-live="polite">
      {running ? (
        <>
          <span className="inline-flex items-center gap-2 text-[13px]" role="status">
            <LoaderCircle size={15} className={job.status === "cancelling" ? "" : "animate-working"} />
            {job.status === "cancelling" ? "Cancelling the ComfyUI job…" : job.progress || "Sending to ComfyUI…"}
          </span>
          <button className={ui.button} disabled={actionBusy || job.status === "cancelling"} onClick={onCancel}>
            <X size={15} />Cancel
          </button>
        </>
      ) : (
        <>
          <button className={ui.button} disabled={disabled || !ready.length} onClick={() => onSend(ready)}
            title="Unloads the prompt engine, renders in your ComfyUI workflow, then frees ComfyUI's memory.">
            <Send size={15} />Send to ComfyUI
          </button>
          {own && job.status === "succeeded" && <span className="text-[13px] text-muted">{job.status_reason}</span>}
        </>
      )}
    </div>
  );
}
