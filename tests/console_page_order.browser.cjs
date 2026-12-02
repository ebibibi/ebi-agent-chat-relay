// A page lists its cards newest first, and one tap flips it to oldest first (and back). The
// choice is kept on this device per page, and the order is asked of the server, which sorts and
// limits the list, so the cards shown are the ones at the front of the chosen order.
// Run: NODE_PATH=<dir with playwright> node tests/console_page_order.browser.cjs
// Set CONSOLE_TEST_SHOTS=<dir> to save desktop and phone screenshots of both orders.
const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '../claude_discord/console/static') + '/';

const row = (group, key, target, hour, extra = {}) => ({key:`${group}:${key}`, title:'', body:`${group} の本文（${target}）`,
  url:'', source:'promote', state:'open', created_at:`2026-12-0${hour < 24 ? 1 : 2}T${String(hour % 24).padStart(2, '0')}:00:00Z`,
  resolved_at:'', resolved_by:'', result_url:'', target, attachments:[], limit:0, count:'chars', length:0, link:'',
  group, group_title:'', mode:'manual', error:'', stalled:false, faded:false, ...extra});
const CONTENT = [
  ['oldest', 'いちばん古い記事', 1],
  ['middle', '真ん中の動画', 10],
  ['newest', 'いちばん新しい記事', 30],
];
const rows = CONTENT.flatMap(([group, title, hour]) => [
  row(group, 'x', 'X', hour, {group_title:title}),
  row(group, 'ig', 'Instagram', hour, {group_title:title}),
]);
const cardsOf = (order) => {
  const groups = new Map();
  for (const i of rows) {
    if (!groups.has(i.group)) groups.set(i.group, {group:i.group, title:i.group_title, created_at:i.created_at,
      latest_at:i.created_at, items:[]});
    groups.get(i.group).items.push(i);
  }
  const list = [...groups.values()].sort((a, b) => a.created_at.localeCompare(b.created_at));
  return order === 'oldest' ? list : list.reverse();
};
const definition = [{slug:'out', title:'📣 配信', open_label:'投稿画面を開く', done_label:'投稿した', skip_label:'',
  position:0, open_count:rows.length}];

async function open(browser, viewport, stored, {oldServer = false} = {}) {
  const context = await browser.newContext({viewport, locale:'ja-JP'});
  const page = await context.newPage();
  const errors = [];
  const asked = []; // the order each card request asked for
  page.on('pageerror', (e) => errors.push(e.message));
  await page.route('http://console.test/**', async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === '/') return route.fulfill({contentType:'text/html', body:fs.readFileSync(root + 'index.html')});
    if (url.pathname.startsWith('/static/')) {
      const file = url.pathname.split('/').pop();
      const type = file.endsWith('.css') ? 'text/css' : file.endsWith('.js') ? 'text/javascript' : 'image/svg+xml';
      return route.fulfill({contentType:type, body:fs.readFileSync(root + file)});
    }
    let data = {};
    if (url.pathname.endsWith('/board')) data = {items:[], slots:{}, places:[], pages:definition};
    else if (url.pathname.endsWith('/pages/out/cards')) {
      asked.push(url.searchParams.get('order'));
      // A server from before `order` lists the open tab oldest first whatever is asked.
      const asks = oldServer ? 'oldest' : url.searchParams.get('order');
      data = {cards: url.searchParams.get('state') === 'open' ? cardsOf(asks) : []};
    }
    return route.fulfill({contentType:'application/json', body:JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  await page.evaluate((saved) => {
    localStorage.setItem('lang', 'ja');
    if (saved === null) localStorage.removeItem('page-order:out'); else localStorage.setItem('page-order:out', saved);
  }, stored);
  await page.reload();
  await page.waitForFunction(() => document.querySelector('.nav-page'));
  if (viewport.width < 640) await page.locator('#nav-toggle').click();
  await page.locator('.nav-page').click();
  await page.locator('.page-card').first().waitFor();
  return {context, page, errors, asked};
}

const titles = (page) => page.locator('.page-card-title').allTextContents();

(async () => {
  const browser = await chromium.launch({headless:true, executablePath:process.env.CONSOLE_TEST_CHROMIUM, args:['--no-sandbox']});
  const shots = process.env.CONSOLE_TEST_SHOTS;
  for (const viewport of [{width:1280, height:900}, {width:390, height:844}]) {
    const name = viewport.width < 640 ? 'phone' : 'desktop';
    const {context, page, errors, asked} = await open(browser, viewport, null);

    // Newest first by default, asked of the server.
    assert.deepEqual(await titles(page), ['いちばん新しい記事', '真ん中の動画', 'いちばん古い記事']);
    assert.deepEqual(asked, ['newest']);
    const toggle = page.locator('.page-order');
    assert.equal(await toggle.getAttribute('data-order'), 'newest');
    assert.match(await toggle.textContent(), /新しい順/);
    if (shots) await page.screenshot({path:path.join(shots, `pages-order-newest-${name}.png`)});

    // One tap flips it, at once and from the server, and the choice is kept for this page.
    await toggle.click();
    await page.waitForFunction(() => document.querySelector('.page-order')?.dataset.order === 'oldest');
    assert.deepEqual(await titles(page), ['いちばん古い記事', '真ん中の動画', 'いちばん新しい記事']);
    assert.equal(await page.evaluate(() => localStorage.getItem('page-order:out')), 'oldest');
    assert.match(await page.locator('.page-order').textContent(), /古い順/);
    if (shots) await page.screenshot({path:path.join(shots, `pages-order-oldest-${name}.png`)});
    assert.ok(asked.includes('oldest'));

    // Nothing spills sideways on a phone.
    const scroll = await page.evaluate(() => document.documentElement.scrollWidth);
    assert.ok(scroll <= viewport.width, `no sideways scroll (${scroll})`);
    const box = await page.locator('.page-order').boundingBox();
    assert.ok(box.x >= 0 && box.x + box.width <= viewport.width, 'the toggle fits the screen');

    // Flipping back returns to newest first.
    await page.locator('.page-order').click();
    await page.waitForFunction(() => document.querySelector('.page-order')?.dataset.order === 'newest');
    assert.deepEqual(await titles(page), ['いちばん新しい記事', '真ん中の動画', 'いちばん古い記事']);
    assert.deepEqual(errors, []);
    await context.close();

    // A remembered order is used when the page opens again.
    const again = await open(browser, viewport, 'oldest');
    assert.deepEqual(await titles(again.page), ['いちばん古い記事', '真ん中の動画', 'いちばん新しい記事']);
    assert.deepEqual(again.asked, ['oldest']);
    assert.deepEqual(again.errors, []);
    await again.context.close();

    // A server that ignores `order` (Python not restarted yet) still shows the chosen order.
    const old = await open(browser, viewport, null, {oldServer:true});
    assert.deepEqual(await titles(old.page), ['いちばん新しい記事', '真ん中の動画', 'いちばん古い記事']);
    await old.page.locator('.page-order').click();
    await old.page.waitForFunction(() => document.querySelector('.page-order')?.dataset.order === 'oldest');
    assert.deepEqual(await titles(old.page), ['いちばん古い記事', '真ん中の動画', 'いちばん新しい記事']);
    assert.deepEqual(old.errors, []);
    await old.context.close();

    // Something unknown in storage falls back to newest first.
    const odd = await open(browser, viewport, 'sideways');
    assert.deepEqual(odd.asked, ['newest']);
    await odd.context.close();
  }
  await browser.close();
  console.log('console_page_order.browser.cjs: ok');
})().catch((err) => { console.error(err); process.exit(1); });
