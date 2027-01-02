// Shareable Console routes. Never copy query strings (which may contain credentials).
"use strict";
window.ConsoleLinks = (() => {
  const L = () => document.documentElement.lang === 'ja' ? {
    copy:'リンクをコピー', copied:'スレッドへのリンクをコピーしました',
    failed:'リンクをコピーできませんでした', missing:'リンク先のスレッドが見つかりません。',
  } : {copy:'Copy thread link', copied:'Thread link copied',
    failed:'Could not copy thread link', missing:'Thread not found.'};
  function route(href) {
    try {
      const url = new URL(href, location.href);
      if (url.origin !== location.origin || url.pathname !== '/' || url.username || url.password) return null;
      const match = url.hash.match(/^#([a-z0-9]+)\/([A-Za-z0-9_-]+)$/);
      if (!match || !isViewKey(match[1])) return null;
      return {view:match[1], id:match[2]};
    } catch { return null; }
  }
  // A note in the viewer: /#note/<vault path>, each segment URL-encoded or not.
  function note(href) {
    try {
      const url = new URL(href, location.href);
      if (url.origin !== location.origin || url.pathname !== '/' || url.username || url.password) return null;
      if (!url.hash.startsWith('#note/')) return null;
      const path = url.hash.slice(6).split('/').map(decodeURIComponent).join('/');
      return path ? path : null;
    } catch { return null; }
  }
  function button(item) {
    const button = h('button',{class:'btn thread-copy-link',type:'button',text:L().copy});
    button.addEventListener('click',async () => {
      button.disabled=true;
      try {
        await navigator.clipboard.writeText(`${location.origin}/#focus/${encodeURIComponent(item.id)}`);
        toast(L().copied);
      } catch (err) { toast(`${L().failed}: ${err.message}`); }
      finally { button.disabled=false; }
    });
    return button;
  }
  // A link to a thread on the board reads as a chip: status icon, live title, status.
  // The author's label stays the tooltip and comes back if the thread leaves the board.
  function paint(root=document) {
    const items=typeof state==='undefined' ? null : state.byId;
    for (const a of root.matches?.('a[data-thread-id]') ? [root] : root.querySelectorAll('a[data-thread-id]')) {
      a.label ??= [...a.childNodes];
      const item=items?.get(a.dataset.threadId);
      if (!item) { if (a.dataset.painted) { delete a.dataset.painted; a.classList.remove('chip','thread-chip'); a.removeAttribute('title'); a.replaceChildren(...a.label); } continue; }
      const title=item.title || item.thread_name || item.id, status=T.st[item.status] || item.status || '';
      const icon=STATUS_ICON[item.status] || '·', painted=`${icon}\n${title}\n${status}`;
      // Unchanged chips keep their nodes: a poll between press and click must not detach the target.
      if (a.dataset.painted===painted) continue;
      a.dataset.painted=painted;
      a.classList.add('chip','thread-chip');
      a.title=a.label.map(n => n.textContent).join('');
      a.replaceChildren(h('span',{class:'thread-chip-icon','aria-hidden':'true',text:icon}),
        h('span',{class:'thread-chip-title',text:title}), h('span',{class:'thread-chip-status',text:status}));
    }
  }
  let navigation=0;
  async function open(target, push=false) {
    const current=++navigation;
    if (!state.byId.has(target.id)) await refresh();
    if (current !== navigation) return;
    if (!state.byId.has(target.id)) { toast(L().missing); syncHash(); return; }
    // A popped-out window keeps its thread; another one goes to the main window (solo.js).
    if (window.ConsoleSolo.active()) { window.ConsoleSolo.redirect(target.id); return; }
    // A link followed inside a note: pushState fires no hashchange, so the viewer would stay on top.
    if (push && !window.ConsoleNotes.leave()) return;
    if (push) history.pushState(null,'',`#${target.view}/${target.id}`);
    state.view=target.view;
    await openItem(target.id);
  }
  function wire() {
    document.addEventListener('click',event => {
      if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      const anchor=event.target.closest?.('a[href]');
      if (!anchor || anchor.hasAttribute('download')) return;
      const path=note(anchor.href);
      // Open in place: following the href itself would drop the query (and its token).
      if (path!==null && window.ConsoleNotes) { event.preventDefault(); window.ConsoleNotes.open(path); return; }
      const board=window.ConsoleBoards.route(anchor.href);
      if (board) {
        event.preventDefault();
        if (window.ConsoleNotes.leave()) window.ConsoleBoards.open(board,true);
        return;
      }
      const target=route(anchor.href);
      if (!target) return;
      event.preventDefault();
      open(target,true);
    });
    window.addEventListener('hashchange',() => {
      const target=route(location.href);
      const board=window.ConsoleBoards.route(location.href);
      if (board) { navigation++; window.ConsoleBoards.open(board); }
      else if (target) open(target);
      else {
        navigation++;
        const view=location.hash.slice(1);
        if (isViewKey(view)) { state.view=view; closeItem(); }
      }
    });
  }
  return {route,note,button,wire,paint};
})();
