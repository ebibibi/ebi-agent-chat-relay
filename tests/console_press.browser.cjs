// A press always answers at once (#2441): a ring where it landed, a line while the request it
// started is open, the change itself for simple fields, and what failed when it did fail.
// A board refresh that lands between press and release must not swallow the click.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

const defaults={backend:'claude',model:'opus',effort:'high',backends:['claude'],models:[],efforts:['high'],skills:[],commands:[]};
function gate(){let open;const wait=new Promise(r=>{open=r;});return {wait,open};}

async function setup(t,{viewport={width:1280,height:800}}={}){
 const browser=await launchBrowser(t);
 const page=await browser.newPage({viewport});page.setDefaultTimeout(4000);
 const errors=[];page.on('pageerror',e=>errors.push(e.message));t.after(()=>assert.deepEqual(errors,[]));
 const world={items:[1,2,3].map(n=>({id:`t10${n}`,thread_id:`10${n}`,title:`Thread ${n}`,status:'idle',bucket:'idle',priority:2})),
  writes:[],boards:0,onWrite:null,onBoard:null};
 await routeConsole(page,async(route,{request,pathname:name})=>{
  const json=(data,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(data)});
  if(request.method()!=='GET'&&!name.endsWith('/secretary/events')&&!name.endsWith('/timing')){
   world.writes.push(`${request.method()} ${name}`);
   const answer=await world.onWrite?.(request);
   return json(answer?.body||{},answer?.status||200);
  }
  if(name.endsWith('/board')){world.boards++;const items=structuredClone(world.items);await world.onBoard?.();return json({items,slots:{},places:[]});}
  if(name.endsWith('/messages'))return json({messages:[]});
  return json(/\/(commands|children|defaults)$/.test(name)?defaults:{});
 });
 await page.goto('http://console.test/?lang=en#idle/t101');
 await page.waitForSelector('.d-pin',{state:'attached'});
 return {page,world};
}
const pin=page=>page.locator('.d-head .d-pin');

test('a press shows the ring, the change and the open request before any answer',async t=>{
 const {page,world}=await setup(t);
 const held=gate();world.onWrite=()=>held.wait;
 const now=await page.evaluate(()=>{
  document.querySelector('.d-pin').click();
  return {ring:document.querySelectorAll('.press-ring').length,line:document.querySelector('.press-status')?.textContent,
   pressed:document.querySelector('.d-pin').getAttribute('aria-pressed')};
 });
 assert.equal(now.ring,1,'a ring in the same task as the click');
 assert.match(now.line,/Pin/,'the line names what was pressed');
 assert.equal(now.pressed,'true','the pin is on before the server answers');
 // A poll that still has the old state must not take the change back while the request is open.
 await page.evaluate(()=>refresh());
 assert.equal(await pin(page).getAttribute('aria-pressed'),'true');
 world.items[0].pinned_at='2026-12-25T00:00:00Z';
 held.open();
 await page.waitForFunction(()=>!document.querySelector('.press-status .press-work:not([hidden])'));
 assert.equal(await pin(page).getAttribute('aria-pressed'),'true');
});

test('a refused change is put back and the failure stays, naming the action',async t=>{
 const {page,world}=await setup(t);
 const held=gate();world.onWrite=async()=>{await held.wait;return {status:500,body:{error:'disk is full'}};};
 await pin(page).click();
 assert.equal(await pin(page).getAttribute('aria-pressed'),'true');
 await page.evaluate(()=>refresh());
 held.open();
 const fail=page.locator('.press-status .press-fail');
 await fail.waitFor();
 assert.match(await fail.textContent(),/Pin.*disk is full/s);
 assert.equal(await pin(page).getAttribute('aria-pressed'),'false','the pin is off again');
 await page.waitForTimeout(3000);
 assert.equal(await fail.isVisible(),true,'still readable after a toast would be gone');
 await fail.locator('button').click();
 assert.equal(await fail.isVisible(),false);
});

test('a lost connection puts the change back without a board to read',async t=>{
 const {page}=await setup(t);
 await page.context().setOffline(true);
 await page.unrouteAll();await page.route('**/*',r=>r.abort());
 await pin(page).click();
 await page.locator('.press-status .press-fail').waitFor();
 assert.equal(await pin(page).getAttribute('aria-pressed'),'false');
});

for(const [name,selector,happened] of [
 ['a detail header button','.d-head .d-pin',w=>w.writes.some(x=>x.startsWith('PATCH'))],
 ['a list row','.row[data-item-id="t102"] .title',(w,page)=>page.evaluate(()=>state.open==='t102')],
])test(`a refresh between press and release does not swallow the click: ${name}`,async t=>{
 const {page,world}=await setup(t);
 const box=await page.locator(selector).first().boundingBox();
 await page.mouse.move(box.x+box.width/2,box.y+box.height/2);
 await page.mouse.down();
 const before=world.boards;
 world.items[2].title='Changed meanwhile';
 await page.evaluate(()=>{state.boardSig='';refresh();});
 await page.waitForTimeout(250);
 assert.ok(world.boards>before,'the board answered during the press');
 await page.mouse.up();
 await page.waitForTimeout(150);
 assert.equal(await happened(world,page),true,'the click arrived');
 await page.waitForFunction(()=>document.querySelector('.list-pane').textContent.includes('Changed meanwhile'));
});

test('background requests and plain navigation show no request line',async t=>{
 const {page}=await setup(t);
 await page.locator('.row[data-item-id="t102"] .title').click();
 await page.waitForTimeout(100);
 assert.equal(await page.locator('.press-status .press-work:visible').count(),0);
});

test('on a phone the line stays inside the screen and lets taps through',async t=>{
 const {page,world}=await setup(t,{viewport:{width:390,height:844}});
 const held=gate();world.onWrite=()=>held.wait;
 await page.keyboard.press('p');
 const line=page.locator('.press-status');
 await line.locator('.press-work').waitFor();
 const box=await line.boundingBox();
 assert.ok(box.x>=0&&box.x+box.width<=390,JSON.stringify(box));
 assert.equal(await line.evaluate(el=>getComputedStyle(el).pointerEvents),'none');
 held.open();
});
