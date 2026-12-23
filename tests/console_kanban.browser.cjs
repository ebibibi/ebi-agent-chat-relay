const {test} = require('node:test');
const assert = require('node:assert/strict');
const {fixture, setup} = require('./console_board.cjs');

async function board(t) {
  const app = await setup(t, [fixture('a'), fixture('b', {status:'waiting'}),
    fixture('c', {parent_id:'a'}), fixture('d', {status:'running'})]);
  const {page} = app;
  let enabled = false;
  await page.route('**/preview/kanban', route => {
    if (route.request().method() === 'POST') enabled = route.request().postDataJSON().enabled;
    return route.fulfill({json:{enabled, forced:false, store:true}});
  });
  async function flip() {
    const previous = enabled;
    await page.evaluate(() => ConsoleDevPreview.show());
    await page.locator('#dp-kanban').click();
    await page.waitForFunction(on => document.querySelector('#dp-kanban').ariaChecked !== String(on), previous);
    await page.evaluate(() => ConsoleDevPreview.hide());
  }
  await page.evaluate(() => ConsoleDevPreview.load());
  assert.equal(await page.locator('.kanban-toggle').count(), 0);
  await flip();
  await page.locator('.kanban-toggle button', {hasText:'Kanban'}).click();
  return {...app, flip};
}

test('Kanban follows the chips, including folded children, and opens a conversation', async t => {
  const {page, row, flip} = await board(t);
  const columns = page.locator('.kanban-column');
  assert.deepEqual(await columns.evaluateAll(cols => cols.map(c => c.dataset.status)), ['waiting','running','idle']);
  const chips = page.locator('.status-bar button');
  for (let i = 0; i < 3; i++) {
    assert.equal(await columns.nth(i).locator('.row').count(), Number((await chips.nth(i+1).innerText()).split(' ').at(-1)));
  }
  await chips.nth(3).click();
  assert.equal(await columns.count(), 1);
  await row('c').click();
  assert.equal(await page.evaluate(() => state.open), 'c');
  await flip();
  assert.equal(await page.locator('.kanban-toggle, .kanban-column').count(), 0);
});

test('Phone keeps the selected column on refresh and bulk follows card order', async t => {
  const {page, row, selected} = await board(t);
  await row('b').locator('.bulk-check').check();
  await row('a').click({modifiers:['Shift']});
  assert.deepEqual(await selected(), ['b','d','a']);
  await page.setViewportSize({width:390,height:844});
  await page.locator('.kanban-track').evaluate(el => el.scrollLeft = el.scrollWidth);
  await page.evaluate(() => renderList());
  assert.ok(await page.locator('.kanban-track').evaluate(el => el.scrollLeft > 0));
  await page.evaluate(() => setView(ConsoleSecretary.VIEW));
  assert.equal(await page.locator('.kanban-toggle').count(), 0);
});

test('Tree pins count once, arrow keys follow columns, and List restores pin controls', async t => {
  const {page} = await board(t);
  await page.evaluate(() => {
    state.items[0].pinned_at = '2026-10-14';
    state.items[1].pinned_at = '2026-10-15';
    setView('tree');
  });
  assert.equal(await page.locator('.kanban-column .row').count(), 4);
  assert.equal(await page.locator('.row.sel').getAttribute('data-item-id'), 'b');
  await page.keyboard.press('ArrowDown');
  assert.equal(await page.locator('.row.sel').getAttribute('data-item-id'), 'd');
  await page.locator('.kanban-toggle button', {hasText:'List'}).click();
  assert.equal(await page.locator('.pin-up:enabled').count(), 1);
  await page.locator('.kanban-toggle button', {hasText:'Kanban'}).click();
  await page.reload();
  await page.locator('.kanban-column').first().waitFor();
  assert.equal(await page.locator('.kanban-column .row').count(), 4);
});

test('Swiping a single filtered column cannot finish a card', async t => {
  const {page, row, requests} = await board(t);
  await page.setViewportSize({width:390,height:844});
  await page.locator('.status-bar button').nth(1).click();
  const rect = await row('b').boundingBox();
  const y = rect.y + rect.height / 2;
  const cdp = await page.context().newCDPSession(page);
  const touch = (type, x) => cdp.send('Input.dispatchTouchEvent',
    {type, touchPoints:x === undefined ? [] : [{x,y}]});
  await touch('touchStart', 80);
  for (const x of [120,180,240,300]) await touch('touchMove', x);
  await touch('touchEnd');
  await page.waitForTimeout(350); // the list commits a swipe after its 200 ms animation
  assert.deepEqual(requests, []);
});
