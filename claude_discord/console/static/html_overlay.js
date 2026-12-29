(() => {
  'use strict';

  function findQuote(text, {exact, prefix = '', suffix = '', start = 0}) {
    if (!exact) return null;
    let best = null, score = -1;
    for (let i = text.indexOf(exact); i !== -1; i = text.indexOf(exact, i + 1)) {
      const end = i + exact.length;
      let left = 0, right = 0;
      while (left < prefix.length && text[i - left - 1] === prefix[prefix.length - left - 1]) left++;
      while (right < suffix.length && text[end + right] === suffix[right]) right++;
      const match = left + right;
      if (match > score || (match === score && Math.abs(i - start) < Math.abs(best.start - start))) {
        best = {start: i, end};
        score = match;
      }
    }
    return best;
  }

  if (typeof module !== 'undefined') {
    module.exports = {findQuote};
    return;
  }

  // Capture before any scripts in the reviewed page run.
  const host = window.top;
  const post = host.postMessage.bind(host);
  const send = data => post(data, '*');
  const listen = window.addEventListener.bind(window);
  const selection = window.getSelection.bind(window);
  const root = document.documentElement;
  const colors = {needs_agent: '#fbbf24', needs_person: '#38bdf8', resolved: '#94a3b8'};
  const native = CSS.highlights && window.Highlight;
  const layer = document.createElement('div');
  layer.style.cssText = 'all:initial;position:fixed;inset:0;pointer-events:none;z-index:2147483647;overflow:hidden';
  const boxes = layer.attachShadow({mode:'closed'});
  const placed = new Map();
  let picking = false, hovered = null;

  // Keep offsets in the same UTF-16 units used by DOM Range and indexOf.
  function bodyText() {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const nodes = [];
    let text = '';
    for (let node; (node = walker.nextNode());) {
      if (!node.length || node.parentElement.closest('script,style')) continue;
      nodes.push({node, offset:text.length});
      text += node.data;
    }
    return {text, nodes};
  }

  function quoteRange({text, nodes}, anchor) {
    const match = findQuote(text, anchor);
    if (!match) return null;
    const first = nodes.find(n => n.offset + n.node.length > match.start);
    const last = nodes.find(n => n.offset + n.node.length >= match.end);
    const range = new Range();
    range.setStart(first.node, match.start - first.offset);
    range.setEnd(last.node, match.end - last.offset);
    return range;
  }

  const rect = ({x, y, width, height}) => [x, y, width, height];
  const clip = (text, limit) => text.slice(0, limit).replace(/[\uD800-\uDBFF]$/, '');

  function select() {
    const sel = selection();
    if (picking || !sel?.rangeCount || sel.isCollapsed) return;
    const range = sel.getRangeAt(0);
    const {text, nodes} = bodyText();
    // Endpoints can be element boundaries, e.g. selectNodeContents().
    const selected = nodes.filter(n => range.intersectsNode(n.node));
    if (!selected.length) return;
    const first = selected[0], last = selected.at(-1);
    const start = first.offset + (range.startContainer === first.node ? range.startOffset : 0);
    const end = last.offset + (range.endContainer === last.node ? range.endOffset : last.node.length);
    const exact = text.slice(start, end);
    if (!exact.trim() || exact.length > 1000) return;
    const prefix = text.slice(Math.max(0, start - 64), start).replace(/^[\uDC00-\uDFFF]/, '');
    const suffix = clip(text.slice(end, end + 64), 64);
    send({type:'select', anchor:{kind:'text', exact, prefix, suffix, start}, rect:rect(range.getBoundingClientRect())});
  }

  function selectorFor(element) {
    const parts = [];
    for (let node = element; node; node = node.parentElement) {
      if (node.id && document.querySelectorAll('#' + CSS.escape(node.id)).length === 1) {
        parts.unshift('#' + CSS.escape(node.id));
        break;
      }
      let index = 1;
      for (let prev = node.previousElementSibling; prev; prev = prev.previousElementSibling) {
        if (prev.localName === node.localName) index++;
      }
      parts.unshift(CSS.escape(node.localName) + ':nth-of-type(' + index + ')');
    }
    return parts.join('>');
  }

  const clamp = n => Math.max(0, Math.min(1, n));
  const scroller = () => document.scrollingElement || root;
  const elementText = element => clip(element.textContent.trim(), 200);
  function pick(element) {
    const selector = selectorFor(element), tag = element.localName;
    if (selector.length > 500 || tag.length > 32) return;
    const text = elementText(element);
    const bounds = rect(element.getBoundingClientRect());
    const [x, y, w, h] = bounds;
    const {scrollWidth, scrollHeight} = scroller();
    const box = [(x + scrollX) / scrollWidth, (y + scrollY) / scrollHeight,
      w / scrollWidth, h / scrollHeight].map(clamp);
    setMode(false);
    send({type:'pick', anchor:{kind:'element', selector, tag, text, box}, rect:bounds});
  }

  function elementFor({selector, tag, text}) {
    try {
      const element = document.querySelector(selector);
      const candidate = element?.localName === tag && element !== layer ? element : null;
      // An inserted sibling can silently redirect a positional selector.
      if (!text || !selector.includes(':nth-of-type(') ||
          (candidate && elementText(candidate) === text)) return candidate;
      let match = null;
      for (const node of document.getElementsByTagName(tag)) {
        if (node === layer || node.localName !== tag || elementText(node) !== text) continue;
        if (match) return null;
        match = node;
      }
      return match;
    } catch {
      return null; // A selector stored by another client may be invalid.
    }
  }

  function drawBox({left, top, width, height}, color, outline) {
    const box = document.createElement('div');
    box.style.cssText = 'position:absolute;left:' + left + 'px;top:' + top + 'px;width:' + width +
      'px;height:' + height + 'px;' + (outline ? 'outline:2px solid ' + color : 'background:' + color + '66');
    boxes.append(box);
  }

  function draw() {
    boxes.replaceChildren();
    for (const {target, status} of placed.values()) {
      if (target instanceof Range) {
        if (!native) for (const r of target.getClientRects()) drawBox(r, colors[status], false);
      } else drawBox(target.getBoundingClientRect(), colors[status], true);
    }
    if (hovered) drawBox(hovered.getBoundingClientRect(), '#2563eb', true);
  }

  function place(comments) {
    const body = bodyText(), missing = [];
    placed.clear();
    const groups = new Map();
    if (native) for (const status of Object.keys(colors)) groups.set(status, new Highlight());
    for (const {id, anchor, status} of comments) {
      const target = anchor.kind === 'text' ? quoteRange(body, anchor) : elementFor(anchor);
      if (!target) {
        missing.push(id);
        continue;
      }
      placed.set(id, {target, status});
      if (target instanceof Range) groups.get(status)?.add(target);
    }
    for (const [status, group] of groups) CSS.highlights.set('console-' + status, group);
    draw();
    send({type:'placed', found:[...placed.keys()], missing});
  }

  function setMode(active) {
    picking = active;
    hovered = null;
    draw();
  }

  listen('mouseup', select, true);
  listen('touchend', select, true);
  listen('pointerover', event => {
    if (!picking) return;
    hovered = event.target;
    draw();
  }, true);
  listen('keydown', event => {
    if (picking && event.key === 'Escape') {
      event.preventDefault();
      setMode(false);
      send({type:'cancel'});
    }
  }, true);
  listen('click', event => {
    if (picking) {
      event.preventDefault();
      event.stopImmediatePropagation();
      pick(event.target);
      return;
    }
    if (!selection()?.isCollapsed) return;
    for (const [id, {target}] of placed) {
      for (const r of target.getClientRects()) {
        if (event.clientX >= r.left && event.clientX <= r.right &&
            event.clientY >= r.top && event.clientY <= r.bottom) {
          send({type:'focus', id});
          return;
        }
      }
    }
  }, true);

  listen('message', ({source, data}) => {
    if (source !== host || !data) return;
    const max = Math.max(0, scroller().scrollHeight - innerHeight);
    switch (data.action) {
      case 'mode': setMode(data.mode === 'pick'); break;
      case 'anchors': place(data.comments); break;
      case 'getScroll': send({type:'scroll', ratio:max ? clamp(scrollY / max) : 0}); break;
      case 'scroll': {
        if (data.id != null) {
          const target = placed.get(data.id)?.target;
          if (!target) return;
          const r = target.getBoundingClientRect();
          scrollBy(0, r.top + (r.height - innerHeight) / 2);
        } else if (Number.isFinite(data.ratio)) scrollTo(0, clamp(data.ratio) * max);
        break;
      }
    }
  });
  listen('scroll', draw, true);
  listen('resize', draw);
  listen('load', () => {
    if (native) {
      const style = document.createElement('style');
      style.textContent = Object.entries(colors).map(([status, color]) =>
        '::highlight(console-' + status + '){background-color:' + color + '66}').join('\n');
      root.append(style);
    }
    root.append(layer);
    new ResizeObserver(draw).observe(document.body);
    send({type:'ready', height:scroller().scrollHeight});
  }, {once:true});
})();
