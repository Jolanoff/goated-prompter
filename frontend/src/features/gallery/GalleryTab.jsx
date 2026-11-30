import { useCallback, useEffect, useState } from "react";
import { ChevronDown, Copy, Images, LoaderCircle, RefreshCw, Undo2, X } from "lucide-react";
import { ui } from "../../ui.js";
import { api } from "../../api.js";
import { finishedRender, galleryCount, imageKey, keptAndRejected, reasonCounts, rejectedEntries, runLabel, visibleRuns }
  from "./gallery.js";

function Lines({ title, rows }) {
  if (!rows.length) return null;
  return <div className="grid gap-1">
    <strong className="text-[11px] font-semibold text-muted">{title}</strong>
    {rows.map(([label, text]) => <p key={label} className="text-xs leading-relaxed wrap-anywhere">
      <span className="text-muted">{label}: </span>{text}</p>)}
  </div>;
}

/** What one image was made from: the request, the vocabulary entries it was dealt and the scene's words. */
function MadeFrom({ details, open }) {
  if (!details) return <p className="text-xs text-muted">Sent without the entries it was made from (only Dataset sends them).</p>;
  return <details className="dataset-details rounded-lg border border-line p-2 text-xs" open={open}>
    <summary><span>Made from</span><ChevronDown size={14} aria-hidden="true" /></summary>
    <div className="mt-2 grid gap-3">
      {details.request && <div className="grid gap-1">
        <strong className="text-[11px] font-semibold text-muted">Request</strong>
        <p className="text-xs leading-relaxed wrap-anywhere">{details.request}</p>
      </div>}
      <Lines title="Entries it was dealt" rows={Object.entries(details.entries || {})} />
      <Lines title="Scene" rows={Object.entries(details.scene || {})} />
    </div>
  </details>;
}

function Reasons({ reasons, picked, disabled, onChange }) {
  return <div className="flex flex-wrap gap-1.5" role="group" aria-label="Why it was rejected">
    {reasons.map((reason) => {
      const on = picked.includes(reason);
      return <button key={reason} type="button" aria-pressed={on} disabled={disabled}
        className={`rounded-full border px-2.5 py-1 text-[11px] font-semibold ${on
          ? "border-[var(--color-accent)] bg-[var(--color-selected)] text-accent" : "border-line text-muted"}`}
        onClick={() => onChange(on ? picked.filter((item) => item !== reason) : [...picked, reason])}>{reason}</button>;
    })}
  </div>;
}

/** Only the images this app's own ComfyUI jobs saved in output/goated-prompter, each with the prompt that made it.
 * Rejecting moves an image and its prompt file into output/goated-prompter/rejected; the Rejected view shows what each
 * was made from and which entries get rejected most. */
export default function GalleryTab({ visible, job, onCopy }) {
  const [gallery, setGallery] = useState(null);
  const [loading, setLoading] = useState(false);
  const [working, setWorking] = useState("");
  const [error, setError] = useState("");
  const [view, setView] = useState("kept");
  const [held, setHeld] = useState(() => new Set());
  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    setHeld(new Set());
    try {
      setGallery(await api("/gallery"));
    } catch (err) {
      setError(`Could not load the gallery. ${err.message}`);
    } finally {
      setLoading(false);
    }
  }, []);
  // Reload when the tab opens and when one of this app's ComfyUI jobs finishes while it is open.
  const finished = finishedRender(job);
  useEffect(() => {
    if (visible) load();
  }, [visible, finished, load]);

  async function change(run, image, action, body) {
    const key = imageKey(run, image);
    setWorking(key);
    setError("");
    try {
      setGallery(await api(`/gallery/images/${run.id}/${image.index}/${action}`, body ?? {}));
      if (action === "reject" && view === "kept") setHeld((current) => new Set(current).add(key));
    } catch (err) {
      setError(`Could not ${action === "reasons" ? "save the reasons" : action} that image. ${err.message}`);
    } finally {
      setWorking("");
    }
  }

  function show(next) {
    setView(next);
    setHeld(new Set());
  }

  const counts = keptAndRejected(gallery);
  const runs = visibleRuns(gallery, view, held);
  const entries = view === "rejected" ? rejectedEntries(gallery) : [];
  const reasons = view === "rejected" ? reasonCounts(gallery) : [];

  return <div hidden={!visible}>
    <div className={ui.pageHeading}>
      <div>
        <h2>Gallery</h2>
        <p>Images from this app&apos;s ComfyUI runs, saved in ComfyUI&apos;s output/goated-prompter folder with their prompts.
          Rejected images move to its rejected folder, so the main folder stays your training set.</p>
      </div>
      <button className={ui.button} onClick={load} disabled={loading}>
        <RefreshCw size={15} aria-hidden="true" />Refresh
      </button>
    </div>
    {error && <div className={ui.message} role="alert"><span>{error}</span></div>}
    {gallery?.unreadable > 0 && <p className={`${ui.warningNote} mb-5`} role="status">
      {gallery.unreadable} saved {gallery.unreadable === 1 ? "run record" : "run records"} could not be read.</p>}
    {galleryCount(gallery) > 0 && <div className="mb-5 flex flex-wrap gap-2" role="group" aria-label="Gallery view">
      {[["kept", `Kept (${counts.kept})`], ["rejected", `Rejected (${counts.rejected})`]].map(([id, label]) =>
        <button key={id} type="button" className={view === id ? ui.primaryButton : ui.button} aria-pressed={view === id}
          onClick={() => show(id)}>{label}</button>)}
    </div>}
    {view === "rejected" && (entries.length > 0 || reasons.length > 0) && <section className={`${ui.panel} mb-6 grid gap-3`}
      aria-label="What rejected images have in common">
      <h3 className="text-sm font-semibold">What rejected images have in common</h3>
      {reasons.length > 0 && <p className="text-xs text-muted">
        {reasons.map(([reason, count]) => `${reason} ${count}`).join(" · ")}</p>}
      {entries.length > 0 && <ol className="grid gap-1.5">
        {entries.map((row) => <li key={`${row.category}/${row.entry}`} className="text-xs leading-relaxed wrap-anywhere">
          <strong>{row.rejected} of {row.total}</strong>
          <span className="text-muted"> · {row.category} · </span>{row.entry}</li>)}
      </ol>}
    </section>}
    {!gallery ? (loading && <div className={ui.emptyState}>
      <LoaderCircle size={30} className="dataset-loader" aria-hidden="true" /><h3>Loading the gallery…</h3>
    </div>) : !runs.length ? <div className={ui.emptyState}>
      <Images size={34} aria-hidden="true" />
      {view === "rejected" ? <><h3>No rejected images</h3><p>Reject an image in Kept to see it here with what it was made from.</p></>
        : <><h3>No images yet</h3>
          <p>Send prompts to ComfyUI from Prompt Builder or Dataset. The images those runs save appear here with their prompts.</p></>}
    </div> : runs.map((run) => <section key={run.id} className="mb-8" aria-label={runLabel(run)}>
      <h3 className="mb-3 text-sm font-semibold text-muted">{runLabel(run)}</h3>
      <div className="grid grid-cols-[repeat(auto-fill,minmax(230px,1fr))] items-start gap-4">
        {run.images.map((image) => {
          const key = imageKey(run, image);
          const rejected = !!image.rejected;
          return <figure key={key} className={`${ui.panel} m-0 grid grid-cols-1 gap-3 p-3`}>
            <a className={`block min-w-0 ${rejected ? "opacity-60" : ""}`} href={image.url} target="_blank" rel="noreferrer"
              title="Open the full image">
              <img src={image.url} alt={`Image ${image.index + 1} of this run`} loading="lazy"
                className="block w-full rounded-lg bg-[var(--raised)]" />
            </a>
            <figcaption className="grid min-w-0 grid-cols-1 gap-2">
              <p className="max-h-32 overflow-auto text-xs leading-relaxed wrap-anywhere">
                {image.prompt || "No prompt could be matched to this image."}</p>
              <div className="flex items-center justify-between gap-2">
                <span className="min-w-0 truncate text-[11px] text-muted" title={image.filename}>{image.filename}</span>
                {image.prompt && <button className={`${ui.button} shrink-0 whitespace-nowrap`} onClick={() => onCopy(image.prompt)}>
                  <Copy size={14} aria-hidden="true" />Copy prompt</button>}
              </div>
              {rejected ? <>
                <Reasons reasons={gallery.reasons || []} picked={image.rejected} disabled={working === key}
                  onChange={(next) => change(run, image, "reasons", { reasons: next })} />
                <button className={ui.button} disabled={working === key} onClick={() => change(run, image, "restore")}>
                  <Undo2 size={14} aria-hidden="true" />Restore to the training set</button>
              </> : <button className={ui.button} disabled={working === key}
                onClick={() => change(run, image, "reject", { reasons: [] })}>
                <X size={14} aria-hidden="true" />Reject</button>}
              {(rejected || view === "rejected") && <MadeFrom details={image.details} open={view === "rejected"} />}
            </figcaption>
          </figure>;
        })}
      </div>
    </section>)}
  </div>;
}
