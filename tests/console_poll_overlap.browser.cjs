// Run with Playwright installed: node --test tests/console_poll_overlap.browser.cjs
// A board poll is not sent while the previous one is unanswered (#2004): on a slow server,
// polling anyway adds requests faster than they finish, and the Console never recovers.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {staticAsset} = require('./console_static.cjs');

test('polls wait for the unanswered one, then resume', async (t) => {
  const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM);
  const page = await browser.newPage({ locale: 'ja-JP' });
  await page.clock.install();
  let boards = 0, hold = false;
  const held = [];
  await page.route('http://console.test/**', async route => {
    const { pathname } = new URL(route.request().url());
    const asset = staticAsset(pathname);
    if (asset) return route.fulfill(asset);
    const board = pathname.endsWith('/board');
    const answer = () => route.fulfill({ contentType: 'application/json',
      body: JSON.stringify(board ? { items: [], slots: {}, places: [] } : {}) });
    if (board) { boards++; if (hold) { held.push(answer); return undefined; } }
    return answer();
  });
  await page.goto('http://console.test/');
  await page.waitForFunction(() => state.lastSync);
  hold = true;
  const start = boards;
  for (let i = 0; i < 4; i++) { await page.clock.runFor(8000); await new Promise(r => setTimeout(r, 100)); }
  assert.equal(boards - start, 1, 'one unanswered poll at a time');
  hold = false;
  await Promise.all(held.map(answer => answer()));
  await new Promise(r => setTimeout(r, 200));
  await page.clock.runFor(8000);
  await new Promise(r => setTimeout(r, 200));
  assert.equal(boards - start, 2, 'polling resumes after the answer');
});

test('an unchanged board still tells an open pull page to read itself again', async (t) => {
  const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM);
  const page = await browser.newPage({ locale: 'ja-JP' });
  let polls = 0, reads = 0;
  await page.route('http://console.test/**', async route => {
    const { pathname } = new URL(route.request().url());
    const asset = staticAsset(pathname);
    if (asset) return route.fulfill(asset);
    let data = {};
    if (pathname.endsWith('/pages/goals/board')) {
      reads++;
      data = { sig: `b${reads}`, board: { schema: 1, sections: [] } };
    } else if (pathname.endsWith('/console/api/board')) {
      polls++;
      const pages = [{ slug: 'goals', title: 'Goals', kind: 'board', pull: true, board_version: String(polls) }];
      data = polls === 1 ? { items: [], slots: {}, places: [], pages, sig: 'S' } : { unchanged: true, sig: 'S', pages };
    }
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify(data) });
  });
  await page.goto('http://console.test/');
  await page.waitForFunction(() => state.lastSync);
  await page.evaluate(() => setView(window.ConsoleBoards.keyOf('goals')));
  await page.waitForTimeout(300);
  const before = reads;
  await page.evaluate(() => refresh());
  await page.waitForTimeout(300);
  assert.equal(reads, before + 1);
});
