// A conversation that was just started opens at once, whatever board requests are under way.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_open_new.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

const NEW = {id:'t1',thread_id:'1',title:'Just started',status:'idle',bucket:'idle',priority:2,tags:[]};

async function consoleWith(t, server) {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport:{width:1280,height:800}});
  page.setDefaultTimeout(4000);  // Shorter than the board's own poll (8 s): waiting for it fails.
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  t.after(() => assert.deepEqual(errors, []));
  await routeConsole(page, async (route, {pathname: p}) => {
    let data = {};
    if (p.endsWith('/board')) {
      const items = [...server.items];  // as they were when the request came in
      await server.hold;
      data = {items,slots:{},places:[]};
    } else if (p.endsWith('/messages')) data = {messages:[{id:'1',author:'AI',content:'Here is a plan',is_bot:true}]};
    else if (p.endsWith('/live')) data = {running:false};
    return route.fulfill({json:data});
  });
  await page.goto('http://console.test/?lang=en#done');  // like Goals, this view reads every item
  await page.waitForFunction(() => state.boardAllDone === true);
  return page;
}

test('a conversation the board does not know yet opens without waiting for the next poll', async t => {
  const server = {items:[]};
  const page = await consoleWith(t, server);
  server.items = [NEW];
  await page.evaluate(() => { openItem('t1'); });
  await page.locator('#msgs').getByText('Here is a plan').waitFor();
});

test('a board answer older than the conversation neither closes nor drops it', async t => {
  const server = {items:[]};
  const page = await consoleWith(t, server);
  let release;
  server.hold = new Promise(resolve => { release = resolve; });
  const asked = page.waitForRequest(r => r.url().includes('/api/board'));
  await page.evaluate(() => { window.older = refresh(); });
  await asked;
  await page.waitForTimeout(100);
  server.hold = null;
  server.items = [NEW];
  await page.evaluate(() => { openItem('t1'); });
  await page.locator('#msgs').getByText('Here is a plan').waitFor();
  release();
  await page.evaluate(() => window.older);
  assert.deepEqual(await page.evaluate(() => [state.open, state.byId.has('t1')]), ['t1', true]);
});

test('an older answer that arrives first does not close the conversation being opened', async t => {
  const server = {items:[]};
  const page = await consoleWith(t, server);
  let first, second;
  server.hold = new Promise(resolve => { first = resolve; });
  await page.evaluate(() => { window.older = refresh(); });
  await page.waitForTimeout(150);
  server.items = [NEW];
  server.hold = new Promise(resolve => { second = resolve; });
  await page.evaluate(() => { openItem('t1'); });
  await page.waitForTimeout(150);
  first();
  await page.evaluate(() => window.older);
  second();
  await page.locator('#msgs').getByText('Here is a plan').waitFor();
});
