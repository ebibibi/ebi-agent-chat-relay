const { test } = require('node:test');
const assert = require('node:assert/strict');
const { launchBrowser } = require('../console_browser.cjs');
const { routeConsole } = require('../console_static.cjs');

exports.rules = ['target-size'];
exports.screen = async function checkTargets(page) {
  const small = await page.evaluate(() => {
    const min = innerWidth <= 700 ? 44 : 24;
    return [...document.querySelectorAll('button,input,textarea,select,summary,a.btn,[role=button]')]
      .filter(el => {
        const target = el.type === 'checkbox' ? el.labels?.[0] || el : el;
        const {width, height} = target.getBoundingClientRect();
        return width && height && getComputedStyle(el).visibility === 'visible' && (width < min || height < min);
      }).map(el => el.outerHTML.slice(0, 120));
  });
  assert.deepEqual(small, []);
};

test('the padding around a checkbox selects the row without opening it', async t => {
  const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM);
  const page = await browser.newPage({viewport:{width:390, height:844}});
  await routeConsole(page, async (route, {pathname}) => {
    const items = [{id:'t1', thread_id:'1', title:'Task', status:'waiting', bucket:'me', priority:2}];
    await route.fulfill({json:pathname.endsWith('/board') ? {items} : {}});
  });
  await page.goto('http://console.test/#me');
  await page.locator('.bulk-target').first().click({position:{x:1,y:1}});
  assert.ok(await page.locator('.bulk-check').first().isChecked());
  assert.equal(await page.locator('#msgs').count(), 0);
});

test('phone targets center the context meter, wide emoji and settings labels', async t => {
  const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM);
  const page = await browser.newPage({viewport:{width:390, height:844}, isMobile:true, hasTouch:true, locale:'ja-JP'});
  await routeConsole(page, async (route, {pathname}) => {
    const items = [{id:'t1', thread_id:'1', title:'Task', status:'waiting', bucket:'me', priority:2,
      context:{pct:22, used:22000, window:100000}}];
    await route.fulfill({json:pathname.endsWith('/board') ? {items} : {messages:[]}});
  });
  await page.goto('http://console.test/#me');
  const check = async (selector, count) => {
    await page.locator(selector).first().waitFor();
    const controls = await page.locator(selector).evaluateAll(nodes => nodes.map(el => {
      const css = getComputedStyle(el);
      const box = el.getBoundingClientRect();
      const range = document.createRange();
      range.selectNodeContents(el);
      const text = range.getBoundingClientRect();
      const centered = Math.abs(text.y + text.height/2 - box.y - box.height/2) <= 2;
      const fits = el.scrollWidth <= el.clientWidth && box.height >= 44 && box.width >= 44;
      const wide = !el.matches('.attach,.night') || (css.paddingLeft === '0px' && css.paddingRight === '0px');
      return {centered, fits, wide};
    }));
    assert.ok(controls.length >= count);
    for (const control of controls) assert.deepEqual(control, {centered:true, fits:true, wide:true}, selector);
  };
  await check('.capture .attach, .capture .night', 2);
  await page.locator('#social-edit').click();
  await check('.social-row label', 1);
  await page.keyboard.press('Escape');
  await page.locator('.row .title').first().click();
  await check('.detail .d-ctx, .reply .attach, .reply .night', 3);
});
