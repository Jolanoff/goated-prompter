/** The packs in the chosen order. "match" keeps the order a search found them in; without a search it is by name. */
export function sortPacks(packs, sort = "match", searched = false) {
  if (sort === "match" && searched) return packs;
  const byName = (a, b) => a.name.localeCompare(b.name) || a.id.localeCompare(b.id);
  return [...packs].sort((a, b) => {
    if (sort === "entries") return b.entries.length - a.entries.length || byName(a, b);
    if (sort === "category") return a.category.localeCompare(b.category) || byName(a, b);
    return byName(a, b);
  });
}
