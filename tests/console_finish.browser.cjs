// One click on Finish completes the open conversation, leaves it as the back button
// would, and says what happened to the Ebi Workspace notes; the toast offers Undo.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {staticAsset} = require('./console_static.cjs');
for(const [width,height,workspace,expected] of [
 [390,844,{path:'Work/Site',task:'Ship it',changed:true},'Obsidian task checked'],
 [1280,800,null,null],
])test(`finish closes the item ${width}x${height}`,async t=>{
 const browser = await launchBrowser(t);
 const page=await browser.newPage({viewport:{width,height},isMobile:width<900,hasTouch:width<900});page.setDefaultTimeout(4000);
 const errors=[];page.on('pageerror',e=>errors.push(e.message));t.after(()=>assert.deepEqual(errors,[]));
 const items=[{id:'t100',thread_id:'100',title:'Ship it',status:'idle',bucket:'idle'}];
 await page.route('http://console.test/**',async route=>{
  const name=new URL(route.request().url()).pathname;
  const asset = staticAsset(name);
  if (asset) return route.fulfill(asset);
  if(name.endsWith('/done')){items[0].bucket='done';items[0].status='done';return route.fulfill({contentType:'application/json',body:JSON.stringify({item:items[0],workspace})});}
  const data=name.endsWith('/board')?{items,slots:{},places:[]}:name.endsWith('/messages')?{messages:[{id:'1',kind:'agent',content:'Finished.'}]}:{};
  return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
 });
 await page.goto('http://console.test/?lang=en#idle/t100');
 await page.waitForSelector('#msgs .msg');
 if(width<900)await page.locator('.d-more').click();
 await page.locator('.d-finish').click();
 await page.waitForFunction(()=>state.open===null);
 assert.equal(await page.evaluate(()=>location.hash),'#idle');
 const toast=await page.locator('.toast.undo').textContent();
 assert.ok(toast.includes('Ship it'),toast);
 assert.ok(toast.includes('Undo'),toast);
 if(expected)assert.ok(toast.includes(expected),toast);else assert.ok(!toast.includes('Obsidian'),toast);
});
test('a double-click finishes once',async t=>{
 const browser = await launchBrowser(t);
 const page=await browser.newPage({viewport:{width:1280,height:800}});page.setDefaultTimeout(4000);
 const errors=[];page.on('pageerror',e=>errors.push(e.message));t.after(()=>assert.deepEqual(errors,[]));
 const items=[{id:'t100',thread_id:'100',title:'Ship it',status:'idle',bucket:'idle'}];
 let done=0,reopened=0;
 await page.route('http://console.test/**',async route=>{
  const name=new URL(route.request().url()).pathname;
  const asset = staticAsset(name);
  if (asset) return route.fulfill(asset);
  if(name.endsWith('/done')){done++;items[0].bucket='done';items[0].status='done';return route.fulfill({contentType:'application/json',body:JSON.stringify({item:items[0]})});}
  if(name.endsWith('/reopen')){reopened++;items[0].bucket='idle';items[0].status='idle';return route.fulfill({contentType:'application/json',body:'{}'});}
  const data=name.endsWith('/board')?{items,slots:{},places:[]}:name.endsWith('/messages')?{messages:[{id:'1',kind:'agent',content:'Finished.'}]}:{};
  return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
 });
 await page.goto('http://console.test/?lang=en#idle/t100');
 await page.waitForSelector('#msgs .msg');
 await page.locator('#d-head .d-finish').dblclick();
 await page.waitForSelector('.toast.undo');
 assert.equal(done,1);
 await page.locator('.toast.undo button.btn').click();
 await page.waitForFunction(()=>state.byId.get('t100')?.bucket==='idle');
 assert.equal(reopened,1);
});
