/** How many images the Gallery holds across its ComfyUI jobs. */
export function galleryCount(gallery) {
  return (gallery?.runs || []).reduce((total, run) => total + run.images.length, 0);
}

/** One job's heading: when it was saved and how many of its images are shown. */
export function runLabel(run, { locale, timeZone } = {}) {
  const saved = new Date(run.created_at);
  const when = Number.isNaN(saved.getTime()) ? run.id
    : saved.toLocaleString(locale, { dateStyle: "medium", timeStyle: "short", timeZone });
  return `${when} · ${run.images.length} ${run.images.length === 1 ? "image" : "images"}`;
}

/** The finished ComfyUI job the Gallery has not shown yet: its id, or "" while none has finished. */
export function finishedRender(job) {
  return job?.kind === "comfyui" && job.status === "succeeded" ? job.id : "";
}

export const imageKey = (run, image) => `${run.id}/${image.index}`;

/** How many images are kept (in the training folder) and how many rejected. */
export function keptAndRejected(gallery) {
  const images = (gallery?.runs || []).flatMap((run) => run.images);
  const rejected = images.filter((image) => image.rejected).length;
  return { kept: images.length - rejected, rejected };
}

/** The runs as one view shows them: "kept" shows images not rejected, plus those rejected while it was open (held,
 * by imageKey) so their reasons can still be picked; "rejected" shows only rejected images. Empty runs are left out. */
export function visibleRuns(gallery, view, held = new Set()) {
  return (gallery?.runs || []).map((run) => ({ ...run, images: run.images.filter((image) => view === "rejected"
    ? !!image.rejected : !image.rejected || held.has(imageKey(run, image))) })).filter((run) => run.images.length);
}

/** The vocabulary entries rejected images were made from, most rejected first: each with how many of the images
 * made from it were rejected. Only entries with at least one rejection; at most limit rows. */
export function rejectedEntries(gallery, limit = 8) {
  const rows = new Map();
  for (const image of (gallery?.runs || []).flatMap((run) => run.images)) {
    for (const [category, entry] of Object.entries(image.details?.entries || {})) {
      const key = `${category}\u0000${entry}`;
      const row = rows.get(key) || { category, entry, rejected: 0, total: 0 };
      row.total += 1;
      if (image.rejected) row.rejected += 1;
      rows.set(key, row);
    }
  }
  return [...rows.values()].filter((row) => row.rejected)
    .sort((a, b) => b.rejected - a.rejected || b.rejected / b.total - a.rejected / a.total
      || a.entry.localeCompare(b.entry))
    .slice(0, limit);
}

/** How often each reason was picked for rejected images, in the Gallery's reason order; unused reasons left out. */
export function reasonCounts(gallery) {
  const picked = (gallery?.runs || []).flatMap((run) => run.images).flatMap((image) => image.rejected || []);
  return (gallery?.reasons || []).map((reason) => [reason, picked.filter((item) => item === reason).length])
    .filter(([, count]) => count);
}

/** Every image the view shows, in order across its runs, for the viewer: [{ run, image, key }]. */
export function viewerImages(runs) {
  return runs.flatMap((run) => run.images.map((image) => ({ run, image, key: imageKey(run, image) })));
}

/** The viewer's next position: step (+1 or -1) from position, wrapping around a list of length images. */
export function stepPosition(position, step, length) {
  return length ? (position + step + length) % length : null;
}

/** The position the viewer keeps when its list changes (an image was deleted or left the view): the same place, or
 * the last image when the list got shorter; null when no image is left. */
export function keptPosition(position, length) {
  return length && position !== null ? Math.min(position, length - 1) : null;
}
