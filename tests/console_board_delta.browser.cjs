// Run with Playwright installed: node --test tests/console_board_delta.browser.cjs
// The board is kept up to date from deltas (#2020), also when refreshes overlap.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../claude_discord/console/static');
const item = (id, title) => ({ id, thread_id: id.slice(1), title, status: 'waiting', bucket: 'me', priority: 2, tags: [] });
const full = (sig, items) => ({ items, slots: {}, places: [], pages: [], done_scope: 'recent', sig });
const delta = (sig, changed, removed = []) => ({ delta: { changed, removed }, slots: {}, places: [], pages: [], done_scope: 'recent', sig });

async function open(t) {
  const browser = await chromium.launch({ headless: true,
    executablePath: process.env.CONSOLE_TEST_CHROMIUM, args: ['--no-sandbox'] });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: 'ja-JP' });
  const errors = []; page.on('pageerror', (e) => errors.push(e.message));
  t.after(() => assert.deepEqual(errors, []));
  const ctl = { page, asked: [], answer: () => full('s1', [item('t1', 'one'), item('t2', 'two'), item('t3', 'three')]) };
  await page.route('http://console.test/**', async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === '/' || url.pathname.startsWith('/static/')) {
      const file = url.pathname === '/' ? 'index.html' : path.basename(url.pathname);
      return route.fulfill({ body: fs.readFileSync(path.join(root, file)),
        contentType: file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html' });
    }
    let data = {};
    if (url.pathname.endsWith('/console/api/board')) {
      const since = url.searchParams.get('since');
      ctl.asked.push(since);
      data = await ctl.answer(since);
    }
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify(data) });
  });
  await page.goto('http://console.test/');
  await page.waitForFunction(() => state.lastSync && state.items.length === 3);
  ctl.titles = () => page.evaluate(() => state.items.map((i) => i.title));
  return ctl;
}

test('a delta updates the list and the rows on screen', async (t) => {
  const c = await open(t);
  c.answer = () => delta('s2', [{ after: 't3', item: item('t1', 'one again') }, { after: 't1', item: item('t4', 'four') }], ['t2']);
  await c.page.evaluate(() => refresh());
  assert.deepEqual(await c.titles(), ['three', 'one again', 'four']);
  assert.equal(await c.page.evaluate(() => state.boardSig), 's2');
  assert.equal(await c.page.evaluate(() => state.byId.get('t4').title), 'four');
});

test('a delta that does not fit asks for the whole list', async (t) => {
  const c = await open(t);
  c.asked.length = 0;
  c.answer = (since) => since ? delta('s2', [{ after: 't99', item: item('t5', 'five') }]) : full('s3', [item('t5', 'five')]);
  await c.page.evaluate(() => refresh());
  assert.deepEqual(c.asked, ['s1', null]);
  assert.deepEqual(await c.titles(), ['five']);
});

test('answers that overlap never mix versions', async (t) => {
  const c = await open(t);
  const held = [];
  c.answer = () => new Promise((resolve) => held.push(resolve));
  const until = async (n) => { while (held.length < n) await new Promise((r) => setTimeout(r, 10)); };
  const runs = c.page.evaluate(() => { const a = refresh(), b = refresh(), d = refresh(); return Promise.all([a, b, d]); });
  await until(3);
  const applied = (sig) => c.page.waitForFunction((s) => state.boardSig === s, sig);
  held[0](delta('s2', [{ after: 't3', item: item('t4', 'four') }]));
  await applied('s2');
  // Also made from s1: it replaces the list, it is not added to s2.
  held[1](delta('s3', [{ after: null, item: item('t5', 'five') }]));
  await applied('s3');
  held[2]({ unchanged: true, sig: 's1', pages: [] });
  await runs;
  assert.deepEqual(await c.titles(), ['five', 'one', 'two', 'three']);
  assert.equal(await c.page.evaluate(() => state.boardSig), 's3', 'a late "unchanged" does not bring s1 back');
});

test('registered waits are distinct from idle until the next board delta', async (t) => {
  const c = await open(t);
  const stopped = { ...item('t1', 'ordinary'), status: 'idle', bucket: 'idle' };
  const pending = { ...item('t2', 'pipeline'), status: 'idle', bucket: 'ai', awaiting_job: true };
  const active = { ...pending, id: 't3', thread_id: '3', title: 'active', status: 'running', running: true };
  c.answer = () => full('s2', [stopped, pending, active]);
  await c.page.evaluate(async () => { state.view = 'recent'; await refresh(); });
  const rows = c.page.locator('.row');
  assert.match(await rows.filter({ hasText: 'pipeline' }).innerText(), /自動再開待ち/);
  assert.match(await rows.filter({ hasText: 'ordinary' }).innerText(), /止まっている/);
  assert.doesNotMatch(await rows.filter({ hasText: 'active' }).innerText(), /自動再開待ち/);
  const chip = c.page.locator('.status-bar button').filter({ hasText: '自動再開待ち 1' });
  await chip.click({ timeout: 2000 });
  assert.equal(await rows.count(), 1);
  await chip.click();
  c.answer = () => delta('s3', [{ after: 't1', item: { ...pending, awaiting_job: false, bucket: 'idle' } }]);
  await c.page.evaluate(() => refresh());
  assert.match(await rows.filter({ hasText: 'pipeline' }).innerText(), /止まっている/);
});
