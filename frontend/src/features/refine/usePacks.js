import { useCallback, useEffect, useState } from "react";
import { api } from "../../api.js";

/** The saved variation packs: load, save (create or edit) and delete. */
export function usePacks() {
  const [packs, setPacks] = useState([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const run = useCallback(async (operation) => {
    setBusy(true);
    setError("");
    try {
      const next = await operation();
      setPacks(next.packs);
      setLoaded(true);
      return next.packs;
    } catch (err) {
      setError(err.message);
      return null;
    } finally { setBusy(false); }
  }, []);
  const reload = useCallback(() => run(() => api("/refine/packs")), [run]);
  useEffect(() => { reload(); }, [reload]);
  return {
    packs, error, busy, loaded, reload,
    save: (pack) => run(() => api("/refine/packs", pack)),
    remove: (id) => run(() => api(`/refine/packs/${encodeURIComponent(id)}`, undefined, "DELETE")),
  };
}
