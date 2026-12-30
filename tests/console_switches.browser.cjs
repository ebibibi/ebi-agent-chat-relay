// Switches registered as data show in the menu, flip with one tap, and their text stays text.
const {runBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');
const assert = require('node:assert/strict');
const hostile = '<img src=x onerror="window.pwned=1">配信方法';
let groups = [{slug:'delivery', title:hostile, description:'説明', updated_at:'', switches:[
  {id:'direct', label:'直接投稿', description:'今の仕組み', default:true, value:true, set:false, changed_at:'', changed_by:''},
  {id:'mail', label:'メールで依頼', description:'', default:false, value:false, set:false, changed_at:'', changed_by:''},
]}];
const patches = [];
runBrowser(async browser => {
  for (const viewport of [{width:1280,height:900},{width:390,height:800}]) {
    const page = await browser.newPage({viewport, locale:'ja-JP'});
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await routeConsole(page, async (route, {request, url}) => {
      let data = {};
      if (url.pathname.endsWith('/board')) data = {items:[], slots:{}, places:[], pages:[]};
      else if (url.pathname.endsWith('/switches')) data = {groups};
      else if (request.method() === 'PATCH' && url.pathname.includes('/switches/delivery/')) {
        const id = url.pathname.split('/').pop();
        const value = request.postDataJSON().value;
        patches.push([id, value]);
        const sw = {...groups[0].switches.find((s) => s.id === id), value, set:true, changed_at:'2026-12-05T00:00:00Z', changed_by:'me@example.com'};
        groups = [{...groups[0], switches: groups[0].switches.map((s) => s.id === id ? sw : s)}];
        data = {switch: sw};
      }
      return route.fulfill({contentType:'application/json', body:JSON.stringify(data)});
    }, 'image/svg+xml');
    await page.goto('http://console.test/');
    await page.evaluate(() => localStorage.setItem('lang', 'ja'));
    await page.reload();
    await page.waitForFunction(() => document.querySelector('.nav-switch'));
    if (viewport.width < 640) await page.locator('#nav-toggle').click();
    await page.locator('#nav-settings-toggle').click();
    await page.locator('.nav-switch').click();
    await page.locator('.switch-row').first().waitFor();
    assert.equal(await page.locator('.switch-group-title').textContent(), hostile);
    assert.equal(await page.evaluate(() => window.pwned), undefined);
    const toggle = page.locator('.switch-toggle').nth(1);
    assert.equal(await toggle.getAttribute('aria-checked'), 'false');
    // A thumb can hit the toggle. The panel is drawn again once its data arrives, so ask until it is there.
    await page.waitForFunction(() => document.querySelectorAll('.switch-toggle')[1]?.getBoundingClientRect().height >= 40);
    await toggle.click();
    await page.waitForFunction(() => document.querySelectorAll('.switch-toggle')[1].getAttribute('aria-checked') === 'true');
    assert.ok((await page.locator('.switch-meta').nth(1).textContent()).includes('me@example.com'));
    await page.screenshot({path: `${process.env.SHOT_DIR || '/tmp'}/switches-${viewport.width}.png`});
    // Back off for the next viewport.
    await toggle.click();
    await page.waitForFunction(() => document.querySelectorAll('.switch-toggle')[1].getAttribute('aria-checked') === 'false');
    assert.deepEqual(errors, []);
    await page.close();
  }
  assert.deepEqual(patches, [['mail', true], ['mail', false], ['mail', true], ['mail', false]]);
  return 'console_switches.browser: ok';
}, {executablePath: process.env.CONSOLE_TEST_CHROMIUM});
