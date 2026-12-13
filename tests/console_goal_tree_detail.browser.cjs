// The goal tree's state icons (goaltreedetail.js): every icon is a button that opens what it
// counts or a conversation that fixes it; GTD findings show on the line and in 📋.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_goal_tree_detail.browser.cjs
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
    roots: ['p:work', 'p:health'], loose: [], unbound: [], stale: 0, out: 0, basis: 'human', focus_rate: {},
    stale_paths: [],
    pillars: [{id: 'work', title: '仕事', number: '1️⃣', depth: 0, state: 'active'},
      {id: 'health', title: '健康', number: '2️⃣', depth: 0, state: 'active'}],
    nodes: {
      'p:work': node('p:work', {kind: 'pillar', pillar: 'work', title: '仕事', number: '1️⃣', state: 'active',
        done_when: '契約を継続する', parent: null, why: 'heading', children: ['f:Clients', 'f:Products/Relay'],
        counts: counts({running: 1, yours: 2, open: 4, done: 1}),
        metrics: [{name: '継続契約', current: '2', target: '5社', previous: '1', delta: 1, text: '継続契約 2 / 5社'}],
        progress: {level: 'good', touched_7: 4, touched_30: 9, ai_only_7: 2},
        rollup: {done: 1, total: 3, projects: 1, next: {name: 'Launch', date: null, project: 'Site'}},
        gtd: [{kind: 'review_outcome', node: 'p:work'}]}),
      'p:health': node('p:health', {kind: 'pillar', pillar: 'health', title: '健康', number: '2️⃣', state: 'active',
        parent: null, why: 'heading', metrics: [], progress: {level: 'none', touched_7: 0, touched_30: 0, ai_only_7: 0}, rollup: null}),
      'f:Clients': node('f:Clients', {kind: 'context', path: 'Clients', title: 'Clients', parent: 'p:work', why: 'frontmatter',
        setting: 'work', default: null, file: '02_Contexts/Clients/AGENTS.md', revision: 'r-clients', follow: 1,
        children: ['f:Clients/Site'], counts: counts({yours: 2, open: 3, done: 1}), items: ['t2', 't4']}),
      'f:Clients/Site': node('f:Clients/Site', {kind: 'project', path: 'Clients/Site', title: 'Site', parent: 'f:Clients',
        file: '02_Contexts/Clients/Site/status.md', revision: 'r-site', setting: null, default: 'f:Clients',
        milestones: {done: 1, total: 3, next: {name: 'Launch', date: '2027-01-15'}}, next: '見積もりを送る', done_when: '公開',
        counts: counts({yours: 1, open: 1}), items: ['t1'], gtd: [{kind: 'stalled', node: 'f:Clients/Site', days: 21}]}),
      'f:Products/Relay': node('f:Products/Relay', {kind: 'project', path: 'Products/Relay', title: 'Relay', parent: 'p:work',
        why: 'note', setting: null, default: 'p:work', file: '02_Contexts/Products/Relay/status.md', revision: 'r-relay',
        done_when: null, next: null, milestones: null, counts: counts({running: 1, open: 1}), items: ['t3'],
        gtd: [{kind: 'missing_next', node: 'f:Products/Relay'}, {kind: 'missing_outcome', node: 'f:Products/Relay'}]}),
    },
  };
}
const item = (id, title, status, bucket, extra = {}) => ({id, thread_id: id.slice(1), title, status, bucket,
  running: status === 'running', priority: 2, tags: [], last_activity_at: '2026-12-09T00:00:00Z', ...extra});
const items = [
  item('t1', 'Quote for the site', 'waiting', 'me', {last_activity_at: '2026-12-11T00:00:00Z'}),
  item('t2', 'Client call notes', 'idle', 'idle'),
  item('t4', 'Contract review', 'review', 'me', {last_activity_at: '2026-12-10T00:00:00Z'}),
  item('t3', 'Build the tree', 'running', 'ai'),
];
const goals = {available: true, tree_preview: true, note: {path: '02_Contexts/目標.md', revision: 'n1', modified: 0}, limit: 9,
  active: 2, goals: [], outside: [], unlinked: [], doing: {}, basis: 'human', activity: {days: 7, started: 0, unplaced: 0,
    previous_started: 0, previous_unplaced: 0, warn: false, warn_percent: 30}, focus_rate: {}};
const findings = [
  {kind: 'missing_next', node: 'f:Products/Relay', path: 'Products/Relay'},
  {kind: 'stalled', node: 'f:Clients/Site', path: 'Clients/Site', evidence: {idle_days: 21}},
  {kind: 'review_outcome', node: 'p:work'},
  {kind: 'missing_outcome', node: 'f:Products/Relay', path: 'Products/Relay'},
];

async function open(browser, viewport, locale = 'ja-JP') {
  const page = await browser.newPage({viewport, locale});
  const posts = [];
  const checks = [];
  await page.route('http://console.test/**', async (route) => {
    const url = new URL(route.request().url());
    const p = url.pathname;
    if (p === '/' || p.startsWith('/static/')) {
      const file = p === '/' ? 'index.html' : path.basename(p);
      return route.fulfill({body: fs.readFileSync(path.join(root, file)), contentType:
        file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html'});
    }
    if (p.endsWith('/goals/tree/check')) {
      const scope = url.searchParams.get('node');
      checks.push(scope);
      return route.fulfill({contentType: 'application/json', body: JSON.stringify({available: true, node: scope,
        total: findings.length, running: null, counts: {missing_next: 1, stalled: 1}, truncated: false, findings})});
    }
    if (p.endsWith('/workspace/note/ask')) {
      posts.push(JSON.parse(route.request().postData()));
      return route.fulfill({status: 201, contentType: 'application/json', body: JSON.stringify({item: {id: 't42'}})});
    }
    let data = {};
    if (p.endsWith('/board')) data = {items, slots: {}, places: []};
    else if (p.endsWith('/workspace')) data = {available: true, entries: []};
    else if (p.endsWith('/goals/tree')) data = tree();
    else if (p.endsWith('/goals')) data = goals;
    else if (p.endsWith('/messages')) data = {messages: []};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  await page.locator('.gtr-card').first().waitFor();
  return {page, posts, checks};
}

const launch = () => chromium.launch({headless: true, args: ['--no-sandbox']});
const panelOf = (page, id) => page.locator(`.gtd-panel[data-node="${id}"]`);

test('⚡ and 🙋 list the threads behind the number, descendants included', {timeout: 60000}, async (t) => {
  const browser = await launch();
  t.after(() => browser.close());
  const {page} = await open(browser, {width: 1440, height: 1000});
  const work = page.locator('.gtr-line.gtr-head[data-node="p:work"]');
  // 🙋 2 on the goal: both threads sit deeper (Clients, Clients/Site), not on the goal itself.
  await work.locator('.gtr-chip.you').click();
  const panel = panelOf(page, 'p:work');
  await panel.waitFor();
  const yours = await panel.locator('.gtd-thread-go').evaluateAll((b) => b.map((x) => x.dataset.id));
  assert.deepEqual(yours, ['t1', 't4'], 'newest first, as many as the chip says');
  assert.match(await panel.locator('.gtd-thread').first().innerText(), /Site の中[\s\S]*回答する →/);
  assert.match(await panel.locator('.gtd-tab.on').innerText(), /あなた待ち 2/);
  // The other tabs re-filter the same subtree.
  await panel.locator('.gtd-tab[data-filter="running"]').click();
  assert.deepEqual(await panelOf(page, 'p:work').locator('.gtd-thread-go').evaluateAll((b) => b.map((x) => x.dataset.id)), ['t3']);
  await panelOf(page, 'p:work').locator('.gtd-tab[data-filter="open"]').click();
  assert.equal(await panelOf(page, 'p:work').locator('.gtd-thread-go').count(), 4);
  // The activity line: the person's touches and the last move.
  assert.match(await panelOf(page, 'p:work').innerText(), /7日で4件 · 30日で9件/);
  await page.screenshot({path: shot('goal-tree-detail-activity.png')});
  // A thread is one tap away.
  await panelOf(page, 'p:work').locator('.gtd-thread-go[data-id="t1"]').click();
  await page.waitForFunction(() => state.open === 't1');
});

test('🏁 opens milestones per project: unset is said, 100% is not the goal done', {timeout: 60000}, async (t) => {
  const browser = await launch();
  t.after(() => browser.close());
  const {page} = await open(browser, {width: 1440, height: 1000});
  await page.locator('.gtr-line.gtr-head[data-node="p:work"] > .gtr-main .gtr-ms').click();
  const panel = panelOf(page, 'p:work');
  await panel.waitFor();
  assert.equal(await panel.getAttribute('data-sec'), 'milestones');
  assert.equal(await panel.locator('.gtd-sec').first().getAttribute('data-sec'), 'milestones', 'the section tapped comes first');
  const rows = await panel.locator('.gtd-ms-row').allInnerTexts();
  assert.equal(rows.length, 2);
  assert.match(rows[0], /Site[\s\S]*1\/3 33%[\s\S]*次: Launch（2027-01-15）/);
  assert.match(rows[1], /Relay[\s\S]*マイルストーン未設定/);
  assert.match(await panel.innerText(), /合計 1\/3（33%）/);
  assert.match(await panel.innerText(), /100%でも目標の達成ではありません/);
  // The rest is there too: metric, done-when, next, warnings.
  assert.match(await panel.locator('.gtd-metric').innerText(), /継続契約/);
  assert.match(await panel.locator('.gtd-outcome').innerText(), /契約を継続する/);
  // Tapping the same icon again closes it.
  await page.locator('.gtr-line.gtr-head[data-node="p:work"] > .gtr-main .gtr-ms').click();
  assert.equal(await panel.count(), 0);
});

test('🎯 done-when not written starts a conversation that asks first', {timeout: 60000}, async (t) => {
  const browser = await launch();
  t.after(() => browser.close());
  const {page, posts} = await open(browser, {width: 1440, height: 1000});
  await page.locator('.gtr-line[data-node="f:Products/Relay"] .gtr-no-done').click();
  const ask = page.locator('.gtr-ask-panel');
  await ask.waitFor();
  const text = await ask.locator('textarea').inputValue();
  assert.match(text, /「Relay」の完了条件がまだ決まっていません/);
  assert.match(text, /決まるまでノートは変えないでください/);
  await ask.locator('.gtr-ask-send').click();
  await page.waitForFunction(() => [...document.querySelectorAll('.toast')].some((x) => x.textContent.includes('AIに頼みました')));
  assert.deepEqual({...posts[0], text: undefined},
    {path: '02_Contexts/Products/Relay/status.md', revision: 'r-relay', text: undefined, goal_tree: true});
});

test('GTD findings: chips on the line, warnings with what to do, and in 📋', {timeout: 60000}, async (t) => {
  const browser = await launch();
  t.after(() => browser.close());
  const {page, posts, checks} = await open(browser, {width: 1440, height: 1000});
  await page.locator('.gtr-summary').waitFor();
  assert.match(await page.locator('.gtr-summary').innerText(), /次の一手なし 1/);
  assert.equal(checks.filter(n => n === null).length, 1);
  const relay = page.locator('.gtr-line[data-node="f:Products/Relay"]');
  assert.deepEqual(await relay.locator('.gtd-chip').allInnerTexts(), ['➡️ 次の一手なし', '🎯 完了条件なし']);
  assert.match(await page.locator('.gtr-line.gtr-head[data-node="p:work"] .gtd-chip').innerText(), /要見直し/);
  await relay.locator('.gtd-chip.missing_next').click();
  const panel = panelOf(page, 'f:Products/Relay');
  await panel.waitFor();
  assert.equal(await panel.locator('.gtd-sec').first().getAttribute('data-sec'), 'warnings');
  assert.ok(checks.includes('f:Products/Relay'), 'the branch is checked by the rules');
  await page.waitForFunction(() => document.querySelectorAll('.gtd-panel .gtd-warn').length >= 3);
  const warns = await panel.locator('.gtd-warn').allInnerTexts();
  assert.match(warns.join('\n'), /次の一手が書かれていない/);
  assert.match(warns.join('\n'), /21日間動きがない/);
  // Next step unset: said, and decided with an AI.
  assert.match(await panel.locator('.gtd-next').innerText(), /未設定/);
  await panel.locator('.gtd-warn[data-kind="missing_next"] .gtd-ask').click();
  assert.match(await page.locator('.gtr-ask-panel textarea').inputValue(), /次の一手が書かれていません/);
  await page.screenshot({path: shot('goal-tree-detail-warnings.png')});
  await page.locator('.gtr-ask-panel .btn', {hasText: 'やめる'}).click();

  // 📋 lists GTD kinds with the same actions.
  await page.locator('.gtr-top .gtr-list').click();
  const list = page.locator('.gtr-check-panel');
  await list.waitFor();
  assert.match(await list.innerText(), /マイルストーンはすべて完了。目標そのものは達成？/);
  await list.locator('.gtr-finding[data-kind="review_outcome"] .gtd-ask').click();
  const ask = page.locator('.gtr-ask-panel');
  assert.match(await ask.locator('textarea').inputValue(), /「1️⃣ 仕事」のマイルストーンはすべて完了しています/);
  await ask.locator('.gtr-ask-send').click();
  await page.waitForFunction(() => document.querySelectorAll('.gtr-ask-panel').length === 0);
  assert.equal(posts[0].pillar, 'work');
});

test('Keyboard: Enter opens, Escape closes and gives focus back', {timeout: 60000}, async (t) => {
  const browser = await launch();
  t.after(() => browser.close());
  const {page} = await open(browser, {width: 1440, height: 1000});
  await page.locator('.gtr-line[data-node="f:Products/Relay"] .gtr-chip.run').focus();
  await page.keyboard.press('Enter');
  const panel = panelOf(page, 'f:Products/Relay');
  await panel.waitFor();
  assert.equal(await page.evaluate(() => document.activeElement.classList.contains('gtd-panel')), true);
  assert.deepEqual(await panel.locator('.gtd-thread-go').evaluateAll((b) => b.map((x) => x.dataset.id)), ['t3']);
  await page.keyboard.press('Escape');
  assert.equal(await panel.count(), 0);
  assert.equal(await page.evaluate(() => document.activeElement.classList.contains('gtr-info')), true);
  // ⓘ is reachable for every line, also one without a chip.
  await page.locator('.gtr-line.gtr-head[data-node="p:health"] .gtr-info').press('Enter');
  const health = panelOf(page, 'p:health');
  await health.waitFor();
  assert.match(await health.locator('.gtd-metric').innerText(), /未設定/);
  assert.equal(await health.locator('.gtd-metric .gtd-ask').count(), 1);
  assert.match(await health.locator('.gtd-outcome').innerText(), /未設定/);
});

test('English, and on a phone it fits', {timeout: 60000}, async (t) => {
  const browser = await launch();
  t.after(() => browser.close());
  const {page} = await open(browser, {width: 390, height: 844}, 'en-US');
  await page.evaluate(() => { document.documentElement.lang = 'en'; });
  await page.locator('.gtr-line.gtr-head[data-node="p:work"] .gtr-chip.you').click();
  const panel = panelOf(page, 'p:work');
  await panel.waitFor();
  assert.match(await panel.innerText(), /Waiting on you 2/);
  assert.match(await panel.innerText(), /Answer →/);
  assert.match(await panel.innerText(), /100% of the milestones is not the goal achieved/);
  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  assert.ok(width <= 390, `no sideways scroll (${width})`);
  await page.screenshot({path: shot('goal-tree-detail-phone.png'), fullPage: true});
});

test('Phone: attach an image to the suggested completion question without leaking it to another goal', {timeout: 30000}, async (t) => {
  const browser = await launch();
  t.after(() => browser.close());
  const {page, posts} = await open(browser, {width: 390, height: 844});
  const source = page.locator('.gtr-head[data-node="p:work"]');
  const image = {name: 'progress.png', mimeType: 'image/png', buffer: await source.screenshot()};
  const url = '/console/api/files/1/abc/progress.png';
  const ask = page.locator('.gtr-ask-panel');
  const openQuestion = () => page.locator('.gtr-line[data-node="f:Products/Relay"] .gtr-no-done').click();
  let uploads = 0;
  let release;
  const paused = new Promise(resolve => { release = resolve; });
  await page.route('**/console/api/uploads', async route => {
    if (++uploads === 1) await paused;
    await route.fulfill({status: 201, json: {url}});
  });
  await openQuestion();
  const input = ask.locator('input[type=file]');
  const waiting = page.waitForRequest('**/console/api/uploads');
  await input.setInputFiles([image, image]);
  await waiting;
  await ask.locator('.gtr-ask-send').click();
  assert.equal(posts.length, 0);
  await ask.locator('.btn.ghost').click();
  await openQuestion();
  const done = page.waitForResponse('**/console/api/uploads');
  release();
  await done;
  const prompt = await ask.locator('textarea').inputValue();
  assert.match(prompt, /完了条件/);
  const choose = async () => {
    const picking = page.waitForEvent('filechooser');
    await ask.locator('.btn.attach').click();
    await (await picking).setFiles(image);
    await ask.locator('.paste-item:not(.busy) img').first().waitFor();
  };
  await choose();
  assert.equal(await ask.locator('.paste-item').count(), 1);
  await ask.locator('.paste-x').click();
  assert.equal(await ask.locator('.paste-item').count(), 0);
  await choose();
  await ask.screenshot({path: shot('goal-criteria-image.png')});
  await ask.locator('.gtr-ask-send').click();
  await ask.waitFor({state: 'detached'});
  assert.equal(uploads, 3);
  assert.deepEqual(posts, [{path:'02_Contexts/Products/Relay/status.md', revision:'r-relay',
    text:prompt, goal_tree:true, files:[url]}]);
});
