// Run with CONSOLE_MENU_LIVE=sessions for local relay data, or board for an
// authenticated snapshot. The browser itself never connects to the relay.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../claude_discord/console/static');

async function snapshot() {
  if (!process.env.CONSOLE_MENU_LIVE) return {
    items:[{id:'t1',thread_id:'1',title:'Mobile conversation',status:'idle',bucket:'idle'}],
    slots:{},places:[]
  };
  return require('./console_snapshot.cjs').localSnapshot(process.env.CONSOLE_MENU_LIVE);
}

test('mobile menu keeps the pressed destination through a board refresh', async t => {
  const board = await snapshot();
  const browser = await chromium.launch({env:{HOME:process.env.HOME,PATH:process.env.PATH}});
  t.after(() => browser.close());
  const page = await browser.newPage({viewport:{width:390,height:844},isMobile:true,
    hasTouch:true,locale:'ja-JP',serviceWorkers:'block',offline:true});
  page.setDefaultTimeout(4000);
  let errors = 0;
  page.on('pageerror', () => errors++);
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
  const client = await page.context().newCDPSession(page);
  for (const [label,view] of [['更新順','recent'],['止まっている','idle']]) {
    await page.locator('#nav-toggle').tap();
    const button = page.locator('#nav-views > button').filter({hasText:label}).first();
    await button.tap({trial:true});
    const {x,y,width,height} = await button.boundingBox();
    const press = () => client.send('Input.dispatchTouchEvent',{
      type:'touchStart',touchPoints:[{x:x+width/2,y:y+height/2}]
    });
    if (view === 'recent') {
      // Scrolling cancels the press. Release the queued redraw without navigating.
      const old = await button.elementHandle();
      await press();
      await page.evaluate(() => renderNav());
      assert.equal(await old.evaluate(el => el.isConnected),true);
      await client.send('Input.dispatchTouchEvent',{type:'touchCancel',touchPoints:[]});
      await page.waitForFunction(el => !el.isConnected,old);
      assert.equal(await page.locator('#nav.open').count(),1);
    }
    await press();
    board.items[0].title += '.';
    await page.evaluate(() => refresh());
    // Also cover a redraw during the compatibility mouse events.
    await page.evaluate(() => document.addEventListener("mousedown", () => renderNav(), {once:true}));
    await client.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
    await page.waitForFunction(v => location.hash === '#'+v && !document.querySelector('#nav.open'),view);
  }
  if (process.env.CONSOLE_MENU_LIVE === 'shared') {
    const timing = await page.evaluate(() => {
      const start = performance.now();
      setView('recent');
      const rows = document.querySelectorAll('#list .row').length;
      void document.getElementById('list').scrollHeight;
      return {rows, recentRenderMs:Math.round(performance.now()-start)};
    });
    t.diagnostic(JSON.stringify(timing));
  }
  if (!process.env.CONSOLE_MENU_LIVE) {
    board.items = Array.from({length:1000}, (_,i) => ({
      id:'t'+i, thread_id:String(i), title:'Conversation '+i, status:'todo', bucket:'todo',
      last_activity_at:new Date(Date.now()-i*3600000).toISOString()
    }));
    await page.evaluate(() => refresh());
    await client.send('Emulation.setCPUThrottlingRate',{rate:4});
    const timing = await page.evaluate(() => {
      const start = performance.now();
      setView('recent');
      void document.getElementById('list').scrollHeight;
      return {rows:document.querySelectorAll('#list .row').length, ms:Math.round(performance.now()-start)};
    });
    t.diagnostic(JSON.stringify(timing));
    assert.equal(timing.rows,40);
    await page.locator('#list .recent-more').tap();
    const ids = () => page.locator('#list .row').evaluateAll(nodes => nodes.map(n => n.dataset.itemId));
    assert.deepEqual(await ids(),Array.from({length:80},(_,i) => 't'+i));
    await page.evaluate(() => { state.selected='t79'; move(1); });
    assert.equal(await page.locator('#list .row.sel').getAttribute('data-item-id'),'t80');
    await page.evaluate(() => { state.filter='Conversation 999'; renderList(); });
    assert.deepEqual(await ids(),['t999']);
  }
  assert.equal(errors,0);
});
