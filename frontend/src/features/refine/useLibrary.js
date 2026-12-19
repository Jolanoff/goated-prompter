import { useCallback, useEffect, useState } from "react";
import { api } from "../../api.js";

/** A saved library on the server (packs, profiles): load, save (create, or replace by id) and delete. */
export function useLibrary(path, key) {
  const [records, setRecords] = useState([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const run = useCallback(async (operation) => {
    setBusy(true);
    setError("");
    try {
      const next = await operation();
      setRecords(next[key]);
      setLoaded(true);
      return next[key];
    } catch (err) {
      setError(err.message);
      return null;
    } finally { setBusy(false); }
  }, [key]);
  const reload = useCallback(() => run(() => api(path)), [run, path]);
  useEffect(() => { reload(); }, [reload]);
  return {
    records, error, busy, loaded, reload,
    save: (record) => run(() => api(path, record)),
    remove: (id) => run(() => api(`${path}/${encodeURIComponent(id)}`, undefined, "DELETE")),
  };
}

/** The saved variation packs. */
export function usePacks() {
  const library = useLibrary("/refine/packs", "packs");
  return { ...library, packs: library.records };
}

/** The saved Variations profiles: how a batch is written, without its sources or results. */
export function useProfiles() {
  return useLibrary("/refine/profiles", "profiles");
}
