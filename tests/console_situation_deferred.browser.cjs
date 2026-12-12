// A card the person put off with "後回し" stays in its thread's panel (folded under "後回し", with
// "戻す"), instead of vanishing from beside the conversation and surviving only on the secretary
// home. It is not counted as something waiting on the person.
// Run: NODE_PATH=<dir with playwright> node tests/console_situation_deferred.browser.cjs
const { chromium } = require('playwright');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const root = require('node:path').resolve(__dirname, '../claude_discord/console/static') + '/';
const fixture = (id, title, status) => ({id, title, parent_id: null, status, thread_id: id.slice(1),
  bucket: 'me', running: false, priority: 2, focus: 100, last_activity_at: '2026-11-15T09:00:00Z'});
const items = [fixture('t41', 'tailscale を入れられない端末から Console に入る', 'waiting'), fixture('t42', 'ほかの単独スレッド', 'idle')];
const card = {request_id: 51, id: 't41', thread_id: '41', item_title: items[0].title, kind: 'waiting', origin: 'mark',
  reasons: [], since: '2026-11-15T08:00:00Z', place: null, parent_id: null, files: [], material: 'inline',
  card: {title: '一時的に公開する方式を選ぶ', context: 'Tailscale を入れられない端末から Console に入る件。後から戻せる。',
    options: [{label: 'A Cloudflare Access', effect: '今の認証のまま外から入れる', recommended: true},
      {label: 'B 見送る', effect: '何も変えない', recommended: false}], deadline: '急ぎではない'},
  detail: {about: 'a', now: 'b', ask: 'c', choices: 'd', recommendation: 'e', materials: 'f', deadline: 'g'}};
const later = {...card, request_id: 52, deferred_at: '2026-11-15T08:30:00Z',
  card: {...card.card, title: 'Buffer に登録して X をつなぐ'}};
const secretary = {deferred: [later], deferred_more: 0, decide: [card], decide_more: 0, review: [], review_more: 0, unexplained: [], unexplained_more: 0,
  working: [], working_more: 0, done_today: [], calm: false};
(async () => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  const page = await browser.newPage({viewport: {width: 1440, height: 900}, locale: 'ja-JP'});
  const errors = [], deferCalls = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.route('http://console.test/**', async (route) => {
    const pathname = new URL(route.request().url()).pathname;
    if (pathname === '/') return route.fulfill({contentType: 'text/html', body: fs.readFileSync(root + 'index.html', 'utf8')});
    if (pathname.startsWith('/static/')) {
      const file = pathname.split('/').pop();
      const type = file.endsWith('.css') ? 'text/css' : file.endsWith('.js') ? 'text/javascript' : 'image/svg+xml';
      return route.fulfill({contentType: type, body: fs.readFileSync(root + file)});
    }
    let data = {};
    if (pathname.endsWith('/defer')) { deferCalls.push([pathname, route.request().postDataJSON()]); data = {ok: true}; }
    else if (pathname.endsWith('/secretary/events')) return route.fulfill({status: 204, body: ''});
    else if (pathname.endsWith('/situation')) data = {situation: null, waits: []};
    else if (pathname.endsWith('/board')) data = {items, slots: {}, places: [], secretary};
    else if (pathname.endsWith('/messages')) data = {messages: []};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  await page.evaluate(() => { localStorage.setItem('lang', 'ja'); localStorage.removeItem('situationHidden'); });
  await page.reload();
  await page.waitForFunction(() => typeof state !== 'undefined' && state.items.length === 2);

  // Only a deferred card: the panel still appears and shows it folded under "後回し".
  secretary.decide = [];
  await page.evaluate(() => refresh && refresh());
  await page.evaluate(() => openItem('t41'));
  const asks = page.locator('#d-side .sit-section.asks');
  await asks.locator('.sit-deferred').waitFor();
  assert.match(await asks.locator('.sit-deferred > details > summary').innerText(), /後回し/);
  assert.equal(await page.locator('#d-side .sit-rail-count').count(), 0, 'a deferred card is not counted as waiting');
  // It can be brought back from here.
  await asks.locator('.sit-deferred > details > summary').click();
  assert.match(await asks.innerText(), /Buffer に登録して X をつなぐ/);
  await asks.getByRole('button', {name: '戻す'}).click();
  await page.waitForFunction(() => true);
  await page.waitForTimeout(200);
  assert.equal(deferCalls.length, 1);
  assert.match(deferCalls[0][0], /decisions\/52\/defer$/);
  assert.deepEqual(deferCalls[0][1], {deferred: false});

  // An active card and a deferred one: the active card comes first, the deferred one is folded after it.
  secretary.decide = [card];
  await page.evaluate(() => refresh && refresh());
  await asks.locator('.sec-card:not(.deferred)').first().waitFor();
  const order = await asks.locator('.sec-card').evaluateAll((els) => els.map((e) => e.dataset.requestId));
  assert.deepEqual(order, ['51', '52']);
  assert.deepEqual(errors, []);
  await browser.close();
  console.log('A deferred decision card stays visible beside its conversation: passed');
})().catch((e) => { console.error(e); process.exit(1); });
