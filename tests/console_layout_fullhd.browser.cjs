// Run with Playwright installed: node --test tests/console_layout_fullhd.browser.cjs
// FullHD and FullHD at 125% / 150% scaling (1920 / 1536 / 1280 CSS px) give the open thread
// the larger share instead of the list; 4K keeps its proportions; a width the person dragged
// still wins; the menu can be folded away and comes back with ☰.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../claude_discord/console/static');

async function open(t, viewport, { storage = {}, ...opts } = {}) {
  const browser = await chromium.launch({ headless: true,
    executablePath: process.env.CONSOLE_TEST_CHROMIUM, args: ['--no-sandbox'] });
  t.after(() => browser.close());
  const page = await browser.newPage({ viewport, locale: 'ja-JP', ...opts });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.addInitScript((s) => {
    if (sessionStorage.getItem('seeded')) return;
    sessionStorage.setItem('seeded', '1');
    for (const [k, v] of Object.entries(s)) localStorage.setItem(k, v);
  }, storage);
  await page.route('http://console.test/**', async route => {
    const pathname = new URL(route.request().url()).pathname;
    if (pathname === '/' || pathname.startsWith('/static/')) {
      const file = pathname === '/' ? 'index.html' : path.basename(pathname);
      return route.fulfill({ body: fs.readFileSync(path.join(root, file)),
        contentType: file.endsWith('.js') ? 'text/javascript' :
          file.endsWith('.css') ? 'text/css' : 'text/html' });
    }
    const item = { id: 'c1', thread_id: '1', title: 'Thread', status: 'idle', running: false,
      bucket: 'idle', priority: 2 };
    const data = pathname.endsWith('/board') ? { items: [item], slots: {}, places: [] } :
      pathname.endsWith('/messages') ? { messages: [] } : {};
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify(data) });
  });
  await page.goto('http://console.test/#focus/c1');
  await page.waitForSelector('#reply');
  return { page, errors };
}

const box = (page, sel) => page.locator(sel).evaluate(n => {
  const r = n.getBoundingClientRect();
  return { x: r.x, width: r.width };
});

for (const [width, height] of [[1920, 1080], [1536, 864], [1280, 720]]) {
  test(`${width}px: the open thread gets more room than the list`, async (t) => {
    const { page, errors } = await open(t, { width, height });
    const list = await box(page, '.list-pane');
    const detail = await box(page, '#detail');
    assert.ok(list.width >= 440 && list.width <= 541, `list ${list.width}`);
    assert.ok(detail.width > list.width, `detail ${detail.width} vs list ${list.width}`);
    // The list header never wraps its buttons into a column.
    const tall = await page.locator('.list-head').evaluate(n => n.getBoundingClientRect().height);
    assert.ok(tall < 60, `list header ${tall}px tall`);
    assert.deepEqual(errors, []);
  });
}

test('4K keeps the 46% detail pane', async (t) => {
  const { page, errors } = await open(t, { width: 3840, height: 2160 });
  const detail = await box(page, '#detail');
  assert.ok(Math.abs(detail.width - 3840 * 0.46) < 2, `detail ${detail.width}`);
  // Tall enough: the hint for selecting several rows stays.
  assert.equal(await page.locator('#bulk-bar').isVisible(), true);
  assert.deepEqual(errors, []);
});

test('a dragged detail width still wins at FullHD', async (t) => {
  const { page, errors } = await open(t, { width: 1920, height: 1080 },
    { storage: { columns: JSON.stringify({ detail: 700 }) } });
  assert.equal(Math.round((await box(page, '#detail')).width), 700);
  assert.deepEqual(errors, []);
});

test('short window: the idle bulk hint is hidden and comes back on selection', async (t) => {
  const { page, errors } = await open(t, { width: 1536, height: 864 });
  assert.equal(await page.locator('#bulk-bar').isVisible(), false);
  await page.locator('.row .row-check, .row input[type=checkbox]').first().check();
  await page.locator('#bulk-bar').waitFor({ state: 'visible' });
  assert.deepEqual(errors, []);
});

test('the menu folds away, is remembered, and ☰ brings it back', async (t) => {
  const { page, errors } = await open(t, { width: 1536, height: 864 });
  const before = await box(page, '#detail');
  assert.equal(await page.locator('#nav-toggle').isVisible(), false);
  await page.getByRole('button', { name: 'メニューを畳む' }).click();
  assert.equal((await box(page, '#nav')).width, 0);
  assert.equal((await box(page, '.list-pane')).x, 0);
  assert.ok((await box(page, '#detail')).width > before.width + 150, 'the detail pane takes the room');
  assert.equal(await page.locator('#nav-toggle').isVisible(), true);
  assert.equal(await page.locator('.col-resize-nav').isVisible(), false);

  await page.reload();
  await page.waitForSelector('#reply');
  assert.equal((await box(page, '#nav')).width, 0, 'remembered across a reload');

  await page.locator('#nav-toggle').click();
  assert.equal((await box(page, '#nav')).width, 220);
  assert.equal(await page.locator('#nav-toggle').isVisible(), false);
  assert.equal(await page.evaluate(() => localStorage.getItem('navCollapsed')), '0');
  assert.deepEqual(errors, []);
});

test('phone: no fold button, ☰ still opens the drawer', async (t) => {
  const { page, errors } = await open(t, { width: 390, height: 844 },
    { isMobile: true, hasTouch: true, storage: { navCollapsed: '1' } });
  assert.equal(await page.locator('.nav-fold').isVisible(), false);
  await page.evaluate(() => closeItem?.());
  await page.locator('#nav-toggle').click();
  assert.ok(await page.locator('#nav').evaluate(n => n.classList.contains('open')));
  assert.deepEqual(errors, []);
});
