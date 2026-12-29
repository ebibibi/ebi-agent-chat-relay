// Run with Playwright installed: node --test tests/console_timing.browser.cjs
// One small record per page load, and the dialog that reads the numbers back (#2532).
const {test} = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const {launchBrowser} = require('./console_browser.cjs');
const {staticAsset} = require('./console_static.cjs');

const STATS = {
  page_loads: {days: 7, count: 12, not_drawn: 1, ttfb: {p50: 40, p90: 90, max: 200}, ready: {p50: 300, p90: 500, max: 900},
    board: {p50: 1200, p90: 3400, max: 13000}, drawn: {p50: 1500, p90: 4100, max: 14000}, recent: [],
    daily: [{date: '2026-01-02', count: 12, drawn: {p50: 1500, p90: 4100, max: 14000}}]},
  api: {since: '2026-01-02T00:00:00Z', routes: [{route: 'GET /items/{item_id}/messages', count: 7, p50: 20, p90: 2100, max: 3000, lag_p90: 800}]},
  event_loop: {p50: 1, p90: 20, max: 900},
};
const PAGES = [{slug: 'goals-preview', title: 'Goals', kind: 'board', pull: true, board_version: '1'}];

// A real server: a fulfilled route would not give the browser Server-Timing to read.
async function open(t, {hash = '', slow = {}, refuse = false, broken = false, lang = 'ja', width = 1280} = {}) {
  const records = [], errors = [];
  const server = http.createServer((req, res) => {
    const {pathname} = new URL(req.url, 'http://x');
    const asset = staticAsset(pathname, 'image/svg+xml');
    if (asset) { res.writeHead(200, {'Content-Type': asset.contentType}); return res.end(asset.body); }
    const path = pathname.replace('/console/api', '');
    if (path === '/timing' && req.method === 'POST') {
      let body = '';
      req.on('data', (part) => { body += part; });
      return req.on('end', () => {
        records.push({body: JSON.parse(body), csrf: req.headers['x-console-request']});
        res.writeHead(broken ? 500 : 204); res.end();
      });
    }
    const data = path === '/board' ? {items: [{id: 't987', title: 'Private title', status: 'idle', bucket: 'ai'}], slots: {}, places: [], pages: PAGES, sig: 'S'}
      : path.endsWith('/goals-preview/board') ? {sig: 'b', board: {schema: 1, state: 'ready', sections: []}}
      : path === '/timing' ? STATS : {};
    const route = path.replace('goals-preview', '{slug}');
    return setTimeout(() => {
      res.writeHead(refuse ? 401 : 200, {'Content-Type': 'application/json', 'Server-Timing': `app;desc="GET ${route}";dur=${slow[path] || 1}, loop;dur=0.1`});
      res.end(JSON.stringify(refuse ? {error: 'sign in'} : data));
    }, slow[path] || 0);
  });
  await new Promise((done) => server.listen(0, '127.0.0.1', done));
  t.after(() => { server.closeAllConnections(); server.close(); });
  const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM);
  const page = await browser.newPage({locale: lang === 'ja' ? 'ja-JP' : 'en-US', viewport: {width, height: 844}});
  page.on('pageerror', (e) => errors.push(e.message));
  // The ten seconds before the record goes out, shortened.
  await page.addInitScript(() => {
    const real = window.setTimeout;
    window.setTimeout = (work, ms, ...rest) => real(work, ms === 10000 ? 700 : ms, ...rest);
  });
  await page.goto(`http://127.0.0.1:${server.address().port}/?q=private${hash}`, {waitUntil: 'commit'});
  return {page, records, errors};
}
const until = async (check) => {
  for (let i = 0; i < 100 && !check(); i++) await new Promise((r) => setTimeout(r, 50));
  assert.ok(check(), 'timed out');
};

test('one record says when the board answered and the opening screen was drawn', async (t) => {
  const {page, records, errors} = await open(t, {slow: {'/board': 600, '/pages/goals-preview/board': 800}});
  await until(() => records.length);
  const {body, csrf} = records[0];
  assert.equal(csrf, '1');
  assert.deepEqual([body.type, body.view], ['navigate', 'goals']);
  assert.ok(body.board >= 600, `board ${body.board}`);
  // The goals screen has its own request; it is drawn when that has answered, not before.
  assert.ok(body.drawn >= body.board + 800, `drawn ${body.drawn}, board ${body.board}`);
  assert.ok(body.ttfb > 0 && body.ready >= body.ttfb);
  const called = new Map(body.calls.map((c) => [c.route, c.server_ms]));
  assert.deepEqual([called.get('GET /pages/{slug}/board'), called.get('GET /board')], [800, 600]);
  assert.ok(body.calls.length <= 5);
  assert.doesNotMatch(JSON.stringify(body), /private|t987|goals-preview/i);
  await page.evaluate(async () => { await refresh(); setView('focus'); });
  await page.reload();
  await until(() => records.length === 2);
  assert.equal(records[1].body.type, 'reload');
  assert.deepEqual(errors, []);
});

test('a list view is drawn with the board answer, and a failing report disturbs nothing', async (t) => {
  const {page, records, errors} = await open(t, {hash: '#focus', broken: true});
  await until(() => records.length);
  assert.equal(records[0].body.view, 'focus');
  assert.ok(records[0].body.drawn - records[0].body.board < 1000);
  assert.equal(await page.locator('.toast, .net-banner').count(), 0);
  assert.deepEqual(errors, []);
});

test('a page left before it was drawn is reported, a page that asks to sign in is not', async (t) => {
  const left = await open(t, {slow: {'/board': 60000}});
  await left.page.waitForLoadState('domcontentloaded');
  await left.page.goto('about:blank');
  await until(() => left.records.length);
  assert.deepEqual([left.records[0].body.board, left.records[0].body.drawn], [null, null]);
  const refused = await open(t, {refuse: true});
  await refused.page.locator('#help[data-mode=login]').waitFor();
  await refused.page.goto('about:blank');
  await new Promise((r) => setTimeout(r, 500));
  assert.equal(refused.records.length, 0);
});

for (const [lang, width] of [['ja', 390], ['ja', 1280], ['en', 390]]) {
  test(`the numbers open from About (${lang}, ${width})`, async (t) => {
    const {page, errors} = await open(t, {lang, width});
    if (width < 900) {
      await page.locator('.nav-about').waitFor({state: 'attached'});
      await page.locator('#nav-toggle').click();
    }
    await page.locator('#nav-settings-toggle').click();
    await page.locator('.nav-about').click();
    await page.locator('.about-timing').click();
    const dialog = page.locator('.timing-dialog');
    await dialog.getByText('GET /items/{item_id}/messages').waitFor();
    const text = await dialog.innerText();
    for (const part of lang === 'ja' ? ['1.2秒', '3.4秒', '40ミリ秒', '中央値', '2026-01-02'] : ['1.2 s', '3.4 s', '40 ms', 'Median', '2026-01-02']) {
      assert.ok(text.includes(part), part);
    }
    const box = await dialog.boundingBox();
    assert.ok(box.x >= 0 && box.x + box.width <= width);
    assert.ok(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth), 'no sideways scroll');
    if (process.env.SHOT_DIR) await page.screenshot({path: `${process.env.SHOT_DIR}/timing-${lang}-${width}.png`});
    assert.deepEqual(errors, []);
  });
}
