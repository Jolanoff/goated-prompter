import { useCallback, useEffect, useRef, useState } from "react";
import { ChevronDown, ChevronLeft, ChevronRight, Copy, ExternalLink, Images, LoaderCircle, RefreshCw, Trash2, Undo2, X }
  from "lucide-react";
import { ui } from "../../ui.js";
import { api } from "../../api.js";
import { finishedRender, galleryCount, imageKey, keptAndRejected, keptPosition, reasonCounts, rejectedEntries, runLabel,
  stepPosition, viewerImages, visibleRuns } from "./gallery.js";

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

/** Reject or restore, and delete for good. Delete asks for a second click (or a second Delete key in the viewer). */
function ImageActions({ run, image, view, gallery, busy, armed, onArm, onChange }) {
  const key = imageKey(run, image);
  const rejected = !!image.rejected;
  return <>
    <div className="flex flex-wrap gap-2">
      {rejected ? <button className={ui.button} disabled={busy} onClick={() => onChange(run, image, "restore")}>
        <Undo2 size={14} aria-hidden="true" />Restore to the training set</button>
        : <button className={ui.button} disabled={busy} onClick={() => onChange(run, image, "reject", { reasons: [] })}>
          <X size={14} aria-hidden="true" />Reject</button>}
      <button className={ui.button} disabled={busy}
        title="Deletes the image and its prompt file from ComfyUI's output folder."
        onClick={() => (armed === key ? onChange(run, image, "delete") : onArm(key))}>
        <Trash2 size={14} aria-hidden="true" />{armed === key ? "Click again to delete" : "Delete"}</button>
    </div>
    {rejected && <Reasons reasons={gallery.reasons || []} picked={image.rejected} disabled={busy}
      onChange={(next) => onChange(run, image, "reasons", { reasons: next })} />}
    {(rejected || view === "rejected") && <MadeFrom details={image.details} open={view === "rejected"} />}
  </>;
}

/** One image at a time, large, with arrows (or the arrow keys) to move through the images the view shows. */
function ImageViewer({ items, position, view, gallery, working, armed, onArm, onMove, onClose, onCopy, onChange }) {
  const dialog = useRef(null);
  const item = position === null ? null : items[position];
  useEffect(() => {
    if (item && !dialog.current?.open) dialog.current?.showModal();
    else if (!item && dialog.current?.open) dialog.current.close();
  }, [item]);
  if (!item) return <dialog ref={dialog} className="app-dialog" />;
  const { run, image, key } = item;

  function keys(event) {
    if (event.target.closest?.("textarea, input, select")) return;
    if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      event.preventDefault();
      onMove(event.key === "ArrowLeft" ? -1 : 1);
    } else if (event.key === "Delete" && working !== key) {
      event.preventDefault();
      if (armed === key) onChange(run, image, "delete");
      else onArm(key);
    }
  }

  const arrow = "absolute top-1/2 z-10 -translate-y-1/2 rounded-full border border-line bg-[var(--color-surface)] p-2 "
    + "shadow disabled:opacity-40";
  return <dialog ref={dialog} className="app-dialog w-[min(1280px,calc(100vw-32px))] p-0" aria-label="Image viewer"
    onKeyDown={keys} onCancel={(event) => { event.preventDefault(); onClose(); }}>
    <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
      <p className="min-w-0 truncate text-sm"><strong>{position + 1} of {items.length}</strong>
        <span className="text-muted"> · {runLabel(run)} · {image.filename}</span></p>
      <div className="flex shrink-0 items-center gap-2">
        <a className={ui.button} href={image.url} target="_blank" rel="noreferrer" title="Open the full image in a new tab">
          <ExternalLink size={14} aria-hidden="true" />Full size</a>
        <button className={ui.iconButton} type="button" aria-label="Close the viewer" onClick={onClose}>
          <X size={20} aria-hidden="true" /></button>
      </div>
    </header>
    <div className="grid gap-4 p-4 md:grid-cols-[minmax(0,1fr)_320px]">
      <div className="relative flex min-h-[50vh] items-center justify-center rounded-lg bg-[var(--raised)]">
        <button type="button" className={`${arrow} left-2`} aria-label="Previous image" disabled={items.length < 2}
          onClick={() => onMove(-1)}><ChevronLeft size={22} aria-hidden="true" /></button>
        <img key={key} src={image.url} alt={`Image ${position + 1} of ${items.length}`}
          className={`max-h-[75vh] max-w-full object-contain ${image.rejected ? "opacity-60" : ""}`} />
        <button type="button" className={`${arrow} right-2`} aria-label="Next image" disabled={items.length < 2}
          onClick={() => onMove(1)}><ChevronRight size={22} aria-hidden="true" /></button>
      </div>
      <aside className="grid min-w-0 content-start gap-3">
        <p className="max-h-[40vh] overflow-auto text-xs leading-relaxed wrap-anywhere">
          {image.prompt || "No prompt could be matched to this image."}</p>
        {image.prompt && <button className={`${ui.button} justify-self-start`} onClick={() => onCopy(image.prompt)}>
          <Copy size={14} aria-hidden="true" />Copy prompt</button>}
        <ImageActions run={run} image={image} view={view} gallery={gallery} busy={working === key} armed={armed}
          onArm={onArm} onChange={onChange} />
        <p className="text-[11px] text-muted">← → move between images · Delete twice deletes · Esc closes</p>
      </aside>
    </div>
  </dialog>;
}

/** Only the images this app's own ComfyUI jobs saved in output/goated-prompter, each with the prompt that made it.
 * Rejecting moves an image and its prompt file into output/goated-prompter/rejected; deleting removes both for good.
 * The Rejected view shows what each was made from and which entries get rejected most. Clicking an image opens it in
 * the viewer, where the arrows move through the images the view shows. */
export default function GalleryTab({ visible, job, onCopy }) {
  const [gallery, setGallery] = useState(null);
  const [loading, setLoading] = useState(false);
  const [working, setWorking] = useState("");
  const [error, setError] = useState("");
  const [view, setView] = useState("kept");
  const [held, setHeld] = useState(() => new Set());
  const [position, setPosition] = useState(null);
  const [armed, setArmed] = useState("");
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
  // A Delete waits for its second click only a few seconds.
  useEffect(() => {
    if (!armed) return undefined;
    const timer = setTimeout(() => setArmed(""), 4000);
    return () => clearTimeout(timer);
  }, [armed]);

  const runs = visibleRuns(gallery, view, held);
  const items = viewerImages(runs);
  const shown = keptPosition(position, items.length);
  useEffect(() => {
    if (shown !== position) setPosition(shown);
  }, [shown, position]);

  async function change(run, image, action, body) {
    const key = imageKey(run, image);
    setWorking(key);
    setArmed("");
    setError("");
    try {
      setGallery(await api(`/gallery/images/${run.id}/${image.index}/${action}`, body ?? {}));
      // A delete renumbers the run's later images, so images held in Kept could point at the wrong ones.
      if (action === "delete") setHeld(new Set());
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
    setPosition(null);
  }

  const counts = keptAndRejected(gallery);
  const entries = view === "rejected" ? rejectedEntries(gallery) : [];
  const reasons = view === "rejected" ? reasonCounts(gallery) : [];

  return <div hidden={!visible}>
    <div className={ui.pageHeading}>
      <div>
        <h2>Gallery</h2>
        <p>Images from this app&apos;s ComfyUI runs, saved in ComfyUI&apos;s output/goated-prompter folder with their prompts.
          Rejected images move to its rejected folder, so the main folder stays your training set; deleted images are
          removed. Click an image to view it large and move through the set with the arrows.</p>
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
          return <figure key={key} className={`${ui.panel} m-0 grid grid-cols-1 gap-3 p-3`}>
            <button type="button" className={`block min-w-0 cursor-zoom-in ${image.rejected ? "opacity-60" : ""}`}
              title="View this image large" onClick={() => setPosition(items.findIndex((item) => item.key === key))}>
              <img src={image.url} alt={`Image ${image.index + 1} of this run`} loading="lazy"
                className="block w-full rounded-lg bg-[var(--raised)]" />
            </button>
            <figcaption className="grid min-w-0 grid-cols-1 gap-2">
              <p className="max-h-32 overflow-auto text-xs leading-relaxed wrap-anywhere">
                {image.prompt || "No prompt could be matched to this image."}</p>
              <div className="flex items-center justify-between gap-2">
                <span className="min-w-0 truncate text-[11px] text-muted" title={image.filename}>{image.filename}</span>
                {image.prompt && <button className={`${ui.button} shrink-0 whitespace-nowrap`} onClick={() => onCopy(image.prompt)}>
                  <Copy size={14} aria-hidden="true" />Copy prompt</button>}
              </div>
              <ImageActions run={run} image={image} view={view} gallery={gallery} busy={working === key} armed={armed}
                onArm={setArmed} onChange={change} />
            </figcaption>
          </figure>;
        })}
      </div>
    </section>)}
    <ImageViewer items={items} position={shown} view={view} gallery={gallery} working={working} armed={armed}
      onArm={setArmed} onMove={(step) => setPosition(stepPosition(shown, step, items.length))}
      onClose={() => setPosition(null)} onCopy={onCopy} onChange={change} />
  </div>;
}
