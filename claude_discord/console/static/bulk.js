// Selection is tied to IDs; range anchors are tied to the displayed row occurrence.
// "Complete all candidates" (finishCandidates) runs the same loop over every 🏁 thread shown,
// without completing the work of a child that is not itself a candidate.
"use strict";
window.ConsoleBulk = (() => {
  const selected = new Set(), errors = new Map();
  let order = [], anchor = null, busy = false, message = '', scope = null;
  const ja = () => document.documentElement.lang === 'ja';
  function sync(rows) {
    const occurrences = new Map();
    const next = rows.filter(r => r.item).map(({item}) => {
      const n = occurrences.get(item.id) || 0;
      occurrences.set(item.id, n + 1);
      return {id:item.id, key:`${item.id}:${n}`};
    });
    if (JSON.stringify(next) !== JSON.stringify(order)) {
      anchor = null;
      if (!busy) {
        const visible = new Set(next.map(r => r.id));
        let removed = 0;
        for (const id of selected) if (!visible.has(id) && !errors.has(id)) { selected.delete(id); removed++; }
        if (removed) message = ja() ? `表示から外れた${removed}件の選択を解除しました` : `Cleared ${removed} hidden selections`;
      }
    }
    order = next;
  }
  // Which of `ids` (plus their 🏁 descendants) to complete, children first. A thread is a
  // target only while it is a completion candidate and no turn is running or queued; one
  // with an unfinished descendant that is not a candidate is skipped, so finishing a parent
  // never leaves a working or waiting child behind it. Pure: tested without a browser.
  function candidateTargets(items, ids) {
    const kids = new Map();
    for (const i of items) if (i.parent_id) kids.set(i.parent_id, [...(kids.get(i.parent_id) || []), i]);
    const byId = new Map(items.map(i => [i.id, i]));
    const isCandidate = i => Boolean(i) && i.bucket === 'candidate' && !i.running && !i.queued;
    const blocked = (id, seen = new Set()) => (kids.get(id) || []).some(child => {
      if (seen.has(child.id)) return false;
      seen.add(child.id);
      return (child.bucket !== 'done' && !isCandidate(child)) || blocked(child.id, seen);
    });
    const requested = new Set(ids), seen = new Set(), result = [], skipped = [];
    const visit = (id, inherited) => {
      if (seen.has(id)) return;
      seen.add(id);
      const wanted = isCandidate(byId.get(id)) && (inherited || requested.has(id));
      for (const child of kids.get(id) || []) visit(child.id, wanted);
      if (wanted) (blocked(id) ? skipped : result).push(id);
    };
    ids.forEach(id => visit(id, false));
    return {ids: result, skipped};
  }
  function choose(id, key, range) {
    if (busy) return;
    scope = null;
    const visible = new Set(order.map(row => row.id));
    for (const chosen of selected) if (!visible.has(chosen)) selected.delete(chosen);
    errors.clear(); message = '';
    const start = order.findIndex(r => r.key === anchor), end = order.findIndex(r => r.key === key);
    if (range && start >= 0 && end >= 0) {
      for (const row of order.slice(Math.min(start,end), Math.max(start,end)+1)) selected.add(row.id);
    } else {
      selected.has(id) ? selected.delete(id) : selected.add(id);
      anchor = key;
    }
    renderList();
  }
  function click(event, id, key) {
    if (busy) return true;
    if (event.shiftKey || event.ctrlKey || event.metaKey) {
      event.preventDefault(); choose(id,key,event.shiftKey); return true;
    }
    anchor = key;
    return false;
  }
  function checkbox(item, key) {
    const input = h('input', {type:'checkbox', class:'bulk-check', checked:selected.has(item.id), disabled:busy,
      'aria-label':(ja()?'まとめて操作する対象に選択: ':'Select for bulk action: ')+(item.title || item.id),
      onclick:e => { e.stopPropagation(); choose(item.id,key,e.shiftKey); }});
    return h('label', {class:'bulk-target', onclick:e => e.stopPropagation()}, input);
  }
  // A Kanban column selects its cards at once; pressed again with all selected, it clears them.
  function selectAll(ids) {
    if (busy) return;
    scope = null; errors.clear(); message = '';
    const all = ids.every(id => selected.has(id));
    for (const id of ids) all ? selected.delete(id) : selected.add(id);
    renderList();
  }
  function clear() { if (busy) return; selected.clear(); errors.clear(); anchor=null; message=''; scope=null; renderList(); }
  // Retrying after "complete all candidates" re-applies the candidate rule to what failed.
  const pending = () => scope === 'candidates' ? candidateTargets(state.items, [...selected]).ids :
    window.ConsoleFinish.targets([...selected]);
  async function finish() {
    if (busy || !selected.size) return;
    await run(pending());
  }
  async function run(ids) {
    busy = true; errors.clear(); message = ja()?'完了処理中…':'Completing…'; renderList();
    const result = await window.ConsoleFinish.completeMany(ids, (n) => {
      message = ja()?`完了処理中 ${n}/${ids.length}`:`Completing ${n}/${ids.length}`; toolbar();
    });
    if (result.cancelled) { busy=false; message=''; renderList(); return; }
    selected.clear();
    for (const [id,error] of result.errors) {selected.add(id); errors.set(id,error);}
    message = ja()?`${result.completed.length}件を完了${errors.size ? `・${errors.size}件失敗（再試行できます）` : ''}`:
      `${result.completed.length} completed${errors.size ? ` · ${errors.size} failed (retry available)` : ''}`;
    await refresh();
    busy=false; renderList();
  }
  function confirmText(targets, skipped) {
    const names = targets.slice(0, 3).map(id => `・${(state.byId.get(id)?.title || id).slice(0, 40)}`);
    const more = targets.length - names.length;
    return ja() ? [`🏁 完了候補 ${targets.length}件をすべて完了にします。`, ...names,
      ...(more > 0 ? [`…ほか${more}件`] : []),
      ...(skipped.length ? [`※ 作業中・判断待ちの子スレッドがある${skipped.length}件は対象外です。`] : [])].join('\n') :
      [`🏁 Complete all ${targets.length} completion candidates?`, ...names,
        ...(more > 0 ? [`…and ${more} more`] : []),
        ...(skipped.length ? [`Skipped ${skipped.length} with a child still working or waiting.`] : [])].join('\n');
  }
  // `ids`: the candidates the human is looking at. Re-read at the click, not at render time.
  async function finishCandidates(ids) {
    if (busy) return;
    const {ids: targets, skipped} = candidateTargets(state.items, ids);
    if (!targets.length) {
      message = ja() ? '完了にできる完了候補はありません' : 'No completion candidates to complete';
      toolbar(); return;
    }
    if (!window.confirm(confirmText(targets, skipped))) return;
    selected.clear(); errors.clear(); anchor = null; scope = 'candidates';
    targets.forEach(id => selected.add(id));
    await run(targets);
    if (!errors.size) scope = null;
  }
  const label = n => (ja() ? `🏁 完了候補をすべて完了（${n}件）` : `🏁 Complete all candidates (${n})`);
  // The buttons beside a list of candidates: confirm them one by one (confirm.js), or all at
  // once. `ids` are the candidates that list shows; `scope` is what one-by-one goes through,
  // null for every candidate.
  function candidatesButton(ids, cls = '', scope = ids) {
    const {ids: targets, skipped} = candidateTargets(state.items, ids);
    const n = targets.length;
    if (!n) return null;
    const all = h('button', {type:'button', class:`btn bulk-candidates ${cls}`.trim(), disabled:busy,
      text:busy ? (ja() ? '処理中…' : 'Completing…') : label(n),
      onclick:e => { e.stopPropagation(); finishCandidates(ids); }});
    return h('span', {class:'bulk-candidate-actions'}, busy ? null : window.ConsoleTidy?.button([...targets, ...skipped]),
      busy ? null : window.ConsoleConfirm.button(scope), all);
  }
  // The candidate view, or a status filter narrowed to candidates alone, offers it in the bar.
  function listCandidates() {
    const onlyCandidates = state.view === 'candidate' || window.ConsoleStatusFilter?.only?.('candidate');
    if (!onlyCandidates || state.view === 'focus') return [];
    return [...new Set(order.map(r => r.id))].filter(id => state.byId.get(id)?.bucket === 'candidate');
  }
  // The list of stopped threads: the AI can read them all, a person would open each one.
  function idleButton() {
    if (state.view !== 'idle') return null;
    const shown = [...new Set(order.map(r => r.id))].filter(id => state.byId.get(id)?.bucket === 'idle');
    return window.ConsoleTidy?.button(shown) || null;
  }
  function toolbar() {
    const bar = $('bulk-bar'); if (!bar) return;
    const all = selected.size || busy ? null : candidatesButton(listCandidates()) || idleButton();
    bar.dataset.active = String(Boolean(selected.size || busy || message || errors.size || all));
    const targets = pending();
    const count = ja()?`${selected.size}件選択・完了対象 ${targets.length}件（子を含む）`:
      `${selected.size} selected · ${targets.length} to complete (including children)`;
    bar.replaceChildren(h('span',{id:'bulk-count',text:selected.size?count:
      (ja()?'チェックまたはShift+クリックで複数選択':'Checkbox or Shift-click to select multiple')}),
      h('button',{id:'bulk-finish',class:'btn',type:'button',disabled:busy||!selected.size,
        text:busy?(ja()?'処理中…':'Completing…'):errors.size?(ja()?'失敗分を再試行':'Retry failed'):(ja()?'まとめて完了':'Complete selected'),onclick:finish}),
      h('button',{id:'bulk-clear',class:'btn',type:'button',disabled:busy||!selected.size,text:ja()?'選択解除':'Clear selection',onclick:clear}),
      ...(all ? [all] : []),
      h('span',{id:'bulk-status',role:'status',text:message}),
      h('ul',{id:'bulk-errors',hidden:!errors.size},...[...errors].map(([id,error])=>h('li',{
        text:`${state.byId.get(id)?.title || id}: ${error}`}))));
  }
  return {sync,click,checkbox,toolbar,clear,selectAll,has:id=>selected.has(id),candidateTargets,candidatesButton,finishCandidates};
})();
