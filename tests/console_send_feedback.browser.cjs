// Send reacts the moment it is pressed: the reply POST waits for the chat thread to take the
// message, so the button must show "Sending…" before that answer arrives, not after (#1715).
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'../claude_discord/console/static');
test('Send shows a busy state at once and stays locked until the reply is accepted',async t=>{
 const browser=await chromium.launch({headless:true,args:['--no-sandbox']});t.after(()=>browser.close());
 const page=await browser.newPage({viewport:{width:1280,height:800}});page.setDefaultTimeout(4000);
 const errors=[];page.on('pageerror',e=>errors.push(e.message));t.after(()=>assert.deepEqual(errors,[]));
 const items=[{id:'t100',thread_id:'100',title:'A thread',status:'idle',bucket:'idle'}];
 let release,replies=0;const held=new Promise(r=>{release=r;});
 await page.route('http://console.test/**',async route=>{
  const name=new URL(route.request().url()).pathname;
  if(name==='/'||name.startsWith('/static/')){const file=name==='/'?'index.html':path.basename(name);return route.fulfill({body:fs.readFileSync(path.join(root,file)),contentType:file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html'});}
  if(name.endsWith('/reply')){replies++;await held;return route.fulfill({contentType:'application/json',body:'{"delivery":"queued"}'});}
  const data=name.endsWith('/board')?{items,slots:{},places:[]}:name.endsWith('/messages')?{messages:[]}:/\/(commands|children|defaults)$/.test(name)?{backend:'claude',model:'opus',effort:'high',backends:['claude'],models:[],efforts:['high'],skills:[],commands:[]}:{};
  return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
 });
 await page.goto('http://console.test/?lang=en#idle/t100');
 await page.waitForSelector('#reply');
 const send=page.locator('form.reply .reply-send');
 await page.fill('#reply','hello');
 // Read the button in the same task as the click: no network answer can have arrived yet.
 const right=await send.evaluate(b=>{b.click();return {text:b.textContent,disabled:b.disabled,busy:b.getAttribute('aria-busy')};});
 assert.deepEqual(right,{text:'Sending…',disabled:true,busy:'true'},'busy before any response');
 assert.equal(await page.locator('#reply').isDisabled(),true);
 await send.click({force:true}).catch(()=>{});
 await page.waitForTimeout(100);
 assert.equal(replies,1,'a second press while sending does not post again');
 release();
 await page.waitForFunction(()=>document.querySelector('form.reply .reply-send')?.textContent==='Send');
 assert.equal(await send.isDisabled(),false);
 assert.equal(await send.getAttribute('aria-busy'),'false');
 assert.equal(await page.locator('#reply').inputValue(),'','sent text is cleared');
});
