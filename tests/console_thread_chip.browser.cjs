// A link to another thread on the board reads as a chip: status icon, live title, status.
// Run with Playwright installed: node --test tests/console_thread_chip.browser.cjs
// SHOT_DIR=/some/dir also saves 390px and 1440px screenshots there.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'../claude_discord/console/static');
const item=(id,status,title,extra={})=>({id,thread_id:id.slice(1),title,status,bucket:status==='done'?'done':'idle',priority:2,...extra});
const board=()=>[
  item('t100','idle','Parent thread'),
  item('t200','running','コンソールのスマホ表示で使用量バーとヘッダーが重なる不具合の修正と回帰テストの追加',{running:true}),
  item('t300','waiting','Pick a release date'),
  item('t400','candidate','Rename the backup job'),
  item('t500','done','Old migration'),
  item('t600','review','Draft reply to the customer'),
  item('t700','action','Sign in to the portal'),
  item('t800','idle','表の中に置かれたとても長いタイトルのスレッドでも画面の幅を押し広げないことを確かめるための項目'),
];
const content=[
  'Child threads: [review this](/#focus/t200) and [Pick a release date](/#focus/t300).',
  'Absolute: http://console.test/#focus/t400 and <http://console.test/#focus/t500>',
  '- [t600](/#focus/t600)',
  '- [sign in](/#focus/t700)',
  '- [Parent thread](/#focus/t100)',
  '',
  '| Thread | Note |',
  '|---|---|',
  '| [long](/#focus/t800) | table cell |',
  '',
  'Missing: [gone thread](/#focus/t404). Code stays code: `[x](/#focus/t200)`',
  '```',
  '[x](/#focus/t300) http://console.test/#focus/t300',
  '```',
].join('\n');

async function open(t,{width=1440,height=900,lang='en'}={}){
  const browser=await chromium.launch({headless:true,args:['--no-sandbox']});t.after(()=>browser.close());
  const page=await browser.newPage({viewport:{width,height},isMobile:width<900,hasTouch:width<900});page.setDefaultTimeout(4000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));t.after(()=>assert.deepEqual(errors,[]));
  const app={items:board(),page};
  await page.route('http://console.test/**',async route=>{
    const name=new URL(route.request().url()).pathname;
    if(name==='/'||name.startsWith('/static/')){const file=name==='/'?'index.html':path.basename(name);return route.fulfill({body:fs.readFileSync(path.join(root,file)),contentType:file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html'});}
    const data=name.endsWith('/board')?{items:app.items,slots:{},places:[]}:name.endsWith('/messages')?{messages:[{id:'1',kind:'agent',is_bot:true,content}]}:{};
    return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
  });
  await page.goto(`http://console.test/?lang=${lang}#idle/t100`);
  await page.waitForSelector('#msgs .msg a.thread-chip');
  app.chip=id=>page.locator(`#msgs a[data-thread-id="${id}"]`);
  app.read=id=>app.chip(id).evaluate(a=>({chip:a.classList.contains('thread-chip'),text:a.textContent,title:a.title,
    icon:a.querySelector('.thread-chip-icon')?.textContent,name:a.querySelector('.thread-chip-title')?.textContent,status:a.querySelector('.thread-chip-status')?.textContent}));
  return app;
}

test('links to board threads become chips; missing threads and code stay as they were',async t=>{
  const app=await open(t);
  assert.equal(await app.page.locator('#msgs a.thread-chip').count(),8);
  assert.deepEqual(await app.read('t200'),{chip:true,text:'⚙️コンソールのスマホ表示で使用量バーとヘッダーが重なる不具合の修正と回帰テストの追加running',
    title:'review this',icon:'⚙️',name:'コンソールのスマホ表示で使用量バーとヘッダーが重なる不具合の修正と回帰テストの追加',status:'running'});
  const icons={t300:['❓','waiting for you'],t400:['🏁','done? (AI thinks so)'],t500:['✅','done'],t600:['👀','to review'],t700:['📋','your task']};
  for(const [id,[icon,status]] of Object.entries(icons)){const r=await app.read(id);assert.equal(r.icon,icon,id);assert.equal(r.status,status,id);}
  assert.equal((await app.read('t400')).title,'http://console.test/#focus/t400','a bare URL keeps itself as the tooltip');
  assert.deepEqual(await app.read('t404'),{chip:false,text:'gone thread',title:'',icon:undefined,name:undefined,status:undefined});
  assert.equal(await app.page.locator('#msgs code a, #msgs pre a').count(),0,'nothing inside code becomes a link');
  assert.equal(await app.page.locator('#msgs pre').textContent(),'[x](/#focus/t300) http://console.test/#focus/t300');
});

test('chips follow the board: status, arrival, departure and language',async t=>{
  const app=await open(t);
  await app.page.evaluate(()=>window.ConsoleLinks.paint());
  app.items=app.items.map(i=>i.id==='t300'?{...i,status:'running',running:true,title:'Release date picked'}:i).filter(i=>i.id!=='t400');
  app.items.push(item('t404','idle','Back again'));
  await app.page.evaluate(()=>refresh());
  assert.deepEqual([(await app.read('t300')).icon,(await app.read('t300')).name,(await app.read('t300')).status],['⚙️','Release date picked','running']);
  assert.deepEqual(await app.read('t400'),{chip:false,text:'http://console.test/#focus/t400',title:'',icon:undefined,name:undefined,status:undefined});
  assert.equal((await app.read('t404')).name,'Back again');
  await app.page.evaluate(()=>setLanguage('ja'));
  assert.equal((await app.read('t300')).status,'実行中');
  assert.equal((await app.read('t500')).status,'完了');
});

test('a chip opens its thread in place',async t=>{
  const app=await open(t);
  await app.chip('t300').click();
  await app.page.waitForFunction(()=>state.open==='t300');
  assert.equal(app.page.context().pages().length,1);
  assert.match(await app.page.evaluate(()=>location.hash),/^#idle\/t300$|^#focus\/t300$/);
});

for(const [width,height,lang] of [[390,844,'ja'],[1440,900,'en']])test(`chips fit ${width}px (${lang})`,async t=>{
  const app=await open(t,{width,height,lang});
  const page=app.page;
  const fit=await page.evaluate(()=>{
    const msgs=document.getElementById('msgs');
    const chips=[...msgs.querySelectorAll('a.thread-chip')].map(a=>a.getBoundingClientRect());
    return {overflow:msgs.scrollWidth-msgs.clientWidth,right:Math.max(...chips.map(r=>r.right)),width:innerWidth,
      long:(()=>{const s=msgs.querySelector('a[data-thread-id="t200"] .thread-chip-title');return s.scrollWidth>s.clientWidth;})()};
  });
  assert.ok(fit.overflow<=0,`no sideways scroll: ${JSON.stringify(fit)}`);
  assert.ok(fit.right<=fit.width,`every chip on screen: ${JSON.stringify(fit)}`);
  if(width<900){
    assert.ok(fit.long,'the long title is cut with an ellipsis on a phone');
    // 44px to tap, and chips on consecutive lines never take each other's taps.
    const hits=await page.evaluate(()=>[...document.querySelectorAll('#msgs li a.thread-chip')].map(a=>{
      const r=a.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;
      const own=dy=>document.elementFromPoint(x,y+dy)?.closest('a')===a;
      return {id:a.dataset.threadId,hits:[-21,-r.height/2+1,0,r.height/2-1,21].map(own),line:a.closest('li').getBoundingClientRect().height};
    }));
    assert.equal(hits.length,3);
    for(const h of hits){
      assert.ok(h.hits.every(Boolean),`44px touch target of its own: ${JSON.stringify(h)}`);
      assert.ok(h.line<=50,`a chip line stays about one tap high: ${JSON.stringify(h)}`);
    }
  }
  if(process.env.SHOT_DIR){
    fs.mkdirSync(process.env.SHOT_DIR,{recursive:true});
    await page.locator('#msgs .msg').first().scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(process.env.SHOT_DIR,`thread-chip-${width}-${lang}.png`)});
  }
});
