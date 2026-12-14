// Pop-out: one thread in its own browser window (#solo/<id>). The main window opens it with
// a named window.open target and focuses the window it already has; the solo window shows
// only that conversation, keeps sending and refreshing, and sends other threads elsewhere.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'../claude_discord/console/static');
const item=(id,title,extra={})=>({id,thread_id:id.slice(1),title,status:'waiting',bucket:'me',priority:1,focus:200,actionable:true,last_activity_at:'2026-12-14T01:00:00Z',...extra});
async function open(t,{width=1280,hash='#focus',items,replies=[],mobile=false}){
 const browser=await chromium.launch({headless:true,args:['--no-sandbox']});t.after(()=>browser.close());
 const page=await browser.newPage({viewport:{width,height:800},isMobile:mobile,hasTouch:mobile});page.setDefaultTimeout(4000);
 const errors=[];page.on('pageerror',e=>errors.push(e.message));t.after(()=>assert.deepEqual(errors,[]));
 await page.route('http://console.test/**',async route=>{
  const name=new URL(route.request().url()).pathname;
  if(name==='/'||name.startsWith('/static/')){const file=name==='/'?'index.html':path.basename(name);return route.fulfill({body:fs.readFileSync(path.join(root,file)),contentType:file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html'});}
  if(name.endsWith('/reply')){const id=decodeURIComponent(name.split('/').slice(-2)[0]);replies.push(id);return route.fulfill({contentType:'application/json',body:JSON.stringify({delivery:'started'})});}
  const data=name.endsWith('/board')?{items,slots:{},places:[]}:name.endsWith('/messages')?{messages:[{id:'1',kind:'agent',content:'Question for you.'}]}:{};
  return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
 });
 await page.goto(`http://console.test/?lang=en${hash}`);
 return page;
}

test('the solo route is parsed strictly and builds a query-free URL',async t=>{
 const page=await open(t,{items:[item('t1','One')]});
 await page.waitForSelector('#list .row');
 const r=await page.evaluate(()=>{const S=window.ConsoleSolo;return {
  ok:S.parse('#solo/t123'),bad:S.parse('#solo/t1/x'),evil:S.parse('#solo/<img>'),other:S.parse('#focus/t1'),
  url:S.url('t123'),name:S.windowName('t123'),active:S.active()};});
 assert.equal(r.ok,'t123');
 assert.equal(r.bad,null);
 assert.equal(r.evil,null);
 assert.equal(r.other,null);
 assert.equal(r.url,'http://console.test/#solo/t123');
 assert.equal(r.name,'ccdb-solo-t123');
 assert.equal(r.active,false);
});

test('pop out opens a named window once and focuses it on the second click',async t=>{
 const page=await open(t,{items:[item('t1','One'),item('t2','Two')]});
 await page.evaluate(()=>{
  window.__opened=[];
  window.open=(url,name,features)=>{const w={closed:false,focused:0,focus(){this.focused++;}};window.__opened.push({url,name,features,w});return w;};
 });
 await page.locator('#list .row',{hasText:'One'}).click();
 await page.waitForSelector('.d-popout');
 await page.locator('.d-popout').click();
 await page.locator('.d-popout').click();
 const r=await page.evaluate(()=>window.__opened.map(o=>({url:o.url,name:o.name,features:o.features,focused:o.w.focused})));
 assert.equal(r.length,1);
 assert.equal(r[0].url,'http://console.test/#solo/t1');
 assert.equal(r[0].name,'ccdb-solo-t1');
 assert.match(r[0].features,/popup/);
 assert.equal(r[0].focused,2);
 // A closed window is opened again; another thread gets its own window.
 await page.evaluate(()=>{window.__opened[0].w.closed=true;});
 await page.locator('.d-popout').click();
 await page.locator('#list .row',{hasText:'Two'}).click();
 await page.waitForFunction(()=>state.open==='t2');
 await page.locator('.d-popout').click();
 const names=await page.evaluate(()=>window.__opened.map(o=>o.name));
 assert.deepEqual(names,['ccdb-solo-t1','ccdb-solo-t1','ccdb-solo-t2']);
});

test('a blocked popup says so',async t=>{
 const page=await open(t,{items:[item('t1','One')]});
 await page.evaluate(()=>{window.open=()=>null;});
 await page.locator('#list .row').first().click();
 await page.locator('.d-popout').click();
 await page.waitForSelector('.toast',{hasText:'blocked'});
});

test('the solo window shows only the thread and stays on it',async t=>{
 const replies=[];
 const items=[item('t1','Popped thread'),item('t2','Other thread')];
 const page=await open(t,{hash:'#solo/t1',items,replies});
 await page.waitForFunction(()=>state.open==='t1'&&document.querySelector('#msgs .msg'));
 assert.ok(await page.evaluate(()=>document.body.classList.contains('solo')));
 for(const sel of ['.nav','.list-pane','#usage'])assert.equal(await page.locator(sel).isVisible(),false,sel);
 assert.ok((await page.locator('#msgs').textContent()).includes('Question for you.'));
 // No close, focus-mode or pop-out buttons inside the popped window.
 assert.equal(await page.locator('.d-popout').count(),0);
 assert.equal(await page.locator('.d-zen').count(),0);
 assert.equal(await page.locator('#d-head [aria-label=close]').count(),0);
 assert.match(await page.title(),/Popped thread/);
 // Esc and list keys do not leave the thread; the hash stays on the solo route.
 await page.locator('body').press('Escape');
 await page.locator('body').press('j');
 await page.locator('body').press('z');
 assert.equal(await page.evaluate(()=>state.open),'t1');
 assert.equal(await page.evaluate(()=>location.hash),'#solo/t1');
 assert.equal(await page.evaluate(()=>document.body.classList.contains('zen')),false);
 // Sending works as usual.
 await page.locator('#reply').fill('yes');
 const sent=page.waitForRequest(r=>r.url().endsWith('/reply'));
 await page.locator('#reply').press('Control+Enter');
 await sent;
 assert.deepEqual(replies,['t1']);
 assert.equal(await page.evaluate(()=>state.open),'t1');
 // A refresh keeps it live.
 items[0].title='Renamed thread';
 await page.evaluate(()=>{state.boardSig='';return refresh();});
 await page.waitForFunction(()=>document.title.includes('Renamed thread'));
});

test('opening another thread from the solo window goes to the main window',async t=>{
 const items=[item('t1','Popped thread'),item('t2','Other thread')];
 const page=await open(t,{hash:'#solo/t1',items});
 await page.waitForFunction(()=>state.open==='t1');
 await page.evaluate(()=>{
  window.__main={focused:0,hash:'',closed:false,location:{set hash(v){window.__main.hash=v;}},focus(){this.focused++;}};
  Object.defineProperty(window,'opener',{value:window.__main,configurable:true});
 });
 await page.evaluate(()=>openItem('t2'));
 assert.equal(await page.evaluate(()=>state.open),'t1');
 const main=await page.evaluate(()=>({hash:window.__main.hash,focused:window.__main.focused}));
 assert.deepEqual(main,{hash:'#focus/t2',focused:1});
 // Without a main window it opens in a new tab.
 await page.evaluate(()=>{
  Object.defineProperty(window,'opener',{value:null,configurable:true});
  window.__tabs=[];window.open=(url,target)=>{window.__tabs.push([url,target]);return {};};
 });
 await page.evaluate(()=>openItem('t2'));
 assert.deepEqual(await page.evaluate(()=>window.__tabs),[['http://console.test/#focus/t2','_blank']]);
 assert.equal(await page.evaluate(()=>state.open),'t1');
});

test('a solo window for a missing thread says so',async t=>{
 const page=await open(t,{hash:'#solo/t9',items:[item('t1','One')]});
 await page.waitForSelector('#solo-empty:not([hidden])');
 assert.ok((await page.locator('#solo-empty').textContent()).includes('not found'));
});

test('a narrow solo window has no menu button either',async t=>{
 const page=await open(t,{width:600,hash:'#solo/t1',items:[item('t1','One')]});
 await page.waitForFunction(()=>state.open==='t1'&&document.querySelector('#msgs .msg'));
 assert.equal(await page.locator('.detail-nav-toggle').isVisible(),false);
 assert.equal(await page.locator('.nav').isVisible(),false);
});

test('no pop-out button on a phone',async t=>{
 const page=await open(t,{width:390,mobile:true,items:[item('t1','One')]});
 await page.locator('#list .row').first().click();
 await page.waitForFunction(()=>state.open==='t1');
 await page.waitForSelector('#d-head');
 assert.equal(await page.locator('.d-popout').count(),0);
});
