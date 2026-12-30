const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

test('Check connection explains a problem, then connects without a reload', {timeout: 20000}, async t => {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport: {width: 1280, height: 900}, locale: 'en-US'});
  page.setDefaultTimeout(3500);
  const entry = {path: 'Work/Website', name: 'Website', kind: 'project', context: 'Work', file: 'status.md',
    revision: 'v1', tasks: [{line: 3, text: 'Ship the website', done: false}]};
  let answer = {connected: false, reason: 'missing_folder', source: '/home/me/notes-folder', folder: '/home/me/notes'};
  let connected = false;
  await routeConsole(page, async (route, {pathname: p}) => {
    let data = {};
    if (p.endsWith('/board')) data = {items: [], slots: {}, places: []};
    else if (p.endsWith('/workspace/connect')) {
      assert.equal(route.request().method(), 'POST');
      data = answer; connected = Boolean(answer.connected);
    } else if (p.endsWith('/workspace')) data = {available: connected, entries: connected ? [entry] : []};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto('http://console.test/?lang=en#focus');
  await page.locator('.nav-workspace').click();
  const check = page.getByRole('button', {name: 'Check connection', exact: true});
  await check.click();
  const result = page.locator('.ws-connect-result');
  await result.filter({hasText: 'does not exist'}).waitFor();
  assert.match(await result.innerText(), /Folder: \/home\/me\/notes\nSet in: \/home\/me\/notes-folder/);

  answer = {connected: true};
  await check.click();
  await page.locator('.ws-entry').waitFor();
  assert.equal(await page.locator('.ws-onboarding').count(), 0);
  assert.equal(await page.locator('.ws-add button').isEnabled(), true);
});
