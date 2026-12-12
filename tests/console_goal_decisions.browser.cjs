// Decisions for the goals at the head of the goal tree (goaldecisions.js, #1886 preview):
// only requests whose thread sits under a goal, the secretary's order and cards, each once,
// answered in place, the thread one tap away, gone once the board no longer has it.
// goaltree.js does not load the module yet, so the test injects it and mounts it itself.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_goal_decisions.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../claude_discord/console/static');
const shot = (name) => process.env.GOALS_SHOT_DIR ? path.join(process.env.GOALS_SHOT_DIR, name) : `/tmp/${name}`;

const counts = (o = {}) => ({running: 0, yours: 0, open: 0, done: 0, ...o});
const node = (id, extra) => ({id, children: [], items: [], counts: counts(), why: 'folder', where: 'tree', follow: 0, ...extra});
const tree = () => ({
  available: true, sig: 's1', note: {path: '02_Contexts/目標.md', revision: 'n1', modified: 0},
  roots: ['p:work', 'p:health'], loose: ['f:Music'], unbound: ['t9'], stale: 0, stale_paths: [], out: 0, basis: 'human',
  focus_rate: {}, pillars: [{id: 'work', title: '仕事', number: '1️⃣', depth: 0, state: 'active'},
    {id: 'health', title: '健康', number: '2️⃣', depth: 0, state: 'active'}],
  nodes: {
    'p:work': node('p:work', {kind: 'pillar', pillar: 'work', title: '仕事', number: '1️⃣', state: 'active', parent: null,
      why: 'heading', children: ['f:Clients', 'f:Products/Relay'], counts: counts({yours: 2, open: 3})}),
    'p:health': node('p:health', {kind: 'pillar', pillar: 'health', title: '健康', number: '2️⃣', state: 'active',
      parent: null, why: 'heading', items: ['t4'], counts: counts({yours: 1, open: 1})}),
    'f:Clients': node('f:Clients', {kind: 'context', path: 'Clients', title: 'Clients', parent: 'p:work',
      file: '02_Contexts/Clients/AGENTS.md', revision: 'r1', children: ['f:Clients/Site'], items: ['t2']}),
    'f:Clients/Site': node('f:Clients/Site', {kind: 'project', path: 'Clients/Site', title: 'Site', parent: 'f:Clients',
      file: '02_Contexts/Clients/Site/status.md', revision: 'r2', done_when: '公開', items: ['t1']}),
    'f:Products/Relay': node('f:Products/Relay', {kind: 'project', path: 'Products/Relay', title: 'Relay', parent: 'p:work',
      file: '02_Contexts/Products/Relay/status.md', revision: 'r3', done_when: 'x', items: ['t3']}),
    'f:Music': node('f:Music', {kind: 'context', path: 'Music', title: 'Music', parent: null, where: 'loose',
      file: '02_Contexts/Music/AGENTS.md', revision: 'r4', items: ['t5']}),
  },
});
const item = (id, title, extra = {}) => ({id, thread_id: id.slice(1), title, status: 'waiting', bucket: 'me', running: false,
  priority: 2, tags: [], parent_id: null, last_activity_at: '2026-12-10T00:00:00Z', ...extra});
const items = [item('t1', '見積もりの相談'), item('t11', '見積もりの子スレッド', {parent_id: 't1'}),
  item('t2', '顧客メモ'), item('t3', 'ツリーの実装'), item('t4', '体重の記録'), item('t5', '曲づくり'), item('t9', 'どこでもない')];
const card = (rid, id, title, extra = {}) => ({request_id: rid, id, thread_id: id.slice(1), item_title: items.find((i) => i.id === id).title,
  kind: 'waiting', origin: 'mark', reasons: [], since: '2026-12-11T10:00:00Z', place: null,
  card: {title, context: `${title} の背景。あとで戻せる。`, options: [
    {label: 'A 進める', effect: `${title}: すぐ着手`, recommended: true}, {label: 'B 待つ', effect: '来週に回す', recommended: false}],
  deadline: '12/15まで'}, detail: {about: 'a', ask: 'c'}, ...extra});
// The server's order (the secretary's ranking): t9 and t5 are outside every goal; 31 appears twice.
const decide = () => [
  card(30, 't9', 'どこにもない判断'),
  card(31, 't11', '子スレッドの見積もり', {reasons: ['overdue'], parent_id: 't1'}),
  card(32, 't3', 'ツリーの描き方'),
  card(33, 't5', '曲の判断'),
  card(34, 't4', '計測の頻度', {reasons: ['leverage'], rank: {ai_minutes: 90}}),
];
const review = () => [card(31, 't11', '子スレッドの見積もり'), card(35, 't2', 'メモの確認', {kind: 'review'})];
const goals = {available: true, tree_preview: true, note: {path: '02_Contexts/目標.md', revision: 'n1', modified: 0}, limit: 9,
  active: 2, goals: [], outside: [], unlinked: [], doing: {}, basis: 'human', activity: {days: 7, started: 0, unplaced: 0,
    previous_started: 0, previous_unplaced: 0, warn: false, warn_percent: 30}, focus_rate: {}};

async function open(browser, viewport, lang = 'ja') {
  const page = await browser.newPage({viewport, locale: 'ja-JP'});
  const errors = [];
  const sent = [];
  const board = {decide: decide(), review: review()};
  page.on('pageerror', (e) => errors.push(e.message));
  await page.route('http://console.test/**', async (route) => {
    const p = new URL(route.request().url()).pathname;
    if (p === '/' || p.startsWith('/static/')) {
      const file = p === '/' ? 'index.html' : path.basename(p);
      return route.fulfill({body: fs.readFileSync(path.join(root, file)), contentType:
        file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html'});
    }
    if (p.endsWith('/reply')) {
      const body = route.request().postDataJSON();
      sent.push({id: decodeURIComponent(p.split('/').slice(-2)[0]), body});
      // The agent picks it up: the request closes, so the next board no longer has it.
      board.decide = board.decide.filter((c) => c.request_id !== body.request_id);
      board.review = board.review.filter((c) => c.request_id !== body.request_id);
      return route.fulfill({contentType: 'application/json', body: JSON.stringify({delivery: 'queued'})});
    }
    if (p.endsWith('/secretary/events')) return route.fulfill({status: 204, body: ''});
    let data = {};
    if (p.endsWith('/board')) {
      data = {items, slots: {}, places: [], secretary: {decide: board.decide, decide_more: 0, review: board.review,
        review_more: 0, unexplained: [], unexplained_more: 0, working: [], working_more: 0, done_today: [], calm: false}};
    } else if (p.endsWith('/workspace')) data = {available: true, entries: []};
    else if (p.endsWith('/goals/tree')) data = tree();
    else if (p.endsWith('/goals')) data = goals;
    else if (p.endsWith('/messages')) data = {messages: []};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  await page.evaluate((l) => localStorage.setItem('lang', l), lang);
  await page.reload();
  await page.waitForFunction(() => typeof state !== 'undefined' && state.items.length === 7);
  await page.evaluate(() => setView('goals'));
  await page.locator('.gtr-card').first().waitFor();
  // What goaltree.js will do: load the module and mount it into an empty box at the head.
  await page.addStyleTag({content: fs.readFileSync(path.join(root, 'goaldecisions.css'), 'utf8')});
  await page.addScriptTag({content: fs.readFileSync(path.join(root, 'goaldecisions.js'), 'utf8')});
  await page.evaluate(async () => {
    const box = document.createElement('div');
    box.id = 'gdc-test';
    document.querySelector('#goals-tree > .gtr-top').after(box);
    const data = await api('/goals/tree');
    window.ConsoleGoalDecisions.mount(box, data, state);
  });
  return {page, errors, sent, board};
}

test('Only the goals\' decisions, once each, in the secretary\'s order', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page, errors, sent} = await open(browser, {width: 1280, height: 1000});
  const box = page.locator('#gdc-test');
  await box.locator('.sec-card').first().waitFor();
  assert.match(await box.locator('.gdc-head').innerText(), /目標に関わる判断（4件）/);
  // Three first, the rest behind a tap; outside-the-tree (t9, loose t5) never; 31 once.
  assert.deepEqual(await box.locator('.sec-title').allInnerTexts(),
    ['🔴 子スレッドの見積もり', '🔴 ツリーの描き方', '🔴 計測の頻度']);
  await box.locator('.gdc-more').click();
  assert.deepEqual(await box.locator('.sec-card').evaluateAll((n) => n.map((c) => c.dataset.requestId)), ['31', '32', '34', '35']);
  // The child thread's request belongs to its parent's place, and says so.
  const first = box.locator('.sec-card[data-request-id="31"]');
  assert.equal(await first.locator('.gdc-path').innerText(), '1️⃣ 仕事 › Clients › Site');
  assert.match(await first.innerText(), /期限超過/, 'the reason it ranks here');
  assert.match(await first.innerText(), /子スレッドの見積もり: すぐ着手/, 'what each choice leads to');
  assert.match(await box.locator('.sec-card[data-request-id="34"]').innerText(), /解除後 AI 約2時間/);
  assert.equal(await box.locator('.sec-card[data-request-id="35"] .gdc-path').innerText(), '1️⃣ 仕事 › Clients');
  // Mounting again with the same data redraws nothing (a draft being typed stays).
  await box.locator('.sec-card[data-request-id="32"]').getByRole('button', {name: '✏️ 別の答え'}).click();
  const reply = box.locator('.sec-card[data-request-id="32"] .sec-reply');
  await reply.fill('来週もう一度');
  await page.evaluate(async () => window.ConsoleGoalDecisions.mount(document.getElementById('gdc-test'), await api('/goals/tree'), state));
  await page.waitForTimeout(900);
  assert.equal(await reply.inputValue(), '来週もう一度');
  assert.equal(await reply.evaluate((n) => document.activeElement === n), true, 'the box keeps the focus');
  await page.screenshot({path: shot('goal-decisions.png')});

  // The goal line shows the place in the tree.
  await first.locator('.gdc-path').click();
  await page.locator('#goals-tree .gtr-flash, #goals-tree .gdc-flash').first().waitFor();

  // Answering: to the child that asked, with the question restated; then gone from the head.
  await first.getByRole('button', {name: 'A 進める'}).click();
  await page.waitForFunction(() => !document.querySelector('#gdc-test .sec-card[data-request-id="31"]'));
  assert.deepEqual(sent.at(-1), {id: 't11', body: {request_id: 31,
    text: '「子スレッドの見積もり」への回答: A 進める — 子スレッドの見積もり: すぐ着手'}});
  assert.match(await box.locator('.gdc-head').innerText(), /（3件）/);

  // ↗ opens the thread that asked.
  await box.locator('.sec-card[data-request-id="34"] .sec-thread').click();
  await page.waitForFunction(() => state.open === 't4');
  assert.deepEqual(errors, []);
});

test('Empty when no request belongs to a goal; English; a phone', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page, errors, board} = await open(browser, {width: 390, height: 844}, 'en');
  const box = page.locator('#gdc-test');
  await box.locator('.sec-card').first().waitFor();
  assert.match(await box.locator('.gdc-head').innerText(), /Decisions for your goals \(4\)/);
  assert.match(await box.locator('.gdc-goal').first().innerText(), /For the goal:/);
  const overflow = await page.evaluate(() => {
    const b = document.getElementById('gdc-test');
    return [...b.querySelectorAll('*')].filter((n) => n.getBoundingClientRect().right > window.innerWidth + 1).length;
  });
  assert.equal(overflow, 0, 'nothing sticks out on a phone');
  await box.screenshot({path: shot('goal-decisions-phone.png')});
  // Every goal request closes elsewhere: the box goes away on the next board.
  board.decide = board.decide.filter((c) => ['t9', 't5'].includes(c.id));
  board.review = [];
  await page.evaluate(() => refresh());
  await page.waitForFunction(() => document.getElementById('gdc-test').hidden);
  assert.equal(await box.locator('.sec-card').count(), 0);
  assert.deepEqual(errors, []);
});
