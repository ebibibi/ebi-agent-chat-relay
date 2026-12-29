// Focus rows from Ebi Workspace: "Tell the AI" what should become of a task, and see the result.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_tasktell.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

const row = (kind, path, text, line) => ({kind,path,text,raw:line ? `${text} 📅2026-10-17` : null,line,revision:line ? 'v1' : null,
  score:50,priority:'P1',status:null,due:null,days:null,stale_days:null});

test('Tell the AI about a task from its row', {timeout: 60000}, async t => {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport:{width:1280,height:900},locale:'ja-JP'});
  page.setDefaultTimeout(8000);
  const report = row('project','Work/Site','Submit the report',3);
  const server = {asks:[],plans:[],items:[],messages:[],fail:false,
    plan:{available:true,date:'2026-10-16',total:2,lapsed:0,items:[report,row('single','Work','Call back',2)],
      stalled_total:2,stalled:[report,row('no_next','Old/Plain',null,null)],
      waiting:[{path:'Work/Site',who:'Vendor',what:'Quote',since:null,due:'2026-10-30',days:14}]}};
  await routeConsole(page, async (route, {url, request, pathname: p}) => {
    let data = {}, status = 200;
    if (p.endsWith('/board')) data = {items:server.items,slots:{},places:[]};
    else if (p.endsWith('/workspace/plan')) { server.plans.push(url.search); data = server.plan; }
    else if (p.endsWith('/uploads')) data = {url:'/console/api/files/0/abc/shot.png'};
    else if (p.endsWith('/workspace/note/ask')) {
      server.asks.push(request.postDataJSON());
      if (server.fail) { status = 500; data = {error:'no agent'}; }
      else { status = 201; data = {item:{id:'t9'}}; }
    } else if (p.endsWith('/messages')) data = {messages:server.messages};
    else if (p.endsWith('/workspace')) data = {available:true,entries:[]};
    return route.fulfill({status,contentType:'application/json',body:JSON.stringify(data)});
  });
  await page.goto('http://console.test/');
  await page.evaluate(() => setView('focus'));
  const top = page.locator('.ws-focus:not(.ws-focus-waiting):not(.ws-focus-stalled):not(.ws-focus-told) .ws-focus-item');
  await top.first().waitFor();

  // Every row has the button, also a project without a next action and a waiting entry.
  assert.equal(await page.locator('.ws-focus-item').count(), 5);
  assert.equal(await page.locator('.ws-focus-item .ws-tell-btn').count(), 5);
  assert.equal(await page.locator('.ws-focus-told').count(), 0);

  // The box opens on that row only (the same project is in the stalled card too) with the focus.
  await top.first().locator('.ws-tell-btn').click();
  assert.equal(await page.locator('.ws-tell').count(), 1);
  const area = top.first().locator('.ws-tell-text');
  assert.ok(await area.evaluate(el => el === document.activeElement));

  // Typing survives a redraw in place; without the focus the words are still there.
  await area.fill('これは私の仕事ではない');
  await area.evaluate(el => { window.typed = el; });
  await page.evaluate(() => render());
  assert.ok(await page.evaluate(() => window.typed.isConnected && document.activeElement === window.typed));
  await page.evaluate(() => { window.typed.blur(); render(); });
  assert.equal(await area.inputValue(), 'これは私の仕事ではない');

  // A failed send keeps the words.
  server.fail = true;
  await area.press('Control+Enter');
  await page.getByText('no agent').first().waitFor();
  assert.equal(await area.inputValue(), 'これは私の仕事ではない');
  server.fail = false;

  // A picked file goes along; the task, its note and its line are named.
  await top.first().locator('.ws-tell input[type=file]').setInputFiles({name:'shot.png',mimeType:'image/png',buffer:Buffer.from('x')});
  await top.first().locator('.paste-item:not(.busy)').waitFor();
  server.items = [{id:'t9',thread_id:'9',title:'🤖 Site',status:'running',bucket:'ai',running:true,last_activity_at:'2026-01-05T09:00:00Z'}];
  await top.first().locator('.ws-tell button[type=submit]').click();
  const told = page.locator('.ws-told');
  await told.getByText('作業中').waitFor();
  assert.deepEqual(server.asks.at(-1), {path:'02_Contexts/Work/Site/status.md',text:'これは私の仕事ではない',task:true,
    about:'Submit the report 📅2026-10-17',revision:'v1',files:['/console/api/files/0/abc/shot.png']});
  assert.equal(await page.locator('.ws-tell').count(), 0);
  assert.equal(await page.evaluate(() => state.open || null), null, 'the person stays in the list');

  // The agent finished: its answer shows, the list is read past the cache, and the task is gone.
  server.messages = [{id:'1',kind:'agent',is_bot:true,author:'a',content:'タスクから外しました。',created_at:'2026-01-05T09:00:00Z'}];
  server.items = [{...server.items[0],status:'idle',running:false,last_activity_at:'2026-01-05T09:01:00Z'}];
  server.plan = {...server.plan,items:server.plan.items.slice(1),stalled:server.plan.stalled.slice(1)};
  await page.evaluate(() => refresh());
  await told.getByText('タスクから外しました。').waitFor();
  await page.waitForFunction(() => ![...document.querySelectorAll('.ws-focus-item:not(.ws-told)')].some(n => n.textContent.includes('Submit the report')));
  const fresh = () => server.plans.filter(q => q === '?fresh=1').length;
  assert.equal(fresh(), 1);
  await page.evaluate(() => { render(); render(); });
  await page.waitForTimeout(200);
  assert.equal(fresh(), 1, 'a redraw does not read the list again');
  assert.match(await told.innerText(), /Submit the report/);

  // An agent that asks back says so. A reload of the page keeps the card.
  server.items = [{...server.items[0],status:'waiting',last_activity_at:'2026-01-05T09:02:00Z'}];
  await page.reload();
  await page.evaluate(() => setView('focus'));
  await told.getByText('あなたの返事を待っています').waitFor();

  // Words about a waiting entry and a project without a task go to its status.md.
  await page.locator('.ws-focus-waiting .ws-tell-btn').click();
  await page.locator('.ws-focus-waiting .ws-tell-text').fill('もう届いた');
  await page.locator('.ws-focus-waiting .ws-tell-text').press('Control+Enter');
  await page.waitForFunction(() => !document.querySelector('.ws-tell'));
  assert.deepEqual(server.asks.at(-1), {path:'02_Contexts/Work/Site/status.md',text:'もう届いた',task:true,about:'Vendor / Quote'});
  const plain = page.locator('.ws-focus-item', {hasText:'Old/Plain'});
  await plain.locator('.ws-tell-btn').click();
  await plain.locator('.ws-tell button[type=submit]').click(); // nothing written: nothing sent
  assert.equal(server.asks.length, 3);
  if (process.env.SHOT) await page.screenshot({path:process.env.SHOT});

  // On a phone nothing sticks out.
  await page.setViewportSize({width:390,height:844});
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= 390));
  await told.first().getByRole('button', {name:'一覧から消す'}).click();
  await page.waitForFunction(() => document.querySelectorAll('.ws-told').length < 2);
});
