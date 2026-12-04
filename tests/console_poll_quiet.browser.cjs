// Run with Playwright installed: node --test tests/console_poll_quiet.browser.cjs
// The open thread's polls stay quiet when nothing can change: an idle thread asks /live
// every 8 s instead of every 2 s, a hidden tab asks nothing, and the transcript is
// re-sent only when it changed (the server answers "unchanged" to the held signature).
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../claude_discord/console/static');

async function open(t, { running }) {
  const browser = await chromium.launch({ headless: true,
    executablePath: process.env.CONSOLE_TEST_CHROMIUM, args: ['--no-sandbox'] });
  t.after(() => browser.close());
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, locale: 'ja-JP' });
  const calls = { live: 0, messages: [], errors: [] };
  page.on('pageerror', e => calls.errors.push(e.message));
  const messages = [{ id: '1', is_bot: false, content: 'Plan Sunday', kind: 'message' },
    { id: '2', is_bot: true, content: 'Here is the plan', kind: 'message' }];
  await page.route('http://console.test/**', async route => {
    const url = new URL(route.request().url());
    const pathname = url.pathname;
    if (pathname === '/' || pathname.startsWith('/static/')) {
      const file = pathname === '/' ? 'index.html' : path.basename(pathname);
      return route.fulfill({ body: fs.readFileSync(path.join(root, file)),
        contentType: file.endsWith('.js') ? 'text/javascript' :
          file.endsWith('.css') ? 'text/css' : 'text/html' });
    }
    const item = { id: 'c1', thread_id: '1', title: 'A task', status: running ? 'running' : 'idle',
      running, bucket: running ? 'ai' : 'idle', priority: 2 };
    let data = {};
    if (pathname.endsWith('/board')) data = { items: [item], slots: {}, places: [] };
    else if (pathname.endsWith('/live')) {
      calls.live++;
      data = { running, live: running ? { can_stop: true, activities: [] } : null };
    } else if (pathname.endsWith('/messages')) {
      const since = url.searchParams.get('since');
      calls.messages.push(since);
      data = since === 'S1' ? { unchanged: true, sig: 'S1' } : { messages, sig: 'S1' };
    }
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify(data) });
  });
  await page.goto('http://console.test/');
  await page.waitForFunction(() => state.items.length === 1);
  await page.evaluate(() => { setView(state.items[0].running ? 'ai' : 'idle'); return openItem('c1'); });
  return { page, calls };
}

test('an idle open thread asks /live every 8 s, not every 2 s', async (t) => {
  const { page, calls } = await open(t, { running: false });
  await page.waitForTimeout(500);
  const start = calls.live;
  await page.waitForTimeout(8500);
  // Every 2 s would be four or five requests in this window.
  assert.ok(calls.live - start <= 2, `idle /live requests: ${calls.live - start}`);
  assert.deepEqual(calls.errors, []);
});

test('a hidden tab stops asking /live and asks again when shown', async (t) => {
  const { page, calls } = await open(t, { running: true });
  await page.waitForTimeout(500);
  await page.evaluate(() => {
    Object.defineProperty(document, 'hidden', { configurable: true, get: () => true });
    document.dispatchEvent(new Event('visibilitychange'));
  });
  const start = calls.live;
  await page.waitForTimeout(4500);
  assert.equal(calls.live - start, 0);
  await page.evaluate(() => {
    Object.defineProperty(document, 'hidden', { configurable: true, get: () => false });
    document.dispatchEvent(new Event('visibilitychange'));
  });
  await page.waitForTimeout(300);
  assert.ok(calls.live - start >= 1);
  assert.deepEqual(calls.errors, []);
});

test('the transcript is fetched with its signature and an unchanged answer keeps it', async (t) => {
  const { page, calls } = await open(t, { running: true });
  await page.waitForFunction(() => document.querySelectorAll('#msgs .msg, #msgs [data-id]').length > 0
    || (state.messages || []).length === 2);
  await page.waitForTimeout(4500); // a running turn re-reads the transcript
  assert.equal(calls.messages[0], null);
  assert.ok(calls.messages.slice(1).length >= 1 && calls.messages.slice(1).every(s => s === 'S1'),
    JSON.stringify(calls.messages));
  assert.equal(await page.evaluate(() => state.messages.length), 2);
  assert.match(await page.locator('#msgs').textContent(), /Here is the plan/);
  assert.deepEqual(calls.errors, []);
});
