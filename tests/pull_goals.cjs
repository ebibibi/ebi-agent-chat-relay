// Driven by test_pull_goals.py with its temporary vault and test-only credential.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
async function checkFamilies(page) {
  // Render the shared full widget with deliberately out-of-order and malformed links.
  await page.evaluate(()=>{
    const original=state.items;
    const sample=original.find(i=>i.id==='t2');
    try {
      const thread=(n,parent,bucket='me')=>({...sample,id:'t'+n,thread_id:String(n),
        parent_id:parent?'t'+parent:null,title:'Family '+n,bucket});
      state.items=[thread(13,12),thread(12,11),thread(11,null,'done'),
        thread(14,15),thread(15,14),thread(16,16),thread(17,18),thread(18,null)];
      const ctx=ConsoleBoardLive.context('goals-preview',[]);
      const widget=ctx.live({type:'threads',style:'full',ids:['13','12','11','14','15','16','17']},'families');
      const panel=document.createElement('dialog');
      panel.className='pb-dialog';
      panel.id='families';
      panel.append(widget.draw());
      document.body.append(panel);
      panel.showModal();
    } finally {state.items=original}
  });
  const panel=page.locator('#families');
  const roots=panel.locator(':scope > .pb-threads > .row');
  const toggle=panel.getByRole('button',{name:/完了 1|Done 1/});
  for(const showDone of [false,true,false]){
    const rootIds=await roots.evaluateAll(rows=>rows.map(r=>r.dataset.itemId));
    assert(rootIds.includes('t17') && !rootIds.includes('t18'));
    assert.equal(rootIds.includes('t12'),!showDone);
    assert.equal(rootIds.includes('t11'),showDone);
    const groups=await panel.locator('details').count();
    for(let i=0;i<groups;i++)
      await panel.locator('details:not([open]) > summary:visible').first().click();
    const visible=await panel.locator('.row:visible').evaluateAll(rows=>rows.map(r=>r.dataset.itemId).sort());
    assert.deepEqual(visible,showDone?['t11','t12','t13','t14','t15','t16','t17']:['t12','t13','t14','t15','t16','t17']);
    const grandchild=panel.locator('[data-item-id="t12"] details [data-item-id="t13"]');
    assert(await grandchild.isVisible());
    assert(await grandchild.evaluate(el=>el.clientWidth>el.closest('dialog').clientWidth*0.7));
    assert(await panel.evaluate(el=>el.scrollWidth<=el.clientWidth));
    await toggle.click();
  }
  await panel.evaluate(el=>el.remove());
}

(async()=>{
  const browser=await chromium.launch({args:['--no-sandbox']});
  try {
    const flat=process.argv[3]==='flat';
    const sizes=flat?[['flat',320,568]]:[['desktop',1360,900],['phone',390,844]];
    for(const [name,width,height] of sizes){
      const page=await browser.newPage({viewport:{width,height},locale:'ja-JP'});
      await page.route('**/*',route=>route.request().url().startsWith(process.argv[2])?
        route.continue({headers:{...route.request().headers(),authorization:'Bearer '+'t'.repeat(40)}}):route.abort());
      const errors=[], actions=[];
      page.on('request',req=>{
        if(new URL(req.url()).pathname.endsWith('/actions')) actions.push(req.postDataJSON().id);
      });
      await page.route('**/api/uploads',route=>route.fulfill({json:{url:'/sample/brief.txt'}}));
      await page.route('**/items/t2/reply',route=>route.fulfill({json:{ok:true}}));
      page.on('pageerror',e=>errors.push(e.message));
      page.setDefaultTimeout(6000);
      const initialBoard=page.waitForResponse(r=>r.url().includes('/goals-preview/board?'));
      await page.goto(process.argv[2]+'#page/goals-preview');
      try{
        if(process.argv[3]==='discuss'){
          await page.getByRole('button',{name:'この提案を相談'}).first().click();
          const dialog=page.locator('dialog.pb-dialog[open]');
          await dialog.locator('textarea').fill('My edits');
          await page.route('**/goals-preview/actions*',route=>route.fulfill({
            status:409,json:{error:'stale action'}}),{times:1});
          await dialog.locator('button.primary').click();
          await dialog.getByRole('alert').filter({hasText:/送信できません|Not sent/}).waitFor();
          assert.equal(await dialog.locator('textarea').inputValue(),'My edits');
          assert.equal(actions.length,1);
          assert.deepEqual(errors,[]);
          await page.close();
          continue;
        }
        const card=page.locator('#page-board [data-node^="p:"]').first();
        const home=page.locator('#page-board');
        await home.locator('[data-node^="map:"]').first().waitFor();
        assert.equal(await home.locator('[data-section="overview"] summary').count(),3);
        await home.locator('[data-section="overview"] summary').first().click();
        assert(await home.locator('[data-section="overview"] details').first().evaluate(el=>el.open));
        if (!flat) {
          const report=home.locator('[data-section="report"]');
          assert.equal((await report.innerText()).includes('6ページの制作'),name==='desktop');
          assert((await home.locator('[data-section="overview"]').innerText()).includes('the client signs off'));
        }
        const request=page.locator('#capture-input');
        assert.equal(await home.locator('[data-section="request"]').count(),0);
        const goal=page.locator('#capture-goal');
        const action=(await (await initialBoard).json()).board.actions.find(a=>a.id==='goal-request');
        await page.evaluate(a=>{
          const key=id=>JSON.stringify(['board-draft','goals-preview','',a.id,a.token,id]);
          sessionStorage.setItem(key('text'),'Earlier draft');
          sessionStorage.setItem(key('target'),a.form[1].options[0]);
        },action);
        await page.reload();
        await goal.waitFor();
        assert.equal(await request.inputValue(),'Earlier draft');
        assert.equal(await goal.evaluate(el=>el.selectedIndex),1);
        await request.evaluate(el=>{
          const dataTransfer=new DataTransfer();
          dataTransfer.items.add(new File(['demo'],'brief.txt',{type:'text/plain'}));
          el.dispatchEvent(new DragEvent('drop',{dataTransfer,bubbles:true,cancelable:true}));
        });
        await page.locator('#capture-tray .paste-file:not(.busy)').waitFor();
        const chosen=await goal.inputValue();
        assert.match(chosen,/^g[a-f0-9]{8}$/);
        await request.fill('Keep this draft');
        await page.evaluate(()=>setView('focus'));
        assert.equal(await request.inputValue(),'Keep this draft');
        assert(await goal.isVisible());
        await page.evaluate(()=>setView('goals'));
        assert.equal(await goal.inputValue(),chosen);
        assert.equal(await request.inputValue(),'Keep this draft');
        // A failed submit preserves the whole request. Only acceptance consumes it.
        const posts=[];
        const capture=route=>{
          posts.push(route.request().postDataJSON());
          return posts.length===1 ? route.fulfill({status:400,json:{error:'Retry'}})
            : route.fulfill({status:201,json:{item:{id:'test'}}});
        };
        await page.route('**/api/items',capture);
        const picker=page.locator('#workspace-capture select');
        const workspace=(await picker.selectOption({index:1}))[0];
        const pin=page.locator('#capture-pin');
        if(!await pin.isChecked()) await pin.press('Space');
        assert(await pin.isChecked());
        await page.locator('#capture-start').uncheck();
        await request.press('Control+Enter');
        await page.waitForFunction(()=>!document.querySelector('#capture-input').readOnly);
        assert.equal(await request.inputValue(),'Keep this draft');
        assert.equal(await goal.inputValue(),chosen);
        await request.press('Meta+Enter');
        await page.waitForFunction(()=>!document.querySelector('#capture-input').value);
        assert.deepEqual(posts,[0,1].map(()=>({title:'Keep this draft',start:false,
          tags:['goal:'+chosen],pinned:true,workspace_path:workspace,files:['/sample/brief.txt']})));
        assert.equal(await goal.inputValue(),'');
        assert.equal(await picker.inputValue(),'');
        assert.equal(await page.locator('#capture-tray .paste-file').count(),0);
        assert.equal(await page.evaluate(()=>sessionStorage.getItem('capture-goal-draft')),null);
        assert.equal(await page.locator('#capture-pin').isChecked(),false);
        await page.locator('#capture-start').check();
        await page.unroute('**/api/items',capture);
        if(name==='desktop'){
          const app=page.locator('.app');
          const wasClosed=await app.evaluate(el=>el.classList.contains('no-detail'));
          await app.evaluate(el=>el.classList.remove('no-detail'));
          assert(await home.evaluate(el=>el.clientWidth<600 && el.scrollWidth<=el.clientWidth));
          await page.screenshot({path:path.join(process.env.GOAL_SHOTS,'split.png')});
          if(wasClosed) await app.evaluate(el=>el.classList.add('no-detail'));
        }
        assert(await request.isVisible());
        await request.fill('Check this goal');
        await request.fill('');
        const firstGoal=home.locator('[data-node^="map:"]').first();
        // What needs the person, then the review, leads even when the editor is expanded on a small phone.
        const intro=home.locator('[data-section="report"]');
        const lead=home.locator('[data-section="attention"],[data-section="report"]').first();
        assert(await lead.evaluate(el=>el.getBoundingClientRect().top<innerHeight));
        assert(await intro.evaluate(el=>el.getBoundingClientRect().top) <
          await firstGoal.evaluate(el=>el.getBoundingClientRect().top));
        if(!flat){
          const button=intro.getByRole('button',{name:'🔄 全目標の整合性をとる',exact:true});
          assert(await button.isVisible());
          assert(await button.evaluate(el=>el.scrollWidth<=el.clientWidth));
          await page.screenshot({path:path.join(process.env.GOAL_SHOTS,name+'-reconcile.png')});
        }
        await intro.locator(".pb-widget").first().click();
        assert(!(await goal.isVisible()));
        await firstGoal.evaluate(el=>el.scrollIntoView({block:"center",behavior:"instant"}));
        assert(await firstGoal.evaluate(el=>el.getBoundingClientRect().bottom<=innerHeight));
        await page.screenshot({path:path.join(process.env.GOAL_SHOTS,name+'-home.png')});
        assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
        page.once('dialog',d=>d.dismiss());
        await home.getByText('AIと目標を見直す').click();
        for (const id of ['tree','summary','decisions']) {
          const toggle=home.locator('[data-section="'+id+'"] .pb-section-head button').first();
          if(await toggle.count() && await toggle.getAttribute('aria-expanded')==='false') await toggle.click();
        }
        await card.waitFor();
        await page.screenshot({path:path.join(process.env.GOAL_SHOTS,name+'.png')});
        assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
        assert.deepEqual(actions,[]);
        if(flat){
          const board=page.locator('#page-board');
          for(const label of ['進行中 2 / 上限 5','期限 2026-12-20','Launch the website']){
            const el=board.getByText(label).filter({visible:true}).first();
            await el.waitFor();
            assert(await el.evaluate(e=>{
              const r=e.getBoundingClientRect();
              return r.left>=0 && r.right<=innerWidth && e.scrollWidth<=e.clientWidth;
            }),label);
          }
          assert.deepEqual(errors,[]);
          continue;
        }
        async function cancelRefresh(root,scope) {
          const before=actions.length;
          let message;
          page.once('dialog',async d=>{message=d.message();await d.dismiss()});
          await root.getByRole('button',{name:'🔄 更新',exact:true}).click();
          assert.match(message,scope);
          assert.equal(actions.length,before);
        }
        const reconcile=intro.getByRole('button',{name:'🔄 全目標の整合性をとる',exact:true});
        assert(await reconcile.isVisible());
        const stub=route=>route.fulfill({json:{effects:[]}});
        await page.route('**/goals-preview/actions*',stub);
        await Promise.all([page.waitForResponse(r=>r.url().includes('/goals-preview/actions')),reconcile.click()]);
        await page.unroute('**/goals-preview/actions*',stub);
        assert.deepEqual(actions.splice(0),['refresh']);
        const quick=page.locator('#page-board').getByRole('button',{name:'＋ タスク'});
        assert.equal(await quick.count(),2);
        await quick.first().click();
        const compose=page.locator('.pb-compose textarea');
        assert(await compose.evaluate(el=>el===document.activeElement));
        await compose.fill('First draft');
        await compose.evaluate(el=>el.setSelectionRange(2,4));
        const poll=page.waitForResponse(r=>r.url().includes('/goals-preview/board?since='));
        await page.evaluate(()=>ConsoleBoards.reload());
        await poll;
        assert.deepEqual(await compose.evaluate(el=>[el===document.activeElement,el.value,el.selectionStart,el.selectionEnd]),[true,'First draft',2,4]);
        await quick.last().click();
        assert.equal(await compose.count(),1);
        assert.equal(await compose.inputValue(),'');
        assert(await compose.evaluate(el=>el===document.activeElement));
        await quick.last().click();
        await page.locator('#page-board').getByText('目標ノート全体をAIに相談').click();
        const whole=page.locator('dialog.pb-dialog form textarea');
        await page.locator('dialog.pb-dialog form button.primary').click();
        assert.deepEqual(actions,[]);
        await whole.fill('Add a goal');
        await whole.press('Control+Enter');
        await page.locator('.toast a[href="#focus/t42"]').waitFor();
        assert.deepEqual(actions,['ask']);
        actions.length=0;
        await card.getByText(/^開く$|^Open$/).first().click();
        const manage=page.locator('dialog.pb-dialog').first();
        await cancelRefresh(manage,/Launch the website/);
        await manage.getByText(/AIに相談|Ask AI/).click();
        const area=page.locator('dialog.pb-dialog form textarea');
        await area.evaluate(el=>{
          const dataTransfer=new DataTransfer();
          dataTransfer.items.add(new File(['demo'],'brief.txt',{type:'text/plain'}));
          el.dispatchEvent(new DragEvent('drop',{dataTransfer,bubbles:true,cancelable:true}));
        });
        await page.locator('dialog.pb-dialog .paste-file:not(.busy)').waitFor();
        await page.keyboard.press('Escape');
        assert.equal(actions.length,1);
        await page.locator('dialog.pb-dialog').getByText(/編集|^Edit$/).click();
        const input=page.locator('dialog.pb-dialog input').first();
        assert.match(await input.inputValue(),/Launch the website/);
        await input.fill(name==='desktop'?'Launch the website · Summer':'Launch the website · Autumn');
        await input.evaluate(el=>el.setSelectionRange(3,7));
        const loaded=page.waitForResponse(r=>r.url().includes('/goals-preview/board?since='));
        await page.evaluate(()=>ConsoleBoards.reload());
        await loaded;
        await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(resolve)));
        assert.deepEqual(await input.evaluate(el=>[document.activeElement===el,el.selectionStart,el.selectionEnd]),[true,3,7]);
        await page.locator('dialog.pb-dialog form button.primary').click();
        await page.locator('#page-board').getByText(name==='desktop'?'Launch the website · Summer':'Launch the website · Autumn',{exact:true}).first().waitFor();
        const calls=[];
        let fail=false, hold;
        await page.route(/items\/t[56]\/(done|reopen)$/,route=>{
          calls.push(route.request().url().split('/items/')[1]);
          if(fail) return route.fulfill({status:400,json:{error:"fixture failure"}});
          if(hold) return hold(route);
          return route.fulfill({json:{}});
        });
        const all=page.locator('#page-board [data-section="all"] .pb-section-head button');
        if(await all.getAttribute('aria-expanded')==='false') await all.click();
        const row=page.locator('#page-board [data-section="all"] [data-node^="all:"]').first();
        await row.locator('.pb-detail-btn').first().click();
        const list=page.locator('#page-board [data-section="all"] .pb-threads').first();
        await list.locator('details summary').first().click();
        await list.locator('details .row[data-item-id="t2"]').waitFor();
        assert.equal(await list.getByText('Review 2',{exact:true}).filter({visible:true}).count(),1);
        assert(await list.locator('details .row[data-item-id="t2"] select.pb-place').isVisible());
        assert(await list.locator('details .row[data-item-id="t2"]').evaluate(el=>
          el.clientWidth>el.closest('details').parentElement.clientWidth*0.7));
        const acceptHandoff=()=>page.getByRole('button',{name:'確認して完了',exact:true}).click();
        await checkFamilies(page);
        assert(await list.evaluate(el=>el.scrollWidth<=el.clientWidth));
        for(const [label,ids] of [['完了',['t5']],['一括完了 1–2',['t5','t6']]]){
          await page.locator('#page-board [data-node="lost0"]').getByText('アーカイブ済み').click();
          await manage.getByText('Archived 5',{exact:true}).waitFor();
          assert.equal(await manage.getByText('再配置').count(),0);
          assert(await manage.evaluate(el=>el.scrollWidth<=el.clientWidth));
          const finish=manage.getByRole('button',{name:label,exact:true}).first();
          if(ids.length===2){
            async function checkRetained(accept){
              const dialog=page.waitForEvent('dialog');
              const click=finish.click();
              const prompt=await dialog;
              await (accept?prompt.accept():prompt.dismiss());
              await click;
              if(accept) await acceptHandoff();
              await manage.locator('button:disabled').waitFor({state:'detached'});
              assert(await finish.isVisible());
              assert.equal(await page.locator('.toast.undo').count(),0);
            }
            await checkRetained(false);
            assert.deepEqual(calls,[]);
            fail=true;
            await checkRetained(true);
            assert.deepEqual(calls.splice(0),['t5/done','t6/done']);
            fail=false;
          }
          page.once('dialog',d=>d.accept());
          await finish.click();
          await acceptHandoff();
          const undo=page.locator('.toast.undo button.btn');
          await undo.waitFor();
          assert.equal(await manage.count(),0);
          const reopened=page.waitForResponse('**/items/'+ids.at(-1)+'/reopen');
          await undo.click();
          await reopened;
          assert.deepEqual(calls.splice(0),['done','reopen'].flatMap(op=>ids.map(id=>id+'/'+op)));
        }
        // Switch panels during a delayed finish. The replacement must stay open.
        const pending=new Promise(resolve=>{hold=resolve});
        await page.locator('#page-board [data-node="lost0"]').getByText('アーカイブ済み').click();
        page.once('dialog',d=>d.accept());
        await manage.getByRole('button',{name:'完了',exact:true}).first().click();
        await acceptHandoff();
        const route=await pending;
        await manage.getByRole('button',{name:'閉じる'}).click();
        await card.getByText(/^開く$|^Open$/).first().click();
        await manage.getByText(/編集|^Edit$/).waitFor();
        hold=null;
        await route.fulfill({json:{}});
        await page.locator('.toast.undo').waitFor();
        assert(await manage.getByText(/編集|^Edit$/).isVisible());
        await manage.getByRole('button',{name:'閉じる'}).click();
        await page.locator('.toast.undo button.btn').click();
        // Secretary supplies an order independent of the provider's thread order.
        await page.evaluate(()=>{
          ConsoleSecretary.onBoard({review:[],decide:[2,1].map(i=>({
            id:'t'+i,request_id:i,thread_id:String(i),kind:'waiting',item_title:'Review '+i,
            detail:{},reasons:[],origin:'mark',card:{title:'Decision '+i,context:'Sample',deadline:'Friday',
              options:[{label:'Approve '+i,effect:'Choose sample '+i,recommended:true}]}
          }))});
          ConsoleBoards.reload();
        });
        const cards=page.locator('#page-board [data-goal-cards] .sec-title:visible');
        await cards.first().waitFor();
        assert.match(await cards.first().innerText(),/Decision 2/);
        const reply=page.waitForRequest('**/items/t2/reply');
        await home.locator('[data-goal-cards]').getByRole('button',{name:'Approve 2'}).first().click();
        assert.equal((await reply).postDataJSON().request_id,2);
        await page.close();
        assert.deepEqual(errors,[]);
      } catch(e){console.error(errors, (await page.locator('body').innerText()).slice(-900));throw e;}
    }
  } finally {await browser.close()}
})();
