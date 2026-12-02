// The first Done of a day that moves a Milestone says which one: "Recorded. Moves [Milestone] forward. Undo" (EXPERIENCE,
// daily use, decision 0010). It is said once a day; what the page asks for is the node's links, read when the Done is recorded.
const keyOf = (day) => `intendora-moves-said-${day}`;

const said = (day) => {
  try {
    return sessionStorage.getItem(keyOf(day)) === "1" || localStorage.getItem(keyOf(day)) === "1";
  } catch (_) {
    return false;
  }
};
const remember = (day) => {
  try {
    localStorage.setItem(keyOf(day), "1");
  } catch (_) {
    /* the page works without it: the line is only said again */
  }
};

// A node's links, read once and kept: the panel asks for them when it opens, so that the notice does not wait for them.
const links = new Map();
export function prefetchLinks(nodeId) {
  if (!links.has(nodeId)) {
    links.set(
      nodeId,
      fetch(`/api/node/${encodeURIComponent(nodeId)}`, { credentials: "same-origin", headers: { Accept: "application/json" } })
        .then((r) => r.json())
        .then((data) => (data && data.ok === true ? data : null))
        .catch(() => null),
    );
  }
  return links.get(nodeId);
}

// The words, or "" when there is nothing to say (already said today, no Milestone above the node, or the links could not be read).
export async function milestoneWords(ctx, nodeId, day) {
  if (said(day)) return "";
  const data = await prefetchLinks(nodeId);
  if (!data) {
    links.delete(nodeId);
    return "";
  }
  const titles = data.titles || {};
  for (const link of data.links || []) {
    if (link.type !== "SUPPORTS" || link.from !== nodeId) continue;
    const up = ctx.grid.nodeOf(link.to);
    if (up && up.type === "milestone") {
      remember(day);
      return `Moves ${titles[link.to] || up.title} forward.`;
    }
  }
  return "";
}
