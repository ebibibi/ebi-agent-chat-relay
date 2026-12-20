// Each test gets a fresh board, its own completion requests and its own error checks.
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

const fixture = (id, extra = {}) => ({id, title: `Thread ${id}`, thread_id: id,
  status: 'idle', bucket: 'idle', priority: 2, ...extra});

async function setup(t, items, {mockClipboard = false} = {}) {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport:{width:1440,height:900}});
  page.setDefaultTimeout(4000);
  const app = {items, requests: [], fail: new Set(), gate: null};
  if (mockClipboard) {
    await page.addInitScript(() => Object.defineProperty(navigator, 'clipboard', {value: {writeText: async text => {window.copied = text;}}}));
  }

  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  t.after(() => assert.deepEqual(errors, []));

  await routeConsole(page, async (route, {pathname}) => {
    const done = pathname.match(/\/items\/([^/]+)\/done$/);
    if (done) {
      const id = decodeURIComponent(done[1]);
      app.requests.push(id);
      if (app.gate) await app.gate;
      if (app.fail.has(id)) {
        return route.fulfill({
          status: 503, contentType: 'application/json', body: JSON.stringify({error: 'Please retry'}),
        });
      }
      app.items = app.items.map(i => i.id === id ? {...i,bucket:'done',status:'done'} : i);
    }
    const data = pathname.endsWith('/board') ? {items:app.items,slots:{},places:[]} :
      pathname.endsWith('/messages') ? {messages:[]} : {};
    await route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
  });

  await page.goto('http://console.test/?lang=en');
  await page.waitForFunction(() => state.items.length > 0);
  await page.evaluate(() => setView('idle'));

  app.page = page;
  app.row = id => page.locator(`.row[data-item-id="${id}"]`).last();
  app.selected = () => page.locator('.bulk-check:checked').evaluateAll(nodes =>
    [...new Set(nodes.map(n => n.closest('.row').dataset.itemId))]);
  return app;
}

function setupWithClipboard(t, items) {
  return setup(t, items, {mockClipboard: true});
}

module.exports = {fixture, setup, setupWithClipboard};
