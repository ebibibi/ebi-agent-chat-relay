// The phone menu drawer closes from its ✕ button and from a tap on the dimmed list beside it;
// that tap must not open the row under it.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const path = require('node:path');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');
const root = path.resolve(__dirname, '../claude_discord/console/static');

const board = {
  items:[{id:'t1',thread_id:'1',title:'Phone conversation',status:'idle',bucket:'idle'}],
  slots:{},places:[]
};

test('phone menu closes from ✕ and from a tap beside it', async t => {
  const browser = await chromium.launch({env:{HOME:process.env.HOME,PATH:process.env.PATH}});
  t.after(() => browser.close());
  const page = await browser.newPage({viewport:{width:390,height:844},isMobile:true,
    hasTouch:true,locale:'ja-JP',serviceWorkers:'block',offline:true});
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.context().route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin !== 'https://console.test' || route.request().method() !== 'GET') return route.abort();
    const name = url.pathname;
    if (name === '/') return route.fulfill({path:path.join(root,'index.html')});
    if (/^\/static\/[\w.-]+\.(js|css|svg|png)$/.test(name))
      return route.fulfill({path:path.join(root,path.basename(name))});
    return route.fulfill({json:name === '/console/api/board' ? board : {}});
  });
  await page.goto('https://console.test/?lang=ja#idle');
  await page.waitForFunction(() => state.items.length > 0);
  const opened = () => page.waitForFunction(() => {
    const r = document.getElementById('nav').getBoundingClientRect();
    return r.left >= 0;
  });
  const closed = () => page.waitForFunction(() => {
    const r = document.getElementById('nav').getBoundingClientRect();
    return !document.querySelector('#nav.open') && r.right <= 0;
  });

  await page.locator('#nav-toggle').tap();
  await opened();
  const close = page.locator('#nav .nav-fold');
  assert.equal(await close.getAttribute('aria-label'), 'メニューを閉じる');
  const box = await close.boundingBox();
  assert.ok(box.width >= 44 && box.height >= 44, `tap target ${box.width}x${box.height}`);
  await close.tap();
  await closed();
  assert.equal(await page.evaluate(() => localStorage.getItem('navCollapsed')), null);

  // The row sits under the dimmed area on the right of the open drawer.
  await page.locator('#nav-toggle').tap();
  await opened();
  const row = await page.locator('.row').first().boundingBox();
  await page.touchscreen.tap(370, row.y + row.height / 2);
  await closed();
  assert.equal(await page.locator('#detail').isHidden(), true);
  assert.equal(await page.evaluate(() => state.open), null);

  // With the drawer closed, the same tap opens the row as before.
  await page.touchscreen.tap(370, row.y + row.height / 2);
  await page.waitForFunction(() => state.open === 't1');
  assert.deepEqual(errors, []);
});

test('a menu left open when the window becomes wide does not swallow the next click', async t => {
  const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM);
  const page = await browser.newPage({viewport:{width:810,height:1080}, locale:'en-US'});
  page.setDefaultTimeout(4000);
  await routeConsole(page, (route, {pathname}) =>
    route.fulfill({json: pathname.endsWith('/board') ? board : {}}));
  await page.goto('http://console.test/#idle');
  await page.locator('.row').first().waitFor();
  await page.locator('#nav-toggle').click();
  await page.setViewportSize({width:1080,height:810});  // a tablet turned to landscape
  await page.locator('.row button.title').first().click();
  await page.waitForFunction(() => state.open === 't1');
});
