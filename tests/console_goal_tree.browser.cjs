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
    roots: ['p:work', 'p:health'], loose: ['f:Music'], unbound: ['t9'], stale: 3, out: 0, basis: 'human',
    focus_rate: {7: {days: 7, linked: 6, total: 8, unlinked: 2, percent: 75}, 30: {days: 30, linked: 9, total: 20, unlinked: 11, percent: 45}},
    stale_paths: [
      {path: 'Old/Site', count: 3, guess: 'Clients/Site', archive: null, threads: [{id: 't7', title: 'Old site thread', status: 'idle'}]},
      {path: 'Office/アンケート集計', count: 2, guess: null, archive: 'Office/_archive/アンケート集計',
        threads: [{id: 't5', title: 'アンケート集計の自動化', status: 'waiting'}, {id: 't6', title: '報告書のドラフト', status: 'idle'}]},
    ],
    pillars: [{id: 'work', title: '仕事', number: '1️⃣', depth: 0, state: 'active'},
      {id: 'health', title: '健康', number: '2️⃣', depth: 0, state: 'active'}],
    nodes: {
      'p:work': node('p:work', {kind: 'pillar', pillar: 'work', title: '仕事', number: '1️⃣', state: 'active',
        done_when: '契約を継続する', parent: null, why: 'heading', children: ['f:Clients', 'f:Products/Relay', 'f:Products/Docs', 'f:Products/Old'],
        statuses: {active: 1, waiting: 1, maintenance: 1, completed: 1},
        counts: counts({running: 1, yours: 1, open: 3}),
        metrics: [{name: '継続契約', current: '2', target: '5社', previous: '1', delta: 1, text: '継続契約 2 / 5社'}],
        progress: {level: 'good', touched_7: 4, touched_30: 9, ai_only_7: 2},
        rollup: {done: 7, total: 12, projects: 2, next: {name: 'Launch', date: '2027-01-15', project: 'Site'}}}),
      'p:health': node('p:health', {kind: 'pillar', pillar: 'health', title: '健康', number: '2️⃣', state: 'active',
        parent: null, why: 'heading', focus: '毎朝体重を記録', metrics: [],
        progress: {level: 'none', touched_7: 0, touched_30: 0, ai_only_7: 0}, rollup: null}),
      'f:Clients': node('f:Clients', {kind: 'context', path: 'Clients', title: 'Clients', parent: 'p:work', why: 'frontmatter',
        setting: 'work', default: null, file: '02_Contexts/Clients/AGENTS.md', revision: 'r-clients', follow: 1,
        children: ['f:Clients/Site'], counts: counts({yours: 1, open: 2}), items: ['t2'], statuses: {waiting: 1}}),
      'f:Clients/Site': node('f:Clients/Site', {kind: 'project', path: 'Clients/Site', title: 'Site', parent: 'f:Clients',
        file: '02_Contexts/Clients/Site/status.md', revision: 'r-site', setting: null, default: 'f:Clients',
        milestones: {done: 1, total: 3, next: {name: 'Launch', date: null}}, next: '見積もりを送る', done_when: '公開',
        status: 'waiting', status_raw: 'waiting', status_note: null,
        counts: counts({yours: 1, open: 1}), items: ['t1']}),
      'f:Products/Relay': node('f:Products/Relay', {kind: 'project', path: 'Products/Relay', title: 'Relay', parent: 'p:work',
        why: 'note', setting: null, default: 'p:work', file: '02_Contexts/Products/Relay/status.md', revision: 'r-relay',
        done_when: null, counts: counts({running: 1, open: 1}), items: ['t3'], status: 'active', status_raw: 'wip', status_note: 'unknown'}),
      'f:Products/Docs': node('f:Products/Docs', {kind: 'project', path: 'Products/Docs', title: 'Docs', parent: 'p:work',
        why: 'note', setting: null, default: 'p:work', file: '02_Contexts/Products/Docs/status.md', revision: 'r-docs',
        done_when: '公開済み', status: 'maintenance', status_raw: 'maintenance', status_note: null}),
      'f:Products/Old': node('f:Products/Old', {kind: 'project', path: 'Products/Old', title: 'Old', parent: 'p:work',
        why: 'note', setting: null, default: 'p:work', file: '02_Contexts/Products/Old/status.md', revision: 'r-old',
        done_when: '引き渡し', status: 'completed', status_raw: 'done', status_note: 'legacy'}),
      'f:Music': node('f:Music', {kind: 'context', path: 'Music', title: 'Music', parent: null, where: 'loose', setting: null,
        default: null, file: '02_Contexts/Music/AGENTS.md', revision: 'r-music'}),
    },
  };
}
const items = [
  {id: 't5', thread_id: '5', title: 'アンケート集計の自動化', status: 'waiting', bucket: 'me', running: false, priority: 2, tags: [],
    last_activity_at: '2026-11-09T00:00:00Z'},
  {id: 't6', thread_id: '6', title: '報告書のドラフト', status: 'idle', bucket: 'idle', running: false, priority: 2, tags: [],
    last_activity_at: '2026-11-08T00:00:00Z'},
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
    if (p.endsWith('/goals/tree/check')) {
      if (route.request().method() === 'POST') {
        const body = JSON.parse(route.request().postData());
        posts.push(body);
        const scope = body.node || '';
        current = {...current, sig: `${current.sig}+`, checks: {...(current.checks || {}), [scope]: {id: 't8', title: body.title}}};
        return route.fulfill({status: 201, contentType: 'application/json', body: JSON.stringify({item: {id: 't8', title: body.title}})});
      }
      const node = new URL(route.request().url()).searchParams.get('node');
      return route.fulfill({contentType: 'application/json', body: JSON.stringify({available: true, node, total: 2,
        running: (current.checks || {})[node || ''] || null, counts: {}, truncated: false, findings: [
          {kind: 'task_open_thread_done', node: 'f:Clients/Site', path: 'Clients/Site', task: '見積もりを送る', line: 3,
            thread_count: 1, threads: [{id: 't2', title: 'Client call notes', status: 'done'}]},
          {kind: 'stale_binding', path: 'Old/Site', count: 3, guess: 'Clients/Site'},
        ]})});
    }
    if (p.endsWith('/goals/tree/refresh')) {
      const body = JSON.parse(route.request().postData());
      posts.push({refresh: body});
      const scope = body.node || '';
      current = {...current, sig: `${current.sig}+`, refreshes: {...(current.refreshes || {}), [scope]: {id: 't9', title: body.title}}};
      return route.fulfill({status: 201, contentType: 'application/json', body: JSON.stringify({item: {id: 't9', title: body.title}})});
    }
    if (/\/items\/[^/]+\/(done|reopen)$/.test(p)) {
      posts.push({action: p.split('/').slice(-2).join('/')});
      if (p.endsWith('/done')) {
        const id = p.split('/').slice(-2)[0];
        current = {...current, sig: `${current.sig}+`, stale_paths: current.stale_paths.filter((s) => !s.archive)};
        return route.fulfill({contentType: 'application/json', body: JSON.stringify({item: {id}, workspace: null})});
      }
      return route.fulfill({contentType: 'application/json', body: '{}'});
    }
    if (p.endsWith('/console/api/uploads')) {
      posts.push({upload: route.request().headers()['content-type']});
      return route.fulfill({status: 201, contentType: 'application/json', body: JSON.stringify({url: '/console/api/files/1/abc/shot.png'})});
    }
    if (p.endsWith('/workspace/note/ask')) {
      posts.push({ask: JSON.parse(route.request().postData())});
      return route.fulfill({status: 201, contentType: 'application/json', body: JSON.stringify({item: {id: 't42'}})});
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
  assert.match(await page.locator('.gtr-section').nth(0).innerText(), /終わったプロジェクトに残っているスレッド（2件）/);
  assert.match(await page.locator('.gtr-section').nth(1).innerText(), /存在しないフォルダを指すスレッド（3件）/);
  assert.match(await page.locator('.gtr-section').nth(2).innerText(), /どこにも入っていない（1）/);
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
  // A moved folder lists its threads (each can be opened) and offers rebinding, not finishing.
  const movedRow = page.locator('.gtr-stale[data-path="Old/Site"]');
  assert.equal(await movedRow.locator('.gtr-thread-go').getAttribute('href'), '#focus/t7');
  assert.equal(await movedRow.locator('.gtr-finish-all').count(), 0);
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

test('The consistency check lists mismatches and starts one AI check per scope', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page, posts} = await open(browser, {width: 1440, height: 1000});
  await page.locator('.gtr-card').first().waitFor();
  // The rules' list needs no AI: it opens under the heading.
  await page.locator('.gtr-top .gtr-list').click();
  const panel = page.locator('.gtr-check-panel');
  await panel.waitFor();
  assert.match(await panel.innerText(), /目標の木全体: 食い違い 2件/);
  assert.match(await panel.innerText(), /☐「見積もりを送る」が未チェックのまま（スレッドは完了）/);
  assert.match(await panel.innerText(), /存在しないフォルダを指すスレッド 3件（いまは Clients\/Site？）/);
  await page.screenshot({path: shot('goal-tree-check-list.png')});
  await panel.locator('.btn', {hasText: '閉じる'}).click();
  assert.equal(await panel.count(), 0);

  // 🔍 on one node asks first, then starts a check of that subtree only.
  page.once('dialog', (d) => { assert.match(d.message(), /「1️⃣ 仕事」の整合チェック.*2件/); d.accept(); });
  await page.locator('.gtr-line[data-node="p:work"] .gtr-check').click();
  await page.waitForFunction(() => document.querySelector('.toast')?.textContent.includes('整合チェックを始めました'));
  assert.deepEqual(posts[0], {node: 'p:work', title: '🔍 整合チェック: 1️⃣ 仕事'});
  // While it runs, the node's button opens it instead of starting another.
  const running = page.locator('.gtr-line[data-node="p:work"] .gtr-check.run');
  await running.waitFor();
  assert.equal(await running.innerText(), '🔍⚡');
  await running.click();
  assert.equal(posts.length, 1);
  // The whole tree is its own scope.
  page.once('dialog', (d) => d.accept());
  await page.locator('.gtr-top .gtr-check').click();
  await page.locator('.gtr-top .gtr-check.run').waitFor();
  assert.deepEqual(posts[1], {node: null, title: '🔍 整合チェック: 目標の木全体'});
  // Declining the question starts nothing.
  page.once('dialog', (d) => d.dismiss());
  await page.locator('.gtr-line[data-node="p:health"] .gtr-check').click();
  await page.waitForTimeout(300);
  assert.equal(posts.length, 2);
});


test('🔄 brings one scope up to date with one AI thread, and fits a phone', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page, posts} = await open(browser, {width: 1440, height: 1000});
  await page.locator('.gtr-card').first().waitFor();
  // Declining the question starts nothing.
  page.once('dialog', (d) => d.dismiss());
  await page.locator('.gtr-line[data-node="p:work"] .gtr-refresh').click();
  await page.waitForTimeout(300);
  assert.equal(posts.length, 0);
  page.once('dialog', (d) => { assert.match(d.message(), /「1️⃣ 仕事」を最新の状態にアップデート/); d.accept(); });
  await page.locator('.gtr-line[data-node="p:work"] .gtr-refresh').click();
  await page.waitForFunction(() => document.querySelector('.toast')?.textContent.includes('アップデートを始めました'));
  assert.deepEqual(posts[0], {refresh: {node: 'p:work', title: '🔄 最新にする: 1️⃣ 仕事'}});
  // While it runs the button opens it; the check of the same node is untouched.
  const running = page.locator('.gtr-line[data-node="p:work"] .gtr-refresh.run');
  await running.waitFor();
  assert.equal(await running.innerText(), '🔄⚡');
  assert.equal(await page.locator('.gtr-line[data-node="p:work"] .gtr-check.run').count(), 0);
  await running.click();
  assert.equal(posts.length, 1);
  // The whole tree from the heading.
  page.once('dialog', (d) => d.accept());
  await page.locator('.gtr-top .gtr-refresh').click();
  await page.locator('.gtr-top .gtr-refresh.run').waitFor();
  assert.deepEqual(posts[1], {refresh: {node: null, title: '🔄 最新にする: 目標の木全体'}});

  const phone = await open(browser, {width: 390, height: 844});
  await phone.page.locator('.gtr-card').first().waitFor();
  const button = phone.page.locator('.gtr-line[data-node="p:work"] .gtr-refresh');
  assert.ok(await button.isVisible(), '🔄 is reachable on a phone');
  const box = await button.boundingBox();
  assert.ok(box.x + box.width <= 390, `🔄 inside the screen (${box.x + box.width})`);
  const width = await phone.page.evaluate(() => document.documentElement.scrollWidth);
  assert.ok(width <= 390, `no sideways scroll (${width})`);
  await phone.page.screenshot({path: shot('goal-tree-refresh-phone.png')});
});

test('An archived project offers finishing its threads, with undo', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page, posts} = await open(browser, {width: 1440, height: 1000});
  await page.locator('.gtr-card').first().waitFor();
  await page.locator('.gtr-section-head', {hasText: '終わったプロジェクト'}).click();
  const row = page.locator('.gtr-stale.gtr-archived');
  await row.waitFor();
  assert.match(await row.innerText(), /Office\/_archive\/アンケート集計 にアーカイブ済み/);
  // Nothing to rebind: the folder was put away on purpose.
  assert.equal(await row.locator('.gtr-put').count(), 0);
  assert.equal(await row.getByText('別のフォルダを選ぶ').count(), 0);
  // Each thread can be opened, or finished alone.
  assert.deepEqual(await row.locator('.gtr-thread-go').evaluateAll((a) => a.map((x) => x.getAttribute('href'))),
    ['#focus/t5', '#focus/t6']);
  assert.equal(await row.locator('.gtr-finish-one').count(), 2);
  await page.screenshot({path: shot('goal-tree-archived.png')});
  await row.locator('.gtr-finish-all').click();
  await page.waitForFunction(() => [...document.querySelectorAll('.toast.undo')].some((t) => t.textContent.includes('2件を完了にしました')));
  assert.deepEqual(posts.filter((x) => x.action).map((x) => x.action), ['t5/done', 't6/done']);
  await page.locator('.gtr-section-archived').waitFor({state: 'detached'});
  await page.locator('.toast.undo', {hasText: '完了にしました'}).locator('.btn').click();
  await page.waitForFunction(() => [...document.querySelectorAll('.toast')].some((t) => t.textContent.includes('元に戻しました')));
  assert.deepEqual(posts.filter((x) => x.action).map((x) => x.action).slice(2).sort(), ['t5/reopen', 't6/reopen']);
});

test('Ask AI from the top and from one node', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page, posts} = await open(browser, {width: 1440, height: 1000});
  await page.locator('.gtr-card').first().waitFor();
  // The top button asks about the goals note.
  await page.locator('.gtr-ask-goals').click();
  const panel = page.locator('.gtr-ask-panel');
  await panel.waitFor();
  assert.match(await panel.innerText(), /AIに頼む: 目標ノート/);
  await panel.locator('.gtr-ask-send').click();
  await page.waitForFunction(() => document.querySelector('.toast')?.textContent.includes('頼む内容を書いて'));
  assert.equal(posts.filter((x) => x.ask).length, 0, 'an empty request is not sent');
  await panel.locator('textarea').fill('採用の目標を足して');
  await panel.locator('textarea').press('Control+Enter');
  await page.waitForFunction(() => [...document.querySelectorAll('.toast')].some((t) => t.textContent.includes('AIに頼みました')));
  assert.deepEqual(posts.find((x) => x.ask).ask,
    {path: '02_Contexts/目標.md', revision: 'n1', text: '採用の目標を足して', goal_tree: true});
  assert.equal(await page.locator('.toast a', {hasText: 'スレッドを開く'}).getAttribute('href'), '#focus/t42');
  assert.equal(await panel.count(), 0);

  // A project's 🤖 asks about its status.md, so the thread is pinned to that folder.
  const relay = page.locator('.gtr-line[data-node="f:Products/Relay"]');
  await relay.locator('.gtr-ask').click();
  assert.match(await page.locator('.gtr-ask-panel').innerText(), /AIに頼む: Relay/);
  await page.locator('.gtr-ask-panel textarea').fill('次の一手は？');
  await page.screenshot({path: shot('goal-tree-ask.png')});
  await page.locator('.gtr-ask-panel .gtr-ask-send').click();
  await page.waitForFunction(() => document.querySelectorAll('.gtr-ask-panel').length === 0);
  assert.deepEqual(posts.filter((x) => x.ask)[1].ask,
    {path: '02_Contexts/Products/Relay/status.md', revision: 'r-relay', text: '次の一手は？', goal_tree: true});

  // A pillar's 🤖 asks about the goals note, naming the pillar.
  await page.locator('.gtr-line[data-node="p:health"] .gtr-ask').click();
  await page.locator('.gtr-ask-panel textarea').fill('見直したい');
  await page.locator('.gtr-ask-panel .gtr-ask-send').click();
  await page.waitForFunction(() => document.querySelectorAll('.gtr-ask-panel').length === 0);
  assert.deepEqual(posts.filter((x) => x.ask)[2].ask,
    {path: '02_Contexts/目標.md', revision: 'n1', text: '見直したい', goal_tree: true, pillar: 'health'});
});

test('A screenshot pasted into the ask box goes with the request', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page, posts} = await open(browser, {width: 1440, height: 1000});
  await page.locator('.gtr-card').first().waitFor();
  await page.locator('.gtr-ask-goals').click();
  const panel = page.locator('.gtr-ask-panel');
  await panel.waitFor();
  assert.equal(await panel.locator('.btn.attach').count(), 1, 'the 📎 button is there');
  // Paste an image the way a browser does: a ClipboardEvent carrying a file.
  await panel.locator('textarea').evaluate((area) => {
    const png = Uint8Array.from(atob('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='), (c) => c.charCodeAt(0));
    const data = new DataTransfer();
    data.items.add(new File([png], 'image.png', {type: 'image/png'}));
    area.dispatchEvent(new ClipboardEvent('paste', {clipboardData: data, bubbles: true, cancelable: true}));
  });
  await panel.locator('.paste-item:not(.busy) img').waitFor();
  await page.screenshot({path: shot('goal-tree-ask-image.png')});
  // An image alone is a request.
  await panel.locator('.gtr-ask-send').click();
  await page.waitForFunction(() => document.querySelectorAll('.gtr-ask-panel').length === 0);
  assert.deepEqual(posts.find((x) => x.upload), {upload: 'image/png'});
  assert.deepEqual(posts.find((x) => x.ask).ask,
    {path: '02_Contexts/目標.md', revision: 'n1', text: '', goal_tree: true, files: ['/console/api/files/1/abc/shot.png']});
  // The next panel starts empty.
  await page.locator('.gtr-ask-goals').click();
  await panel.waitFor();
  assert.equal(await panel.locator('.paste-item').count(), 0);
});

test('On a phone the archived threads and the ask box fit', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page} = await open(browser, {width: 390, height: 844});
  await page.locator('.gtr-card').first().waitFor();
  await page.locator('.gtr-section-head', {hasText: '終わったプロジェクト'}).click();
  await page.locator('.gtr-section-head', {hasText: '存在しない'}).click();
  await page.locator('.gtr-ask-goals').click();
  await page.locator('.gtr-ask-panel textarea').fill('次の一手は？');
  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  assert.ok(width <= 390, `no sideways scroll (${width})`);
  await page.screenshot({path: shot('goal-tree-phone-archived.png'), fullPage: true});
});

test('Each goal shows how far it has come: engagement, metric, milestones, focus rate', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  for (const viewport of [{width: 1440, height: 1000}, {width: 390, height: 844}]) {
    const {page} = await open(browser, viewport);
    await page.locator('.gtr-card').first().waitFor();
    const rates = page.locator('.gtr-rates .gd-rate');
    assert.equal(await rates.count(), 2, 'the focus rate of the last 7 and 30 days');
    assert.match(await rates.nth(0).innerText(), /直近7日[\s\S]*75%[\s\S]*6 \/ 8/);
    assert.match(await rates.nth(1).innerText(), /45%/);
    const work = page.locator('.gtr-card[data-node="p:work"] .gtr-head');
    assert.match(await work.locator('.gtr-level').innerText(), /ちゃんとやっている/);
    assert.match(await work.locator('.gtr-ms.roll').innerText(), /🏁 7\/12 58%/);
    assert.match(await work.locator('.gtr-ms.roll').getAttribute('title'), /プロジェクト 2件[\s\S]*Launch（2027-01-15） — Site/);
    const facts = await work.locator('.gtr-facts-line').innerText();
    assert.match(facts, /継続契約\s*2\s*\/ 5社\s*▲1/);
    assert.match(facts, /あなた 4件\/7日 · 9件\/30日/);
    assert.match(facts, /次のマイルストーン: Launch（2027-01-15） — Site/);
    const health = page.locator('.gtr-card[data-node="p:health"] .gtr-head');
    assert.match(await health.locator('.gtr-level').innerText(), /全然取り組めていない/);
    assert.match(await health.locator('.gtr-facts-line').innerText(), /指標未設定/);
    assert.equal(await health.locator('.gtr-ms').count(), 0, 'no milestones below: no bar');
    // A folder gets no engagement chip: that is a goal's number.
    assert.equal(await page.locator('.gtr-line[data-node="f:Clients"] .gtr-level').count(), 0);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    assert.equal(overflow, false, `no sideways scroll at ${viewport.width}px`);
    await page.screenshot({path: shot(`goal-tree-metrics-${viewport.width}.png`), fullPage: false});
    await page.close();
  }
});

test('Projects show their state, goals count them, and quiet states fold away', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  for (const [viewport, name] of [[{width: 1280, height: 900}, 'goal-tree-states.png'], [{width: 390, height: 844}, 'goal-tree-states-phone.png']]) {
    const {page} = await open(browser, viewport);
    await page.evaluate(() => localStorage.clear());
    await page.reload();
    const work = page.locator('.gtr-card[data-node="p:work"]');
    await work.waitFor();
    // The goal's tally, in the vocabulary's order.
    assert.deepEqual(await work.locator('.gtr-head .gtr-sts-i').allInnerTexts(), ['🔥1', '⏳1', '🛠️1', '✅1']);
    // A badge per project; an unknown value is read as active and says so.
    const relay = work.locator('.gtr-line[data-node="f:Products/Relay"] .gtr-st');
    assert.equal(await relay.innerText(), '🔥 進行中 ⚠');
    assert.match(await relay.getAttribute('title'), /wip/);
    // By default maintenance and completed fold into one line under the goal.
    assert.equal(await work.locator('.gtr-line[data-node="f:Products/Docs"]').count(), 0);
    assert.equal(await work.locator('.gtr-line[data-node="f:Products/Old"]').count(), 0);
    await page.screenshot({path: shot(name.replace('.png', '-default.png')), fullPage: true});
    const more = work.locator('.gtr-more');
    assert.equal(await more.innerText(), '＋ 🛠️1 ✅1 を表示');
    await more.click();
    const docs = work.locator('.gtr-line[data-node="f:Products/Docs"]');
    await docs.waitFor();
    // Opened, a hidden project reads like any other: dimming it looked like a status of its own.
    assert.equal(await docs.evaluate((el) => getComputedStyle(el).opacity), '1');
    assert.equal(await docs.locator('.gtr-st').innerText(), '🛠️ 保守');
    assert.match(await work.locator('.gtr-line[data-node="f:Products/Old"] .gtr-st').getAttribute('title'), /status: done/);
    await more.click();
    assert.equal(await work.locator('.gtr-line[data-node="f:Products/Docs"]').count(), 0);
    // The filter on top turns a state on for the whole tree, and is remembered.
    const chip = page.locator('.gtr-fchip[data-state="maintenance"]');
    assert.equal(await chip.getAttribute('aria-pressed'), 'false');
    await chip.click();
    await docs.waitFor();
    assert.equal(await page.evaluate(() => localStorage.getItem('goalTreeStates')),
      JSON.stringify(['planning', 'active', 'waiting', 'maintenance']));
    // A filtered-out state still shows when something runs there.
    await page.locator('.gtr-fchip[data-state="active"]').click();
    await work.locator('.gtr-line[data-node="f:Products/Relay"]').waitFor();
    await page.locator('.gtr-fchip[data-state="active"]').click();
    assert.equal(await more.innerText(), '＋ ✅1 を表示');
    await more.click();
    await work.locator('.gtr-line[data-node="f:Products/Old"]').waitFor();
    if (viewport.width < 500) {
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      assert.ok(overflow <= 1, `no sideways scroll on a phone (${overflow}px)`);
    }
    await page.screenshot({path: shot(name), fullPage: true});
    // The screen names what the filter hides, and one tap shows every state.
    const hidden = page.locator('.gtr-hidden');
    assert.match(await hidden.innerText(), /✅ 完了 を隠しています/);
    await page.locator('.gtr-fchip[data-state="active"]').click();
    assert.match(await hidden.innerText(), /🔥 進行中・✅ 完了 を隠しています/);
    await page.screenshot({path: shot(name.replace('.png', '-hidden.png')), fullPage: true});
    await hidden.getByRole('button', {name: '全部表示'}).click();
    assert.equal(await hidden.count(), 0, 'nothing hidden: no notice');
    assert.equal(await work.locator('.gtr-more').count(), 0);
    assert.equal(await page.locator('.gtr-fchip[aria-pressed="false"]').count(), 0);
    await page.reload();
    await work.waitFor();
    assert.equal(await hidden.count(), 0, 'remembered after a reload');
    await page.close();
  }
});
