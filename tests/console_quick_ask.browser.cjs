const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

for (const width of [390, 1440]) test('a small chat on a thread at '+width, async t => {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport:{width,height:844},locale:'ja-JP'});
  page.setDefaultTimeout(6000);
  const captures = [], replies = [], messages = [];
  let n = 0;
  const say = (kind, content) => messages.push({id:String(++n), kind, is_bot:kind!=='human', author:kind, content});
  await routeConsole(page, (route,{request,pathname}) => {
    let json = {};
    if (pathname.endsWith('/board')) json = {items:captures.map((c,i) => ({id:'t'+(42+i), thread_id:String(42+i), title:c.title,
      status:'idle', bucket:'idle'})), slots:{}, places:[]};
    if (pathname.endsWith('/workspace')) json = {available:false,entries:[]};
    if (pathname.endsWith('/preview/quick-ask')) json = {enabled:true,store:true};
    if (pathname.endsWith('/quick-ask/ai')) {
      const backend = new URL(request.url()).searchParams.get('backend');
      json = {backends:['claude','codex','pi','antigravity'], backend, model:backend==='claude'?'haiku':null, effort:null,
        connections:[], efforts:['low','high'], models:backend==='antigravity'
          ? [{value:'gemini-helium-low',label:'Gemini Helium (Low)'}] : [{value:'haiku',label:'Haiku'},{value:'sonnet',label:'Sonnet'}]};
    }
    if (pathname.endsWith('/items') && request.method()==='POST') {
      const body = request.postDataJSON();
      captures.push(body);
      say('human', [body.title, body.note].filter(Boolean).join('\n\n'));
      say('agent', '**Paris** <img src=x>');
      json = {item:{id:'t'+(41+captures.length),thread_id:String(41+captures.length)}};
    }
    if (pathname.endsWith('/reply')) {
      replies.push([pathname, request.postDataJSON()]);
      say('human', request.postDataJSON().text);
      say('activity', '-# tool');
      say('agent', '**Lyon**');
    }
    if (pathname.endsWith('/messages')) json = {messages};
    return route.fulfill({json});
  });
  await page.goto('http://console.test/#focus');
  await page.click('#quick-ask');
  const input = page.locator('.qa-window textarea');
  assert.equal(await page.locator('.qa-actions').isVisible(), false);
  // The Console's usual AI picker opens inside the window and picks the new thread's AI.
  await page.click('.qa-ai');
  const picker = page.locator('.qa-window .backend-picker');
  for (const text of ['Antigravity','gemini-helium-low','high']) {
    await picker.locator('.chip',{hasText:text}).click();
    await picker.locator('.chip.on',{hasText:text}).waitFor();
  }
  await page.keyboard.press('Escape');
  await picker.waitFor({state:'detached'});
  assert.ok(await page.locator('.qa-window').isVisible());
  assert.match(await page.locator('.qa-ai').textContent(),/Antigravity · gemini-helium-low · high/);
  await input.fill('France?');
  await input.press('Enter');
  await page.waitForSelector('.qa-log .msg.agent strong');
  assert.deepEqual(captures[0], {title:'France?', start:true, ai:{backend:'antigravity',model:'gemini-helium-low',effort:'high'}});
  assert.equal(await page.locator('.qa-window img').count(),0);
  assert.ok(await page.locator('.qa-ai').isDisabled());
  // A follow-up is a reply to the same thread; the relay's own notes stay out of the window.
  await input.fill('And?');
  await input.press('Enter');
  await page.waitForSelector('.qa-log .msg.agent >> nth=1');
  assert.deepEqual(replies, [['/console/api/items/t42/reply', {text:'And?'}]]);
  assert.equal(await page.locator('.qa-log .msg').count(), 4);
  assert.ok(await page.evaluate(()=>document.querySelector('.qa-window').scrollWidth<=innerWidth));
  // Closed and reopened, the window is back on its thread.
  await page.keyboard.press('Escape');
  await page.waitForSelector('.qa-window',{state:'detached'});
  await page.keyboard.press('Alt+q');
  await page.waitForSelector('.qa-log .msg >> nth=3');
  await page.click('.qa-open');
  await page.waitForSelector('.qa-window',{state:'detached'});
  assert.equal(await page.evaluate(() => state.open), 't42');
  // New question: another thread, the picker free again; later lines go in the note.
  await page.keyboard.press('Alt+q');
  await page.click('.qa-fresh');
  assert.equal(await page.locator('.qa-log .msg').count(), 0);
  assert.ok(await page.locator('.qa-ai').isEnabled());
  await input.fill('Line one\nLine two');
  await input.press('Enter');
  await page.waitForFunction(() => localStorage.getItem('console.quickAsk.item') === 't43');
  assert.deepEqual(captures[1].title, 'Line one');
  assert.deepEqual(captures[1].note, 'Line two');
});

test('off by default: no button, Alt+Q does nothing', async t => {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport:{width:1440,height:844},locale:'ja-JP'});
  page.setDefaultTimeout(6000);
  const asked = [];
  await routeConsole(page, (route,{pathname}) => {
    let json = {};
    if (pathname.endsWith('/board')) json = {items:[],slots:{},places:[]};
    if (pathname.endsWith('/workspace')) json = {available:false,entries:[]};
    if (pathname.endsWith('/preview/quick-ask')) json = {enabled:false,store:true};
    if (pathname.includes('/quick-ask/') || pathname.endsWith('/items')) asked.push(pathname);
    return route.fulfill({json});
  });
  await page.goto('http://console.test/#focus');
  await page.waitForFunction(() => window.ConsoleDevPreview.load().then(() => true));
  assert.equal(await page.locator('#quick-ask').isVisible(), false);
  await page.keyboard.press('Alt+q');
  assert.equal(await page.locator('.qa-window').count(), 0);
  assert.deepEqual(asked, []);
});
