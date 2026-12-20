// The Finish button stays pressable: the Undo toast from the last finish never covers
// the next item's button, and a board poll does not swap the button out from under a click.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'../claude_discord/console/static');
const items=[
 {id:'t100',thread_id:'100',title:'First',status:'idle',bucket:'idle'},
 {id:'n1',thread_id:null,title:'Next',status:'todo',bucket:'todo'},
];
async function open(t){
 const browser=await chromium.launch({headless:true,args:['--no-sandbox']});t.after(()=>browser.close());
 const page=await browser.newPage({viewport:{width:980,height:800}});page.setDefaultTimeout(4000);
 const errors=[];page.on('pageerror',e=>errors.push(e.message));t.after(()=>assert.deepEqual(errors,[]));
 await page.route('http://console.test/**',async route=>{
  const name=new URL(route.request().url()).pathname;
  if(name==='/'||name.startsWith('/static/')){const file=name==='/'?'index.html':path.basename(name);return route.fulfill({body:fs.readFileSync(path.join(root,file)),contentType:file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html'});}
  const data=name.endsWith('/board')?{items:items.map(i=>({...i,updated_at:String(polls++)})),slots:{},places:[]}:name.endsWith('/messages')?{messages:[{id:'1',kind:'agent',content:'Hi.'}]}:{};
  return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
 });
 return page;
}
let polls=0;
const overlap=(a,b)=>a.left<b.right&&b.left<a.right&&a.top<b.bottom&&b.top<a.bottom;
test('the undo toast does not cover the next item\'s finish button',async t=>{
 const page=await open(t);
 await page.goto('http://console.test/?lang=en#idle/t100');
 // The usage strip (or a wrapped header) pushes the header down into the toast's default spot.
 await page.addStyleTag({content:'#detail{padding-top:40px}'});
 const finish=page.locator('#d-head .d-finish');
 await finish.click();
 await page.waitForSelector('.toast.undo');
 await page.evaluate(()=>{location.hash='#todo/n1';});
 await page.waitForSelector('#d-head .d-finish');
 const rects=await page.evaluate(()=>[...document.querySelectorAll('.toast.undo, #d-head .d-finish')]
  .map(n=>n.getBoundingClientRect().toJSON()));
 assert.equal(rects.length,2);
 console.log(JSON.stringify(rects));
 assert.ok(!overlap(rects[0],rects[1]),JSON.stringify(rects));
});
test('a board refresh keeps the same finish button node',async t=>{
 const page=await open(t);
 await page.goto('http://console.test/?lang=en#idle/t100');
 await page.waitForSelector('#d-head .d-finish');
 const same=await page.evaluate(async()=>{
  const before=document.querySelector('#d-head .d-finish');
  await refresh();
  return before===document.querySelector('#d-head .d-finish')&&before.isConnected;
 });
 assert.equal(same,true);
});

test('handoff survives board repaint and native close unlocks Finish',async t=>{
 const page=await open(t);
 await page.goto('http://console.test/?lang=en#idle/t100');
 await page.waitForSelector('#d-head .d-finish');
 await page.evaluate(()=>{window.ConsoleWorkspace.available=()=>true;});
 const finish=page.locator('#d-head .d-finish');
 const review=page.getByRole('dialog',{name:'Review handoff before finishing'});
 let posts=0;
 page.on('request',req=>{if(req.url().endsWith('/done')) posts++;});
 await finish.click();
 await review.waitFor();
 await page.evaluate(()=>window.ConsoleBoards.paint());
 assert.ok(await review.isVisible());
 await review.evaluate(d=>d.close());
 await page.waitForSelector('#d-head .d-finish:enabled');
 assert.equal(posts,0);
 await finish.click();
 await review.getByText('Confirm and finish').click();
 await page.waitForSelector('.toast.undo');
 assert.equal(posts,1);
});

test('handoff inserts an English closeout draft without finishing or sending',async t=>{
 const page=await open(t);
 await page.goto('http://console.test/?lang=ja#idle/t100');
 const reply=page.locator('#reply');
 await reply.fill('メモ');
 await page.evaluate(()=>{window.ConsoleWorkspace.available=()=>true;});
 const posts=[];
 page.on('request',r=>{if(r.method()==='POST') posts.push(new URL(r.url()).pathname);});
 for(let i=0;i<2;i++){
  await page.locator('#d-head .d-finish').click();
  await page.getByRole('button',{name:'終了処理の依頼文を挿入'}).click();
  assert.equal(await reply.evaluate(box=>box===document.activeElement),true);
 }
 const draft=await reply.inputValue();
 assert.match(draft,/^メモ\n\nPlease/);
 assert.equal(draft.split('Please').length,2);
 for(const phrase of ['Obsidian','CI','untracked','worktrees','Never force','automatic resumption','completion candidate'])
  assert.ok(draft.includes(phrase),phrase);
 assert.ok(posts.every(p=>p.endsWith('/workspace/handoff')),posts.join(','));
});

test('choosing a child leaves the parent draft untouched',async t=>{
 const page=await open(t);
 await page.goto('http://console.test/?lang=en#idle/t100');
 await page.locator('#reply').fill('parent');
 await page.evaluate(()=>{
  window.ConsoleWorkspace.available=()=>true;
  const child={...state.byId.get('t100'),id:'t101',thread_id:'101',parent_id:'t100',title:'Child'};
  state.items.push(child);
  state.byId.set(child.id,child);
 });
 await page.locator('#d-head .d-finish').click();
 await page.locator('dialog section').filter({hasText:'Child'}).getByText('Insert wrap-up prompt').click();
 assert.equal(await page.evaluate(()=>state.open),'t101');
 assert.equal(await page.evaluate(()=>state.drafts.t100),'parent');
 assert.match(await page.locator('#reply').inputValue(),/^Please wrap up/);
});
