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
