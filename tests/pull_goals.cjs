// Driven by test_pull_goals.py with its temporary vault and test-only credential.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
(async()=>{
  const browser=await chromium.launch({args:['--no-sandbox']});
  try {
    for(const [name,width,height] of [['desktop',1360,900],['phone',390,844]]){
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
      await page.goto(process.argv[2]+'#page/goals-preview');
      try{
        const card=page.locator('#page-board [data-node^="p:"]').first();
        await card.waitFor();
        await page.screenshot({path:path.join(process.env.GOAL_SHOTS,name+'.png')});
        assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
        assert.deepEqual(actions,[]);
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
        await card.getByText(/操作|Manage/).first().click();
        const manage=page.locator('dialog.pb-dialog').first();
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
        // Secretary supplies an order independent of the provider's thread order.
        await page.evaluate(()=>{
          ConsoleSecretary.onBoard({review:[],decide:[2,1].map(i=>({
            id:'t'+i,request_id:i,thread_id:String(i),kind:'waiting',item_title:'Review '+i,
            detail:{},reasons:[],origin:'mark',card:{title:'Decision '+i,context:'Sample',deadline:'Friday',
              options:[{label:'Approve '+i,effect:'Choose sample '+i,recommended:true}]}
          }))});
          ConsoleBoards.reload();
        });
        const cards=page.locator('#page-board .sec-title');
        await cards.first().waitFor();
        assert.match(await cards.first().innerText(),/Decision 2/);
        const reply=page.waitForRequest('**/items/t2/reply');
        await page.getByRole('button',{name:'Approve 2'}).first().click();
        assert.equal((await reply).postDataJSON().request_id,2);
        await page.close();
        assert.deepEqual(errors,[]);
      } catch(e){console.error(errors, (await page.locator('body').innerText()).slice(-900));throw e;}
    }
  } finally {await browser.close()}
})();
