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
    if (pathname.endsWith('/preview/quick-ask')) json = {enabled:true,store:true};
    if (pathname.endsWith('/quick-ask/ai')) {
      const backend = new URL(request.url()).searchParams.get('backend');
      json = {backends:['claude','codex','pi','antigravity'], backend, model:backend==='claude'?'haiku':null, effort:null,
        connections:[], efforts:['low','high'], models:backend==='antigravity'
          ? [{value:'gemini-helium-low',label:'Gemini Helium (Low)'}] : [{value:'haiku',label:'Haiku'},{value:'sonnet',label:'Sonnet'}]};
    }
    if (pathname.endsWith('/api/quick-ask')) {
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
  assert.deepEqual(asks[0].ai,{backend:'claude',model:'haiku',effort:null});
  assert.equal(await page.locator('.qa-window img').count(),0);
  // The Console's usual AI picker opens inside the window and switches backend and model.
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
  await input.fill('And?');
  await input.press('Enter');
  await page.waitForSelector('.qa-log strong >> nth=1');
  assert.deepEqual(asks[1].ai,{backend:'antigravity',model:'gemini-helium-low',effort:'high'});
  assert.deepEqual(asks[1].history,[{question:'France?',answer:'**Paris** <img src=x>'}]);
  assert.equal(captures.length,0);
  assert.ok(await page.evaluate(()=>document.querySelector('.qa-window').scrollWidth<=innerWidth));
  await page.click('.qa-thread');
  await page.waitForSelector('.qa-window',{state:'detached'});
  assert.equal(captures.length,1);
  assert.equal(captures[0].start,true);
  assert.deepEqual(captures[0].ai,{backend:'antigravity',model:'gemini-helium-low',effort:'high'});
  assert.match(captures[0].note,/France\?[\s\S]*Paris[\s\S]*And\?/);
  await page.keyboard.press('Alt+q');
  assert.match(await page.locator('.qa-ai').textContent(),/Antigravity · gemini-helium-low/);
  assert.equal(await page.locator('.qa-log strong').count(),0);
  await input.press('Escape');
  await page.waitForSelector('.qa-window',{state:'detached'});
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
    if (/\/quick-ask(\/|$)/.test(pathname) && !pathname.includes('/preview/')) asked.push(pathname);
    return route.fulfill({json});
  });
  await page.goto('http://console.test/#focus');
  await page.waitForFunction(() => window.ConsoleDevPreview.load().then(() => true));
  assert.equal(await page.locator('#quick-ask').isVisible(), false);
  await page.keyboard.press('Alt+q');
  assert.equal(await page.locator('.qa-window').count(), 0);
  assert.deepEqual(asked, []);
});

for (const width of [390, 1440]) test('waiting shows the AI and seconds, lets the next question be typed, then focuses it at '+width, async t => {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport:{width,height:844},locale:'ja-JP'});
  page.setDefaultTimeout(6000);
  const asks = [];
  let release, fail = false;
  await routeConsole(page, async (route,{request,pathname}) => {
    let json = {};
    if (pathname.endsWith('/board')) json = {items:[],slots:{},places:[]};
    if (pathname.endsWith('/workspace')) json = {available:false,entries:[]};
    if (pathname.endsWith('/preview/quick-ask')) json = {enabled:true,store:true};
    if (pathname.endsWith('/api/quick-ask')) {
      asks.push(request.postDataJSON());
      await new Promise(r => { release = r; });
      if (fail) return route.fulfill({status:502, json:{error:'No answer from claude'}});
      json = {answer:'Paris'};
    }
    return route.fulfill({json});
  });
  await page.goto('http://console.test/#focus');
  await page.click('#quick-ask');
  const input = page.locator('.qa-window textarea');
  await input.fill('France?');
  await input.press('Enter');
  const wait = page.locator('.qa-wait');
  await wait.locator('.qa-bar').waitFor();
  assert.match(await wait.textContent(), /Claude · haiku に質問中/);
  assert.equal(await page.locator('.qa-question').textContent(), 'France?');
  await page.waitForFunction(() => /[1-9]秒/.test(document.querySelector('.qa-wait').textContent));
  assert.equal(await page.evaluate(() => getComputedStyle(document.querySelector('.qa-bar'), '::before').animationName), 'qa-slide');
  await page.emulateMedia({reducedMotion:'reduce'});
  assert.equal(await page.evaluate(() => getComputedStyle(document.querySelector('.qa-bar'), '::before').animationName), 'none');
  // The next question can be written now; Enter does not send it until the answer is in.
  assert.equal(await input.inputValue(), '');
  await input.fill('Next?');
  await input.press('Enter');
  assert.equal(asks.length, 1);
  release();
  await wait.waitFor({state:'detached'});
  assert.equal(await page.locator('.qa-log .md').textContent(), 'Paris');
  assert.ok(await page.evaluate(() => document.activeElement === document.querySelector('.qa-window textarea')));
  assert.equal(await input.inputValue(), 'Next?');
  // A failure says so in place, with the seconds waited, and puts the question back to resend.
  fail = true;
  await input.press('Enter');
  await wait.waitFor();
  assert.deepEqual(asks[1].history, [{question:'France?', answer:'Paris'}]);
  release();
  await page.locator('.qa-error').waitFor();
  assert.match(await page.locator('.qa-error').textContent(), /回答を取得できませんでした。.*（\d+秒）/);
  assert.equal(await page.locator('.qa-question').count(), 1);
  assert.equal(await input.inputValue(), 'Next?');
  assert.ok(await page.evaluate(() => document.activeElement === document.querySelector('.qa-window textarea')));
});

test('a long exchange still continues in a thread, and a busy relay says so', async t => {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport:{width:1440,height:844},locale:'en-US'});
  page.setDefaultTimeout(6000);
  const captures = [];
  let status = 200, n = 0;
  await routeConsole(page, (route,{request,pathname}) => {
    let json = {};
    if (pathname.endsWith('/board')) json = {items:[],slots:{},places:[]};
    if (pathname.endsWith('/workspace')) json = {available:false,entries:[]};
    if (pathname.endsWith('/preview/quick-ask')) json = {enabled:true,store:true};
    if (pathname.endsWith('/api/quick-ask')) {
      if (status !== 200) return route.fulfill({status, json:{error:'Busy'}});
      n += 1;
      json = {answer:`answer${n} ` + '😀'.repeat(3500)};
    }
    if (pathname.endsWith('/items') && request.method() === 'POST') {
      const body = request.postDataJSON();
      if (Array.from(body.note).length > 4000) return route.fulfill({status:400, json:{error:'note is too long'}});
      captures.push(body);
      json = {item:{id:'t42',thread_id:'42'}};
    }
    return route.fulfill({json});
  });
  await page.goto('http://console.test/?lang=en#focus');
  await page.click('#quick-ask');
  const input = page.locator('.qa-window textarea');
  for (const q of ['First?', 'Second?']) {
    await input.fill(q);
    await input.press('Enter');
    await page.locator('.qa-question', {hasText:q}).waitFor();
    await page.locator('.qa-wait').waitFor({state:'detached'});
  }
  status = 429;
  await input.fill('Third?');
  await input.press('Enter');
  await page.locator('.qa-error').waitFor();
  assert.match(await page.locator('.qa-error').textContent(), /^Two questions are already being answered\. Try again in a moment\. \(\d+s\)$/);
  await page.click('.qa-thread');
  await page.waitForSelector('.qa-window', {state:'detached'});
  assert.equal(captures.length, 1);
  // The newest exchange is kept; what does not fit is said to be missing.
  assert.match(captures[0].note, /Second\?[\s\S]*answer2/);
  assert.match(captures[0].note, /omitted/);
});

test('an open thread does not repeat the button', async t => {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport:{width:1440,height:844}});
  page.setDefaultTimeout(6000);
  const item = {id:'t1',thread_id:'1',title:'One',status:'waiting',bucket:'me',priority:1,focus:200,
    actionable:true,last_activity_at:'2026-12-14T01:00:00Z'};
  await routeConsole(page, (route,{pathname}) => {
    let json = {};
    if (pathname.endsWith('/board')) json = {items:[item],slots:{},places:[]};
    if (pathname.endsWith('/messages')) json = {messages:[]};
    if (pathname.endsWith('/preview/quick-ask')) json = {enabled:true,store:true};
    return route.fulfill({json});
  });
  await page.goto('http://console.test/?lang=en#focus/t1');
  await page.locator('.d-head [aria-label="close"]').waitFor();
  await page.locator('#quick-ask').waitFor();
  assert.equal(await page.getByRole('button',{name:'Ask AI'}).count(), 1);
});
