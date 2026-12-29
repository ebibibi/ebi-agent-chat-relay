// The detail pane's close button points the way the pane goes: right while the pane sits on
// the right of the list, left ("back") when it fills a phone screen.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');
const item={id:'t1',thread_id:'1',title:'One',status:'waiting',bucket:'me',priority:1,focus:200,actionable:true,last_activity_at:'2026-12-14T01:00:00Z'};
async function arrowAt(t,width){
 const browser=await launchBrowser(t);
 const page=await browser.newPage({viewport:{width,height:800}});page.setDefaultTimeout(4000);
 await routeConsole(page,async(route,{pathname:name})=>route.fulfill({contentType:'application/json',
  body:JSON.stringify(name.endsWith('/board')?{items:[item],slots:{},places:[]}:name.endsWith('/messages')?{messages:[]}:{})}));
 await page.goto('http://console.test/?lang=en#focus/t1');
 const btn=page.locator('.d-head [aria-label="close"]');
 await btn.waitFor();
 return btn.evaluate(el=>getComputedStyle(el,'::before').content);
}
test('beside the list the close arrow points right',async t=>{assert.equal(await arrowAt(t,1280),'"→"');});
test('full screen on a phone the close arrow points back',async t=>{assert.equal(await arrowAt(t,390),'"←"');});
