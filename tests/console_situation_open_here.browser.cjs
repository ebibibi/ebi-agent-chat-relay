// A review card with nothing attached says "open the thread to check it there". Shown inside
// that very thread (the conversation and the panel beside it), the button opened the thread
// that was already open, so a tap did nothing. There the card carries its answer buttons.
// On the secretary home, with no thread open, it still sends the person to the thread.
// Run: NODE_PATH=<dir with playwright> node tests/console_situation_open_here.browser.cjs
const {runBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');
const assert = require('node:assert/strict');
const fixture = (id, title) => ({id, title, parent_id: null, status: 'waiting', thread_id: id.slice(1),
  bucket: 'me', running: false, priority: 2, focus: 100, last_activity_at: '2026-12-26T02:00:00Z'});
const items = [fixture('t61', 'ドット絵の見本'), fixture('t62', 'ほかのスレッド')];
const card = {request_id: 71, id: 't61', thread_id: '61', item_title: items[0].title, kind: 'review', origin: 'mark',
  reasons: [], since: '2026-12-26T01:00:00Z', place: null, parent_id: null, files: [], material: 'none',
  card: {title: 'ドット絵の見本を確認する', context: '要項アプリに入れる前の見本。',
    options: [{label: '本体に入れる', effect: '担当スレッドへ渡す', recommended: true},
      {label: '作り直す', effect: '見本を直す', recommended: false}], deadline: '急ぎではない'},
  detail: {}};
const secretary = {decide: [], decide_more: 0, review: [card], review_more: 0, unexplained: [], unexplained_more: 0,
  working: [], working_more: 0, done_today: [], calm: false};
runBrowser(async browser => {
  const page = await browser.newPage({viewport: {width: 1440, height: 900}, locale: 'ja-JP'});
  const errors = [], sent = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await routeConsole(page, async (route, {pathname}) => {
    let data = {};
    if (pathname.endsWith('/reply')) { sent.push(route.request().postDataJSON()); data = {delivery: 'queued'}; }
    else if (pathname.endsWith('/secretary/events')) return route.fulfill({status: 204, body: ''});
    else if (pathname.endsWith('/situation')) data = {situation: null, waits: []};
    else if (pathname.endsWith('/board')) data = {items, slots: {}, places: [], secretary};
    else if (pathname.endsWith('/messages')) data = {messages: [{id: 1, kind: 'agent', author: 'AI', content: '見本を作りました。', created_at: '2026-12-26T01:00:00Z'}]};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  }, 'image/svg+xml');
  await page.goto('http://console.test/');
  await page.evaluate(() => { localStorage.setItem('lang', 'ja'); localStorage.removeItem('situationHidden'); });
  await page.reload();
  await page.waitForFunction(() => typeof state !== 'undefined' && state.items.length === 2);

  // The secretary home, no thread open: the card still sends the person to the thread.
  await page.goto('http://console.test/#secretary');
  const home = page.locator('.sec-review .sec-card.no-material');
  await home.waitFor();
  assert.equal(await home.getByRole('button', {name: /スレッドを開いて確認する/}).count(), 1);

  // Inside the thread: no button that reopens it, the answer buttons instead.
  await page.evaluate(() => openItem('t61'));
  const inline = page.locator('#msgs .sec-card');
  await inline.waitFor();
  assert.equal(await page.locator('#msgs .no-material, #d-side .no-material').count(), 0,
    'the open thread is not sent to itself');
  await inline.getByRole('button', {name: '本体に入れる'}).click();
  await page.locator('#msgs .sec-card.sent').waitFor({state: 'attached'});
  assert.equal(sent.length, 1);
  assert.equal(sent[0].request_id, 71);
  assert.deepEqual(errors, []);
  await page.close();
  return 'A card with nothing attached is answered inside its own thread: passed';
});
