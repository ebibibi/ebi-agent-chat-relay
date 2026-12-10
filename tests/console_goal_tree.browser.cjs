// The goal tree preview (ADR-0042): top nodes with the level under them, ⋯ to move, undo.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_goal_tree.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../claude_discord/console/static');
const shot = (name) => process.env.GOALS_SHOT_DIR ? path.join(process.env.GOALS_SHOT_DIR, name) : `/tmp/${name}`;

const counts = (o = {}) => ({running: 0, yours: 0, open: 0, done: 0, ...o});
const node = (id, extra) => ({id, children: [], items: [], counts: counts(), why: 'folder', where: 'tree', follow: 0, ...extra});
function tree() {
  return {
    available: true, sig: 's1', note: {path: '02_Contexts/目標.md', revision: 'n1', modified: 0},
    roots: ['p:work', 'p:health'], loose: ['f:Music'], unbound: ['t9'], stale: 3, out: 0,
    stale_paths: [{path: 'Old/Site', count: 3, guess: 'Clients/Site'}],
    pillars: [{id: 'work', title: '仕事', number: '1️⃣', depth: 0, state: 'active'},
      {id: 'health', title: '健康', number: '2️⃣', depth: 0, state: 'active'}],
    nodes: {
      'p:work': node('p:work', {kind: 'pillar', pillar: 'work', title: '仕事', number: '1️⃣', state: 'active',
        done_when: '契約を継続する', parent: null, why: 'heading', children: ['f:Clients', 'f:Products/Relay'],
        counts: counts({running: 1, yours: 1, open: 3})}),
      'p:health': node('p:health', {kind: 'pillar', pillar: 'health', title: '健康', number: '2️⃣', state: 'active',
        parent: null, why: 'heading', focus: '毎朝体重を記録'}),
      'f:Clients': node('f:Clients', {kind: 'context', path: 'Clients', title: 'Clients', parent: 'p:work', why: 'frontmatter',
        setting: 'work', default: null, file: '02_Contexts/Clients/AGENTS.md', revision: 'r-clients', follow: 1,
        children: ['f:Clients/Site'], counts: counts({yours: 1, open: 2}), items: ['t2']}),
      'f:Clients/Site': node('f:Clients/Site', {kind: 'project', path: 'Clients/Site', title: 'Site', parent: 'f:Clients',
        file: '02_Contexts/Clients/Site/status.md', revision: 'r-site', setting: null, default: 'f:Clients',
        milestones: {done: 1, total: 3, next: {name: 'Launch', date: null}}, next: '見積もりを送る', done_when: '公開',
        counts: counts({yours: 1, open: 1}), items: ['t1']}),
      'f:Products/Relay': node('f:Products/Relay', {kind: 'project', path: 'Products/Relay', title: 'Relay', parent: 'p:work',
        why: 'note', setting: null, default: 'p:work', file: '02_Contexts/Products/Relay/status.md', revision: 'r-relay',
        done_when: null, counts: counts({running: 1, open: 1}), items: ['t3']}),
      'f:Music': node('f:Music', {kind: 'context', path: 'Music', title: 'Music', parent: null, where: 'loose', setting: null,
        default: null, file: '02_Contexts/Music/AGENTS.md', revision: 'r-music'}),
    },
  };
}
const items = [
  {id: 't1', thread_id: '1', title: 'Quote for the site', status: 'waiting', bucket: 'me', running: false, priority: 2, tags: [],
    last_activity_at: '2026-12-09T00:00:00Z'},
  {id: 't2', thread_id: '2', title: 'Client call notes', status: 'idle', bucket: 'idle', running: false, priority: 2, tags: [],
    last_activity_at: '2026-12-08T00:00:00Z'},
  {id: 't3', thread_id: '3', title: 'Build the tree', status: 'running', bucket: 'ai', running: true, priority: 2, tags: [],
    last_activity_at: '2026-12-10T00:00:00Z'},
];
const goals = {available: true, tree_preview: true, note: {path: '02_Contexts/目標.md', revision: 'n1', modified: 0}, limit: 9,
  active: 2, goals: [], outside: [], unlinked: [], doing: {}, basis: 'human', activity: {days: 7, started: 0, unplaced: 0,
    previous_started: 0, previous_unplaced: 0, warn: false, warn_percent: 30}, focus_rate: {}};

async function open(browser, viewport, {preview = true, conflict = false} = {}) {
  const page = await browser.newPage({viewport, locale: 'ja-JP'});
  const posts = [];
  let current = tree();
  await page.route('http://console.test/**', async (route) => {
    const p = new URL(route.request().url()).pathname;
    if (p === '/' || p.startsWith('/static/')) {
      const file = p === '/' ? 'index.html' : path.basename(p);
      return route.fulfill({body: fs.readFileSync(path.join(root, file)), contentType:
        file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html'});
    }
    if (p.endsWith('/goals/tree/rebind')) {
      const body = JSON.parse(route.request().postData());
      posts.push(body);
      if (body.from) current = {...current, sig: `${current.sig}+`, stale: 0, stale_paths: []};
      return route.fulfill({contentType: 'application/json', body: JSON.stringify({count: 3,
        restore: [{id: 't7', path: 'Old/Site'}]})});
    }
    if (p.endsWith('/goals/tree') && route.request().method() === 'POST') {
      const body = JSON.parse(route.request().postData());
      posts.push(body);
      if (conflict) return route.fulfill({status: 409, contentType: 'application/json', body: '{"error":"changed"}'});
      const n = current.nodes[`f:${body.path}`];
      const previous = n.setting ?? null;
      n.setting = body.value;
      n.revision = `${n.revision}+`;
      current = {...current, sig: `${current.sig}+`};
      return route.fulfill({contentType: 'application/json', body: JSON.stringify({path: body.path, value: body.value,
        previous, revision: n.revision})});
    }
    let data = {};
    if (p.endsWith('/board')) data = {items, slots: {}, places: []};
    else if (p.endsWith('/workspace')) data = {available: true, entries: []};
    else if (p.endsWith('/goals/tree')) data = current;
    else if (p.endsWith('/goals')) data = preview ? goals : {...goals, tree_preview: undefined};
    else if (p.endsWith('/messages')) data = {messages: []};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  return {page, posts};
}

test('The goal tree shows the top nodes and the level under them', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page, posts} = await open(browser, {width: 1440, height: 1000});
  await page.locator('.gtr-card').first().waitFor();
  assert.equal(await page.locator('#goals-dash').isVisible(), false, 'the dashboard gives way to the tree');
  assert.match(await page.locator('.gtr-top').innerText(), /目標の木/);
  assert.match(await page.locator('.gtr-facts').innerText(), /紐づかないスレッド 1件/);

  // Two levels: the pillar and its children; the grandchild waits behind a tap.
  const work = page.locator('.gtr-card[data-node="p:work"]');
  assert.match(await work.locator('.gtr-head').innerText(), /1️⃣ 仕事/);
  assert.match(await work.locator('.gtr-head').innerText(), /完了条件: 契約を継続する/);
  assert.equal(await work.locator('.gtr-line[data-node="f:Clients"]').count(), 1);
  assert.equal(await work.locator('.gtr-line[data-node="f:Products/Relay"]').count(), 1);
  assert.equal(await work.locator('.gtr-line[data-node="f:Clients/Site"]').count(), 0);
  assert.match(await work.locator('.gtr-line[data-node="f:Products/Relay"]').innerText(), /⚡ 1/);
  assert.match(await work.locator('.gtr-line[data-node="f:Products/Relay"]').innerText(), /完了条件が未定義/);
  await work.locator('.gtr-line[data-node="f:Clients"] .gtr-title').click();
  const site = work.locator('.gtr-line[data-node="f:Clients/Site"]');
  await site.waitFor();
  assert.match(await site.innerText(), /🏁 1\/3/);
  assert.match(await site.innerText(), /次: 見積もりを送る/);
  // Threads open on request.
  await site.locator('.gtr-threads').click();
  assert.deepEqual(await work.locator('.gtr-thread-title').allInnerTexts(), ['Quote for the site']);
  // A pillar's focus is its next line; the not-placed folders are folded.
  assert.match(await page.locator('.gtr-card[data-node="p:health"]').innerText(), /次: 毎朝体重を記録/);
  assert.match(await page.locator('.gtr-section').nth(0).innerText(), /存在しないフォルダを指すスレッド（3件）/);
  assert.match(await page.locator('.gtr-section').nth(1).innerText(), /どこにも入っていない（1）/);
  await page.screenshot({path: shot('goal-tree.png')});

  // ⋯ → under another pillar writes the key and offers undo.
  await site.locator('.gtr-menu').click();
  const options = await page.locator('.gtr-pop .ws-bind-option').allInnerTexts();
  assert.deepEqual(options, ['⬆ いちばん上に置く', '🧭 「1️⃣ 仕事」の下へ', '🧭 「2️⃣ 健康」の下へ', '✕ 目標の木から外す']);
  await page.locator('.gtr-pop .ws-bind-option', {hasText: '健康'}).click();
  await page.locator('.toast.undo').waitFor();
  assert.deepEqual(posts[0], {path: 'Clients/Site', value: 'health', revision: 'r-site'});
  await page.locator('.toast.undo .btn').click();
  await page.waitForFunction(() => document.querySelector('.toast')?.textContent.includes('元に戻しました'));
  assert.deepEqual(posts[1], {path: 'Clients/Site', value: null, revision: 'r-site+'});

  // Removing asks first and says how many go with it.
  page.once('dialog', (d) => { assert.match(d.message(), /配下のフォルダ 1件/); d.accept(); });
  await work.locator('.gtr-line[data-node="f:Clients"] .gtr-menu').click();
  await page.locator('.gtr-pop .ws-bind-option', {hasText: '外す'}).click();
  await page.waitForFunction(() => document.querySelector('.toast.undo'));
  assert.equal(posts[2].value, 'none');

  // A not-placed folder goes in with one tap.
  await page.locator('.gtr-section-head', {hasText: 'どこにも'}).click();
  await page.locator('.gtr-loose .gtr-put').click();
  await page.locator('.gtr-pop .ws-bind-option', {hasText: 'いちばん上'}).click();
  await page.waitForFunction(() => document.querySelectorAll('.toast.undo').length >= 1);
  assert.deepEqual(posts[3], {path: 'Music', value: 'top', revision: 'r-music'});

  // Threads bound to a folder that moved are rebound with one tap, and undone.
  await page.locator('.gtr-section-head', {hasText: '存在しない'}).click();
  await page.screenshot({path: shot('goal-tree-stale.png')});
  await page.locator('.gtr-stale .gtr-put').click();
  await page.waitForFunction(() => [...document.querySelectorAll('.toast.undo')].some((t) => t.textContent.includes('付け替えました')));
  assert.deepEqual(posts[4], {from: 'Old/Site', to: 'Clients/Site'});
  await page.locator('.toast.undo', {hasText: '付け替えました'}).locator('.btn').click();
  await page.waitForFunction(() => document.querySelector('.toast')?.textContent.includes('元に戻しました'));
  assert.deepEqual(posts[5], {restore: [{id: 't7', path: 'Old/Site'}]});
});

test('A conflict reloads instead of overwriting', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page} = await open(browser, {width: 1000, height: 800}, {conflict: true});
  await page.locator('.gtr-card').first().waitFor();
  await page.locator('.gtr-line[data-node="f:Products/Relay"] .gtr-menu').click();
  await page.locator('.gtr-pop .ws-bind-option', {hasText: 'いちばん上'}).click();
  await page.waitForFunction(() => document.querySelector('.toast')?.textContent.includes('別の場所で更新'));
  assert.equal(await page.locator('.toast.undo').count(), 0);
});

test('Without the preview the dashboard stays', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page} = await open(browser, {width: 1000, height: 800}, {preview: false});
  await page.locator('#goals-dash:not([hidden])').waitFor();
  assert.equal(await page.locator('#goals-tree').isVisible(), false);
  assert.equal(await page.locator('.gtr-card').count(), 0);
});

test('On a phone the cards stay readable', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page} = await open(browser, {width: 390, height: 844});
  await page.locator('.gtr-card').first().waitFor();
  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  assert.ok(width <= 390, `no sideways scroll (${width})`);
  await page.screenshot({path: shot('goal-tree-phone.png')});
});
