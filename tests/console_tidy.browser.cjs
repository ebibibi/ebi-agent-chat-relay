// Run with Playwright installed: node --test tests/console_tidy.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

const thread = (id, bucket = 'idle') => ({id, title: `Thread ${id}`, thread_id: id, status: bucket, bucket, priority: 2});
const row = (id, outcome, extra = {}) => ({id, title: `Thread ${id}`, outcome, code: null, reason: '', left: '', next: '', ...extra});

async function setup(t, {view = 'idle', available = true, run = null, viewport = {width: 1280, height: 850}, lang = 'en'} = {}) {
  const page = await (await launchBrowser(t)).newPage({viewport});
  page.setDefaultTimeout(4000);
  const app = {page, run, posts: [], dialogs: [],
    items: [thread('a'), thread('b'), thread('c'), thread('k', 'candidate')]};
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('dialog', d => { app.dialogs.push(d.message()); d.accept(); });
  t.after(() => assert.deepEqual(errors, []));
  await routeConsole(page, async (route, {pathname}) => {
    const req = route.request(), method = req.method();
    let data = {};
    if (pathname.endsWith('/tidy')) {
      if (method === 'POST') {
        const body = req.postDataJSON();
        app.posts.push(['tidy', body]);
        app.run = {id: 'r1', state: 'running', threads: body.ids.map(id => row(id, 'pending'))};
      }
      if (method === 'DELETE') { app.posts.push(['stop']); app.run = {...app.run, state: 'stopped'}; }
      data = {available, run: app.run};
    } else if (pathname.endsWith('/board')) data = {items: app.items, slots: {}, places: []};
    else if (pathname.endsWith('/messages')) data = {messages: []};
    else if (method === 'POST') {
      const [, id, action] = pathname.match(/\/items\/([^/]+)\/(\w+)$/) || [];
      if (id) {
        app.posts.push([action, id, req.postDataJSON()]);
        const bucket = {done: 'done', reopen: 'idle', reply: 'ai'}[action];
        app.items = app.items.map(i => i.id === id ? {...i, bucket, status: bucket} : i);
      }
    }
    await route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto(`http://console.test/?lang=${lang}`);
  await page.waitForFunction(() => state.items.length > 0);
  await page.evaluate(v => setView(v), view);
  return app;
}
const result = () => ({id: 'r1', state: 'finished', threads: [
  row('a', 'closed', {reason: 'Answered'}),
  row('b', 'attention', {reason: 'Asked', left: 'The invoice was not sent', next: 'Send the invoice'}),
  row('c', 'blocked', {code: 'decision'})]});

test('stopped threads: one press starts the check, shows progress and then what is left', async t => {
  const app = await setup(t);
  await app.page.locator('#bulk-bar .bulk-tidy').click();
  assert.match(app.dialogs[0], /3 threads/);
  assert.deepEqual(app.posts, [['tidy', {ids: ['a', 'b', 'c'], lang: 'en'}]]);
  const dialog = app.page.locator('.tidy-dialog');
  assert.match(await dialog.innerText(), /0 of 3 checked/);
  app.items = app.items.map(i => i.id === 'a' ? {...i, bucket: 'done', status: 'done'} : i);
  app.run = result();
  await dialog.locator('.tidy-attention').waitFor();
  assert.match(await dialog.locator('.tidy-attention').innerText(), /The invoice was not sent\s+Next: Send the invoice/);
  assert.doesNotMatch(await dialog.innerText(), /null|undefined/);
  assert.equal(await dialog.locator('.tidy-closed').getAttribute('open'), null);
  await dialog.locator('.tidy-blocked summary').click();
  assert.match(await dialog.locator('.tidy-blocked').innerText(), /a decision or review waits for you/);
  await dialog.locator('.tidy-continue').click();
  await dialog.locator('.tidy-clean').waitFor();
  assert.deepEqual(app.posts.at(-1), ['reply', 'b', {text: 'Please continue. Still left: The invoice was not sent'}]);
  await dialog.locator('.tidy-closed summary').click();
  await dialog.locator('.tidy-reopen').click();
  await dialog.locator('.tidy-closed').waitFor({state: 'detached'});
  assert.deepEqual(app.posts.at(-1), ['reopen', 'a', {}]);
});

test('candidates get the same button beside the other two, and an earlier result is one tap away', async t => {
  const app = await setup(t, {view: 'candidate', run: result()});
  const bar = app.page.locator('#bulk-bar');
  await bar.locator('.bulk-tidy-last').click();
  assert.match(await app.page.locator('.tidy-dialog').innerText(), /The invoice was not sent/);
  await app.page.keyboard.press('Escape');
  assert.equal(await bar.locator('.bulk-review, .bulk-candidates').count(), 2);
  await bar.locator('.bulk-tidy').click();
  assert.deepEqual(app.posts, [['tidy', {ids: ['k'], lang: 'en'}]]);
  await app.page.locator('.tidy-stop').click();
  await app.page.getByText('Stopped early').waitFor();
});

test('without a model there is no button; on a phone the result fits the screen', async t => {
  const none = await setup(t, {available: false});
  await none.page.waitForTimeout(200);
  assert.equal(await none.page.locator('.bulk-tidy').count(), 0);
  const phone = await setup(t, {run: result(), viewport: {width: 390, height: 844}, lang: 'ja'});
  await phone.page.evaluate(() => window.ConsoleTidy.show());
  const box = await phone.page.locator('.tidy-dialog').boundingBox();
  assert.ok(box.x >= 0 && box.x + box.width <= 390);
  assert.match(await phone.page.locator('.tidy-dialog').innerText(), /やり残しがありそう \(1\)/);
  if (process.env.SHOT) await phone.page.screenshot({path: `${process.env.SHOT}/phone.png`});
});
