import { useEffect, useReducer, useRef, useState } from "react";
import { RefreshCw, Upload } from "lucide-react";
import { api } from "../../api.js";
import { ui } from "../../ui.js";
import { packSections, packWithEntry } from "./catalog.js";
import PackDetail from "./PackDetail.jsx";
import { isUnsaved, packDrafts } from "./packDrafts.js";
import PackList from "./PackList.jsx";
import { useCatalog } from "./useCatalog.js";

/** Sends each chosen file to the server, which saves it in data/vocabulary/<its category's folder>/. */
export async function importPackFiles(files, send = (body) => api("/vocabulary/import", body)) {
  const results = [];
  for (const file of files) {
    try {
      const data = await send({ filename: file.name, content: await file.text() });
      results.push({ file: file.name, ok: true, pack: data.pack });
    } catch (failure) {
      results.push({ file: file.name, ok: false, error: failure.message });
    }
  }
  return results;
}

/** The packs on the left, the chosen one on the right: the user's own to edit, a built-in one to read.
 * locate: { text, at } of an entry another tab asked to edit; the pack that holds it is chosen and shows it. */
export default function VocabularyTab({ visible, locate }) {
  const { catalog, error, loading, reload } = useCatalog(visible);
  const input = useRef(null);
  const [importing, setImporting] = useState(false);
  const [imported, setImported] = useState([]);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState("");
  const [drafts, dispatch] = useReducer(packDrafts, {});
  const [problem, setProblem] = useState("");
  const [target, setTarget] = useState(null);
  const located = useRef(0);
  const packs = catalog?.packs || [];
  const pack = packs.find(({ id }) => id === selected) || packSections(packs)[0]?.packs[0];
  const toOpen = visible && pack?.source === "imported" && !drafts[pack.id] ? pack.id : "";
  const unsaved = Object.values(drafts).some(isUnsaved);

  useEffect(() => { // catalog: a refresh tries again a pack that could not be opened
    setProblem("");
    if (!toOpen) return undefined;
    let left = false;
    api(`/vocabulary/pack?id=${encodeURIComponent(toOpen)}`)
      .then((data) => { if (!left) dispatch({ type: "opened", id: toOpen, file: data.pack }); })
      .catch((failure) => { if (!left) setProblem(failure.message); });
    return () => { left = true; };
  }, [toOpen, catalog]);
  useEffect(() => { if (!visible) dispatch({ type: "closed" }); }, [visible]);
  useEffect(() => { // each request once, when the catalog is here; a later refresh leaves the user's choice alone
    if (!locate || !catalog || located.current === locate.at) return;
    located.current = locate.at;
    const found = packWithEntry(catalog, locate.text);
    setTarget({ ...locate, id: found?.id || "" });
    if (found) setSelected(found.id);
  }, [locate, catalog]);
  useEffect(() => {
    if (!unsaved) return undefined;
    const warn = (event) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [unsaved]);

  function refresh(ids) {
    dispatch({ type: "closed", ids });
    return reload();
  }
  async function onFiles(event) {
    const files = [...(event.target.files || [])];
    event.target.value = "";
    if (!files.length) return;
    setImporting(true);
    const results = await importPackFiles(files);
    const ids = results.filter((row) => row.ok).map((row) => row.pack.id);
    setImported(results);
    setImporting(false);
    if (ids.length) setSelected(ids[0]);
    await refresh(ids);
  }
  return <section className="vocabulary-view" hidden={!visible} aria-label="Vocabulary" aria-busy={loading}>
    <div className={ui.pageHeading}>
      <div><h2>Vocabulary</h2><p>Packs of words the Dataset tab picks from. Choose one of yours to edit it.</p></div>
      <div className="flex flex-wrap gap-2">
        <input ref={input} type="file" accept=".json,application/json" multiple hidden aria-label="Vocabulary pack files"
          onChange={onFiles} />
        <button className={ui.button} type="button" disabled={loading || importing} onClick={() => input.current?.click()}>
          <Upload size={15} aria-hidden="true" />{importing ? "Importing…" : "Import packs"}</button>
        <button className={ui.button} type="button" disabled={loading} onClick={() => refresh()}>
          <RefreshCw size={15} aria-hidden="true" />Refresh</button>
      </div>
    </div>
    {!!imported.length && <ul className="vocabulary-feedback" role="status">{imported.map((row) => <li key={row.file}>
      {row.ok ? `Imported ${row.pack.name} into ${row.pack.category}.` : row.error}</li>)}</ul>}
    {error && <div className={ui.message} role="alert"><span>{error}</span></div>}
    {target && !target.id && <p className="vocabulary-feedback" role="status">
      No pack holds “{target.text}” now. It may have been changed or removed since the run.</p>}
    {loading &&<p className="vocabulary-feedback" role="status">Loading vocabulary…</p>}
    {!!catalog?.problems.length && <div className="vocabulary-problems" role="alert">
      <strong>{catalog.problems.length === 1 ? "One file could not be read" : `${catalog.problems.length} files could not be read`}</strong>
      <span>Every other pack still works.</span>
      <ul>{catalog.problems.map((row, index) => <li key={`${row.file}-${index}`}><code>{row.file}</code>: {row.problem}</li>)}</ul>
    </div>}
    {pack && <div className="vocabulary-panes">
      <PackList catalog={catalog} drafts={drafts} selected={pack.id} onSelect={setSelected} query={query} onQuery={setQuery} />
      <PackDetail key={pack.id} pack={pack} draft={drafts[pack.id]} problem={problem} dispatch={dispatch} onSaved={reload}
        target={target?.id === pack.id ? target : null} />
    </div>}
    <details className="vocabulary-format">
      <summary>What a pack file looks like</summary>
      <pre><code>{'{\n  "name": "Rooftops",\n  "category": "Spaces",\n  "description": "City rooftops at night",\n  "entries": ["rooftop bar", "water tower"]\n}'}</code></pre>
      <p>Import packs saves a file like this in <code>data/vocabulary/</code>, in the folder of its category; importing the
        same file again replaces it. The description is optional: a short note on what the pack is for, which the scene
        writer reads with the pack.</p>
    </details>
  </section>;
}
