// On a phone the tools above the list fold so the list keeps most of the screen: the capture box
// shows one line until it is used; search, the filter and AI usage are icons on the header row
// that open what they stand for (the filter with "show done" beside it). Nothing is removed: a tap on the box brings back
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
// Two statuses, so the status chip bar is offered above the list.
const items=Array.from({length:8},(_,i)=>({id:`t${i}`,thread_id:String(100+i),title:`作業 ${i}`,status:i%2?'auto_resume':'running',bucket:'ai',running:!(i%2)}));
async function open(t,width,compact=true){
 const browser=await launchBrowser(t);
 const phone=width<900;
 const page=await browser.newPage({viewport:{width,height:844},isMobile:phone,hasTouch:phone});
 page.setDefaultTimeout(4000);
 const errors=[];page.on('pageerror',e=>errors.push(e.message));t.after(()=>assert.deepEqual(errors,[]));
 await routeConsole(page,async(route,{pathname:p})=>{
  const data=p.endsWith('/board')?{items,slots:{},places:[]}
   :p.endsWith('/usage')?USAGE
   :p.endsWith('/defaults')?{backend:'antigravity',model:null,effort:null}
   :p.endsWith('/preview/compact-phone')?{enabled:compact,forced:false,chosen:compact,store:true}
   :p.endsWith('/workspace')?{available:true,entries:[{path:'Work/Site',kind:'project',tasks:[]}]}
   :{};
  return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
 });
 await page.goto('http://console.test/?lang=ja#ai');
 await page.locator('#workspace-capture select').waitFor({state:'attached'});
 await page.locator('#usage .u-name').nth(2).waitFor({state:'attached'});
 if(compact)await page.waitForFunction(()=>document.documentElement.classList.contains('phone-compact'));
 await page.locator('.status-bar').waitFor({state:'attached'});
 return page;
}
const shown=(page,sel)=>page.locator(sel).first().isVisible();
async function outside(page){await page.locator('#view-title').click();}

test('phone: the list starts in the upper part of the screen',async t=>{
 const page=await open(t,390);
 const top=await page.locator('#list').evaluate(e=>e.getBoundingClientRect().top);
 assert.ok(top<=200,`the list starts at ${top}px of 844`);
 // Search, filter and usage are icons on the header row; one row is all the header takes.
 const head=await page.locator('.list-head').boundingBox();
 assert.ok(head.height<=64,`the header is one row (${head.height}px)`);
 const search=page.locator('#search-messages');
 assert.equal(await search.textContent(),'本文も検索','the search button keeps its name for screen readers');
 for(const sel of ['#search-messages','#filter-toggle','.usage-icon','#find-thread']){
  const box=await page.locator(sel).boundingBox();
  assert.ok(box.width>=40&&box.height>=40&&box.width<=56,`${sel} is a ${box.width}x${box.height} icon`);
 }
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'nothing overflows sideways');
});

test('phone: the filter opens from its icon, with "show done" beside it',async t=>{
 const page=await open(t,390);
 const toggle=page.locator('#filter-toggle');
 assert.equal(await shown(page,'#filter'),false);
 assert.equal(await shown(page,'#hide-done'),false);
 assert.equal(await shown(page,'.status-bar'),false,'the chip bars wait behind the filter icon too');
 assert.equal(await toggle.getAttribute('aria-expanded'),'false');
 await toggle.tap();
 assert.equal(await toggle.getAttribute('aria-expanded'),'true');
 assert.ok(await page.locator('#filter').evaluate(e=>e===document.activeElement),'the filter takes the focus');
 const [filter,done]=await Promise.all([page.locator('#filter').boundingBox(),page.locator('#hide-done').boundingBox()]);
 assert.ok(Math.abs(filter.y-done.y)<filter.height,'the filter and "show done" share a row');
 assert.ok(filter.height>=40&&done.height>=40,'tap targets keep their height');
 assert.equal(await shown(page,'.status-bar'),true,'the chip bars open with the filter');
 await page.locator('#filter').fill('作業 1');
 const title=await page.locator('#view-title').boundingBox();
 assert.ok(title.width>=100,`the title keeps its room while "save as view" is offered (${title.width}px)`);
 await toggle.tap();
 assert.equal(await shown(page,'#filter'),false,'the icon closes it again');
 assert.equal(await page.locator('#filter').inputValue(),'作業 1','closing keeps the filter');
 assert.equal(await toggle.evaluate(e=>getComputedStyle(e).color),'rgb(122, 162, 255)','the icon shows that a filter is on');
});

test('phone: AI usage is an icon that opens the strip, marked when a backend is used up',async t=>{
 const page=await open(t,390);
 const icon=page.locator('.usage-icon');
 assert.equal(await shown(page,'#usage'),false,'the strip waits behind its icon');
 assert.match(await icon.getAttribute('class'),/\balert\b/,'a used-up backend marks the icon');
 assert.equal(await icon.getAttribute('aria-expanded'),'false');
 await icon.tap();
 assert.equal(await shown(page,'#usage'),true);
 assert.equal(await page.locator('#usage .u-name').count(),4,'every backend shows once opened');
 assert.equal(await icon.getAttribute('aria-expanded'),'true');
 await page.locator('#usage .u-toggle').tap();
 assert.equal(await shown(page,'#usage'),false,'the strip closes from inside too');
 assert.equal(await page.evaluate(()=>getComputedStyle(document.documentElement).getPropertyValue('--usage-h').trim()),'0px');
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
 for(const sel of ['#capture-send','#capture-start','#workspace-capture select','#filter','#hide-done','#usage'])
  assert.equal(await shown(page,sel),true,`${sel} is shown without a tap`);
 for(const sel of ['#filter-toggle','.usage-icon'])
  assert.equal(await shown(page,sel),false,`${sel} is for phones`);
 assert.equal(await page.locator('#usage .u-name').count(),4);
 assert.ok((await page.locator('#search-messages').boundingBox()).width>60,'search keeps its label');
});

test('phone with the preview off: the header is as before',async t=>{
 const page=await open(t,390,false);
 for(const sel of ['#filter','#hide-done','#capture-send','.status-bar','#usage'])
  assert.equal(await shown(page,sel),true,`${sel} is shown without a tap`);
 for(const sel of ['#filter-toggle','.usage-icon'])
  assert.equal(await shown(page,sel),false,`${sel} belongs to the preview`);
 assert.ok((await page.locator('#search-messages').boundingBox()).width>60,'search keeps its label');
});

test('phone: a chosen status chip lights the closed filter icon',async t=>{
 const page=await open(t,390);
 const toggle=page.locator('#filter-toggle');
 const color=()=>toggle.evaluate(e=>getComputedStyle(e).color);
 assert.notEqual(await color(),'rgb(122, 162, 255)');
 await toggle.tap();
 await page.locator('.status-bar .chip').nth(1).tap();
 await toggle.tap();
 assert.equal(await shown(page,'.status-bar'),false);
 assert.equal(await color(),'rgb(122, 162, 255)','the icon shows that a chip narrows the list');
});
