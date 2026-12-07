// A goal card lets a person act (goaltasks.js): open a goal's tasks, hand one to an agent or
// jump to the conversation already on it, add a task to the goal's project, and take the next
// move on a goal nobody works on. On the dashboard and in the tree alike.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_goal_tasks.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../claude_discord/console/static');
const shot = (name) => process.env.GOALS_SHOT_DIR ? path.join(process.env.GOALS_SHOT_DIR, name) : `/tmp/${name}`;

const progress = (level, extra = {}) => ({started_7: 0, started_30: 0, done_30: 0, running: 0, yours: 0,
  touched_7: 0, touched_30: 0, level, ...extra});
const task = (p, line, text, extra = {}) => ({path: p, name: p.split('/').at(-1), line, text, due: null, overdue: false,
  revision: `rev-${p}`, thread: null, ...extra});
const goal = (id, number, title, level, extra = {}) => ({id, number, title, state: 'active', done_when: null, due: null,
  why: null, line: 1, projects: [], contexts: [], context_projects: [], items: [], why_placed: {},
  counts: {running: 0, yours: 0, done: 0, open: 0}, quiet: false, deliverables: [], progress: progress(level),
  pages: [], metrics: [], focus: null, next_step: null, tasks: {open: 0, list: [], targets: []}, stalled: false, ...extra});
function fixture() {
  return {
    available: true, note: {path: '02_Contexts/目標.md', revision: 'r1', modified: 0}, limit: 9, active: 3,
    goals: [
      goal('g1', '1️⃣', 'SNS上のプレゼンスを高める', 'good', {
        done_when: '指名相談が月1件以上', items: ['t1'], progress: progress('good', {started_7: 4, touched_7: 5, running: 1}),
        projects: [{path: 'Biz/YouTube', name: 'YouTube', milestones: null, done_when: 'x', defined: true}],
        tasks: {open: 7, targets: [{path: 'Biz/YouTube', name: 'YouTube', kind: 'project', revision: 'rev-Biz/YouTube'}],
          list: [task('Biz/YouTube', 12, 'AZ-900 第5回を撮る 📅2026-12-01', {due: '2026-12-01', overdue: true}),
            task('Biz/YouTube', 13, 'サムネの勝ちパターンを更新する', {thread: 't1'}),
            task('Biz/YouTube', 14, '概要欄テンプレートを直す')]}}),
      goal('g2', '2️⃣', 'AD健全性診断を商品にする', 'none', {
        done_when: '販売ページが公開できる状態', stalled: true,
        projects: [{path: 'Biz/ADCheck', name: 'ADCheck', milestones: null, done_when: 'x', defined: true}],
        tasks: {open: 1, targets: [{path: 'Biz/ADCheck', name: 'ADCheck', kind: 'project', revision: 'rev-Biz/ADCheck'}],
          list: [task('Biz/ADCheck', 20, 'サンプルレポートを1件作る')]}}),
      goal('g3', '3️⃣', '健康を維持する', 'low', {
        quiet: true, stalled: true,
        projects: [{path: 'Me/Health', name: 'Health', milestones: null, done_when: null, defined: false}],
        contexts: [{path: 'Me', name: 'Me'}],
        tasks: {open: 0, list: [], targets: [{path: 'Me/Health', name: 'Health', kind: 'project', revision: 'rev-Me/Health'},
          {path: 'Me', name: 'Me', kind: 'context', revision: 'rev-Me'}]}}),
    ],
    outside: [], unlinked: [], doing: {},
    activity: {days: 7, started: 5, unplaced: 0, previous_started: 3, previous_unplaced: 0, warn: false, warn_percent: 30},
    focus_rate: {'7': {days: 7, linked: 5, total: 5, unlinked: 0, percent: 100}},
  };
}
const items = [
  {id: 't1', thread_id: '1', title: 'サムネの勝ちパターンを更新する', status: 'running', bucket: 'ai', running: true, priority: 2,
    tags: [], workspace_path: 'Biz/YouTube', last_activity_at: '2026-12-04T00:00:00Z'},
  {id: 't7', thread_id: '7', title: 'started', status: 'idle', bucket: 'ai', running: false, priority: 2, tags: [],
    last_activity_at: '2026-12-04T00:00:00Z'},
];

async function open(browser, viewport) {
  const page = await browser.newPage({viewport, locale: 'ja-JP'});
  // The dashboard lists the goals folded; the tasks are inside an opened goal.
  await page.addInitScript(() => localStorage.setItem('goalsDashOpen', JSON.stringify(['g1', 'g2', 'g3'])));
  const writes = [];
  await page.route('http://console.test/**', async (route) => {
    const req = route.request();
    const p = new URL(req.url()).pathname;
    if (p === '/' || p.startsWith('/static/')) {
      const file = p === '/' ? 'index.html' : path.basename(p);
      return route.fulfill({body: fs.readFileSync(path.join(root, file)), contentType:
        file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html'});
    }
    const method = req.method();
    if (method !== 'GET') writes.push({p, method, body: JSON.parse(req.postData() || '{}')});
    let data = {};
    if (p.endsWith('/board')) data = {items, slots: {}, places: []};
    else if (p.endsWith('/workspace')) data = {available: true, entries: [{path: 'Biz/YouTube', kind: 'project', tasks: []}]};
    else if (p.endsWith('/goals')) data = fixture();
    else if (p.endsWith('/workspace/run') || p.endsWith('/items')) data = {item: {id: 't7', thread_id: '7'}};
    else if (p.endsWith('/workspace/tasks')) data = {path: 'Biz/ADCheck', tasks: []};
    else if (p.endsWith('/messages')) data = {messages: []};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  await page.locator('.gd-card').first().waitFor();
  return {page, writes};
}

test('A goal card on the dashboard lists its tasks and acts on them', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page, writes} = await open(browser, {width: 1440, height: 1100});

  const sns = page.locator('.gd-card[data-goal-id="g1"]');
  assert.match(await sns.locator('.gt-head').innerText(), /次のアクション（7件）/);
  assert.deepEqual(await sns.locator('.gt-text').allInnerTexts(),
    ['AZ-900 第5回を撮る 📅2026-12-01', 'サムネの勝ちパターンを更新する', '概要欄テンプレートを直す']);
  assert.match(await sns.locator('.gt-due.over').innerText(), /12-01 期限切れ/);
  assert.match(await sns.locator('.gt-more').innerText(), /ほか 4 件/);
  // A goal that is worked on gets no "next move" box.
  assert.equal(await sns.locator('.gt-next').count(), 0);
  await page.screenshot({path: shot('goal-tasks-dashboard.png'), fullPage: true});

  // A task with a conversation on it opens that conversation; none starts a new one.
  const rows = sns.locator('.gt-task');
  assert.equal(await rows.nth(1).locator('.gt-go').innerText(), '↗ 会話を開く');
  await rows.nth(1).locator('.gt-go').click();
  await page.waitForFunction(() => state.selected === 't1');
  assert.equal(writes.filter((w) => w.p.endsWith('/workspace/run')).length, 0);

  await page.evaluate(() => { setView('goals'); });
  await page.locator('.gd-card').first().waitFor();
  await sns.locator('.gt-task').first().locator('.gt-go').click();
  await page.waitForFunction(() => state.selected === 't7');
  const run = writes.find((w) => w.p.endsWith('/workspace/run'));
  assert.deepEqual(run.body, {path: 'Biz/YouTube', line: 12, revision: 'rev-Biz/YouTube', goal: 'g1'});

  // Marking a task done writes that one line.
  await page.evaluate(() => { setView('goals'); });
  await page.locator('.gd-card').first().waitFor();
  await sns.locator('.gt-task').nth(2).locator('.gt-done').click();
  await page.waitForFunction(() => document.querySelector('.toast, #toast'));
  const done = writes.find((w) => w.method === 'PATCH');
  assert.deepEqual(done.body, {path: 'Biz/YouTube', line: 14, revision: 'rev-Biz/YouTube', done: true});
});

test('A stalled goal offers the next move, and the box adds a task that survives redraws', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page, writes} = await open(browser, {width: 1440, height: 1100});

  // A stalled goal with a task: start with it.
  const ad = page.locator('.gd-card[data-goal-id="g2"]');
  assert.match(await ad.locator('.gt-next').innerText(), /次の一手/);
  assert.match(await ad.locator('.gt-next').innerText(), /この30日、この目標の会話がありません/);
  assert.match(await ad.locator('.gt-first').innerText(), /サンプルレポートを1件作る/);

  // A stalled goal with no task: write one, or have an agent propose them.
  const health = page.locator('.gd-card[data-goal-id="g3"]');
  assert.match(await health.locator('.gt-next').innerText(), /14日動いていません/);
  assert.match(await health.locator('.gt-next').innerText(), /次のアクションがまだ書かれていません/);
  await health.locator('.gt-write').click();
  const box = health.locator('.gt-compose textarea');
  await box.waitFor();
  assert.ok(await box.evaluate((el) => el === document.activeElement), 'the box opens focused');
  await box.pressSequentially('週3回 散歩する');
  // The dashboard redraws every few seconds; what is typed stays, and so does the focus.
  const handle = await box.elementHandle();
  for (let i = 0; i < 3; i++) await page.evaluate(async () => { await window.ConsoleGoals.load(true); render(); });
  assert.ok(await handle.evaluate((el) => el.isConnected && el === document.activeElement));
  assert.equal(await box.inputValue(), '週3回 散歩する');
  // Two places can hold the goal's tasks: the person picks one.
  await health.locator('.gt-target').selectOption('Me');
  await page.screenshot({path: shot('goal-tasks-stalled.png'), fullPage: true});
  await health.locator('.gt-add').click();
  await page.waitForFunction(() => !document.querySelector('.gd-card[data-goal-id="g3"] .gt-compose'));
  const add = writes.find((w) => w.p.endsWith('/workspace/tasks') && w.method === 'POST');
  assert.deepEqual(add.body, {path: 'Me', revision: 'rev-Me', text: '週3回 散歩する'});

  // Asking an agent for the next move starts one conversation under the goal.
  await health.locator('.gt-ask').click();
  await page.waitForFunction(() => state.selected === 't7');
  const ask = writes.find((w) => w.p.endsWith('/items'));
  assert.equal(ask.body.title, '次の一手: 健康を維持する');
  assert.deepEqual(ask.body.tags, ['goal:g3']);
  assert.equal(ask.body.workspace_path, 'Me/Health');
  assert.match(ask.body.note, /Me\/Health、Me/);
});

test('The tree shows the same tasks and one box for tasks and work', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page, writes} = await open(browser, {width: 1440, height: 1100});
  await page.evaluate(() => window.ConsoleGoals.showTree(null));
  const card = page.locator('#list .goal-card[data-goal-id="g1"]');
  await card.waitFor();
  assert.equal(await card.locator('.gt-task').count(), 3);
  // One button opens one box, which can either keep the task or start the work now.
  assert.equal(await card.locator('.goal-start').count(), 1);
  await card.locator('.goal-start').click();
  await card.locator('.goal-start-text').fill('ショート動画を3本作る\n縦型で');
  await page.screenshot({path: shot('goal-tasks-tree.png')});
  await card.locator('.gt-start').click();
  await page.waitForFunction(() => state.selected === 't7');
  const start = writes.find((w) => w.p.endsWith('/items'));
  assert.deepEqual(start.body, {title: 'ショート動画を3本作る', start: true, tags: ['goal:g1'], note: '縦型で',
    workspace_path: 'Biz/YouTube'});
});

test('The task rows fit a phone', {timeout: 40000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page} = await open(browser, {width: 390, height: 844});
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1 ||
    [...document.querySelectorAll('.gd-card')].some((el) => el.scrollWidth > el.clientWidth + 1));
  assert.equal(overflow, false);
  await page.screenshot({path: shot('goal-tasks-390.png'), fullPage: true});
});
