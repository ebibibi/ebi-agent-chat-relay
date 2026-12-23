// On a phone the usage strip waits behind a 📊 icon on the list header, which turns red while a
// CLI needs signing in or a backend is nearly used up; opened, it shows every backend. Wide screens always show every backend,
// whether the Auto line (aifold.js) is folded or open (#1938).
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');
const win=(type,utilization)=>({type,utilization,resets_at:Math.floor(Date.now()/1000)+3600,status:'allowed',reset:false});
const USAGE=(agy)=>({backends:[
 {backend:'claude',profile:null,available:true,unavailable_until:null,windows:[win('five_hour',.09),win('seven_day',.34)]},
 {backend:'codex',profile:null,available:true,unavailable_until:null,windows:[win('five_hour',.1)]},
 {backend:'antigravity',profile:null,available:true,unavailable_until:null,windows:[win('gemini',agy)]}]});
for(const [width,height] of [[1280,800],[390,844]])test(`usage fold ${width}x${height}`,async t=>{
 const browser = await launchBrowser(t);
 const page=await browser.newPage({viewport:{width,height},isMobile:width<900,hasTouch:width<900});page.setDefaultTimeout(4000);
 const errors=[];page.on('pageerror',e=>errors.push(e.message));t.after(()=>assert.deepEqual(errors,[]));
 let def='claude',agy=.5;
 await routeConsole(page, async (route, {pathname: name}) => {
  const data=name.endsWith('/board')?{items:[],slots:{},places:[]}
   :name.endsWith('/usage')?{now:Math.floor(Date.now()/1000),...USAGE(agy)}
   :name.endsWith('/defaults')?{backend:def,model:null,effort:null}
   :name.endsWith('/cli-login')?{backends:[{backend:'claude',logged_in:true,method:null,flow:null},{backend:'codex',logged_in:false,method:null,flow:null}]}
   :{};
  return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
 });
 await page.goto('http://console.test/?lang=en');
 const names=()=>page.locator('#usage .u-be:not(.cl-chip) .u-name').evaluateAll(e=>e.map(x=>x.firstChild.textContent));
 const toggle=page.locator('#usage .u-toggle');
 await page.locator('#usage .cl-chip').waitFor({state:'attached'});
 if(width>=900){
  await page.waitForFunction(()=>document.querySelectorAll('#usage .u-be:not(.cl-chip) .u-name').length===3);
  assert.equal(await page.evaluate(()=>ConsoleAiFold.isOpen()),false,'the Auto line is folded');
  assert.deepEqual(await names(),['Claude','Codex','Antigravity']);
  assert.equal(await toggle.count(),0);
  await page.evaluate(()=>ConsoleAiFold.setOpen(true));
  assert.deepEqual(await names(),['Claude','Codex','Antigravity']);
  return;
 }
 // Phone: the strip waits behind the 📊 icon on the list header.
 const icon=page.locator('.usage-icon');
 await icon.waitFor();
 assert.equal(await page.locator('#usage').isVisible(),false);
 assert.equal(await icon.getAttribute('aria-expanded'),'false');
 assert.match(await icon.getAttribute('class'),/\balert\b/,'a CLI that needs signing in marks the icon');
 await icon.click();
 assert.deepEqual(await names(),['Claude','Codex','Antigravity'],'opened, every backend shows');
 assert.equal(await page.locator('#usage .cl-chip').count(),1,'with the sign-in chip');
 assert.equal(await icon.getAttribute('aria-expanded'),'true');
 // Keyboard and screen-reader users stay on the close button through its own re-render.
 const onToggle=()=>page.evaluate(()=>document.activeElement?.classList.contains('u-toggle'));
 await toggle.focus();
 await page.evaluate(()=>window.dispatchEvent(new Event('resize')));
 assert.equal(await onToggle(),true,'focus survives a periodic re-render');
 await page.keyboard.press('Space');
 assert.equal(await page.locator('#usage').isVisible(),false,'the close button closes the strip');
 assert.equal(await page.evaluate(()=>getComputedStyle(document.documentElement).getPropertyValue('--usage-h').trim()),'0px');
 // A used-up backend marking the icon is covered by console_mobile_top.browser.cjs.
});
