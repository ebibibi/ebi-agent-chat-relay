// The goals dashboard is where goals are read, so it is also where they are written and acted
// on: a goal is added right on it (goals.js's own form), and each folded goal row opens that
// goal's task box (goaltasks.js) in one tap.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_goals_dashboard_add.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../claude_discord/console/static');
const shot = (name) => process.env.GOALS_SHOT_DIR ? path.join(process.env.GOALS_SHOT_DIR, name) : `/tmp/${name}`;

const progress = (level) => ({started_7: 0, started_30: 0, done_30: 0, running: 0, yours: 0,
  touched_7: 0, touched_30: 0, ai_only_7: 0, ai_only_30: 0, level});
const goal = (id, number, title, extra = {}) => ({id, number, title, state: 'active', done_when: null, due: null,
  why: null, line: 1, projects: [], contexts: [], context_projects: [], items: [], why_placed: {},
  counts: {running: 0, yours: 0, done: 0, open: 0}, quiet: false, deliverables: [], progress: progress('low'),
  pages: [], metrics: [], focus: null, next_step: null, tasks: {open: 0, list: [], targets: []}, stalled: false, ...extra});
function fixture(goals) {
  return {
    available: true, note: {path: '02_Contexts/目標.md', revision: 'r1', modified: 0}, limit: 3,
    active: goals.filter((g) => g.state === 'active').length, goals,
    outside: [], unlinked: [], doing: {}, basis: 'human',
    activity: {days: 7, started: 0, unplaced: 0, previous_started: 0, previous_unplaced: 0, warn: false, warn_percent: 30},
    focus_rate: {'7': {days: 7, linked: 0, total: 0, unlinked: 0, percent: null}},
  };
}
const twoGoals = () => [
  goal('g1', '1️⃣', 'SNS上のプレゼンスを高める', {
    projects: [{path: 'Biz/YouTube', name: 'YouTube', milestones: null, done_when: 'x', defined: true}],
    tasks: {open: 1, targets: [{path: 'Biz/YouTube', name: 'YouTube', kind: 'project', revision: 'rev-Biz/YouTube'}],
      list: [{path: 'Biz/YouTube', name: 'YouTube', line: 12, text: '次の動画の台本を書く', due: null, overdue: false,
        revision: 'rev-Biz/YouTube', thread: null}]}}),
  goal('g2', '2️⃣', 'ドラムを続ける'),
];

async function open(browser, viewport, goals) {
  const page = await browser.newPage({viewport, locale: 'ja-JP'});
  const writes = [];
  let current = goals;
  await page.route('http://console.test/**', async (route) => {
    const req = route.request();
    const p = new URL(req.url()).pathname;
    if (p === '/' || p.startsWith('/static/')) {
      const file = p === '/' ? 'index.html' : path.basename(p);
      return route.fulfill({body: fs.readFileSync(path.join(root, file)), contentType:
        file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html'});
    }
    const method = req.method();
    const body = JSON.parse(req.postData() || '{}');
    if (method !== 'GET') writes.push({p, method, body});
    let data = {};
    if (p.endsWith('/goals') && method === 'POST' && body.op === 'add') {
      current = [...current, goal(`g${current.length + 1}`, '', body.title)];
      data = {ok: true};
    } else if (p.endsWith('/board')) data = {items: [], slots: {}, places: []};
    else if (p.endsWith('/workspace')) data = {available: true, entries: []};
    else if (p.endsWith('/goals')) data = fixture(current);
    else if (p.endsWith('/items')) data = {item: {id: 't7', thread_id: '7'}};
    else if (p.endsWith('/messages')) data = {messages: []};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  await page.locator('.gd-add-goal').waitFor();
  return {page, writes};
}

const redraw = (page) => page.evaluate(async () => { await window.ConsoleGoals.load(true); render(); });

test('A goal is written right on the dashboard, even with none yet', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page, writes} = await open(browser, {width: 1280, height: 900}, []);
  assert.equal(await page.locator('.gd-card').count(), 0);
  assert.equal(await page.locator('.gd-add-goal').innerText(), '＋ 目標を書く');
  assert.equal(await page.locator('.gd-add-count').innerText(), '進行中 0 / 上限 3');
  // The add bar sits under the top line, above the goals.
  assert.ok(await page.evaluate(() => document.querySelector('.gd-top').nextElementSibling.classList.contains('gd-add')));

  await page.locator('.gd-add-goal').click();
  const title = page.locator('.gd-add .goal-form input').first();
  await title.waitFor();
  assert.ok(await title.evaluate((el) => el === document.activeElement), 'the form opens focused');
  assert.equal(await page.locator('.gd-add-goal').innerText(), '書くのをやめる');
  await title.pressSequentially('英語で発信する');
  // The dashboard redraws every few seconds: what is typed stays, and so does the focus.
  const handle = await title.elementHandle();
  for (let i = 0; i < 3; i++) await redraw(page);
  assert.ok(await handle.evaluate((el) => el.isConnected && el === document.activeElement));
  assert.equal(await title.inputValue(), '英語で発信する');
  await page.locator('.gd-add textarea').fill('Substack の購読者 100人');
  await page.screenshot({path: shot('goals-dashboard-add.png')});
  await page.locator('.gd-add .goal-form .btn.primary').click();

  await page.locator('.gd-card').first().waitFor();
  const add = writes.find((w) => w.p.endsWith('/goals') && w.method === 'POST');
  assert.deepEqual(add.body, {op: 'add', title: '英語で発信する', done_when: 'Substack の購読者 100人', due: '', revision: 'r1'});
  assert.equal(await page.locator('.gd-add .goal-form').count(), 0, 'the form closes once saved');
  assert.deepEqual(await page.locator('.gd-title').allInnerTexts(), ['英語で発信する']);
  // The tree's own button still opens the same form.
  await page.evaluate(() => window.ConsoleGoals.showTree(null));
  await page.locator('#list .goal-add').click();
  await page.locator('#list .goal-form input').first().waitFor();
});

test('Past the limit the dashboard asks first, like the tree', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const full = [...twoGoals(), goal('g3', '3️⃣', '健康を維持する')];
  const {page, writes} = await open(browser, {width: 1280, height: 900}, full);
  await page.locator('.gd-add-goal').click();
  await page.locator('.gd-add .goal-form input').first().fill('4つ目');
  const asked = [];
  page.once('dialog', (d) => { asked.push(d.message()); d.dismiss(); });
  await page.locator('.gd-add .goal-form .btn.primary').click();
  await page.waitForFunction(() => true);
  assert.match(asked[0], /上限 3 を超えます/);
  assert.equal(writes.filter((w) => w.p.endsWith('/goals')).length, 0, 'nothing is written when declined');
});

test('A folded goal row opens its task box in one tap', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page, writes} = await open(browser, {width: 1280, height: 900}, twoGoals());
  const sns = page.locator('.gd-card[data-goal-id="g1"]');
  assert.equal(await page.locator('.gd-detail').count(), 0, 'goals start folded');
  assert.equal(await page.locator('.gd-quick').count(), 2, 'every goal row has the button');
  assert.equal(await sns.locator('.gd-quick').innerText(), '＋ タスク');

  await sns.locator('.gd-quick').click();
  const box = sns.locator('.gt-compose textarea');
  await box.waitFor();
  assert.ok(await box.evaluate((el) => el === document.activeElement), 'the box opens focused');
  assert.equal(await sns.locator('.gd-row').getAttribute('aria-expanded'), 'true', 'the goal opens with it');
  assert.equal(await sns.locator('.gd-quick').getAttribute('aria-pressed'), 'true');
  // One box only: the goal's own "add a task" button is the box now, not a second one.
  assert.equal(await page.locator('.gt-compose').count(), 1);
  assert.equal(await sns.locator('.goal-start').count(), 0);

  await box.pressSequentially('ショート動画を1本作る');
  const handle = await box.elementHandle();
  for (let i = 0; i < 3; i++) await redraw(page);
  assert.ok(await handle.evaluate((el) => el.isConnected && el === document.activeElement));
  assert.equal(await box.inputValue(), 'ショート動画を1本作る');
  // A tap on another goal's button moves the one box there.
  await page.locator('.gd-card[data-goal-id="g2"] .gd-quick').click();
  await page.locator('.gd-card[data-goal-id="g2"] .gt-compose textarea').waitFor();
  assert.equal(await page.locator('.gt-compose').count(), 1);
  await page.locator('.gd-card[data-goal-id="g2"] .gt-compose textarea').fill('練習を週2回');
  await page.screenshot({path: shot('goals-dashboard-quick-task.png')});
  await page.locator('.gd-card[data-goal-id="g2"] .gt-start').click();
  await page.waitForFunction(() => state.selected === 't7');
  const start = writes.find((w) => w.p.endsWith('/items'));
  assert.deepEqual(start.body, {title: '練習を週2回', start: true, tags: ['goal:g2']});
});

test('The add bar and the row buttons fit a phone', {timeout: 40000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page} = await open(browser, {width: 390, height: 844}, twoGoals());
  await page.locator('.gd-add-goal').click();
  await page.locator('.gd-add .goal-form input').first().waitFor();
  await page.locator('.gd-card[data-goal-id="g1"] .gd-quick').click();
  await page.locator('.gt-compose textarea').waitFor();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1 ||
    [...document.querySelectorAll('.gd-card, .gd-add')].some((el) => el.scrollWidth > el.clientWidth + 1));
  assert.equal(overflow, false);
  const quick = await page.locator('.gd-card[data-goal-id="g2"] .gd-quick').boundingBox();
  assert.ok(quick.x + quick.width <= 390, 'the row button stays on screen');
  await page.screenshot({path: shot('goals-dashboard-add-390.png'), fullPage: true});
});
