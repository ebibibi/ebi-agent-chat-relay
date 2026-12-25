const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

for (const width of [390, 1440]) test('quick question and explicit handoff at '+width, async t => {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport:{width,height:844},locale:'ja-JP'});
  page.setDefaultTimeout(6000);
  const asks = [], captures = [];
  await routeConsole(page, (route,{request,pathname}) => {
    let json = {};
    if (pathname.endsWith('/board')) json = {items:[],slots:{},places:[]};
    if (pathname.endsWith('/workspace')) json = {available:false,entries:[]};
    if (pathname.endsWith('/quick-ask')) {
      asks.push(request.postDataJSON());
      json = {answer:'**Paris** <img src=x>'};
    }
    if (pathname.endsWith('/items') && request.method()==='POST') {
      captures.push(request.postDataJSON());
      json = {item:{id:'t42',thread_id:'42'}};
    }
    return route.fulfill({json});
  });
  await page.goto('http://console.test/#focus');
  await page.click('#quick-ask');
  const input = page.locator('.qa-window textarea');
  await input.fill('France?');
  await input.press('Enter');
  await page.waitForSelector('.qa-log strong');
  assert.equal(asks[0].model,'haiku');
  assert.equal(await page.locator('.qa-window img').count(),0);
  await page.selectOption('.qa-window select','sonnet');
  await input.fill('And?');
  await input.press('Enter');
  await page.waitForSelector('.qa-log strong >> nth=1');
  assert.equal(asks[1].model,'sonnet');
  assert.deepEqual(asks[1].history,[{question:'France?',answer:'**Paris** <img src=x>'}]);
  assert.equal(captures.length,0);
  assert.ok(await page.evaluate(()=>document.querySelector('.qa-window').scrollWidth<=innerWidth));
  await page.click('.qa-thread');
  await page.waitForSelector('.qa-window',{state:'detached'});
  assert.equal(captures.length,1);
  assert.equal(captures[0].start,true);
  assert.match(captures[0].note,/France\?[\s\S]*Paris[\s\S]*And\?/);
  await page.keyboard.press('Alt+q');
  assert.equal(await page.locator('.qa-window select').inputValue(),'sonnet');
  assert.equal(await page.locator('.qa-log strong').count(),0);
  await input.press('Escape');
  await page.waitForSelector('.qa-window',{state:'detached'});
});
