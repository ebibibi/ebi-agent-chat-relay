const { test } = require('node:test');
const assert = require('node:assert/strict');
const { launchBrowser } = require('../console_browser.cjs');
const { routeConsole } = require('../console_static.cjs');

exports.rules = [
  'aria-input-field-name', 'aria-required-attr', 'aria-required-children', 'listitem',
  'nested-interactive', 'label-content-name-mismatch', 'scrollable-region-focusable',
];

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
  await page.locator('#nav-settings-toggle').click(); // the shortcut setting lives under Settings
  await page.locator('#single-key').uncheck();
  await title.focus();
  await page.keyboard.press('/');
  assert.ok(await title.evaluate(n => n === document.activeElement));
  await page.locator('#single-key').check();
  await page.locator('#nav-settings-toggle').click();
  await title.focus();
  await page.keyboard.press('/');
  assert.equal(await page.evaluate(() => document.activeElement.id), 'filter');
  await page.setViewportSize({ width: 390, height: 844 });
  // Settings folded: the first visible menu button takes the keyboard, not the hidden pause control.
  await page.locator('#nav-toggle').press('Enter');
  assert.ok(await page.evaluate(() => document.activeElement.closest('#nav') !== null
    && document.activeElement.id !== 'list-updates' && document.activeElement.getClientRects().length > 0));
  await page.keyboard.press('Escape');
  assert.equal(await page.evaluate(() => document.activeElement.id), 'nav-toggle');
  // Settings open: pause list updates comes first.
  await page.locator('#nav-toggle').click();
  await page.locator('#nav-settings-toggle').click();
  await page.keyboard.press('Escape');
  await page.locator('#nav-toggle').press('Enter');
  assert.equal(await page.evaluate(() => document.activeElement.id), 'list-updates');
  await page.keyboard.press('Escape');
});
