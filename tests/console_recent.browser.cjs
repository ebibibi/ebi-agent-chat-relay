// Synthetic data only. Run with node --test tests/console_recent.browser.cjs.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const path = require('node:path');
const root = path.resolve(__dirname, '../claude_discord/console/static');

test('Recent groups long lists and preserves a scrolled tap target on refresh', async t => {
  const browser = await chromium.launch();
  t.after(() => browser.close());
  const page = await browser.newPage({viewport:{width:390,height:844}, isMobile:true,
    hasTouch:true, locale:'ja-JP', timezoneId:'Asia/Tokyo', serviceWorkers:'block'});
  page.setDefaultTimeout(6000);
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  const items = Array.from({length:946}, (_,i) => ({
    id:'t'+i, thread_id:String(i), title:'Thread '+i, priority:2, status:'idle', bucket:'idle',
    last_activity_at:new Date(Date.UTC(2023,0,1,i)).toISOString()
  }));
  await page.route('**/*', route => {
    const u = new URL(route.request().url());
    if (u.origin !== 'https://console.test') return route.abort();
    if (u.pathname === '/' || u.pathname.startsWith('/static/'))
      return route.fulfill({path:path.join(root,u.pathname === '/' ? 'index.html' : path.basename(u.pathname))});
    return route.fulfill({json:u.pathname.endsWith('/board') ? {items,slots:{},places:[]} : {messages:[]}});
  });
  await page.goto('https://console.test/?lang=ja#idle');
  await page.waitForFunction(() => state.items.length === 946);
  assert.equal(await page.locator('#list .row').last().evaluate(el => getComputedStyle(el).contentVisibility),'visible');
  assert.ok(await page.evaluate(() => {
    const today = new Date();
    const yesterday = new Date(today.getFullYear(), today.getMonth(), today.getDate()-1, 12);
    const old = new Date(2020, 0, 2);
    const stamps = [today, yesterday, old].map(d => ({created_at:d.toISOString()}));
    const groups = ConsoleRecent.rows(stamps).filter(r => r.group).map(r => r.group);
    return groups[0] === T.today && groups[1] === T.yesterday &&
      groups[2] === old.toLocaleDateString(LANG, {year:'numeric',month:'numeric',day:'numeric',weekday:'short'});
  }));
  const timings = await page.evaluate(() => Array.from({length:3}, () => {
    setView('idle');
    void $('list').scrollHeight;
    const start = performance.now();
    setView('recent');
    void $('list').scrollHeight;
    return Math.round(performance.now()-start);
  }));
  t.diagnostic('Recent switch (ms) '+timings.join(', '));
  const rows = page.locator('#list .row');
  assert.equal(await rows.count(),946);
  assert.equal(await rows.first().getAttribute('data-item-id'),'t945');
  assert.equal(await rows.last().getAttribute('data-item-id'),'t0');
  assert.equal(await page.locator('#list .group').count(),40);
  assert.equal(await rows.last().evaluate(el => getComputedStyle(el).contentVisibility),'auto');

  const middle = page.locator('[data-item-id="t400"]').first();
  const settle = () => page.evaluate(() => new Promise(resolve =>
    requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
  await middle.evaluate(el => el.scrollIntoView({block:'center'}));
  await settle();
  const before = (await middle.boundingBox()).y;
  items.push({...items.at(-1), id:'t946', thread_id:'946', last_activity_at:'2023-02-10T10:00:00Z'});
  await page.evaluate(() => refresh());
  await settle();
  const after = (await middle.boundingBox()).y;
  assert.ok(Math.abs(before-after)<3, 'anchor moved from '+before+' to '+after);
  // A deliberate scroll during a redraw must win over the position correction.
  await page.evaluate(() => { renderList(); $('list').scrollTop = 0; });
  await settle();
  assert.equal(await page.locator('#list').evaluate(el => el.scrollTop),0);
  await rows.last().evaluate(el => el.scrollIntoView({block:'end'}));
  await settle();
  await rows.last().locator('.title').tap();
  await page.waitForFunction(() => state.open === 't0');
  assert.deepEqual(errors,[]);
});
