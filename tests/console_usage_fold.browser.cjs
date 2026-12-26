// On a phone the usage strip folds to the default backend: the others sit behind a +N toggle on
// the same row, a sign-in chip stays out, changing the default re-folds, and a backend that is
// nearly used up stays out, outlined, even while folded. Wide screens always show every backend,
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
 await page.locator('#usage .cl-chip').waitFor();
 if(width>=900){
  await page.waitForFunction(()=>document.querySelectorAll('#usage .u-be:not(.cl-chip) .u-name').length===3);
  assert.equal(await page.evaluate(()=>ConsoleAiFold.isOpen()),false,'the Auto line is folded');
  assert.deepEqual(await names(),['Claude','Codex','Antigravity']);
  assert.equal(await toggle.count(),0);
  await page.evaluate(()=>ConsoleAiFold.setOpen(true));
  assert.deepEqual(await names(),['Claude','Codex','Antigravity']);
  return;
 }
 await page.waitForFunction(()=>document.querySelectorAll('#usage .u-be:not(.cl-chip) .u-name').length===1);
 assert.deepEqual(await names(),['Claude']);
 assert.equal(await toggle.textContent(),'+2 ▾');
 assert.equal(await toggle.getAttribute('aria-expanded'),'false');
 assert.equal(await page.locator('#usage .cl-chip').count(),1,'a sign-in chip is not folded away');
 // The toggle shares the default backend's row instead of taking one of its own.
 const [be,tg]=await Promise.all([page.locator('#usage .u-be:not(.cl-chip)').first().boundingBox(),toggle.boundingBox()]);
 assert.ok(tg.y<be.y+be.height,'toggle sits beside the folded backend');
 await toggle.click();
 assert.deepEqual(await names(),['Claude','Codex','Antigravity']);
 assert.equal(await toggle.textContent(),'▴');
 await toggle.click();
 assert.deepEqual(await names(),['Claude']);
 // Keyboard and screen-reader users stay on the toggle through its own re-render and the
 // periodic one, instead of being dropped to the top of the page.
 const onToggle=()=>page.evaluate(()=>document.activeElement?.classList.contains('u-toggle'));
 await toggle.focus();await page.keyboard.press('Space');
 assert.equal(await toggle.textContent(),'▴');
 assert.equal(await onToggle(),true,'focus stays on the toggle after it re-renders');
 await page.evaluate(()=>window.dispatchEvent(new Event('resize')));
 assert.equal(await onToggle(),true,'focus survives a periodic re-render');
 // A new default re-folds the strip around it, even while it is expanded.
 def='codex';
 await page.evaluate(()=>window.ConsoleBackend.loadDefaults());
 assert.deepEqual(await names(),['Codex']);
 assert.equal(await toggle.textContent(),'+2 ▾');
 assert.equal(await toggle.getAttribute('aria-expanded'),'false');
 // A non-default backend at 80% or more stays out while folded, outlined; the others stay folded.
 agy=.95;
 await page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')));
 await page.waitForFunction(()=>document.querySelectorAll('#usage .u-be.alert').length===1);
 assert.deepEqual(await names(),['Codex','Antigravity']);
 assert.equal(await toggle.textContent(),'+1 ▾');
 assert.equal(await page.locator('#usage .u-be.alert .u-name').evaluate(e=>e.firstChild.textContent),'Antigravity');
 // Nearly used up is yellow; fully used up (or refused) is red.
 assert.match(await page.locator('#usage .u-be.alert').getAttribute('class'),/\bwarn\b/);
 assert.equal(await page.locator('#usage .u-be.warn .u-name').evaluate(e=>getComputedStyle(e,'::before').content),'"⚠️"');
 agy=1;
 await page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')));
 await page.waitForFunction(()=>document.querySelector('#usage .u-be.alert')?.classList.contains('hot'));
 assert.match(await page.locator('#usage .u-be.alert .u-win').getAttribute('class'),/\bhot\b/);
 // Once it recovers it folds away again.
 agy=.5;
 await page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')));
 await page.waitForFunction(()=>document.querySelectorAll('#usage .u-be.alert').length===0);
 assert.deepEqual(await names(),['Codex']);
 assert.equal(await toggle.textContent(),'+2 ▾');
});

// Red is only for what cannot take work now, everywhere the strip speaks: the percentage never reads
// 100% early, the phone icon is yellow while every backend still works, and a sign-in chip stays red.
test('usage colours: red only when a backend cannot take work', async t => {
 const browser = await launchBrowser(t);
 const page = await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true});page.setDefaultTimeout(4000);
 let agy = .996, loggedIn = true;
 await routeConsole(page, async (route, {pathname: name}) => route.fulfill({json:
  name.endsWith('/board') ? {items:[],slots:{},places:[]}
  : name.endsWith('/usage') ? {now:Math.floor(Date.now()/1000),...USAGE(agy)}
  : name.endsWith('/defaults') ? {backend:'claude',model:null,effort:null}
  : name.endsWith('/preview/compact-phone') ? {enabled:true,store:true}
  : name.endsWith('/cli-login') ? {backends:[{backend:'codex',logged_in:loggedIn,method:null,flow:null}]}
  : {}}));
 await page.goto('http://console.test/?lang=en');
 const icon = page.locator('.usage-icon');
 const red = 'rgb(255, 107, 107)';
 const border = (sel) => page.locator(sel).first().evaluate(e => getComputedStyle(e).borderTopColor);
 await page.waitForFunction(() => document.querySelector('.usage-icon').classList.contains('alert'));
 await icon.click();
 assert.equal(await page.locator('#usage .u-be.warn .u-pct').textContent(), '99%');
 assert.equal(await border('.usage-icon'), 'rgb(227, 179, 65)');
 agy = 1;
 await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
 await page.locator('#usage .u-be.hot').waitFor();
 assert.equal(await page.locator('#usage .u-be.hot .u-pct').textContent(), '100%');
 assert.equal(await border('.usage-icon'), red);
 agy = .5; loggedIn = false;
 await page.reload();
 await page.locator('.usage-icon.alert').click();
 assert.equal(await border('#usage .cl-chip'), red);
 assert.equal(await border('.usage-icon'), red);
});
