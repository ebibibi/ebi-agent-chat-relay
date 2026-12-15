const {test} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname,'../claude_discord/console/static');
const shots = process.env.FINDER_SHOTS;

test('⚡ finder opens with Ctrl+K and the button, shows reasons and notices, and jumps', {timeout:30000}, async t=>{
  const browser=await chromium.launch({headless:true,args:['--no-sandbox']});
  t.after(()=>browser.close());
  for(const viewport of [{width:1280,height:800},{width:390,height:844}]){
    const page=await browser.newPage({viewport,locale:'ja-JP'});
    page.setDefaultTimeout(5000);
    const listed={id:'t1',thread_id:'1',title:'freee 見積の確認',bucket:'done',status:'done',priority:2,last_activity_at:'2026-12-05T10:00:00Z',project:'freee'};
    const older={id:'t2',thread_id:'2',title:'HRD 宣言型エージェント',bucket:'done',status:'done',priority:2,last_activity_at:'2026-11-20T10:00:00Z'};
    const finds=[], cancels=[];
    await page.route('**/*',async route=>{
      const url=new URL(route.request().url()), p=url.pathname;
      if(p==='/'||p.startsWith('/static/')){
        const file=p==='/'?'index.html':path.basename(p);
        return route.fulfill({body:fs.readFileSync(path.join(root,file)),contentType:file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html'});
      }
      let data={};
      if(p.endsWith('/board'))data={items:[listed],slots:{},places:[]};
      if(p.endsWith('/messages'))data={messages:[{id:'m1',is_bot:true,content:'見積の本文'}]};
      if(p.endsWith('/workspace'))data={available:false,entries:[]};
      if(p.endsWith('/find/cancel')){cancels.push(route.request().headers()['x-console-request']);data={cancelled:true};}
      if(p.endsWith('/find')){
        const body=JSON.parse(route.request().postData());
        if(body.q==='slow'){await new Promise(r=>setTimeout(r,1500));return route.fulfill({status:409,contentType:'application/json',body:'{"cancelled":true,"results":[]}'});}
        finds.push({body,csrf:route.request().headers()['x-console-request']});
        data=body.q==='plain'
          ?{query:'plain',ai:false,notice:'model_failed',partial:false,results:[{item:listed,snippet:'plain hit',reason:''}]}
          :{query:body.q,ai:true,notice:null,partial:false,results:[
            {item:older,snippet:'エージェントの話 <img src=x onerror=alert(1)>',reason:'HRDのエージェント'},
            {item:listed,snippet:'見積の件',reason:'先週の freee の見積'}]};
      }
      return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
    });
    await page.goto('http://console.test/');
    await page.waitForFunction(()=>state.items.length===1);
    assert.equal(await page.locator('#find-thread').isVisible(),true);
    if(viewport.width>700){
      await page.keyboard.press('Control+k');
    }else{
      await page.locator('#find-thread').click();
    }
    await page.locator('#thread-finder-query').waitFor();
    await page.locator('#thread-finder-query').fill('先週の freee の見積もりのやつ');
    if(shots&&viewport.width>700)await page.screenshot({path:path.join(shots,'finder-open.png')});
    await page.locator('#thread-finder-query').press('Enter');
    await page.locator('#thread-finder .search-result').nth(1).waitFor();
    assert.deepEqual(finds.at(-1),{body:{q:'先週の freee の見積もりのやつ'},csrf:'1'});
    assert.match(await page.locator('#thread-finder').textContent(),/先週の freee の見積/);
    assert.equal(await page.locator('#thread-finder img').count(),0);
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    if(shots)await page.screenshot({path:path.join(shots,`finder-results-${viewport.width}.png`)});
    // Plain-search fallback says so.
    await page.locator('#thread-finder-query').fill('plain');
    await page.locator('#thread-finder-query').press('Enter');
    await page.waitForFunction(()=>/ふつうの検索結果/.test(document.querySelector('#thread-finder').textContent));
    // A slow find shows the waiting line; 中止 stops it on the server.
    await page.locator('#thread-finder-query').fill('slow');
    await page.locator('#thread-finder-query').press('Enter');
    await page.waitForFunction(()=>/AIが探しています/.test(document.querySelector('#thread-finder').textContent));
    if(shots&&viewport.width>700)await page.screenshot({path:path.join(shots,'finder-waiting.png')});
    await page.locator('#thread-finder button',{hasText:'中止'}).click();
    await page.waitForFunction(()=>!/AIが探しています/.test(document.querySelector('#thread-finder').textContent));
    assert.deepEqual(cancels,['1']);
    // Back to the AI results; a thread not on the board is opened all the same.
    await page.locator('#thread-finder-query').fill('again');
    await page.locator('#thread-finder-query').press('Enter');
    await page.locator('#thread-finder .search-result').nth(1).waitFor();
    await page.locator('#thread-finder-query').press('ArrowDown');
    assert.equal(await page.evaluate(()=>document.activeElement.textContent.includes('HRD')),true);
    await page.keyboard.press('Enter');
    await page.waitForFunction(()=>state.open==='t2');
    assert.equal(await page.locator('#thread-finder').isVisible(),false);
    await page.close();
  }
});
