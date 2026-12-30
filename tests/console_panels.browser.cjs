// Run with Playwright installed: node --test tests/console_panels.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {staticAsset} = require('./console_static.cjs');

for (const width of [390, 1280]) test(`Console dialogs keep focus and placement at ${width}px`, async t => {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport: {width, height: 800}});
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.route('http://console.test/**', route => {
    const p = new URL(route.request().url()).pathname;
    const asset = staticAsset(p);
    if (asset) return route.fulfill(asset);
    const defaults = {enabled: true, store: true, backends: ['claude'], max_children: 5};
    const json = p.endsWith('/board') ? {items: [], slots: {}, places: [], pages: [{slug: 'list', title: 'List', open_count: 0}]}
      : p.endsWith('/cards') ? {cards: []} : p.includes('/defaults') ? defaults : {};
    return route.fulfill({json});
  });
  await page.goto('http://console.test/?lang=en');
  await page.waitForFunction(() => document.querySelector('.nav-followup') && document.querySelector('.nav-page'));
  for (const [id, open] of [
    ['page-panel', () => ConsolePages.show('list')],
    ['switch-panel', () => ConsoleSwitches.show()],
    ['devpreview-panel', () => ConsoleDevPreview.show()],
  ]) {
    const dialog = page.locator('#' + id);
    await page.evaluate(open);
    assert.equal(await dialog.evaluate(el => document.activeElement === el && el.getAttribute('aria-modal') === 'true'), true);
    await page.keyboard.press('Escape');
    assert.equal(await dialog.isHidden(), true);
    await page.evaluate(open);
    await dialog.evaluate(el => el.click());
    assert.equal(await dialog.evaluate(el => el.hidden), true);
  }

  // Pin the button near the lower right edge. Only the backend picker flips above it.
  const picker = page.locator('.backend-picker');
  for (const selector of ['.nav-backend', '.nav-parent-mode:not(.nav-followup)', '.nav-followup']) {
    await page.locator(selector).first().evaluate(el => {
      el.getBoundingClientRect = () => ({top: 720, bottom: 750, left: innerWidth - 40});
      el.click();
    });
    await picker.locator('.bp-head').waitFor();
    const [top, left, height, w] = await picker.evaluate(el => [parseFloat(el.style.top), parseFloat(el.style.left), el.offsetHeight, el.offsetWidth]);
    assert.equal(top, Math.max(8, (selector === '.nav-backend' ? 714 : 792) - height));
    assert.equal(left, Math.max(8, width - w - 8));
    if (selector === '.nav-backend') await page.keyboard.press('Escape');
    else if (selector === '.nav-followup') await page.locator('body').evaluate(el => el.click());
    else await picker.locator('.icon-btn').click();
    assert.equal(await picker.count(), 0, `${selector} is still open after it was dismissed`);
  }

  // No timer may pass between opening and dismissing, so each step runs in one task (#2768).
  for (const selector of ['.nav-backend', '.nav-parent-mode:not(.nav-followup)', '.nav-followup']) {
    const result = await page.locator(selector).first().evaluate(async el => {
      const count = () => document.querySelectorAll('.backend-picker').length;
      // False when a listener called preventDefault, which is how a picker swallows Escape.
      const escape = () => document.body.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true, cancelable: true}));
      const seen = {};
      el.click(); seen.opened = count();
      escape(); seen.afterEscape = count();
      el.click(); document.body.click(); seen.afterOutsideClick = count();
      // The backend picker has no close button until its catalog arrives.
      el.click();
      const button = document.querySelector('.backend-picker .icon-btn');
      if (button) button.click(); else escape();
      await new Promise(done => setTimeout(done, 20));
      seen.escapeIsFree = escape();
      return seen;
    });
    assert.deepEqual(result, {opened: 1, afterEscape: 0, afterOutsideClick: 0, escapeIsFree: true}, selector);
  }
  assert.deepEqual(errors, []);
});
