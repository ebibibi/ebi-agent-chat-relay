// The development preview panel (#1895): a person turns the goal tree preview on and off.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_dev_preview.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../claude_discord/console/static');
const shot = (name) => process.env.GOALS_SHOT_DIR ? path.join(process.env.GOALS_SHOT_DIR, name) : `/tmp/${name}`;

const counts = {running: 0, yours: 0, open: 0, done: 0};
const tree = {
  available: true, sig: 't1', note: {path: '02_Contexts/目標.md', revision: 'n1', modified: 0},
  roots: ['p:work'], loose: [], unbound: [], stale: 0, out: 0, stale_paths: [],
  pillars: [{id: 'work', title: '仕事', number: '1️⃣', depth: 0, state: 'active'}],
  nodes: {'p:work': {id: 'p:work', kind: 'pillar', pillar: 'work', title: '仕事', number: '1️⃣', state: 'active',
    parent: null, why: 'heading', where: 'tree', children: [], items: [], counts, follow: 0}},
};
const goals = {available: true, note: {path: '02_Contexts/目標.md', revision: 'n1', modified: 0}, limit: 9,
  active: 0, goals: [], outside: [], unlinked: [], doing: {}, basis: 'human', activity: {days: 7, started: 0, unplaced: 0,
    previous_started: 0, previous_unplaced: 0, warn: false, warn_percent: 30}, focus_rate: {}};

async function open(browser, viewport, {forced = false} = {}) {
  const page = await browser.newPage({viewport, locale: 'ja-JP'});
  const posts = [];
  let chosen = null;
  const status = () => ({enabled: forced || chosen === true, forced, chosen, store: true});
  await page.route('http://console.test/**', async (route) => {
    const p = new URL(route.request().url()).pathname;
    if (p === '/' || p.startsWith('/static/')) {
      const file = p === '/' ? 'index.html' : path.basename(p);
      return route.fulfill({body: fs.readFileSync(path.join(root, file)), contentType:
        file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html'});
    }
    if (p.endsWith('/preview/goal-tree') && route.request().method() === 'POST') {
      const body = JSON.parse(route.request().postData());
      posts.push(body);
      chosen = body.enabled;
      return route.fulfill({contentType: 'application/json', body: JSON.stringify(status())});
    }
    let data = {};
    if (p.endsWith('/preview/goal-tree')) data = status();
    else if (p.endsWith('/board')) data = {items: [], slots: {}, places: []};
    else if (p.endsWith('/workspace')) data = {available: true, entries: []};
    else if (p.endsWith('/goals/tree')) {
      if (!status().enabled) return route.fulfill({status: 404, body: 'not found'});
      data = tree;
    } else if (p.endsWith('/goals')) data = status().enabled ? {...goals, tree_preview: true} : goals;
    else if (p.endsWith('/messages')) data = {messages: []};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  return {page, posts};
}

test('A person turns the goal tree preview on and off from the menu', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page, posts} = await open(browser, {width: 1440, height: 1000});
  await page.locator('#goals-dash:not([hidden])').waitFor();
  const entry = page.locator('.nav-devpreview-btn');
  await entry.waitFor();
  assert.match(await entry.innerText(), /🧪 開発プレビュー/);
  assert.match(await entry.innerText(), /開発中/);
  await page.screenshot({path: shot('devpreview-menu.png')});

  await entry.click();
  const panel = page.locator('#devpreview-panel');
  await panel.locator('.dp-warn').waitFor();
  const text = await panel.innerText();
  assert.match(text, /開発中の機能です。仕様と見た目は予告なく変わります。開発に興味がある人向け/);
  assert.match(text, /frontmatter に goal: の1行を書きます/);
  assert.match(text, /オフに戻しても書いた goal: は残ります/);
  const toggle = panel.locator('#dp-goal-tree');
  assert.equal(await toggle.getAttribute('aria-checked'), 'false');
  await page.screenshot({path: shot('devpreview-panel-off.png')});

  await toggle.click();
  await page.waitForFunction(() => document.querySelector('#dp-goal-tree')?.getAttribute('aria-checked') === 'true');
  assert.deepEqual(posts[0], {enabled: true});
  await page.screenshot({path: shot('devpreview-panel-on.png')});
  // The goals screen now shows the tree, without a reload.
  await panel.locator('.btn', {hasText: '閉じる'}).click();
  await page.locator('.gtr-card').first().waitFor();
  assert.equal(await page.locator('#goals-dash').isVisible(), false);

  // Off again: the dashboard is back.
  await entry.click();
  await toggle.click();
  await page.waitForFunction(() => document.querySelector('#dp-goal-tree')?.getAttribute('aria-checked') === 'false');
  assert.deepEqual(posts[1], {enabled: false});
  await panel.locator('.btn', {hasText: '閉じる'}).click();
  await page.locator('#goals-dash:not([hidden])').waitFor();
  assert.equal(await page.locator('#goals-tree').isVisible(), false);
});

test('When the server forces the preview on, the switch says so and cannot be flipped', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page, posts} = await open(browser, {width: 390, height: 844}, {forced: true});
  await page.locator('.gtr-card').first().waitFor();
  await page.evaluate(() => window.ConsoleDevPreview.show());
  const panel = page.locator('#devpreview-panel');
  await panel.locator('.dp-note').waitFor();
  assert.match(await panel.locator('.dp-note').innerText(), /CCDB_CONSOLE_GOAL_TREE/);
  assert.equal(await panel.locator('#dp-goal-tree').isDisabled(), true);
  assert.equal(await panel.locator('#dp-goal-tree').getAttribute('aria-checked'), 'true');
  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  assert.ok(width <= 390, `no sideways scroll (${width})`);
  await page.screenshot({path: shot('devpreview-phone-forced.png')});
  assert.equal(posts.length, 0);
});

test('Board pages have a switch of their own, and a server without it shows no row', {timeout: 60000}, async (t) => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const {page} = await open(browser, {width: 1280, height: 900});
  await page.locator('.nav-devpreview-btn').click();
  await page.locator('#dp-goal-tree').waitFor();
  assert.equal(await page.locator('#dp-boards').count(), 0);

  const posts = [];
  let on = false;
  await page.route('http://console.test/console/api/preview/boards', (route) => {
    if (route.request().method() === 'POST') { posts.push(route.request().postDataJSON()); on = posts.at(-1).enabled; }
    return route.fulfill({contentType: 'application/json', body: JSON.stringify({enabled: on, forced: false, chosen: on, store: true})});
  });
  await page.reload();
  await page.locator('.nav-devpreview-btn').click();
  const toggle = page.locator('#dp-boards');
  await toggle.waitFor();
  const board = page.waitForRequest((r) => r.url().includes('/console/api/board'));
  await toggle.click();
  await board; // the menu asks for its pages again at once
  await page.waitForFunction(() => document.querySelector('#dp-boards')?.getAttribute('aria-checked') === 'true');
  assert.deepEqual(posts, [{enabled: true}]);
  assert.equal(await page.locator('#dp-goal-tree').getAttribute('aria-checked'), 'false', 'the other one is untouched');
  await page.screenshot({path: shot('devpreview-boards.png')});
});
