// Run with Playwright installed: node --test tests/console_language.browser.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const {fixture, setupWithClipboard: setup} = require('./console_board.cjs');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

for (const width of [1440,390]) test(`language switch preserves work at width ${width}`,async t=>{
 const app=await setup(t,[fixture('t100')]);const page=app.page;
 await page.setViewportSize({width,height:844});
 await page.locator('#search-messages').click();
 await page.getByRole('button',{name:'Close',exact:true}).click();
 await page.evaluate(()=>{window.noReload=true;return openItem('t100');});
 await page.locator('#reply').fill('Keep my reply');
 await page.locator('#capture-input').fill('Keep my capture');
 await page.route('**/console/api/uploads',r=>r.fulfill({contentType:'application/json',body:JSON.stringify({url:'/console/api/files/1/test/report.txt'})}));
 await page.locator('#detail input[type=file]').setInputFiles({name:'report.txt',mimeType:'text/plain',buffer:Buffer.from('notes')});
 await page.waitForFunction(()=>window.ConsolePaste.ready('t100')?.length===1);
 if(width===390)await page.locator('.detail-nav-toggle').click();
 await page.locator('#lang-toggle [data-lang=ja]').click();
 assert.equal(await page.locator('html').getAttribute('lang'),'ja');
 assert.equal(await page.evaluate(()=>window.noReload),true);
 assert.equal(await page.locator('#reply').inputValue(),'Keep my reply');
 assert.equal(await page.locator('#capture-input').inputValue(),'Keep my capture');
 assert.equal(await page.evaluate(()=>state.open),'t100');
 assert.equal(await page.evaluate(()=>window.ConsolePaste.ready('t100').length),1);
 assert.equal(await page.locator('#detail .paste-tray').isVisible(),true);
 assert.match(await page.locator('#reply').getAttribute('placeholder'),/返信/);
 assert.match(await page.locator('.nav-auth').textContent(),/パスキー/);
 await page.locator('#d-head button[aria-label=close]').click();
 await page.locator('#search-messages').click();
 await page.getByRole('button',{name:'閉じる',exact:true}).click();
 await app.row('t100').click();
 if(width===390)await page.locator('.detail-nav-toggle').click();
 await page.locator('#lang-toggle [data-lang=en]').click();
 assert.match(await page.locator('.nav-auth').textContent(),/Passkeys/);
 assert.equal(new URL(page.url()).searchParams.get('lang'),'en');
 await page.reload();
 assert.equal(await page.locator('html').getAttribute('lang'),'en');
 assert.equal(await page.locator('#lang-toggle [data-lang=en]').getAttribute('aria-pressed'),'true');
 assert.equal(await page.evaluate(()=>localStorage.getItem('lang')),'en');
});

test('the phone toggle fits beside ✕, and opening the menu by keyboard does not focus it',async t=>{
 const page=await (await launchBrowser(t)).newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
 page.setDefaultTimeout(5000);
 await routeConsole(page,(r,{pathname})=>r.fulfill({json:pathname.endsWith('/board')?{items:[],slots:{},places:[]}:{}}));
 await page.goto('http://console.test/?lang=en#me');
 await page.locator('#nav-toggle').press('Enter');
 await page.waitForFunction(()=>document.getElementById('nav').getBoundingClientRect().left>=0);
 assert.equal(await page.evaluate(()=>Boolean(document.activeElement.closest('#nav'))),true);
 assert.equal(await page.evaluate(()=>Boolean(document.activeElement.closest('#lang-toggle'))),false);
 const boxes=await page.locator('#nav .brand button').evaluateAll(all=>all.map(b=>b.getBoundingClientRect().toJSON()));
 assert.equal(boxes.length,3);
 for(const b of boxes)assert.ok(b.width>=44&&b.height>=44,`tap target ${b.width}x${b.height}`);
 assert.ok(boxes[1].right<=boxes[2].left);
 // A wide fallback font shortens the name with an ellipsis; it never runs under the toggle.
 for(const font of ['system-ui','monospace']){
  await page.evaluate(f=>{document.body.style.fontFamily=f;},font);
  const [name,toggle]=await page.evaluate(()=>['.brand-name','#lang-toggle'].map(q=>document.querySelector(q).getBoundingClientRect().toJSON()));
  assert.ok(name.width>0&&name.right<=toggle.left,`${font}: name ends at ${name.right}, toggle starts at ${toggle.left}`);
  assert.ok(name.top<toggle.bottom&&toggle.top<name.bottom,`${font}: one row`);
 }
});
