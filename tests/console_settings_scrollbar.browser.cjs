// Opening Settings makes the menu scroll. Where a scrollbar takes room (Windows), the menu's rows
// must not get narrower when it appears, and the product name must stay whole beside it.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_settings_scrollbar.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

for (const fluent of [false, true]) {
  test(`opening Settings keeps the menu rows' width with visible scrollbars (fluent ${fluent})`, {timeout: 60000}, async (t) => {
    const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM, {scrollbars: true});
    const page = await browser.newPage({viewport: {width: 1440, height: 800}, locale: 'ja-JP'});
    const json = (route, data) => route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
    await routeConsole(page, async (route, {pathname: p}) => {
      if (p.endsWith('/preview/fluent')) return json(route, {enabled: fluent, store: true});
      if (p.endsWith('/board')) return json(route, {items: [], slots: {running: 2, max: 3}, places: [], pages: []});
      return json(route, {});
    });
    await page.goto('http://console.test/');
    await page.locator('#nav-settings-toggle').waitFor();
    const measure = () => page.evaluate(() => {
      const nav = document.getElementById('nav');
      const name = nav.querySelector('.brand-name');
      return {inner: nav.clientWidth, row: document.getElementById('nav-settings-toggle').getBoundingClientRect().width,
        scrolls: nav.scrollHeight > nav.clientHeight, nameCut: name.scrollWidth > name.clientWidth};
    });
    const before = await measure();
    await page.locator('#nav-settings-toggle').click();
    await page.locator('#nav-settings-body').waitFor();
    const after = await measure();
    assert.ok(after.scrolls, 'the open Settings menu should overflow for this check to mean anything');
    assert.equal(after.inner, before.inner, 'the menu got narrower when Settings opened');
    assert.equal(after.row, before.row, 'the Settings row got narrower when it opened');
    assert.ok(!before.nameCut && !after.nameCut, 'the product name is cut off beside the scrollbar gutter');
  });
}
