// On a phone the tools above the list fold so the list keeps most of the screen: the capture box
// shows one line until it is used and the filter shares a row with "show done". Nothing is removed: a tap on the box brings back
// its options, Send and the Workspace picker, and they stay while there is something to send.
// Wide screens keep every row open.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {launchBrowser}=require('./console_browser.cjs');
const {routeConsole}=require('./console_static.cjs');
const now=Math.floor(Date.now()/1000);
const win=(type,u,s=3600)=>({type,utilization:u,resets_at:now+s,status:u>=1?'rejected':'allowed',reset:false});
// The shape reported from a phone: the default backend has two pooled logins and another is used up.
const USAGE={now,backends:[
 {backend:'codex',profile:'default',available:false,unavailable_until:now+300000,windows:[win('five_hour',1,6000),win('seven_day',.96,300000)]},
 {backend:'antigravity',profile:'agy-main',available:true,unavailable_until:null,windows:[win('gemini',.1,590000)]},
 {backend:'antigravity',profile:'agy-sub',available:true,unavailable_until:null,windows:[win('gemini',0,600000)]},
 {backend:'claude',profile:null,available:true,unavailable_until:null,windows:[win('five_hour',.2),win('seven_day',.3)]}]};
const items=Array.from({length:8},(_,i)=>({id:`t${i}`,thread_id:String(100+i),title:`作業 ${i}`,status:'running',bucket:'ai',running:true}));
async function open(t,width){
 const browser=await launchBrowser(t);
 const phone=width<900;
 const page=await browser.newPage({viewport:{width,height:844},isMobile:phone,hasTouch:phone});
 page.setDefaultTimeout(4000);
 const errors=[];page.on('pageerror',e=>errors.push(e.message));t.after(()=>assert.deepEqual(errors,[]));
 await routeConsole(page,async(route,{pathname:p})=>{
  const data=p.endsWith('/board')?{items,slots:{},places:[]}
   :p.endsWith('/usage')?USAGE
   :p.endsWith('/defaults')?{backend:'antigravity',model:null,effort:null}
   :p.endsWith('/workspace')?{available:true,entries:[{path:'Work/Site',kind:'project',tasks:[]}]}
   :{};
  return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
 });
 await page.goto('http://console.test/?lang=ja#ai');
 await page.locator('#workspace-capture select').waitFor({state:'attached'});
 await page.locator('#usage .u-name').nth(2).waitFor();
 return page;
}
const shown=(page,sel)=>page.locator(sel).first().isVisible();
async function outside(page){await page.locator('#view-title').click();}

test('phone: the list starts in the upper part of the screen',async t=>{
 const page=await open(t,390);
 const top=await page.locator('#list').evaluate(e=>e.getBoundingClientRect().top);
 assert.ok(top<=320,`the list starts at ${top}px of 844`);
 const [filter,done]=await Promise.all([page.locator('#filter').boundingBox(),page.locator('#hide-done').boundingBox()]);
 assert.ok(Math.abs(filter.y-done.y)<filter.height,'the filter and "show done" share a row');
 assert.ok(filter.height>=40&&done.height>=40,'tap targets keep their height');
 assert.equal(await page.locator('#usage .u-name').count(),3,'the used-up backend still shows while folded');
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'nothing overflows sideways');
});

test('phone: the capture box opens when used and stays open while there is something to send',async t=>{
 const page=await open(t,390);
 for(const sel of ['#capture-send','#capture-start','#workspace-capture select'])
  assert.equal(await shown(page,sel),false,`${sel} waits until the box is used`);
 await page.locator('#capture-input').tap();
 for(const sel of ['#capture-send','#capture-start','#capture-pin','#workspace-capture select'])
  assert.equal(await shown(page,sel),true,`${sel} shows once the box is used`);
 // A tap on an option must land: the options do not fold away under the finger.
 await page.locator('label:has(#capture-pin)').tap();
 assert.equal(await page.locator('#capture-pin').isChecked(),true);
 assert.equal(await shown(page,'#capture-send'),true);
 await page.locator('#capture-input').fill('スマホから');
 await outside(page);
 assert.equal(await shown(page,'#capture-send'),true,'typed text keeps Send');
 await page.locator('#capture-input').fill('');
 await outside(page);
 assert.equal(await shown(page,'#capture-send'),false,'an empty box folds again');
 // A Workspace chosen for the next capture is part of what will be sent.
 await page.locator('#capture-input').tap();
 await page.locator('#workspace-capture select').selectOption('Work/Site');
 await outside(page);
 assert.equal(await shown(page,'#workspace-capture select'),true,'a chosen Workspace stays visible');
});

test('wide screen: every row above the list stays open',async t=>{
 const page=await open(t,1280);
 for(const sel of ['#capture-send','#capture-start','#workspace-capture select'])
  assert.equal(await shown(page,sel),true,`${sel} is shown without a tap`);
});
