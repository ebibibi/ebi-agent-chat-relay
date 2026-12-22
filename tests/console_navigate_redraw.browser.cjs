// Going to another view's address works even when the Console redraws at that very moment.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_navigate_redraw.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

async function consoleAt(t, hash) {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport:{width:1280,height:800}});
  await routeConsole(page, (route, {pathname: p}) => route.fulfill({
    json:p.endsWith('/board') ? {items:[],slots:{},places:[]} : {}}));
  await page.goto(`http://console.test/?lang=en${hash}`);
  await page.waitForFunction(() => state.boardAllDone !== undefined && document.querySelector('#nav button'));
  return page;
}
const settled = page => page.evaluate(() => new Promise(resolve => setTimeout(
  () => resolve([location.hash, state.view]), 200)));

test('redraws before the browser reports the new address do not undo the move', async t => {
  const page = await consoleAt(t, '#goals');
  await page.evaluate(() => { location.hash = '#focus'; render(); render(); });
  assert.deepEqual(await settled(page), ['#focus', 'focus']);
  await page.evaluate(() => { location.hash = '#goals'; render(); });
  assert.deepEqual(await settled(page), ['#goals', 'goals']);
});

test('the address still follows the view, at once', async t => {
  const page = await consoleAt(t, '#goals');
  assert.equal(await page.evaluate(() => { setView('done'); return location.hash; }), '#done');
});

test('an address that leads nowhere is corrected', async t => {
  const page = await consoleAt(t, '#focus');
  await page.evaluate(() => { history.pushState(null, '', '#nowhere'); render(); });
  assert.deepEqual(await settled(page), ['#focus', 'focus']);
});
