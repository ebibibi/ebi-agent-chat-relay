// The development preview panel (#1895): a person turns an unfinished feature on and off.
// Goals was released in 6.0, so it must not be listed here (#2342).
// Run: NODE_PATH=<dir with playwright> node --test tests/console_dev_preview.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');
const path = require('node:path');
const shot = (name) => process.env.GOALS_SHOT_DIR ? path.join(process.env.GOALS_SHOT_DIR, name) : `/tmp/${name}`;

async function open(browser, viewport, {boards = true, store = true, fluent = false} = {}) {
  const page = await browser.newPage({viewport, locale: 'ja-JP'});
  const posts = [];
  const asked = [];
  let on = false;
  let appearance = fluent === 'on';
  const json = (route, data) => route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  await routeConsole(page, async (route, {pathname: p}) => {
    asked.push(p);
    if (fluent && p.endsWith('/preview/fluent')) {
      if (route.request().method() === 'POST') {
        posts.push(route.request().postDataJSON());
        appearance = posts.at(-1).enabled;
      }
      return json(route, {enabled: appearance, store});
    }
    if (p.endsWith('/preview/goal-tree')) return json(route, {enabled: true, forced: false, chosen: null, store: true});
    if (p.endsWith('/preview/boards')) {
      if (route.request().method() === 'POST') { posts.push(route.request().postDataJSON()); on = posts.at(-1).enabled; }
      return json(route, boards ? {enabled: on, forced: false, chosen: on, store} : {});
    }
    if (p.endsWith('/pages/goals-preview/board')) {
      return json(route, {sig: 'goals', board: {schema: 1, state: 'ready', sections: [
        {id: 'test', title: 'Goals content', widgets: [{type: 'stat', label: 'Sample', value: '1'}]}
      ]}});
    }
    if (p.endsWith('/board')) {
      return json(route, {items: [], slots: {}, places: [], pages: [
        {kind: 'board', slug: 'goals-preview', pull: true, board_version: '1', title: 'Goals'}
      ]});
    }
    if (p.endsWith('/workspace')) return json(route, {available: true, entries: []});
    if (p.endsWith('/messages')) return json(route, {messages: []});
    return json(route, {});
  });
  await page.goto('http://console.test/');
  return {page, posts, asked};
}

test('The panel lists board pages and not Goals, which stays open to everyone', {timeout: 60000}, async (t) => {
  const browser = await launchBrowser(t);
  const {page, posts, asked} = await open(browser, {width: 1440, height: 1000});
  await page.getByText('Goals content').waitFor();
  await page.locator('#nav-settings-toggle').click();
  const entry = page.locator('.nav-devpreview-btn');
  await entry.waitFor();
  assert.match(await entry.innerText(), /🧪 開発プレビュー/);
  assert.match(await entry.innerText(), /開発中/);
  await page.screenshot({path: shot('devpreview-menu.png')});

  await entry.click();
  const panel = page.locator('#devpreview-panel');
  const toggle = panel.locator('#dp-boards');
  await toggle.waitFor();
  assert.match(await panel.innerText(), /開発中の機能です。仕様と見た目は予告なく変わります。開発に興味がある人向け/);
  assert.equal(await panel.locator('.dp-row').count(), 1);
  assert.equal(await panel.locator('#dp-goal-tree').count(), 0);
  assert.doesNotMatch(await panel.innerText(), /目標の木/);
  assert.equal(asked.some((p) => p.endsWith('/preview/goal-tree')), false);
  assert.equal(await toggle.getAttribute('aria-checked'), 'false');
  await page.screenshot({path: shot('devpreview-panel-off.png')});

  const board = page.waitForRequest((r) => r.url().includes('/console/api/board'));
  await toggle.click();
  await board; // the menu asks for its pages again at once
  await page.waitForFunction(() => document.querySelector('#dp-boards')?.getAttribute('aria-checked') === 'true');
  await page.screenshot({path: shot('devpreview-panel-on.png')});
  await toggle.click();
  await page.waitForFunction(() => document.querySelector('#dp-boards')?.getAttribute('aria-checked') === 'false');
  assert.deepEqual(posts, [{enabled: true}, {enabled: false}]);
  await panel.locator('.btn', {hasText: '閉じる'}).click();
  await page.getByText('Goals content').waitFor(); // Goals does not depend on a preview
});

test('The folded Settings entry shows that a preview is on', {timeout: 60000}, async (t) => {
  const browser = await launchBrowser(t);
  const {page} = await open(browser, {width: 1440, height: 1000});
  const settings = page.locator('#nav-settings-toggle');
  const mark = settings.getByRole('img', {name: '🧪 開発プレビュー: オン'});
  await page.locator('.nav-devpreview-btn').waitFor({state: 'attached'});
  assert.equal(await settings.getAttribute('aria-expanded'), 'false');
  assert.equal(await mark.count(), 0);
  await page.evaluate(() => window.ConsoleDevPreview.show());
  await page.locator('#dp-boards').click();
  await mark.waitFor();
  await page.locator('#dp-boards').click();
  await mark.waitFor({state: 'detached'});
});

test('Without a settings store the switch says so and cannot be flipped', {timeout: 60000}, async (t) => {
  const browser = await launchBrowser(t);
  const {page, posts} = await open(browser, {width: 390, height: 844}, {store: false});
  await page.getByText('Goals content').waitFor();
  await page.evaluate(() => window.ConsoleDevPreview.show());
  const panel = page.locator('#devpreview-panel');
  await panel.locator('.dp-note').waitFor();
  assert.match(await panel.locator('.dp-note').innerText(), /設定の保存先がない/);
  assert.equal(await panel.locator('#dp-boards').isDisabled(), true);
  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  assert.ok(width <= 390, `no sideways scroll (${width})`);
  await page.screenshot({path: shot('devpreview-phone-nostore.png')});
  assert.equal(posts.length, 0);
});

test('A server that knows no preview shows no menu entry', {timeout: 60000}, async (t) => {
  const browser = await launchBrowser(t);
  const {page} = await open(browser, {width: 1280, height: 900}, {boards: false});
  await page.getByText('Goals content').waitFor();
  await page.evaluate(() => window.ConsoleDevPreview.load());
  assert.equal(await page.locator('.nav-devpreview-btn').count(), 0);
});

test('Fluent toggles in place and restores the original control styles', async t => {
  const browser = await launchBrowser(t);
  const {page, posts} = await open(browser, {width: 1440, height: 1000}, {fluent: true});
  await page.locator('#nav-settings-toggle').click();
  await page.locator('.nav-devpreview-btn').click();
  const toggle = page.locator('#dp-fluent');
  await toggle.waitFor();
  const close = page.locator('#devpreview-panel .btn').first();
  const radius = await close.evaluate(el => getComputedStyle(el).borderRadius);
  await toggle.click();
  await page.waitForSelector('html.preview-fluent');
  assert.equal(await close.evaluate(el => getComputedStyle(el).borderRadius), '4px');
  assert.equal(await page.locator('#capture-input').evaluate(el => getComputedStyle(el).borderRadius), '4px');
  assert.equal(await toggle.evaluate(el => getComputedStyle(el).borderRadius), '10000px');
  await toggle.click();
  await page.waitForSelector('html:not(.preview-fluent)');
  assert.equal(await close.evaluate(el => getComputedStyle(el).borderRadius), radius);
  assert.deepEqual(posts, [{enabled: true}, {enabled: false}]);
});

test('Fluent keeps the main action filled, link buttons plain and the phone menu backdrop', async t => {
  const browser = await launchBrowser(t);
  const {page} = await open(browser, {width: 390, height: 844}, {fluent: 'on'});
  await page.waitForSelector('html.preview-fluent');
  const style = (selector, name) => page.locator(selector).first().evaluate((el, n) => getComputedStyle(el)[n], name);
  assert.equal(await style('#capture-send', 'backgroundColor'), 'rgb(14, 81, 142)');
  assert.equal(await page.evaluate(() => {
    const link = document.body.appendChild(Object.assign(document.createElement('button'), {className: 'btn link'}));
    return getComputedStyle(link).borderTopWidth;
  }), '0px');
  await page.evaluate(() => document.getElementById('nav').classList.add('open'));
  assert.match(await style('#nav', 'boxShadow'), /rgba\(0, 0, 0, 0\.5\)/);
});
