// Goals view: goal cards from the goals note, threads under their goal, edits sent back.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_goals.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../claude_discord/console/static');

function goalsFixture() {
  return {
    available: true, note: {path: '02_Contexts/Me/goals.md', revision: 'r1', modified: 0}, limit: 3, active: 2,
    goals: [
      {id: 'g1', number: '1️⃣', title: 'Launch the website', state: 'active', done_when: 'the client signs off',
        due: '2099-12-20', why: null, line: 5,
        projects: [{path: 'Work/Website', name: 'Website', milestones: {done: 1, total: 3, next: {name: 'Launch', date: '2099-12-20'}}}],
        items: ['t1', 't2'], why_placed: {t1: 'project', t2: 'parent'},
        counts: {running: 1, yours: 1, done: 0, open: 2}, quiet: false,
        deliverables: [{title: 'PR #12', url: 'https://example.com/pull/12', kind: 'pr'}]},
      {id: 'g2', number: '2️⃣', title: 'Hire someone', state: 'active', done_when: null, due: null, why: null, line: 9,
        projects: [], items: [], why_placed: {}, counts: {running: 0, yours: 0, done: 0, open: 0}, quiet: false, deliverables: []},
      {id: 'g3', number: '', title: 'Old idea', state: 'paused', done_when: null, due: null, why: null, line: 12,
        projects: [], items: [], why_placed: {}, counts: {running: 0, yours: 0, done: 0, open: 0}, quiet: false, deliverables: []},
    ],
    outside: [{path: 'Me/Ads', name: 'Ads', milestones: null, items: ['t3'], counts: {running: 0, yours: 0, done: 0, open: 1}, deliverables: []}],
    unlinked: ['t4'],
    doing: {t1: 'Writing the landing page'},
  };
}

const items = [
  {id: 't1', thread_id: '1', title: 'Build the page', status: 'running', bucket: 'ai', running: true, priority: 2,
    workspace_path: 'Work/Website', tags: [], last_activity_at: '2026-11-24T00:00:00Z'},
  {id: 't2', thread_id: '2', title: 'Answer the client', status: 'waiting', bucket: 'me', running: false, priority: 2,
    parent_id: null, tags: [], last_activity_at: '2026-11-23T00:00:00Z'},
  {id: 't3', thread_id: '3', title: 'Ad copy', status: 'idle', bucket: 'idle', running: false, priority: 2,
    workspace_path: 'Me/Ads', tags: [], last_activity_at: '2026-11-22T00:00:00Z'},
  {id: 't4', thread_id: '4', title: 'Random question', status: 'idle', bucket: 'idle', running: false, priority: 2,
    tags: [], last_activity_at: '2026-11-21T00:00:00Z'},
];

async function open(browser, viewport, writes, goals) {
  const page = await browser.newPage({viewport, locale: 'ja-JP'});
  page.on('dialog', (d) => d.accept());
  await page.route('http://console.test/**', async (route) => {
    const p = new URL(route.request().url()).pathname;
    if (p === '/' || p.startsWith('/static/')) {
      const file = p === '/' ? 'index.html' : path.basename(p);
      return route.fulfill({body: fs.readFileSync(path.join(root, file)), contentType:
        file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html'});
    }
    const method = route.request().method();
    let data = {};
    if (p.endsWith('/board')) data = {items, slots: {}, places: []};
    else if (p.endsWith('/workspace')) data = {available: true, entries: [
      {path: 'Work/Website', kind: 'project', tasks: []}, {path: 'Me/Ads', kind: 'project', tasks: []}, {path: 'Me', kind: 'context', tasks: []}]};
    else if (p.endsWith('/goals') && method === 'GET') data = goals();
    else if (p.endsWith('/goals') || p.includes('/items/')) {
      if (method !== 'GET') writes.push({p, method, body: route.request().postDataJSON()});
      data = p.endsWith('/goals') ? {note: {path: 'x', revision: 'r2'}} : {item: {}};
    } else if (p.endsWith('/messages')) data = {messages: []};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  await page.waitForFunction(() => window.ConsoleWorkspace && window.ConsoleWorkspace.available());
  await page.evaluate(() => { setView('goals'); window.ConsoleGoals.showTree(null); });
  await page.locator('.goal-card').first().waitFor();
  return page;
}

test('Goals view on a desktop', {timeout: 40000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const writes = [];
  const page = await open(browser, {width: 1440, height: 900}, writes, goalsFixture);

  // The nav lists the view; active goals only, paused ones on request.
  assert.ok(await page.locator('#nav-views button', {hasText: '🧭 目標'}).count());
  assert.deepEqual(await page.locator('.goal-card:not(.outside) .goal-title').allTextContents(),
    ['Launch the website', 'Hire someone']);
  const card = page.locator('.goal-card[data-goal-id="g1"]');
  assert.match(await card.textContent(), /the client signs off/);
  assert.match(await page.locator('.goal-proj-node[data-project="Work/Website"] .goal-chip').first().textContent(), /1\/3/);
  assert.match(await card.locator('.goal-live').textContent(), /あなた待ち 1/);
  assert.equal(await card.locator('.goal-deliverables a').getAttribute('href'), 'https://example.com/pull/12');

  // The long sections start folded; the filter chips are hidden in this view.
  assert.equal(await page.locator('.row[data-item-id="t4"]').count(), 0);
  assert.equal(await page.locator('.status-bar, .ws-filter-bar').count(), 0);
  assert.match(await page.locator('.goal-yours').textContent(), /あなた待ち 1件/);
  await page.locator('.goal-section-toggle').nth(0).click();
  await page.locator('.goal-section-toggle').nth(1).click();
  // Threads are ordinary rows under their goal and project.
  const titles = await page.locator('#list > li').evaluateAll((lis) => lis.map((li) =>
    li.dataset.goalId ? `goal:${li.dataset.goalId}` : li.classList.contains('goal-card') ? 'outside'
      : li.classList.contains('row') ? li.querySelector('.title').textContent.trim() : li.textContent.trim()));
  const at = (x) => titles.findIndex((s) => s.includes(x));
  // The project's thread under the project first, then the one placed on the goal directly.
  assert.ok(at('goal:g1') < at('Build the page'));
  assert.ok(at('Build the page') < at('Answer the client'));
  assert.ok(at('Answer the client') < at('goal:g2'));
  assert.ok(at('outside') < at('Ad copy'));
  assert.ok(at('Ad copy') < at('Random question'));
  assert.match(await page.locator('.row[data-item-id="t1"] .goal-note').textContent(), /Writing the landing page/);

  // Moving a thread to another goal writes a goal:<id> tag.
  await page.locator('.row[data-item-id="t4"] .goal-pick').click();
  await page.locator('.goal-pop .ws-bind-option', {hasText: 'Hire someone'}).click();
  await page.waitForFunction(() => true);
  await page.waitForTimeout(200);
  const tagWrite = writes.find((w) => w.p.endsWith('/items/t4'));
  assert.deepEqual(tagWrite.body, {tags: ['goal:g2']});

  // Writing a goal posts it with the revision the view read.
  await page.locator('.goal-add').click();
  await page.locator('.goal-header .goal-form input').first().fill('Write a book');
  await page.locator('.goal-header .goal-form textarea').fill('one chapter a month');
  await page.locator('.goal-header .goal-form .btn.primary').click();
  await page.waitForTimeout(200);
  const add = writes.find((w) => w.p.endsWith('/goals'));
  assert.deepEqual(add.body, {op: 'add', title: 'Write a book', done_when: 'one chapter a month', due: '', revision: 'r1'});

  // Reorder and pause from the card's menu.
  await card.locator('.goal-tools summary').click();
  await card.locator('.goal-tools-body button', {hasText: '↓'}).click();
  await page.waitForTimeout(200);
  assert.deepEqual(writes.at(-1).body, {op: 'move', id: 'g1', index: 1, revision: 'r1'});

  await page.locator('.goal-bar-buttons .btn.ghost').click();
  assert.equal(await page.locator('.goal-card.state-paused').count(), 1);
  await page.screenshot({path: process.env.GOALS_SHOT_DIR ? path.join(process.env.GOALS_SHOT_DIR, 'goals-desktop.png') : '/tmp/goals-desktop.png'});
});

test('Goals view at 390 px', {timeout: 40000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const page = await open(browser, {width: 390, height: 844}, [], goalsFixture);
  const overflow = await page.evaluate(() => {
    const list = document.getElementById('list');
    return [...list.querySelectorAll('.goal-card, .goal-header')].some((el) => el.scrollWidth > el.clientWidth + 1)
      || document.documentElement.scrollWidth > window.innerWidth + 1;
  });
  assert.equal(overflow, false);
  const box = await page.locator('.goal-card[data-goal-id="g1"]').boundingBox();
  assert.ok(box.width <= 390);
  await page.screenshot({path: process.env.GOALS_SHOT_DIR ? path.join(process.env.GOALS_SHOT_DIR, 'goals-390.png') : '/tmp/goals-390.png'});
  await page.evaluate(() => openItem('t1'));
  await page.locator('#d-head .d-more').click();
  const chip = page.locator('#mobile-tools .goal-head-chip');
  const before = await chip.boundingBox();
  await chip.click();
  const menu = await page.locator('.goal-pop').boundingBox();
  assert.deepEqual(await chip.boundingBox(), before);
  assert.ok(Math.abs(menu.y - before.y - before.height) <= 6);
  assert.ok(menu.x >= 8 && menu.x + menu.width <= 382);
  await page.locator('.goal-pop input').fill('Hire');
  await page.evaluate(() => renderDetail());
  assert.equal(await page.locator('.goal-pop input').inputValue({timeout: 1000}), 'Hire');
  await page.keyboard.press('Escape');
  assert.equal(await page.locator('.goal-pop').count(), 0);
});

test('Goals view asks for a note when none is configured', {timeout: 30000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const writes = [];
  const page = await browser.newPage({viewport: {width: 1200, height: 800}, locale: 'ja-JP'});
  await page.route('http://console.test/**', async (route) => {
    const p = new URL(route.request().url()).pathname;
    if (p === '/' || p.startsWith('/static/')) {
      const file = p === '/' ? 'index.html' : path.basename(p);
      return route.fulfill({body: fs.readFileSync(path.join(root, file)), contentType:
        file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html'});
    }
    let data = {};
    if (p.endsWith('/board')) data = {items: [], slots: {}, places: []};
    else if (p.endsWith('/workspace')) data = {available: true, entries: []};
    else if (p.endsWith('/goals/config')) { writes.push(route.request().postDataJSON()); data = {}; }
    else if (p.endsWith('/goals')) data = {available: false, reason: 'config'};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  await page.waitForFunction(() => window.ConsoleWorkspace && window.ConsoleWorkspace.available());
  await page.evaluate(() => setView('goals'));
  await page.locator('.goal-setup input').fill('02_Contexts/Me/goals.md');
  await page.locator('.goal-setup .btn.primary').click();
  await page.waitForTimeout(200);
  assert.deepEqual(writes, [{note: '02_Contexts/Me/goals.md'}]);
});

test('Work starts from a goal, projects join goals, the header shows the goal', {timeout: 40000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const writes = [];
  const page = await browser.newPage({viewport: {width: 1440, height: 900}, locale: 'ja-JP'});
  await page.route('http://console.test/**', async (route) => {
    const p = new URL(route.request().url()).pathname;
    if (p === '/' || p.startsWith('/static/')) {
      const file = p === '/' ? 'index.html' : path.basename(p);
      return route.fulfill({body: fs.readFileSync(path.join(root, file)), contentType:
        file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html'});
    }
    const method = route.request().method();
    let data = {};
    if (method !== 'GET') writes.push({p, method, body: route.request().postDataJSON()});
    if (p.endsWith('/board')) data = {items, slots: {}, places: []};
    else if (p.endsWith('/workspace')) data = {available: true, entries: [{path: 'Work/Website', kind: 'project', tasks: []}]};
    else if (p.endsWith('/goals') && method === 'GET') data = goalsFixture();
    else if (p.endsWith('/goals')) data = {note: {path: 'x', revision: 'r2'}};
    else if (p.endsWith('/items') && method === 'POST') data = {item: {id: 't1', thread_id: '1'}};
    else if (p.endsWith('/messages')) data = {messages: []};
    return route.fulfill({status: method === 'POST' && p.endsWith('/items') ? 201 : 200,
      contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  await page.waitForFunction(() => window.ConsoleWorkspace && window.ConsoleWorkspace.available());
  await page.evaluate(() => { setView('goals'); window.ConsoleGoals.showTree(null); });
  await page.locator('.goal-card').first().waitFor();

  // An empty goal is compact, with starting work as its main action.
  const hire = page.locator('.goal-card[data-goal-id="g2"]');
  assert.ok(await hire.evaluate((el) => el.classList.contains('compact')));
  await page.locator('.goal-card[data-goal-id="g1"] .goal-start').click();
  await page.locator('.goal-start-text').fill('Write the FAQ page\nUse the client notes');
  await page.locator('.goal-start-form .btn.primary').click();
  await page.waitForFunction(() => document.querySelector('#d-head'));
  const start = writes.find((w) => w.p.endsWith('/items'));
  assert.deepEqual(start.body, {title: 'Write the FAQ page', start: true, tags: ['goal:g1'],
    note: 'Use the client notes', workspace_path: 'Work/Website'});

  // The thread header always says which goal the thread serves.
  await page.locator('#d-head .goal-head-chip').waitFor();
  assert.match(await page.locator('#d-head .goal-head-chip').textContent(), /目標: 1️⃣ Launch the website/);

  // Opening the picker must not scroll the conversation or send the menu to the page edge.
  const chip = page.locator('#d-head .goal-head-chip');
  const before = await chip.boundingBox();
  const scroll = await page.evaluate(() => [scrollX, scrollY]);
  await chip.click();
  const menu = await page.locator('.goal-pop').boundingBox();
  assert.deepEqual(await page.evaluate(() => [scrollX, scrollY]), scroll);
  assert.deepEqual(await chip.boundingBox(), before);
  assert.ok(Math.abs(menu.y - before.y - before.height) <= 6);
  assert.ok(menu.x <= before.x && menu.x + menu.width >= before.x + before.width);
  assert.ok(menu.x >= 0 && menu.x + menu.width <= page.viewportSize().width);
  await page.locator('.goal-pop input').fill('Hire');
  const saved = page.waitForResponse((r) => r.url().endsWith('/items/t1') && r.request().method() === 'PATCH');
  await page.locator('.goal-pop .ws-bind-option').click();
  await saved;
  assert.deepEqual(writes.find((w) => w.p.endsWith('/items/t1')).body, {tags: ['goal:g2']});

  // A project outside every goal joins one in one tap.
  await page.evaluate(() => { setView('goals'); window.ConsoleGoals.showTree(null); });
  await page.locator('.goal-section-toggle').first().click();
  await page.locator('.goal-card.outside .goal-into').click();
  await page.locator('.goal-pop .ws-bind-option', {hasText: 'Hire someone'}).click();
  await page.waitForTimeout(200);
  assert.deepEqual(writes.at(-1).body, {op: 'link', id: 'g2', project: 'Me/Ads', revision: 'r1'});
});

// A board poll or the goals reload redraws the list every few seconds. Whatever is being
// typed must survive it: the text, the focus and the caret (and so an IME composition).
test('Typing in the goals view survives the periodic redraw', {timeout: 40000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  let revision = 1;
  const fresh = () => { const g = goalsFixture(); g.note.revision = `r${revision++}`; return g; };
  const page = await open(browser, {width: 1440, height: 900}, [], fresh);
  const redraw = () => page.evaluate(async () => { await window.ConsoleGoals.load(true); render(); });

  // A new goal being written.
  await page.locator('.goal-add').click();
  const title = page.locator('.goal-header .goal-form input').first();
  await title.pressSequentially('Write a bo');
  await page.locator('.goal-header .goal-form textarea').click();
  await page.locator('.goal-header .goal-form textarea').pressSequentially('one chapter');
  await page.evaluate(() => { const el = document.activeElement; el.setSelectionRange(3, 3); });
  const before = await page.locator('.goal-header .goal-form textarea').elementHandle();
  await redraw();
  await redraw();
  assert.equal(await title.inputValue(), 'Write a bo');
  assert.equal(await page.locator('.goal-header .goal-form textarea').inputValue(), 'one chapter');
  assert.ok(await before.evaluate((el) => el.isConnected && document.activeElement === el),
    'the textarea being typed in is the same node and keeps the focus');
  assert.deepEqual(await page.evaluate(() => [document.activeElement.selectionStart, document.activeElement.selectionEnd]), [3, 3]);
  // Text typed but left unfocused is not lost either.
  await page.locator('.goal-header .goal-form input').nth(1).click();
  await page.evaluate(() => document.activeElement.blur());
  await redraw();
  assert.equal(await page.locator('.goal-header .goal-form textarea').inputValue(), 'one chapter');
  await page.locator('.goal-header .goal-form .btn.ghost').click();
  assert.equal(await page.locator('.goal-header .goal-form').count(), 0);

  // Editing an existing goal.
  const card = page.locator('.goal-card[data-goal-id="g1"]');
  await card.locator('.goal-tools summary').click();
  await card.locator('.goal-tools-body button', {hasText: '直す'}).click();
  const edit = page.locator('.goal-card[data-goal-id="g1"] .goal-form input').first();
  await edit.press('End');
  await edit.pressSequentially(' now');
  await redraw();
  assert.equal(await edit.inputValue(), 'Launch the website now');
  assert.ok(await edit.evaluate((el) => document.activeElement === el));

  // Saving closes the form even though its input had the focus.
  await edit.press('Control+Enter');
  await page.waitForTimeout(300);
  assert.equal(await page.locator('.goal-card[data-goal-id="g1"] .goal-form').count(), 0);

  // The "start work" box and the goal picker's search box.
  await page.locator('.goal-card[data-goal-id="g1"] .goal-start').click();
  await page.locator('.goal-start-text').pressSequentially('Draft the FAQ');
  await redraw();
  assert.equal(await page.locator('.goal-start-text').inputValue(), 'Draft the FAQ');
  assert.ok(await page.locator('.goal-start-text').evaluate((el) => document.activeElement === el));
  await page.locator('.goal-start-form .btn.ghost').click();

  await page.locator('.row[data-item-id="t1"] .goal-pick').click();
  await page.locator('.goal-pop input').pressSequentially('Hir');
  await redraw();
  assert.equal(await page.locator('.goal-pop input').inputValue(), 'Hir');
  assert.ok(await page.locator('.goal-pop input').evaluate((el) => document.activeElement === el));
});

// Each goal is a branch: its threads hang under it as a tree, what moves now is marked, the
// finished ones wait behind a toggle, and a goal folds to its one line.
test('Goals view shows each goal as a tree of its threads', {timeout: 40000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const tree = () => {
    const g = goalsFixture();
    g.goals[0].items = ['t1', 't2', 't5', 't6'];
    g.goals[0].counts = {running: 2, yours: 1, done: 1, open: 3};
    g.activity = {days: 7, started: 5, unplaced: 3, previous_started: 2, previous_unplaced: 1, warn: true, warn_percent: 30};
    g.outside[0].done_when = 'Ads bring 10 leads a month';
    g.outside[0].defined = true;
    return g;
  };
  items.push(
    {id: 't5', thread_id: '5', title: 'Child of the page', status: 'running', bucket: 'ai', running: true, priority: 2,
      parent_id: 't1', tags: [], last_activity_at: '2026-11-24T01:00:00Z'},
    {id: 't6', thread_id: '6', title: 'Old finished work', status: 'done', bucket: 'done', running: false, priority: 2,
      tags: [], last_activity_at: '2026-11-20T00:00:00Z'});
  t.after(() => items.splice(-2));
  const page = await open(browser, {width: 1440, height: 1300}, [], tree);
  await page.evaluate(() => localStorage.clear());

  const order = () => page.locator('#list > li').evaluateAll((lis) => lis.map((li) =>
    li.dataset.goalId ? `goal:${li.dataset.goalId}` : li.classList.contains('goal-proj-node') ? `project:${li.dataset.project}`
      : li.dataset.itemId || li.className));
  const indent = (id) => page.locator(`.row[data-item-id="${id}"] .main`).evaluate((el) => parseFloat(getComputedStyle(el).paddingLeft) || 0);
  let rows = await order();
  const at = (x) => rows.indexOf(x);
  // Under the goal: its project (a goal of its own), the project's thread with its child
  // beneath it, then the thread placed on the goal directly.
  assert.ok(at('goal:g1') < at('project:Work/Website') && at('project:Work/Website') < at('t1'));
  assert.ok(at('t1') < at('t5') && at('t5') < at('t2') && at('t2') < at('goal:g2'));
  const proj = page.locator('.goal-proj-node[data-project="Work/Website"]');
  assert.match(await proj.textContent(), /完了条件が未定義/);
  assert.equal(await proj.locator('a.undefined').getAttribute('href'), '#note/02_Contexts/Work/Website/overview.md');
  assert.match(await proj.locator('.goal-live').textContent(), /実行中 2/);
  assert.ok(await indent('t1') > 0, 'a project thread sits under its project');
  // The work no goal holds is counted, and warns when it grows.
  const activity = page.locator('.goal-activity');
  assert.match(await activity.textContent(), /目標に紐づかない活動: 直近7日に始めた 5件中 3件（60%）/);
  assert.ok(await activity.evaluate((el) => el.classList.contains('warn')));
  assert.ok(await page.locator('.row[data-item-id="t5"]').evaluate((el) => el.classList.contains('goal-branch')));
  assert.ok(await indent('t5') > await indent('t1'), 'the child sits deeper than its parent');
  assert.ok(await page.locator('.row[data-item-id="t1"]').evaluate((el) => el.classList.contains('run')));
  assert.match(await page.locator('.goal-card[data-goal-id="g1"] .goal-live').textContent(), /実行中 2.*あなた待ち 1/);

  // Finished threads are hidden until asked for, then hidden again.
  assert.equal(await page.locator('.row[data-item-id="t6"]').count(), 0);
  await page.locator('.goal-done-toggle .btn', {hasText: '完了 1件を表示'}).click();
  assert.equal(await page.locator('.row[data-item-id="t6"]').count(), 1);
  await page.locator('.goal-done-toggle .btn', {hasText: '完了 1件を隠す'}).click();
  assert.equal(await page.locator('.row[data-item-id="t6"]').count(), 0);

  // A goal folds to its line and keeps saying what moves under it.
  await page.locator('.goal-card[data-goal-id="g1"] .goal-tw').click();
  rows = await order();
  assert.equal(at('t1'), -1);
  assert.match(await page.locator('.goal-card[data-goal-id="g1"] .goal-live').textContent(), /実行中 2/);
  await page.locator('.goal-card[data-goal-id="g1"] .goal-tw').click();
  assert.equal(await page.locator('.row[data-item-id="t1"]').count(), 1);

  // Threads no goal holds form their own branch.
  await page.locator('.goal-section[data-section="unlinked"] .goal-section-toggle').click();
  assert.match(await page.locator('.goal-section[data-section="unlinked"]').textContent(), /目標なし/);
  assert.ok(await page.locator('.row[data-item-id="t4"]').evaluate((el) => el.classList.contains('goal-branch')));
  await page.locator('.goal-section-toggle').first().click();
  assert.match(await page.locator('.goal-card.outside').textContent(), /Ads bring 10 leads a month/);
  await page.screenshot({path: process.env.GOALS_SHOT_DIR ? path.join(process.env.GOALS_SHOT_DIR, 'goals-tree.png') : '/tmp/goals-tree.png', fullPage: true});
});

test('A project in a goal-linked context hangs under that goal without an unlink button', {timeout: 40000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  // ADR-0035: the second goal links the context "Me"; its project "Me/Ads" follows it.
  const viaContext = () => {
    const g = goalsFixture();
    g.goals[1].contexts = [{path: 'Me', name: 'Me'}];
    g.goals[1].context_projects = [{path: 'Me/Ads', name: 'Ads', milestones: {done: 1, total: 2}, done_when: null, defined: false}];
    g.goals[1].items = ['t3'];
    g.goals[1].why_placed = {t3: 'context'};
    g.outside = [];
    return g;
  };
  const page = await open(browser, {width: 1440, height: 1100}, [], viaContext);
  await page.evaluate(() => localStorage.clear());
  const order = await page.locator('#list > li').evaluateAll((lis) => lis.map((li) =>
    li.dataset.goalId ? `goal:${li.dataset.goalId}` : li.classList.contains('goal-proj-node') ? `project:${li.dataset.project}`
      : li.dataset.itemId || li.className));
  const at = (x) => order.indexOf(x);
  assert.ok(at('goal:g2') < at('project:Me/Ads') && at('project:Me/Ads') < at('t3'));
  const node = page.locator('.goal-proj-node[data-project="Me/Ads"]');
  assert.equal(await node.locator('.goal-x').count(), 0, 'not on the goal line: nothing to unlink');
  assert.equal(await node.locator('.goal-via-context').count(), 1);
  assert.match(await node.textContent(), /1\/2/);
  assert.equal(await page.locator('.goal-section[data-section="outside"]').count(), 0);
});
