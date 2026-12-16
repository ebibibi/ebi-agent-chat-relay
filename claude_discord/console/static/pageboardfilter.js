// Which nodes of a board's tree a filter leaves in sight (ADR-0048). Pure: no DOM, no storage.
// A board declares facets ("state": planning, active, paused …) and a node may carry one value
// of each. A value switched off takes its nodes out of sight, except that:
//  - a node marked `keep` stays (something runs there, or waits on the person), and
//  - a node stays as the path to something below it that stays.
// A node without a value is a folder: it goes only when everything below it that has one went.
"use strict";

window.ConsoleBoardFilter = (() => {
  // {facet id: Set of the values that are on}. What the person chose wins over the default.
  function selection(facets, chosen) {
    return new Map((facets || []).map((facet) => {
      const all = facet.values.map((v) => v.id);
      const wanted = Array.isArray(chosen?.[facet.id]) ? chosen[facet.id] : facet.default || all;
      return [facet.id, new Set(all.filter((id) => wanted.includes(id)))];
    }));
  }

  // The first facet value that puts this node out of sight, or null.
  function offBy(node, on) {
    for (const [facet, value] of Object.entries(node.facets || {})) {
      if (on.has(facet) && !on.get(facet).has(value)) return `${facet}/${value}`;
    }
    return null;
  }

  // Map of node id -> {hidden, off}: `off` is a node shown only as a path to what stays.
  function apply(roots, on) {
    const result = new Map();
    const visit = (node) => {
      const below = (node.children || []).map(visit);
      const valued = Object.keys(node.facets || {}).length > 0;
      const off = offBy(node, on);
      const stays = Boolean(node.keep) || (valued && !off) || below.some((b) => b.stays);
      const anyValue = valued || below.some((b) => b.anyValue);
      result.set(node.id, { hidden: !stays && anyValue, off: Boolean(off) && !node.keep, by: off });
      return { stays, anyValue };
    };
    roots.forEach(visit);
    return result;
  }

  // What a folded line stands for: {"facet/value": number of nodes}, topmost valued nodes only.
  function tally(nodes, result) {
    const counts = new Map();
    const visit = (node) => {
      const by = result.get(node.id)?.by;
      if (by) counts.set(by, (counts.get(by) || 0) + 1);
      else (node.children || []).forEach(visit);
    };
    nodes.forEach(visit);
    return counts;
  }

  // How many nodes carry each value, for the numbers on the toggles.
  function counts(roots) {
    const found = new Map();
    const visit = (node) => {
      for (const [facet, value] of Object.entries(node.facets || {})) {
        const key = `${facet}/${value}`;
        found.set(key, (found.get(key) || 0) + 1);
      }
      (node.children || []).forEach(visit);
    };
    roots.forEach(visit);
    return found;
  }

  return { selection, apply, tally, counts };
})();
