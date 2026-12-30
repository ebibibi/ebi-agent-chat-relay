const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

test('only built-in status and menu symbols switch to SVG, even after a redraw', async t => {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({locale: 'en-US'});
  const title = '❓ Keep this title 🧭';
  const note = '⚙️ Keep this message 🎯';
  const items = [{id: 't1', title, note, status: 'waiting', bucket: 'me', priority: 2}];
  let enabled = false;
  await routeConsole(page, async (route, {pathname, request}) => {
    if (pathname.endsWith('/preview/fluent')) {
      if (request.method() === 'POST') enabled = request.postDataJSON().enabled;
      return route.fulfill({json: {enabled, store: true}});
    }
    return route.fulfill({json: pathname.endsWith('/board') ? {items} : {}});
  });
  await page.goto('http://console.test/#me');
  const status = page.locator('.row .st').first();
  await status.waitFor();
  const name = await status.getAttribute('aria-label');
  assert.ok(name);
  assert.equal(await status.textContent(), '❓');
  await page.locator('.row button.title').first().click();
  await page.locator('#nav-settings-toggle').click();
  await page.locator('.nav-devpreview-btn').click();
  const toggle = page.locator('#dp-fluent');
  await toggle.click();
  await page.waitForSelector('html.preview-fluent');
  await page.evaluate(() => render());
  assert.equal(await status.getAttribute('aria-label'), name);
  assert.equal(await status.locator('svg[aria-hidden=true]').count(), 1);
  assert.ok(await page.locator('#nav-views svg.fluent-icon').count());
  // As an icon ⚙️ is the running status, so the settings entries keep the gear.
  assert.equal(await page.locator('#nav-settings-toggle > span').first().textContent(), '⚙️ Settings');
  assert.match(await page.locator('#social-settings').textContent(), /^⚙️ /);
  assert.ok((await page.locator('.row button.title').first().textContent()).includes(title));
  assert.ok((await page.locator('#msgs').textContent()).includes(note));
  assert.equal(await page.locator('#msgs .fluent-icon, .row button.title .fluent-icon').count(), 0);
  await toggle.click();
  await page.waitForSelector('html:not(.preview-fluent)');
  assert.deepEqual(await page.evaluate(() => ["--fluent-person", "--fluent-bot"].map(
    key => document.documentElement.style.getPropertyValue(key))), ["", ""]);
  assert.equal(await status.textContent(), '❓');
  assert.equal(await page.locator('svg.fluent-icon').count(), 0);
});

test('the live status, workspace path and thread notes heading switch to SVG too', async t => {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({locale: 'ja-JP'});
  const items = [{id: 't1', title: 'Work', status: 'running', bucket: 'me', priority: 2, running: true, thread_id: '1'}];
  let enabled = true;
  await routeConsole(page, async (route, {pathname, request}) => {
    if (pathname.endsWith('/preview/fluent')) {
      if (request.method() === 'POST') enabled = request.postDataJSON().enabled;
      return route.fulfill({json: {enabled, store: true}});
    }
    if (pathname.endsWith('/live')) {
      return route.fulfill({json: {running: true, live: {status: 'hook', activities: [], can_stop: false}}});
    }
    return route.fulfill({json: pathname.endsWith('/board') ? {items} : {}});
  });
  await page.goto('http://console.test/#me');
  await page.waitForSelector('html.preview-fluent');
  await page.locator('.row button.title').first().click();
  const live = page.locator('.live-status');
  await live.waitFor();
  assert.equal(await live.locator('svg.fluent-icon').count(), 1);
  assert.ok((await live.textContent()).includes('作業中'));
  // Every symbol these three places can show has a drawing.
  const missing = await page.evaluate(() => ['💭', '📖', '✏️', '⌨️', '🌐', '🔧', '🪝', '🗜️', '⏳', '⚠️', '⚙️',
    '🗂️', '📝'].filter(s => !(consoleIcon(s) instanceof SVGElement)));
  assert.deepEqual(missing, []);
});
