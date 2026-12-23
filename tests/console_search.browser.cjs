const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {staticAsset} = require('./console_static.cjs');
test('message search shows safe snippets, ignores stale requests and resumes the original thread', {timeout:20000}, async t=>{
  const browser = await launchBrowser(t);
  const page=await browser.newPage({viewport:{width:390,height:844},locale:'ja-JP'});
  page.setDefaultTimeout(4000);
  const item={id:'t1',thread_id:'1',title:'Original conversation',bucket:'done',status:'done',priority:2};
  await page.route('**/*',async route=>{
    const url=new URL(route.request().url()), p=url.pathname;
    const asset = staticAsset(p);
    if (asset) return route.fulfill(asset);
    let data={};
    if(p.endsWith('/board'))data={items:[item],slots:{},places:[]};
    if(p.endsWith('/messages'))data={messages:[{id:'m1',is_bot:true,content:'Migration done'}]};
    if(p.endsWith('/workspace'))data={available:false,entries:[]};
    if(p.endsWith('/search')){
      if(url.searchParams.get('q')==='slow')await new Promise(resolve=>setTimeout(resolve,800));
      data={results:url.searchParams.get('q')==='empty'?[]:[{item,snippet:'Earlier migration <img src=x onerror=alert(1)>',source:'body'}]};
    }
    return route.fulfill({contentType:'application/json',body:JSON.stringify(data)});
  });
  await page.goto('http://console.test/#focus');
  await page.waitForFunction(()=>state.items.length===1);
  if (await page.locator('#filter-toggle[aria-expanded=false]').isVisible()) await page.locator('#filter-toggle').click(); // phone: the filter is behind its icon
  await page.locator('#filter').fill('migration');
  await page.locator('#search-messages').click();
  await page.locator('.search-result').waitFor();
  assert.match(await page.locator('.search-result').textContent(),/Earlier migration/);
  assert.equal(await page.locator('.search-result img').count(),0);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.locator('#message-search-query').fill('slow');
  await page.locator('#message-search-query').press('Enter');
  await page.locator('#message-search-query').fill('empty');
  await page.locator('#message-search-query').press('Enter');
  await page.waitForTimeout(1000);
  assert.equal(await page.locator('.search-result').count(),0);
  await page.locator('#message-search-query').fill('migration');
  await page.locator('#message-search-query').press('Enter');
  await page.locator('.search-result').click();
  await page.waitForFunction(()=>state.open==='t1'&&state.messagesFor==='t1');
  assert.equal(await page.locator('#message-search').isVisible(),false);
  assert.match(await page.locator('#detail').textContent(),/Migration done/);
});
