// npm install --no-save playwright axe-core && node --test tests/console_accessibility.browser.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { launchBrowser } = require('./console_browser.cjs');
const { visitScreens } = require('../scripts/readme_screenshots.cjs');

const { routeConsole } = require('./console_static.cjs');

async function checkScreen(page) {
  const failures = await page.evaluate(async () => {
    const result = await axe.run(document, { runOnly: [
      'color-contrast', 'color-contrast-enhanced',
      'aria-input-field-name', 'aria-required-attr', 'aria-required-children', 'listitem',
      'nested-interactive', 'label-content-name-mismatch', 'scrollable-region-focusable', 'target-size',
    ] });
    return result.violations.flatMap(rule =>
      rule.nodes.map(node => [rule.id, node.target, node.failureSummary]));
  });
  assert.deepEqual(failures, []);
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
}

test('README Focus, Tree and phone have accessible structure, names and contrast', async t => {
  const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM);
  // The Japanese fixtures translate the English samples in place.
  for (const language of ['en', 'ja']) {
    await visitScreens(browser, language, async (page, name) => {
      await t.test(language + ' ' + name, async () => {
        await page.addScriptTag({ path: require.resolve('axe-core/axe.min.js') });
        await checkScreen(page);
      });
      if (name === 'console-focus.png') {
        await t.test(language + ' selected automatic candidate', async () => {
          await page.evaluate(() => { closeItem(); setView('candidate'); });
          await page.locator('.row.sel .started-auto').first().waitFor();
          await checkScreen(page);
        });
      }
    });
  }
});

test('row controls, navigation shortcuts and conversation focus work independently', async t => {
  const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM);
  const page = await browser.newPage({ locale: 'en-US' });
  await routeConsole(page, async (route, {pathname}) => {
    const items = ['1', '2'].map(id => ({
      id:'t'+id, thread_id:id, title:'Task '+id, status:'waiting', bucket:'me', priority:2
    }));
    await route.fulfill({ json: pathname.endsWith('/board') ? {items} : {messages:[]} });
  });
  await page.goto('http://console.test/#me');
  const title = page.locator('.row button.title').first();
  await title.focus();
  await page.keyboard.press('j');
  assert.ok(await title.evaluate(n => n === document.activeElement));
  await page.keyboard.press('j');
  assert.ok(await page.locator('.row button.title').nth(1).evaluate(n => n === document.activeElement));
  await page.keyboard.press('k');
  assert.ok(await title.evaluate(n => n === document.activeElement));
  await page.getByRole('img', {name:'waiting for you'}).first().waitFor();
  const checkbox = page.locator('.row .bulk-check').first();
  // The padding around the native checkbox must select, not open the row.
  const hit = page.locator('.bulk-target').first();
  await hit.click({position:{x:1,y:1}});
  assert.ok(await checkbox.isChecked());
  assert.equal(await page.locator('#msgs').count(), 0);
  await hit.click({position:{x:1,y:1}});
  await checkbox.press('Space');
  assert.ok(await checkbox.evaluate(n => n.checked && n === document.activeElement));
  await checkbox.press('Space');
  await page.keyboard.press('Tab');
  assert.ok(await title.evaluate(n => n.matches(':focus-visible') && parseFloat(getComputedStyle(n).outlineWidth) >= 2));
  await title.press('Enter');
  await page.locator('#reply').waitFor();
  assert.equal(await page.evaluate(() => document.activeElement.id), 'msgs');
  await page.keyboard.press('Escape');
  assert.ok(await title.evaluate(n => n === document.activeElement));
  await page.locator('#single-key').uncheck();
  await title.focus();
  await page.keyboard.press('/');
  assert.ok(await title.evaluate(n => n === document.activeElement));
  await page.locator('#single-key').check();
  await title.focus();
  await page.keyboard.press('/');
  assert.equal(await page.evaluate(() => document.activeElement.id), 'filter');
  await page.setViewportSize({ width: 390, height: 844 });
  await page.locator('#nav-toggle').press('Enter');
  assert.ok(await page.evaluate(() => document.activeElement.closest('#nav') !== null));
  await page.keyboard.press('Escape');
  assert.equal(await page.evaluate(() => document.activeElement.id), 'nav-toggle');
});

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
  const pause = page.locator('#list-updates');
  const notice = page.locator('#list-notice');
  const title = page.locator('#list button.title').first();
  await title.click();
  await page.locator('#msgs', {hasText:'Reply 1'}).waitFor();
  assert.ok(await notice.isHidden());
  assert.equal(await pause.innerText(), 'Pause list updates');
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
  await checkScreen(page);
  await page.evaluate(() => window.dispatchEvent(new Event('console:reconnected')));
  await page.locator('#msgs', {hasText:'Reply 2'}).waitFor();
  await page.evaluate(() => pollBoard());
  await page.locator('#msgs', {hasText:'Reply 3'}).waitFor();
  assert.match(await title.innerText(), /Task 1/);
  version = 3;
  await pause.press('Space');
  await page.locator('#list button.title', {hasText:'Task 3'}).waitFor();
  assert.ok(await notice.isHidden());
  await pause.click();
  await page.evaluate(() => pollBoard());
  assert.equal(await notice.innerText(), 'List updates paused');
  await page.reload();
  await title.waitFor();
  assert.ok(await notice.isHidden());
});
