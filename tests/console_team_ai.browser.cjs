// Run with Playwright installed: node --test tests/console_team_ai.browser.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const {fixture, setupWithClipboard: setup} = require('./console_board.cjs');

for (const width of [1440,390]) test(`independent manager and child AI pickers at width ${width}`, async t => {
 const app=await setup(t,[fixture('t100')]);const page=app.page;
 await page.setViewportSize({width,height:844});
 const configs={manager:{backend:'claude',model:'opus'},child:{backend:'claude',model:'sonnet'},global:{backend:'claude',model:'sonnet'}};
 const requests=[];
 await page.route('**/console/api/**',async route=>{
  const url=new URL(route.request().url());
  const scope=url.pathname.endsWith('/defaults/children')?'global':url.pathname.endsWith('/children')?'child':/\/(command|commands)$/.test(url.pathname)?'manager':null;
  if(!scope)return route.fallback();
  const c=configs[scope];
  if(route.request().method()==='POST'){
   const body=route.request().postDataJSON();requests.push([scope,body]);
   c[body.name]=body.arg;if(body.name==='backend')c.model='';
  }
  const catalog={...c,backends:['claude','codex','pi'],models:[{value:c.backend==='pi'?'provider/gpt-6.1-sol':'opus'}],efforts:['high','medium']};
  await route.fulfill({contentType:'application/json',body:JSON.stringify(route.request().method()==='POST'?{catalog}:catalog)});
 });
 await page.evaluate(()=>openItem('t100'));
 if(width===390)await page.locator('.d-more').click();
 // Folded behind the "Auto" line by default (#1760): one tap opens the pickers.
 assert.equal(await page.locator('.team-child-ai').isVisible(),false);
 await page.locator('.ai-fold-toggle').click();
 await page.locator('.team-child-ai').click();
 await page.locator('.backend-picker').getByRole('button',{name:'pi',exact:true}).click();
 await page.locator('.backend-picker').getByRole('button',{name:'provider/gpt-6.1-sol',exact:true}).click();
 await page.locator('.backend-picker').getByRole('button',{name:'high',exact:true}).click();
 await page.locator('.backend-picker button[aria-label=close]').click();
 assert.equal(configs.manager.backend,'claude');
 assert.equal(configs.child.backend,'pi');assert.equal(configs.child.model,'provider/gpt-6.1-sol');
 assert.match(await page.locator('.team-child-ai').innerText(),/gpt-6.1-sol/);
 await page.locator('.team-manager-ai').click();
 await page.locator('.backend-picker').getByRole('button',{name:'Codex',exact:true}).click();
 await page.locator('.backend-picker button[aria-label=close]').click();
 assert.equal(configs.manager.backend,'codex');assert.equal(configs.child.backend,'pi');
 if(width===390){await page.locator('.mobile-tools-close').click();await page.locator('.detail-nav-toggle').click();}
 await page.locator('#nav-settings-toggle').click();
 await page.locator('.nav-child-ai').click();
 await page.locator('.backend-picker').getByRole('button',{name:'pi',exact:true}).click();
 await page.locator('.backend-picker button[aria-label=close]').click();
 assert.equal(configs.global.backend,'pi');
 assert.deepEqual(requests.map(r=>r[0]),['child','child','child','manager','global']);
});

test('captured notes do not display a phantom AI control', async t => {
 const {page}=await setup(t,[fixture('note',{thread_id:null,note:'Draft note'})]);
 await page.evaluate(()=>openItem('note'));
 assert.equal(await page.locator('.team-settings').count(),0);
 assert.equal(await page.locator('#detail').evaluate(node=>[...node.childNodes].filter(n=>n.nodeType===Node.TEXT_NODE).map(n=>n.textContent).join('')),'');
});

for (const width of [1440, 390]) test(`thread AI stays in sync across both pickers and slash commands at ${width}px`, async t => {
 const {page} = await setup(t, [fixture('t100'), fixture('t200')]);
 await page.setViewportSize({width, height:844});
 const current = {backend:'codex', model:'gpt-test', effort:'high'};
 const catalog = () => ({...current, backends:['codex','antigravity'], commands:[{name:'effort'}],
  skills:[], models:[{value:'gemini-test'}], efforts:['high','medium']});
 await page.route('**/items/t100/command*', async route => {
  if (route.request().method() === 'POST') {
   const {name,arg} = route.request().postDataJSON();
   current[name] = arg;
   if (name === 'backend') current.model = 'gemini-test';
   return route.fulfill({json:{catalog:catalog()}});
  }
  await route.fulfill({json:catalog()});
 });
 await page.evaluate(()=>openItem('t100'));
 if (width===390) await page.locator('.d-more').click();
 await page.locator('.ai-fold-toggle').click();
 const manager = page.locator('.team-manager-ai'), reply = page.locator('.slash-now');
 const check = async expected => {
  assert.ok((await manager.textContent()).includes(expected));
  assert.ok((await reply.textContent()).includes(expected));
  assert.equal(await page.locator('.ai-fold-toggle').getAttribute('data-summary'), expected);
 };
 const choose = async (button, name) => {
  await button.click();
  const picker = page.locator('.backend-picker');
  await picker.getByRole('button',{name,exact:true}).click();
  await picker.getByRole('button',{name,exact:true,pressed:true}).waitFor();
  await picker.locator('button[aria-label=close]').click();
 };
 // On phones the composer label is hidden. Use the manager in the tools panel.
 await choose(width===390 ? manager : reply, 'Antigravity');
 await check('Antigravity · gemini-test · high');
 await choose(manager, 'medium');
 await check('Antigravity · gemini-test · medium');
 if (width===390) await page.locator('.mobile-tools-close').click();
 await page.locator('#reply').fill('/effort high');
 await page.locator('.reply-send').click();
 await page.waitForFunction(()=>document.querySelector('#reply').value==='');
 await check('Antigravity · gemini-test · high');
 await page.evaluate(()=>openItem('t200'));
 current.model = 'changed-elsewhere';
 await page.evaluate(()=>openItem('t100'));
 await page.waitForFunction(()=>document.querySelector('.team-manager-ai')?.textContent.includes('changed-elsewhere'));
 await check('Antigravity · changed-elsewhere · high');
});

test('a slow settings read cannot undo a slash command or change another thread', async t => {
 const {page} = await setup(t, [fixture('t100'), fixture('t200')]);
 const base = {backend:'codex', model:'original', commands:[{name:'model'}], skills:[]};
 let delayed;
 await page.route('**/items/t100/commands', route => {
  if (delayed) return delayed(route);
  return route.fulfill({json:base});
 });
 await page.route('**/items/t100/command', route => route.fulfill({json:{
  catalog:{...base, model:route.request().postDataJSON().arg},
 }}));
 await page.route('**/items/t200/commands', route => route.fulfill({json:{...base, model:'other'}}));
 await page.evaluate(()=>openItem('t100'));
 await page.waitForFunction(()=>document.querySelector('.slash-now')?.textContent.includes('original'));
 const startRead = async () => {
  const request = new Promise(resolve => { delayed = resolve; });
  await page.evaluate(()=>{window.reading = ConsoleSlash.refresh('t100');});
  return request;
 };
 const stale = await startRead();
 await page.evaluate(()=>ConsoleSlash.run('t100','/model updated'));
 await stale.fulfill({json:base});
 await page.evaluate(()=>window.reading);
 for (const selector of ['.team-manager-ai','.slash-now']) {
  assert.match(await page.locator(selector).textContent(),/updated/);
 }
 const oldThread = await startRead();
 await page.evaluate(()=>openItem('t200'));
 await page.waitForFunction(()=>document.querySelector('.slash-now')?.textContent.includes('other'));
 await oldThread.fulfill({json:base});
 await page.evaluate(()=>window.reading);
 for (const selector of ['.team-manager-ai','.slash-now']) {
  assert.match(await page.locator(selector).textContent(),/other/);
 }
});

test('a command that finishes after leaving and reopening its thread updates the open view', async t => {
 const {page} = await setup(t, [fixture('t100'), fixture('t200')]);
 const current = {backend:'codex', model:'original', commands:[{name:'model'}], skills:[]};
 let finish;
 const finished = new Promise(resolve => { finish = resolve; });
 let reads = 0;
 await page.route('**/items/t100/commands', route => { reads += 1; return route.fulfill({json:{...current}}); });
 await page.route('**/items/t100/command', async route => {
  const {arg} = route.request().postDataJSON();
  await finished;
  current.model = arg;
  await route.fulfill({json:{catalog:{...current}}});
 });
 await page.route('**/items/t200/commands', route => route.fulfill({json:{...current, model:'other'}}));
 const shows = text => page.waitForFunction(expected => ['.team-manager-ai','.slash-now'].every(
  selector => document.querySelector(selector)?.textContent.includes(expected)), text, {timeout:5000});
 await page.evaluate(()=>openItem('t100'));
 await shows('original');
 await page.evaluate(()=>{window.command = ConsoleSlash.run('t100','/model updated');});
 await page.evaluate(()=>openItem('t200'));
 await shows('other');
 const before = reads;
 await page.evaluate(()=>openItem('t100'));
 await shows('original');
 assert.ok(reads > before);
 finish();
 await page.evaluate(()=>window.command);
 await shows('updated');
 assert.match(await page.locator('.ai-fold-toggle').getAttribute('data-summary'),/updated/);
});
