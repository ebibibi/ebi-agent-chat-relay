// The goals dashboard (ADR-0036, ADR-0039): the Console's first screen.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_goals_dashboard.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../claude_discord/console/static');
const shot = (name) => process.env.GOALS_SHOT_DIR ? path.join(process.env.GOALS_SHOT_DIR, name) : `/tmp/${name}`;

const progress = (level, extra = {}) => ({started_7: 0, started_30: 0, done_30: 0, running: 0, yours: 0,
  touched_7: 0, touched_30: 0, ai_only_7: 0, ai_only_30: 0, level, ...extra});
function fixture() {
  return {
    available: true, note: {path: '02_Contexts/目標.md', revision: 'r1', modified: 0}, limit: 9, active: 3,
    goals: [
      {id: 'g1', number: '1️⃣', title: 'SNS上のプレゼンスを高める', state: 'active', done_when: '指名相談が月1件以上',
        due: null, why: '受注の入口', line: 5, projects: [], contexts: [], context_projects: [], items: ['t1', 't3', 't4'],
        why_placed: {}, counts: {running: 1, yours: 0, done: 0, open: 1}, quiet: false, deliverables: [],
        progress: progress('good', {started_7: 4, started_30: 9, done_30: 6, running: 1, yours: 2, touched_7: 5, touched_30: 11,
          ai_only_7: 3, ai_only_30: 7}),
        metrics: [{name: '指名相談', current: '1', target: '月1件', previous: '0', delta: 1, text: '指名相談 1 / 月1件'},
          {name: '登録者', current: '12,345', target: '20,000', previous: null, delta: null, text: '登録者 12,345 / 20,000'}],
        focus: '2️⃣ YouTube D枠を月1本', next_step: {path: 'media', name: 'メインチャンネル', text: '次の動画の台本を書く', line: 12},
        pages: [{url: 'https://dash.test/growth', title: '発信の成長'}]},
      {id: 'g2', number: '2️⃣', title: 'ドラムを続ける', state: 'active', done_when: '発表会に出る', due: '2027-03-31',
        why: null, line: 9, projects: [], contexts: [], context_projects: [], items: [], why_placed: {},
        counts: {running: 0, yours: 0, done: 0, open: 0}, quiet: false, deliverables: [],
        progress: progress('low', {touched_30: 1}), metrics: [], focus: null, next_step: null, pages: []},
      {id: 'g3', number: '3️⃣', title: '健康を維持する', state: 'active', done_when: null, due: null, why: null, line: 12,
        projects: [], contexts: [], context_projects: [], items: [], why_placed: {}, counts: {running: 0, yours: 0, done: 0, open: 0},
        quiet: false, deliverables: [], progress: progress('none'), metrics: [], focus: '体重を毎朝記録',
        next_step: {path: 'health', name: '健康', text: '健康診断の予約', line: 3}, pages: []},
      {id: 'g4', number: '', title: '昔の目標', state: 'done', done_when: null, due: null, why: null, line: 14,
        projects: [], contexts: [], context_projects: [], items: [], why_placed: {}, counts: {running: 0, yours: 0, done: 0, open: 0},
        quiet: false, deliverables: [], progress: progress('none'), metrics: [], focus: null, next_step: null, pages: []},
    ],
    outside: [], unlinked: ['t2'], doing: {}, basis: 'human',
    activity: {days: 7, started: 5, unplaced: 2, previous_started: 3, previous_unplaced: 1, warn: true, warn_percent: 30},
    focus_rate: {'7': {days: 7, linked: 3, total: 5, unlinked: 2, percent: 60},
      '30': {days: 30, linked: 5, total: 8, unlinked: 3, percent: 62}},
  };
}
const items = [
  {id: 't1', thread_id: '1', title: 'Write the post', status: 'running', bucket: 'ai', running: true, priority: 2, tags: [],
    last_activity_at: '2026-12-03T00:00:00Z'},
  {id: 't3', thread_id: '3', title: 'A child of the post', status: 'idle', bucket: 'idle', running: false, priority: 2, tags: [],
    parent_id: 't1', last_activity_at: '2026-12-04T00:00:00Z'},
  {id: 't4', thread_id: '4', title: 'An old finished post', status: 'done', bucket: 'done', running: false, priority: 2, tags: [],
    last_activity_at: '2026-11-01T00:00:00Z'},
  {id: 't2', thread_id: '2', title: 'A loose question', status: 'idle', bucket: 'idle', running: false, priority: 2, tags: [],
    last_activity_at: '2026-12-03T00:00:00Z'},
];

async function open(browser, viewport, goals = fixture, hash = '') {
  const page = await browser.newPage({viewport, locale: 'ja-JP'});
  const frames = [];
  await page.route('https://dash.test/**', (route) => {
    frames.push(route.request().url());
    return route.fulfill({contentType: 'text/html; charset=utf-8', body: '<!doctype html><body style="font:14px sans-serif">登録者 1,234 → 1,300</body>'});
  });
  await page.route('http://console.test/**', async (route) => {
    const p = new URL(route.request().url()).pathname;
    if (p === '/' || p.startsWith('/static/')) {
      const file = p === '/' ? 'index.html' : path.basename(p);
      return route.fulfill({body: fs.readFileSync(path.join(root, file)), contentType:
        file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html'});
    }
    let data = {};
    if (p.endsWith('/board')) data = {items, slots: {}, places: []};
    else if (p.endsWith('/workspace')) data = {available: true, entries: []};
    else if (p.endsWith('/goals')) data = goals();
    else if (p.endsWith('/messages')) data = {messages: []};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto(`http://console.test/${hash}`);
  return {page, frames};
}

test('The Console opens on the goals dashboard', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page, frames} = await open(browser, {width: 1440, height: 1000});
  await page.locator('.gd-card').first().waitFor();
  assert.equal(await page.evaluate(() => state.view), 'goals');

  // The menu: goals, the secretary, then focus lead (#1826); no display-mode switch; language at the bottom.
  const nav = await page.locator('#nav-views > button').allInnerTexts();
  assert.match(nav[0], /目標/);
  assert.match(nav[1], /秘書/);
  assert.match(nav[2], /今やること/);
  assert.equal(await page.locator('.mode-switch').count(), 0);
  assert.ok(await page.evaluate(() => document.getElementById('nav-views').compareDocumentPosition(
    document.querySelector('.language-picker')) & Node.DOCUMENT_POSITION_FOLLOWING));

  // The top: how much of the work serves a goal, and the way to what does not.
  assert.deepEqual(await page.locator('.gd-rate-value').allInnerTexts(), ['60%', '62%']);
  assert.match(await page.locator('.gd-unlinked').innerText(), /目標に紐づかない仕事 2件/);

  // First the list: one line per active goal; the goals with a focus line first, starred.
  assert.deepEqual(await page.locator('.gd-title').allInnerTexts(), ['★ SNS上のプレゼンスを高める', '★ 健康を維持する', 'ドラムを続ける']);
  assert.deepEqual(await page.locator('.gd-level').allInnerTexts(), ['🟢 ちゃんとやっている', '🔴 全然取り組めていない', '🟡 少ない']);
  const first = page.locator('.gd-card[data-goal-id="g1"] .gd-row');
  // The outcome leads: the first metric, current / target, large, and the change since last time.
  assert.equal(await first.locator('.gd-metric-value').innerText(), '1 / 月1件');
  assert.equal(await first.locator('.gd-metric-name').innerText(), '指名相談');
  assert.equal(await first.locator('.gd-metric-delta').innerText(), '▲1');
  const big = await first.locator('.gd-metric-value b').evaluate((el) => parseFloat(getComputedStyle(el).fontSize));
  const title = await first.locator('.gd-title').evaluate((el) => parseFloat(getComputedStyle(el).fontSize));
  assert.ok(big > title, `the metric (${big}px) is larger than the title (${title}px)`);
  assert.equal(await page.locator('.gd-card[data-goal-id="g2"] .gd-metric.unset').innerText(), '指標未設定');
  // The person's time, and the work the AI did alone, apart and small.
  assert.match(await first.innerText(), /あなた 5件\/7日 · 11件\/30日/);
  assert.equal(await first.locator('.gd-ai-only').innerText(), '🤖 AIのみ 3');
  assert.equal(await page.locator('.gd-card[data-goal-id="g2"] .gd-ai-only').count(), 0);
  assert.match(await page.locator('.gd-basis').innerText(), /あなたが発言したスレッドだけ/);
  // What comes next, in one line: the focus and the first open next action.
  assert.equal(await first.locator('.gd-focus').innerText(), '注力: 2️⃣ YouTube D枠を月1本');
  assert.equal(await first.locator('.gd-step').innerText(), '▶ 次: 次の動画の台本を書く');
  assert.equal(await page.locator('.gd-card[data-goal-id="g2"] .gd-next').count(), 0);
  assert.equal(await page.locator('.gd-detail').count(), 0);
  assert.equal(await page.locator('.gd-thread').count(), 0);
  // All of it fits the first screen: the last goal's level is visible without scrolling.
  const lastLevel = await page.locator('.gd-card[data-goal-id="g2"] .gd-level').boundingBox();
  assert.ok(lastLevel.y + lastLevel.height <= 1000, `the last goal's level is on the first screen (${lastLevel.y})`);
  assert.match(await page.locator('.gd-foot').innerText(), /止めた・達成した目標 1件/);
  // The thread list and the capture box give the dashboard the whole width.
  assert.equal(await page.locator('#capture').isVisible(), false);
  await page.screenshot({path: shot('goals-dashboard-list.png')});

  // A tap opens the goal: its parent conversations first, then the note's side below them.
  const sns = page.locator('.gd-card[data-goal-id="g1"]');
  await sns.locator('.gd-row').click();
  await sns.locator('.gd-detail').waitFor();
  assert.equal(await sns.locator('.gd-row').getAttribute('aria-expanded'), 'true');
  assert.deepEqual(await sns.locator('.gd-thread-title').allInnerTexts(), ['Write the post']);
  assert.match(await sns.locator('.gd-thread[data-item-id="t1"] .gd-kids').innerText(), /子 1/);
  assert.equal(await sns.locator('.gd-thread[data-item-id="t3"]').count(), 0, 'a child conversation is not listed');
  const parts = await sns.locator('.gd-detail > *').evaluateAll((els) => els.map((e) => e.className));
  assert.deepEqual(parts.slice(0, 3), ['gd-threads', 'gd-acts', 'gd-info']);
  assert.match(await sns.locator('.gd-info').innerText(), /指名相談が月1件以上/);
  assert.match(await sns.locator('.gd-info').innerText(), /指名相談 1 \/ 月1件 \(前回 0 ▲1\)/);
  assert.match(await sns.locator('.gd-info').innerText(), /登録者 12,345 \/ 20,000/);
  assert.match(await sns.locator('.gd-info').innerText(), /始めた 4件（7日）· 9件（30日）/);
  assert.match(await sns.locator('.gd-info').innerText(), /完了 6件（30日）/);
  assert.equal(await sns.locator('.gd-note-link').getAttribute('href'), '#note/02_Contexts/%E7%9B%AE%E6%A8%99.md');
  // Finished conversations wait behind a toggle.
  await sns.locator('.gd-done-toggle').click();
  await sns.locator('.gd-thread[data-item-id="t4"]').waitFor();
  await sns.locator('.gd-done-toggle').click();
  await page.waitForFunction(() => !document.querySelector('.gd-thread[data-item-id="t4"]'));

  // Related pages are plain links in the opened goal; nothing is framed any more (ADR-0039).
  const link = sns.locator('.gd-pages a');
  assert.equal(await link.getAttribute('href'), 'https://dash.test/growth');
  assert.equal(await link.getAttribute('target'), '_blank');
  assert.equal(await link.getAttribute('rel'), 'noopener noreferrer');
  assert.equal(await page.locator('iframe').count(), 0);
  const button = await sns.locator('.gd-thread-go').first().elementHandle();
  for (let i = 0; i < 3; i++) await page.evaluate(async () => { await window.ConsoleGoals.load(true); render(); });
  assert.ok(await button.evaluate((el) => el.isConnected), 'an unchanged thread list is not rebuilt');
  assert.equal(frames.length, 0, 'no external page is loaded');
  await page.screenshot({path: shot('goals-dashboard.png')});

  // Opening stays across a reload; a tap on a conversation opens it.
  assert.deepEqual(await page.evaluate(() => JSON.parse(localStorage.getItem('goalsDashOpen'))), ['g1']);
  await sns.locator('.gd-thread-go').first().click();
  await page.waitForFunction(() => state.selected === 't1');
  await page.evaluate(() => { setView('goals'); });
  await sns.locator('.gd-detail').waitFor();

  // Down to the tree at one goal, and back.
  await sns.locator('.gd-tree').click();
  await page.locator('#list .goal-card[data-goal-id="g1"]').waitFor();
  assert.equal(await page.locator('#goals-dash').isVisible(), false);
  await page.locator('.goal-to-dash').click();
  await page.locator('.gd-card').first().waitFor();
  // The unplaced work opens as the "No goal" branch.
  await page.locator('.gd-unlinked').click();
  await page.locator('.row[data-item-id="t2"]').waitFor();
});

test('A link to another view still opens it, and the dashboard fits a phone', {timeout: 40000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const first = await open(browser, {width: 1200, height: 800}, fixture, '#focus');
  await first.page.waitForFunction(() => typeof state !== 'undefined' && state.items.length > 0);
  assert.equal(await first.page.evaluate(() => state.view), 'focus');
  assert.equal(await first.page.locator('#goals-dash').isVisible(), false);

  // Without a record of the person's own messages, the screen says it counts every thread.
  const all = await open(browser, {width: 1200, height: 800}, () => ({...fixture(), basis: 'all'}));
  await all.page.locator('.gd-basis').waitFor();
  assert.match(await all.page.locator('.gd-basis').innerText(), /すべてのスレッドを数えています/);

  const {page} = await open(browser, {width: 390, height: 844});
  await page.locator('.gd-card').first().waitFor();
  await page.locator('.gd-card[data-goal-id="g1"] .gd-row').click();
  await page.locator('.gd-thread').first().waitFor();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1 ||
    [...document.querySelectorAll('.gd-card')].some((el) => el.scrollWidth > el.clientWidth + 1));
  assert.equal(overflow, false);
  await page.screenshot({path: shot('goals-dashboard-390.png')});
});

test('Without a goals note the dashboard explains how to set one up', {timeout: 30000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page} = await open(browser, {width: 1200, height: 800}, () => ({available: false, reason: 'config'}));
  await page.locator('.goal-setup input').waitFor();
  assert.equal(await page.locator('#goals-dash').isVisible(), false);
  const none = await open(browser, {width: 1200, height: 800}, () => ({available: false, reason: 'workspace'}));
  await none.page.locator('.goal-setup').waitFor();
  assert.match(await none.page.locator('.goal-setup').innerText(), /Ebi Workspace/);
});
