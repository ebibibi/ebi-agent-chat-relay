const { chromium } = require('playwright');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const root = require('node:path').resolve(__dirname, '../claude_discord/console/static') + '/';
const fixture = (id, title, parent_id, status = 'idle') => ({id, title, parent_id, status,
  thread_id: id, bucket: status === 'done' ? 'done' : status === 'running' ? 'ai' : 'idle',
  running: status === 'running', priority: 2, last_activity_at: '2026-10-13T11:00:00Z'});
const items = [fixture('p','サイト公開をまとめる'), fixture('c','画面を改善','p','running'),
  fixture('g','スマートフォンを確認','c','done'), fixture('w','レビュー結果を確認','p','waiting'),
  fixture('x','単独の会話')];
(async () => {
  const browser = await chromium.launch({headless:true, executablePath:process.env.CONSOLE_TEST_CHROMIUM, args:['--no-sandbox']});
  const page = await browser.newPage({viewport:{width:1440,height:1000},locale:'ja-JP'});
  const errors = [];
  page.on('pageerror',e => errors.push(e.message));
  await page.route('http://console.test/**', async route => {
    const pathname = new URL(route.request().url()).pathname;
    if (pathname === '/') return route.fulfill({contentType:'text/html',body:fs.readFileSync(root+'index.html','utf8')});
    if (pathname.startsWith('/static/')) {
      const file = pathname.split('/').pop();
      const type = file.endsWith('.css') ? 'text/css' : file.endsWith('.js') ? 'text/javascript' : 'image/svg+xml';
      return route.fulfill({contentType:type,body:fs.readFileSync(root+file)});
    }
    let data = {};
    // A parent's long record fills the panel beside the conversation.
    if (pathname.endsWith('/situation')) data = {situation:{asks:Array.from({length:4},(_, i) => `確認${i}: `+'長い質問文。'.repeat(20)),
      doing:['作業A','作業B','作業C','作業D'],decided:['決定1','決定2','決定3','決定4','決定5'],updated_at:'2026-10-13T11:00:00Z'},waits:[]};
    else if (pathname.endsWith('/board')) data = {items,slots:{},places:[]};
    else if (pathname.endsWith('/messages')) data = {messages:[{id:'m1',kind:'agent',is_bot:true,content:'画面の実装が完了。スマートフォン表示を確認しています。',created_at:'2026-10-13T11:00:00Z'}]};
    return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  // The family list itself: with the situation panel folded it stays in the conversation column.
  await page.evaluate(() => { localStorage.setItem('lang','ja'); localStorage.setItem('situationHidden','1'); });
  await page.reload();
  await page.waitForFunction(() => typeof state !== 'undefined' && state.items.length > 0);
  await page.evaluate(() => { setView('tree'); return openItem('p'); });
  await page.locator('.family-report').first().waitFor();
  assert.equal(await page.locator('.family-task').count(),3);
  assert.ok((await page.locator('.family-counts').textContent()).includes('完了 1'));
  assert.ok((await page.locator('.family-report').first().textContent()).includes('画面の実装'));
  await page.locator('#reply').fill('この文章は更新中も残る');
  await page.evaluate(() => refresh());
  assert.equal(await page.locator('#reply').inputValue(),'この文章は更新中も残る');
  if (process.env.CONSOLE_TEST_SCREENSHOTS) {
    await page.screenshot({path: process.env.CONSOLE_TEST_SCREENSHOTS + '/desktop.png'});
  }
  // A child row in the sidebar opens that child, not the family root.
  await page.locator('#list .row[data-item-id="c"]').click();
  await page.waitForFunction(() => state.open === 'c');
  assert.equal(await page.locator('#list .row[data-item-id="c"]').getAttribute('aria-selected'),'true');
  await page.locator('#list .row[data-item-id="p"]').click();
  await page.waitForFunction(() => state.open === 'p');
  await page.evaluate(() => { state.selected = 'w'; document.body.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true})); });
  await page.waitForFunction(() => state.open === 'w');
  await page.evaluate(() => openItem('c'));
  assert.equal(await page.locator('form.reply').isVisible(),false);
  // Open the panel again: the child's way to reply must not move into it.
  await page.locator('#d-side-rail').click();
  // The way to reply to a child stays in the conversation column, not under the parent's record.
  await page.waitForFunction(() => document.querySelector('.sit-ask'));
  await page.evaluate(() => renderDetail());
  assert.equal(await page.evaluate(() => document.querySelector('.family-direct').closest('#d-main') !== null),true);
  await page.getByRole('button',{name:'この子に直接返信する',exact:true}).click({trial:true,timeout:2000});
  await page.getByRole('button',{name:'この子に直接返信する',exact:true}).click();
  assert.equal(await page.locator('form.reply').isVisible(),true);
  await page.getByRole('button',{name:'親との会話に戻る',exact:true}).click();
  assert.equal(await page.locator('#reply').inputValue(),'この文章は更新中も残る');
  await page.setViewportSize({width:390,height:844});
  await page.waitForFunction(() => document.getElementById('nav').getBoundingClientRect().right <= 0);
  await page.evaluate(() => renderDetail());
  if (process.env.CONSOLE_TEST_SCREENSHOTS) {
    await page.screenshot({path: process.env.CONSOLE_TEST_SCREENSHOTS + '/mobile.png'});
  }
  assert.equal(await page.locator('#reply').isVisible(),true);
  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  assert.ok(width <= 390,`overflow width ${width}`);
  await page.evaluate(() => openItem('x'));
  assert.equal(await page.locator('#d-family').isVisible(),false);
  assert.equal(await page.locator('form.reply').isVisible(),true);
  // A folded, finished parent must not replace its unfinished descendants.
  Object.assign(items[0], {status:'done', bucket:'done'});
  await page.evaluate(async () => { await refresh(); setView('ai'); });
  const ids = () => page.locator('#list .row').evaluateAll(rows => rows.map(r => r.dataset.itemId));
  await page.locator('#hide-done').click();
  assert.deepEqual(await ids(), ['c']);
  await page.evaluate(() => setView('recent'));
  assert.deepEqual(await ids(), ['c','w','x']);
  await page.fill('#filter', 'is:done');
  assert.deepEqual(await ids(), ['p','g']);
  assert.equal(await page.locator('#hide-done').isDisabled(), true);
  await page.fill('#filter', '');
  assert.deepEqual(await ids(), ['c','w','x']);
  await page.evaluate(() => setView('done'));
  assert.equal(await page.locator('#hide-done').getAttribute('aria-pressed'), 'false');
  await page.evaluate(() => setView('recent'));
  assert.deepEqual(await ids(), ['c','w','x']);
  await page.locator('#hide-done').click();
  assert.deepEqual(await ids(), ['p','c','g','w','x']);
  assert.deepEqual(errors,[]);
  await browser.close();
  console.log('Desktop/mobile family flow, drafts, direct child reply, standalone flow: passed');
})().catch(e => {console.error(e);process.exit(1)});
