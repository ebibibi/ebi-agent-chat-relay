// The nav opens the automation AI dialog: every private job that uses an AI, with its choice and last run.
// Changing one job to a fixed backend and saving PUTs the whole policy with the CSRF header.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');
const JOBS={default:{mode:'backend',backend:'codex',model:null,effort:null},master:{backend:'claude',model:'opus',effort:'high'},
 configured:false,jobs_error:null,backends:{codex:{efforts:['low','medium','high'],models:['gpt-5.5']},claude:{efforts:['low','high'],models:['opus','sonnet']}},
 jobs:[
  {id:'deep',name:'Deep work',enabled:true,schedules:['07:00'],entry:{mode:'master'},effective:{mode:'master'},last_run:{mode:'master',backend:'claude',model:'opus',effort:'high',thread_id:'9',at:'2026-11-16T05:00:00+00:00'}},
  {id:'plain',name:'Plain job',group:'Reports',enabled:false,schedules:[],unmarked:true,entry:null,effective:{mode:'backend',backend:'codex',model:null,effort:null},last_run:null}]};
for(const [width,height] of [[1280,800],[390,844]])test(`automation AI ${width}x${height}`,async t=>{
 const browser = await launchBrowser(t);
 const page=await browser.newPage({viewport:{width,height},isMobile:width<900,hasTouch:width<900});page.setDefaultTimeout(4000);
 const errors=[];page.on('pageerror',e=>errors.push(e.message));t.after(()=>assert.deepEqual(errors,[]));
 const puts=[];
 await routeConsole(page, async (route, {request: req, pathname: name}) => {
  if(name==='/console/api/automation/routines')return route.fulfill({json:{routines:[]}});
  if(name==='/console/api/automation/jobs')return route.fulfill({contentType:'application/json',body:JSON.stringify(JOBS)});
  if(name==='/console/api/automation/ai-policy'&&req.method()==='PUT'){puts.push({body:JSON.parse(req.postData()),csrf:req.headers()['x-console-request']});return route.fulfill({contentType:'application/json',body:'{}'});}
  const data=name.endsWith('/board')?{items:[],slots:{},places:[]}:name.endsWith('/usage')?{now:Math.floor(Date.now()/1000),backends:[]}:{};
  return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
 });
 await page.goto('http://console.test/?lang=en#schedules');
 const nav=page.locator('.nav-automation').first();
 await nav.waitFor({state:'attached'});
 assert.equal(await page.locator('.nav-automation').count(),1);
 await nav.evaluate(b=>b.click());
 const card=page.locator('.card.automation');
 await card.locator('tbody').waitFor();
 assert.match(await card.textContent(),/Not saved yet/);
 assert.match(await card.textContent(),/Claude · opus · high/);
 const rows=card.locator('tbody tr');
 assert.equal(await rows.count(),2);
 assert.match(await rows.nth(0).textContent(),/Last run: Claude · opus · high \(Follow the master\)/);
 assert.match(await rows.nth(1).textContent(),/Reports · disabled/);
 assert.match(await rows.nth(1).textContent(),/does not say uses_ai = true/);
 assert.match(await rows.nth(1).textContent(),/Last run: no run recorded yet/);
 assert.doesNotMatch(await rows.nth(0).textContent(),/uses_ai/);
 // Plain job: use the default → Claude with a model and effort.
 const plain=rows.nth(1);
 await plain.locator('select.auto-choice').selectOption('claude');
 await plain.locator('input.auto-model').fill('sonnet');
 await plain.locator('select.auto-effort').selectOption('high');
 const refreshed = page.waitForResponse(r => r.url().endsWith('/automation/routines'));
 await card.locator('.auto-routines button').click();
 await refreshed;
 await card.getByText(/No routines registered/).waitFor();
 assert.equal(await plain.locator('input.auto-model').inputValue(),'sonnet');
 await card.locator('button.primary').click();
 await page.waitForFunction(()=>document.querySelector('.toast')!==null);
 assert.equal(puts.length,1);
 assert.equal(puts[0].csrf,'1');
 assert.deepEqual(puts[0].body,{default:{mode:'backend',backend:'codex',model:null,effort:null},
  jobs:{deep:{mode:'master'},plain:{mode:'backend',backend:'claude',model:'sonnet',effort:'high'}}});
});

for (const [lang, width] of [['en', 1280], ['ja', 360]]) test('built-in routines ' + lang, async t => {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport:{width,height:740}, isMobile:width<900, hasTouch:width<900});
  page.setDefaultTimeout(3500);
  const errors = [], writes = [];
  page.on('pageerror', e => errors.push(e.message));
  const base = '/console/api/automation/routines';
  const at = '2026-11-20T12:30:00Z';
  const job = {id:'report', name:'<report>' + 'a'.repeat(60), enabled:true, interval_seconds:600,
    timeout_seconds:60, retries:1, next_run_at:at, running:false,
    history:['failed','success'].map(status => ({status, started_at:at, finished_at:at, attempt:1}))};
  let busy = true;
  await routeConsole(page, async (route, {request, pathname}) => {
    const reply = (json, status=200) => route.fulfill({json,status});
    if (pathname === '/console/api/automation/jobs') return reply({error:'unavailable'},503);
    if (pathname === base) return reply({routines:[job]});
    if (pathname.startsWith(base+'/')) {
      writes.push([request.method(), pathname, request.postDataJSON(), request.headers()['x-console-request']]);
      if (pathname.endsWith('/run')) {
        if (busy) { busy = false; return reply({error:'busy'},409); }
        job.running = true;
      } else {
        job.enabled = request.postDataJSON().enabled;
        if (!job.enabled) job.running = false;
      }
      return reply({ok:true});
    }
    return reply(pathname.endsWith('/board') ? {items:[],slots:{},places:[]} :
      pathname.endsWith('/usage') ? {now:1,backends:[]} : {});
  });
  await page.goto('http://console.test/?lang='+lang+'#schedules');
  await page.locator('.nav-automation').first().evaluate(b => b.click());
  const panel = page.locator('.auto-routines');
  const button = (en, ja) => panel.getByRole('button',{name:lang==='ja'?ja:en,exact:true});
  await panel.locator('summary').click();
  assert.equal(await panel.locator('li').count(),2);
  assert.match(await panel.innerText(),lang==='ja'?/失敗/:/Failed/);
  assert.match(await panel.innerText(),lang==='ja'?/10分ごと/:/Every 10 min/);
  assert.equal(await panel.locator('time').first().getAttribute('datetime'),at);
  assert.ok(await panel.evaluate(el => el.scrollWidth <= el.clientWidth && !el.querySelector('input,textarea,report')));
  await button('Pause','停止').click();
  await button('Enable','有効にする').waitFor();
  await button('Retry once','1回再試行').click();
  await panel.getByText(lang==='ja'?/すでに実行中/:/Already running/).waitFor();
  job.history[0].status = 'pending';
  await button('Retry once','1回再試行').click();
  await panel.locator('button:disabled').waitFor();
  assert.equal(await panel.locator('li').count(),2);
  const cancel = button('Cancel and pause','中断して停止');
  page.once('dialog', dialog => dialog.dismiss());
  await cancel.click();
  assert.equal(writes.length,3);
  page.once('dialog', dialog => dialog.accept());
  await cancel.click();
  await button('Enable','有効にする').click();
  await panel.getByText(lang==='ja'?/保留/:/Pending/).first().waitFor();
  await button('Pause','停止').waitFor();
  assert.ok(await page.locator('.card.automation').evaluate(el => el.scrollWidth <= el.clientWidth));
  assert.deepEqual(writes, [
    ['PUT',base+'/report',{enabled:false},'1'],
    ['POST',base+'/report/run',{},'1'], ['POST',base+'/report/run',{},'1'],
    ['PUT',base+'/report',{enabled:false},'1'], ['PUT',base+'/report',{enabled:true},'1']
  ]);
  assert.deepEqual(errors,[]);
});

test('no registered routines or private jobs with AI still allows choosing a default AI', async t => {
  const browser = await launchBrowser(t);
  const page = await browser.newPage();
  page.setDefaultTimeout(3000);
  await routeConsole(page, (route, {pathname}) => {
    const json = pathname.endsWith('/automation/jobs') ? {...JOBS, jobs:[]} :
      pathname.endsWith('/automation/routines') ? {routines:[]} :
      pathname.endsWith('/board') ? {items:[],slots:{},places:[]} :
      pathname.endsWith('/usage') ? {now:1,backends:[]} : {};
    return route.fulfill({json});
  });
  await page.goto('http://console.test/?lang=en#schedules');
  await page.locator('.nav-automation').first().evaluate(b => b.click());
  await page.locator('.auto-default select.auto-choice').waitFor();
  const card = page.locator('.card.automation');
  assert.match(await card.innerText(), /No private job uses an AI yet/);
  assert.doesNotMatch(await card.innerText(), /null/);
  assert.equal(await card.locator('table, input[type=search]').count(), 0);
  await card.getByText(/No routines registered/).waitFor();
});

test('the times of a job are in the reader\'s language', async t => {
  const browser = await launchBrowser(t);
  const page = await browser.newPage();
  page.setDefaultTimeout(3000);
  await routeConsole(page, (route, {pathname}) => {
    const json = pathname.endsWith('/automation/jobs') ? {...JOBS, jobs:[{...JOBS.jobs[0], schedules:['18:50 on fri']}]} :
      pathname.endsWith('/automation/routines') ? {routines:[]} :
      pathname.endsWith('/board') ? {items:[],slots:{},places:[]} :
      pathname.endsWith('/usage') ? {now:1,backends:[]} : {};
    return route.fulfill({json});
  });
  await page.goto('http://console.test/?lang=ja#schedules');
  await page.locator('.nav-automation').first().evaluate(b => b.click());
  await page.locator('.auto-table').getByText(/金曜 18:50/).waitFor();
});
