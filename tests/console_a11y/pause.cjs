const { test } = require('node:test');
const assert = require('node:assert/strict');
const { launchBrowser } = require('../console_browser.cjs');
const { routeConsole } = require('../console_static.cjs');

test('pausing holds late list changes, keeps messages live and resumes with a fresh board', async t => {
  const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM);
  const page = await browser.newPage({ locale: 'en-US' });
  page.setDefaultTimeout(5000);
  let release, version = 1, messages = 0;
  const held = new Promise(resolve => { release = resolve; });
  await routeConsole(page, async (route, {pathname, url}) => {
    let data = {};
    if (pathname.endsWith('/board')) {
      const sig = String(version);
      if (version === 2) await held;
      data = url.searchParams.get('since') === sig ? {unchanged:true, sig} : {
        sig, items:[{id:'t1', thread_id:'1', title:'Task '+sig, status:'waiting', bucket:'me', priority:2}]
      };
    } else if (pathname.endsWith('/messages')) {
      data = {messages:[{id:String(++messages), content:'Reply '+messages, is_bot:true}]};
    }
    await route.fulfill({json:data});
  });
  await page.goto('http://console.test/#me');
  await page.locator('#nav-settings-toggle').click();
  const pause = page.locator('#list-updates');
  const notice = page.locator('#list-notice');
  const title = page.locator('#list .title').first();
  await title.click();
  await page.locator('#msgs', {hasText:'Reply 1'}).waitFor();
  assert.ok(await notice.isHidden());
  assert.equal(await pause.innerText(), '🔄 List updates: on');
  version = 2;
  const request = page.waitForRequest(r => new URL(r.url()).pathname.endsWith('/board'));
  const pending = page.evaluate(() => pollBoard());
  await request;
  await pause.press('Enter');
  assert.equal(await notice.innerText(), 'List updates paused');
  release();
  await pending;
  assert.match(await notice.innerText(), /Updates waiting/);
  await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
  const violations = await page.evaluate(async () => {
    const result = await axe.run(document.querySelector('#list-notice'), {
      runOnly: ['color-contrast', 'color-contrast-enhanced', 'aria-allowed-role']
    });
    return result.violations.map(rule => rule.id);
  });
  assert.deepEqual(violations, []);
  await page.evaluate(() => window.dispatchEvent(new Event('console:reconnected')));
  await page.locator('#msgs', {hasText:'Reply 2'}).waitFor();
  await page.evaluate(() => pollBoard());
  await page.locator('#msgs', {hasText:'Reply 3'}).waitFor();
  assert.match(await title.innerText(), /Task 1/);
  version = 3;
  await pause.press('Space');
  await page.locator('#list .title', {hasText:'Task 3'}).waitFor();
  assert.ok(await notice.isHidden());
  // The menu rebuild moves the control; the keyboard stays on it.
  assert.equal(await page.evaluate(() => document.activeElement.id), 'list-updates');
  await pause.click();
  await page.evaluate(() => pollBoard());
  assert.equal(await notice.innerText(), 'List updates paused');
  await page.reload();
  await title.waitFor();
  assert.ok(await notice.isHidden());
});

test('a turn that ends while the list is paused shows its answer and leaves the list alone', async t => {
  const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM);
  const page = await browser.newPage({ locale: 'en-US' });
  page.setDefaultTimeout(6000);  // Shorter than the board's own poll (8 s): waiting for it fails.
  let running = true;
  await routeConsole(page, async (route, {pathname}) => {
    let data = {};
    if (pathname.endsWith('/board')) {
      data = {sig:String(running), items:[{id:'t1', thread_id:'1', title:running ? 'Before' : 'After',
        status:running ? 'running' : 'waiting', running, bucket:'me', priority:2}]};
    } else if (pathname.endsWith('/live')) data = {running, live:running ? {can_stop:true, activities:[]} : null};
    else if (pathname.endsWith('/messages')) {
      data = {messages:[{id:'1', content:running ? 'Working on it' : 'Finished answer', is_bot:true}]};
    }
    await route.fulfill({json:data});
  });
  await page.goto('http://console.test/#recent');
  const title = page.locator('#list .title').first();
  await title.click();
  await page.locator('.live-stop').waitFor();
  await page.locator('#nav-settings-toggle').click();
  await page.locator('#list-updates').click();
  running = false;
  await page.locator('#msgs', {hasText:'Finished answer'}).waitFor();
  assert.match(await title.innerText(), /Before/);
  await page.locator('#list-notice', {hasText:'Updates waiting'}).waitFor();
});
