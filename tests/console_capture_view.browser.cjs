// Capturing work with "AI starts right away" must not move the user off the view they are on.
const {runBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');
const assert = require('node:assert/strict');
runBrowser(async browser => {
  for (const width of [390, 1440]) {
    const page = await browser.newPage({viewport:{width,height:844}});
    const errors = [];
    const board = [{id:'old', title:'既存のタスク', bucket:'todo', status:'todo', priority:2}];
    page.on('pageerror', e => errors.push(e.message));
    await routeConsole(page, async (route, {pathname: path}) => {
      if (path === '/console/api/items' && route.request().method() === 'POST') {
        const item = {id:`n${board.length}`, title:route.request().postDataJSON().title, bucket:'ai', status:'running',
          running:true, thread_id:'123', priority:2};
        board.push(item);
        return route.fulfill({status:201,contentType:'application/json',body:JSON.stringify({item})});
      }
      return route.fulfill({contentType:'application/json',body:JSON.stringify(path.endsWith('/board')?{items:board,slots:{},places:[]}:{})});
    }, 'text/javascript');
    await page.goto('http://console.test/#todo');
    await page.evaluate(() => {localStorage.setItem('lang','ja'); localStorage.setItem('autostart','1');});
    await page.reload();
    await page.waitForFunction(() => document.querySelector('#list .row'));
    assert.equal(await page.evaluate(() => location.hash), '#todo');
    const title = await page.locator('#view-title').textContent();
    const input = page.locator('#capture-input');
    await input.fill('AIに任せる仕事');
    await input.press('Control+Enter');
    await page.waitForFunction(() => !document.querySelector('#capture-input').readOnly && document.querySelector('#capture-input').value === '');
    assert.equal(board.length, 2, 'the capture reached the server');
    assert.match(await page.evaluate(() => location.hash), /^#todo/, `${width}px: the view stays where the user was`);
    assert.equal(await page.locator('#view-title').textContent(), title, `${width}px: the first column is unchanged`);
    assert.deepEqual(errors, []);
    await page.close();
  }
  return 'Capture with autostart keeps the current view';
}, {executablePath: process.env.CONSOLE_TEST_CHROMIUM});
