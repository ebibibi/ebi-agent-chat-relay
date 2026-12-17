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
      const errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      page.setDefaultTimeout(6000);
      await page.goto(process.argv[2]+'#page/goals-preview');
      try{
        const card=page.locator('#page-board [data-node^="p:"]').first();
        await card.waitFor();
        await page.screenshot({path:path.join(process.env.GOAL_SHOTS,name+'.png')});
        assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
        await card.getByText(/操作|Manage/).first().click();
        await page.locator('dialog').getByText(/編集|^Edit$/).click();
        const input=page.locator('dialog input').first();
        assert.match(await input.inputValue(),/Launch the website/);
        await input.fill(name==='desktop'?'Launch the website · Summer':'Launch the website · Autumn');
        await page.locator('dialog form button.primary').click();
        await page.locator('#page-board').getByText(name==='desktop'?'Launch the website · Summer':'Launch the website · Autumn',{exact:true}).first().waitFor();
        await page.close();
        assert.deepEqual(errors,[]);
      } catch(e){console.error(errors, (await page.locator('body').innerText()).slice(-900));throw e;}
    }
  } finally {await browser.close()}
})();
