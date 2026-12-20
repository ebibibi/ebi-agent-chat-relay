// Enter presses the focused button, as in any web page; the list's own Enter (open the selected
// row) only applies when focus is not on something that Enter already activates.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {staticAsset} = require('./console_static.cjs');
test('Enter activates a focused button and still opens the selected row',async t=>{
 const browser = await launchBrowser(t);
 const page=await browser.newPage({viewport:{width:1280,height:800}});page.setDefaultTimeout(4000);
 const errors=[];page.on('pageerror',e=>errors.push(e.message));t.after(()=>assert.deepEqual(errors,[]));
 const items=[{id:'t100',thread_id:'100',title:'A thread',status:'idle',bucket:'idle'}];
 await page.route('http://console.test/**',async route=>{
  const name=new URL(route.request().url()).pathname;
  const asset = staticAsset(name);
  if (asset) return route.fulfill(asset);
  const data=name.endsWith('/board')?{items,slots:{},places:[]}:name.endsWith('/messages')?{messages:[]}:/\/(commands|children|defaults)$/.test(name)?{backend:'claude',model:'opus',effort:'high',backends:['claude'],models:[],efforts:['high'],skills:[]}:{};
  return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
 });
 await page.goto('http://console.test/?lang=en#idle');
 await page.waitForSelector('#list .row');
 const hideDone=page.locator('#hide-done');
 const before=await hideDone.getAttribute('aria-pressed');
 await hideDone.focus();
 await page.keyboard.press('Enter');
 assert.notEqual(await hideDone.getAttribute('aria-pressed'),before,'Enter pressed the focused button');
 assert.equal(await page.evaluate(()=>state.open),null,'Enter on a button does not also open the selected row');
 await page.evaluate(()=>document.activeElement.blur());
 if(!await page.evaluate(()=>state.selected))await page.keyboard.press('j');
 assert.equal(await page.evaluate(()=>state.selected),'t100');
 await page.keyboard.press('Enter');
 assert.equal(await page.evaluate(()=>state.open),'t100','Enter elsewhere still opens the selected row');
});
