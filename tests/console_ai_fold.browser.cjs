// "Auto" display (#1760): the LLM details of a thread (its AI and its children's AI, the model
// line above the reply box, the 🧠 context percentage) fold behind one "🤖 Auto: …" line, one
// tap opens all of them, the choice survives a reload, the operator's default applies only to
// a browser that never chose, and a context window about to run out stays on screen while folded.
// Run with NODE_PATH pointing at a node_modules that has playwright. CONSOLE_SCREENSHOT_DIR=…
// writes the screenshots used in the PR.
const {test}=require('node:test'),assert=require('node:assert/strict');
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'../claude_discord/console/static');
const shots=process.env.CONSOLE_SCREENSHOT_DIR;

async function setup(t,{width=1280,height=900,pct=34,operator='folded',stored=null,lang='en'}={}){
 const browser=await chromium.launch({headless:true,args:['--no-sandbox']});t.after(()=>browser.close());
 const mobile=width<900;
 const context=await browser.newContext({viewport:{width,height},isMobile:mobile,hasTouch:mobile,locale:'ja-JP'});
 const page=await context.newPage();page.setDefaultTimeout(4000);
 const errors=[];page.on('pageerror',e=>errors.push(e.message));t.after(()=>assert.deepEqual(errors,[]));
 if(stored!==null)await page.addInitScript(v=>{if(!sessionStorage.getItem('seeded')){localStorage.setItem('aiDetailsOpen',v);sessionStorage.setItem('seeded','1');}},stored);
 const ctx={used:Math.round(pct*2000),window:200000,pct};
 await page.route('http://console.test/**',async route=>{
  const p=new URL(route.request().url()).pathname;
  if(p==='/'||p.startsWith('/static/')){const file=p==='/'?'index.html':path.basename(p);return route.fulfill({body:fs.readFileSync(path.join(root,file)),contentType:file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html'});}
  let data={};
  if(p.endsWith('/me'))data={identity:'token',ui:{ai_details:operator}};
  else if(p.endsWith('/board'))data={items:[{id:'t100',thread_id:'100',title:'Fix the login page',status:'idle',bucket:'idle',context:ctx}],slots:{},places:[]};
  else if(p.endsWith('/children'))data={backend:'codex',model:'gpt-6',effort:'medium',backends:['claude','codex'],models:[],efforts:[]};
  else if(p.endsWith('/commands'))data={backend:'claude',model:'opus',effort:'high',commands:[],skills:[],builtins:[],backends:['claude','codex'],models:[{value:'opus'}],efforts:['high','medium']};
  else if(p.endsWith('/parent-mode'))data={mode:'default',enabled:false,default_enabled:false,is_child:false};
  else if(p.endsWith('/messages'))data={messages:[{id:'m1',kind:'agent',content:'Done: the login page loads again.'}]};
  return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
 });
 await page.goto(`http://console.test/?lang=${lang}#idle/t100`);await page.locator('#reply').waitFor();
 await page.waitForFunction(()=>/opus/.test(document.querySelector('.ai-fold-toggle')?.dataset.summary||''));
 return {page};
}
const visible=(page,sel)=>page.locator(sel).first().isVisible();
const details=['.team-manager-ai','.team-child-ai','.slash-now','.d-ctx'];

test('folded by default: one Auto line, every LLM control one tap away, remembered',async t=>{
 const {page}=await setup(t);
 const toggle=page.locator('.ai-fold-toggle');
 assert.equal(await toggle.textContent(),'🤖 Auto: Claude · opus · high ▸');
 assert.equal(await toggle.getAttribute('aria-expanded'),'false');
 for(const sel of details)assert.equal(await visible(page,sel),false,`${sel} folded`);
 assert.equal(await visible(page,'.team-parent'),true,'parent mode is not an LLM detail');
 assert.equal(await visible(page,'.slash-hint'),true,'the / hint stays');
 if(shots)await page.screenshot({path:`${shots}/folded-1280.png`});
 await toggle.click();
 assert.equal(await toggle.getAttribute('aria-expanded'),'true');
 for(const sel of details)assert.equal(await visible(page,sel),true,`${sel} shown`);
 assert.match(await page.locator('.team-child-ai').innerText(),/gpt-6/);
 if(shots)await page.screenshot({path:`${shots}/open-1280.png`});
 // The picker itself is unchanged.
 await page.locator('.team-manager-ai').click();
 await page.locator('.backend-picker').waitFor();
 await page.locator('.backend-picker button[aria-label=close]').click();
 await page.reload();await page.locator('#reply').waitFor();
 assert.equal(await page.locator('.ai-fold-toggle').getAttribute('aria-expanded'),'true','remembered');
 assert.equal(await visible(page,'.team-manager-ai'),true);
 await page.locator('.ai-fold-toggle').click();
 await page.reload();await page.locator('#reply').waitFor();
 assert.equal(await visible(page,'.team-manager-ai'),false,'folding is remembered too');
});

test('context at the alert level stays out while folded, in the head and in the list',async t=>{
 const {page}=await setup(t,{pct:93});
 assert.equal(await page.evaluate(()=>ConsoleAiFold.CONTEXT_ALERT_PCT),90);
 assert.equal(await visible(page,'.d-ctx'),true);
 assert.match(await page.locator('.d-ctx').innerText(),/93%/);
 assert.equal(await visible(page,'#list .ctx'),true);
 assert.equal(await visible(page,'.team-manager-ai'),false);
});

test('below the alert level the list row folds its percentage too',async t=>{
 const {page}=await setup(t,{pct:89});
 assert.equal(await page.locator('#list .ctx').count(),1);
 assert.equal(await visible(page,'#list .ctx'),false);
});

test('the operator default opens a browser that never chose, not one that did',async t=>{
 const {page}=await setup(t,{operator:'open'});
 await page.waitForFunction(()=>document.documentElement.classList.contains('ai-open'));
 for(const sel of details)assert.equal(await visible(page,sel),true,`${sel} shown`);
 const other=await setup(t,{operator:'open',stored:'0'});
 assert.equal(await visible(other.page,'.team-manager-ai'),false);
});

for(const [width,height] of [[390,844]])test(`phone ${width}px: Auto line in the tools panel, urgent context in the head`,async t=>{
 const {page}=await setup(t,{width,height,pct:95,lang:'ja'});
 assert.equal(await visible(page,'#d-head .d-ctx'),true,'urgent context stays in the head row');
 assert.equal(await page.locator('#d-head .d-ctx .d-ctx-more').isVisible(),false);
 if(shots)await page.screenshot({path:`${shots}/phone-head-${width}.png`});
 await page.locator('.d-more').click();
 const toggle=page.locator('.ai-fold-toggle');
 assert.match(await toggle.textContent(),/^🤖 おまかせ: Claude · opus · high ▸$/);
 assert.equal(await visible(page,'.team-child-ai'),false);
 if(shots)await page.screenshot({path:`${shots}/phone-folded-${width}.png`});
 await toggle.click();
 assert.equal(await visible(page,'.team-child-ai'),true);
 if(shots)await page.screenshot({path:`${shots}/phone-open-${width}.png`});
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'no sideways scroll');
});
