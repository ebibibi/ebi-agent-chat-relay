const {test} = require('node:test');
const assert = require('node:assert/strict');
const {fixture, setup} = require('./console_board.cjs');

async function board(t) {
  const app = await setup(t, [fixture('a', {project:'Zulu', tags:['goal:g1','goal:g2','goal:g1']}),
    fixture('b', {status:'waiting', project:'Alpha', workspace_path:'Other', tags:['goal:g2']}),
    fixture('c', {parent_id:'a', workspace_path:'Alpha', tags:['topic', 'goal:none']}), fixture('d', {status:'running'})]);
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

const groupBy = (page, name) => page.locator('.kanban-toggle').getByRole('button', {name, exact:true}).click();
const summary = page => page.locator('.kanban-column').evaluateAll(cols => cols.map(col => [
  col.querySelector('.kanban-cards').ariaLabel, Number(col.querySelector('h3 span').textContent),
  [...col.querySelectorAll('.row')].map(row => row.dataset.itemId),
]));

test('Project columns sort by name, keep status icons and filter before grouping', async t => {
  const {page} = await board(t);
  await groupBy(page, 'Project');
  assert.deepEqual(await summary(page), [['Alpha',2,['b','c']], ['Zulu',1,['a']], ['No project',1,['d']]]);
  assert.equal(await page.locator('.kanban-column .st').count(), 4);
  await page.locator('.status-bar button').nth(3).click();
  assert.deepEqual(await summary(page), [['Alpha',1,['c']], ['Zulu',1,['a']]]);
  await groupBy(page, 'List');
  assert.equal(await page.locator('.kanban-toggle button').count(), 2);
  await groupBy(page, 'Kanban');
  await groupBy(page, 'Status');
  assert.deepEqual(await page.locator('.kanban-column').evaluateAll(cs => cs.map(c=>c.dataset.status)), ['idle']);
});

test('Goal names survive reload, each goal counts a shared card once, and untagged work comes last', async t => {
  const {page} = await board(t);
  let reads = 0;
  await page.route('**/api/goals', route => {
    reads++;
    return route.fulfill({json:{goals:[{id:'g1', title:'Launch'}, {id:'g2', title:'Adoption'}]}});
  });
  await groupBy(page, 'Goal');
  const expected = [['Adoption',2,['a','b']], ['Launch',1,['a']], ['No goal',2,['c','d']]];
  await page.locator('.kanban-column h3', {hasText:'Launch'}).waitFor();
  assert.deepEqual(await summary(page), expected);
  await page.evaluate(() => setView('idle'));
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('ArrowDown');
  assert.equal(await page.evaluate(() => state.selected), 'c');
  assert.equal(reads, 1);
  await page.reload();
  await page.locator('.kanban-column h3', {hasText:'Launch'}).waitFor();
  assert.deepEqual(await summary(page), expected);
  await page.locator('.status-bar button').nth(1).click();
  assert.deepEqual(await summary(page), [['Adoption',1,['b']]]);
});

test('A missing goal title never exposes a machine ID or drops the card', async t => {
  const {page} = await board(t);
  await page.route('**/api/goals', route => route.fulfill({json:{goals:[{id:'g2', title:'Adoption'}]}}));
  await groupBy(page, 'Goal');
  await page.locator('.kanban-column h3', {hasText:'Adoption'}).waitFor();
  assert.deepEqual(await summary(page), [['Adoption',2,['a','b']], ['Unknown goal',1,['a']], ['No goal',2,['c','d']]]);
});

test('Untagged cards follow the Goals screen placement, and goal:none stays without a goal', async t => {
  const {page} = await board(t);
  await page.route('**/api/goals', route => route.fulfill({json:{goals:[
    {id:'g1', title:'Launch', items:['d', 'c']}, {id:'g2', title:'Adoption', items:[]}]}}));
  await groupBy(page, 'Goal');
  await page.locator('.kanban-column h3', {hasText:'Launch'}).waitFor();
  assert.deepEqual(await summary(page), [['Adoption',2,['a','b']], ['Launch',2,['a','d']], ['No goal',1,['c']]]);
});

test('Standing conversations stay above the columns and out of their counts', async t => {
  const app = await board(t);
  const {page} = app;
  await page.evaluate(() => {
    state.items.push({id:'lounge', title:'AI Lounge', thread_id:'lounge', status:'standing', bucket:'standing', priority:2});
    renderList();
  });
  const layout = () => page.evaluate(() => [...document.querySelectorAll('#list > *')]
    .map(el => el.matches('.standing-group') ? '#standing' : el.matches('.kanban-track') ? '#columns' : el.dataset.itemId)
    .filter(Boolean));
  assert.deepEqual(await layout(), ['#standing', 'lounge', '#columns']);
  assert.equal(await page.locator('.kanban-column .row').count(), 4);
  await page.locator('.status-bar button').nth(1).click();
  assert.deepEqual(await layout(), ['#standing', 'lounge', '#columns']);
  await page.evaluate(() => setView('done'));
  assert.deepEqual(await layout(), ['#columns']);
});

test('A status the filter does not know yet gets the last column instead of losing its card', async t => {
  const {page} = await board(t);
  await page.evaluate(() => {
    state.items.push({id:'new', title:'New state', thread_id:'new', status:'brand_new', bucket:'idle', priority:2});
    renderList();
  });
  assert.deepEqual(await page.locator('.kanban-column').evaluateAll(cols => cols.map(c => c.dataset.status)),
    ['waiting','running','idle','brand_new']);
  assert.deepEqual((await summary(page)).at(-1), ['brand_new', 1, ['new']]);
});

test('Desktop can scroll across a tall board from the list edge without moving the controls', async t => {
  const {page} = await board(t);
  await page.setViewportSize({width:1100,height:720});
  await page.evaluate(() => {
    for (let i = 0; i < 40; i++) {
      state.items.push({...state.items[0], id:'long-' + i, thread_id:'long-' + i, status:'idle'});
    }
    state.items.push({id:'lounge', title:'AI Lounge', thread_id:'lounge', status:'standing', bucket:'standing', priority:2});
    renderList();
  });
  const list = page.locator('#list');
  const controls = page.locator('.kanban-toggle, .status-bar, .standing-group, [data-item-id="lounge"]');
  const positions = () => controls.evaluateAll(nodes => nodes.map(node => node.getBoundingClientRect().left));
  const before = await positions();
  assert.equal(before.length, 4);
  const last = page.locator('.kanban-column').last();
  const start = await last.boundingBox();
  assert.ok(start.height > 2 * (await list.boundingBox()).height);
  // The native scrollbar belongs to the visible pane, not the bottom of the tallest column.
  const distance = await list.evaluate(el => el.scrollWidth - el.clientWidth);
  assert.ok(distance > 0);
  await list.evaluate(el => el.scrollLeft = el.scrollWidth);
  assert.deepEqual(await positions(), before);
  assert.equal(Math.round(start.x - (await last.boundingBox()).x), distance);
  await list.evaluate(el => el.scrollTop = 400);
  await page.evaluate(() => renderList());
  assert.deepEqual(await list.evaluate(el => [el.scrollLeft, el.scrollTop]), [distance, 400]);
  await list.evaluate(el => el.scrollLeft = 0);
  assert.equal((await last.boundingBox()).x, start.x);
  assert.equal(await list.evaluate(el => el.scrollTop), 400);
  await page.locator('.status-bar button').nth(1).click();
  assert.equal(await list.evaluate(el => el.scrollWidth), await list.evaluate(el => el.clientWidth));
});

test('A long due date sits under the card text instead of squeezing the title', async t => {
  const {page, row} = await board(t);
  await page.setViewportSize({width:1100,height:720});
  await page.evaluate(() => {
    Object.assign(state.items.find(item => item.id === 'b'), {
      title: 'A long title that should use the full width of the card', due_at: new Date(Date.now() + 6 * 3600e3).toISOString()});
    renderList();
  });
  const card = row('b');
  const [main, side] = [await card.locator('.main').boundingBox(), await card.locator('.side').boundingBox()];
  assert.ok(side.y >= main.y + main.height - 1, 'side column is below the text');
  assert.ok(main.width > (await card.boundingBox()).width * 0.7, 'title keeps most of the card width');
});

test('Cards finish or snooze in one click, but a running card offers neither', async t => {
  const {page, row, requests} = await board(t);
  const patches = [];
  await page.route('**/items/b', route => {
    if (route.request().method() === 'PATCH') patches.push(route.request().postDataJSON());
    return route.fulfill({json:{}});
  });
  await page.evaluate(() => { state.byId.get('d').running = true; renderList(); });
  assert.equal(await row('d').locator('.card-finish, .card-snooze').count(), 0);
  await row('b').locator('.card-snooze').click();
  await page.waitForFunction(() => document.querySelector('.toast'));
  assert.ok(new Date(patches[0].snoozed_until) > new Date());
  await row('b').locator('.card-finish').click();
  // A Workspace-bound card asks first, like the detail header's Done.
  await page.locator('.handoff-dialog button', {hasText:'Confirm and finish'}).click();
  await page.waitForFunction(() => state.byId.get('b')?.bucket === 'done');
  assert.deepEqual(requests, ['b']);
  assert.equal(await page.evaluate(() => state.open), null, 'a button does not open the card');
  await page.evaluate(() => ConsoleKanban.controls()[0].node.querySelector('button').click());
  assert.equal(await row('a').locator('.card-finish').count(), 0, 'the list keeps its rows as they were');
});

test('Section columns follow the sidebar lists, and a column selects all its cards', async t => {
  const {page, selected} = await board(t);
  await page.evaluate(() => {
    for (const [id, bucket] of [['a', 'todo'], ['b', 'candidate'], ['c', 'todo'], ['d', 'ai']]) state.byId.get(id).bucket = bucket;
    renderList();
  });
  await page.locator('.kanban-group button', {hasText:'Section'}).click();
  const columns = page.locator('.kanban-column');
  assert.deepEqual(await columns.evaluateAll(cols => cols.map(c => c.getAttribute('aria-label') || c.querySelector('ul').ariaLabel)),
    ['Done?', 'Running / waiting', 'To do'], 'every work list, though the Idle list is open');
  const todo = columns.nth(2);
  await todo.locator('.kanban-select').click();
  assert.deepEqual((await selected()).sort(), ['a', 'c']);
  assert.equal(await todo.locator('.kanban-select').innerText(), 'Clear');
  await todo.locator('.kanban-select').click();
  assert.deepEqual(await selected(), []);
});

test('Done on a card names its family, waits for a running child and is not offered on a feed', async t => {
  const {page, row, requests} = await board(t);
  await page.evaluate(() => {
    state.items.push({id:'lounge', title:'AI Lounge', thread_id:'lounge', status:'standing', bucket:'standing', priority:2});
    state.byId.get('c').running = true; renderList();
  });
  assert.equal(await row('lounge').locator('.card-actions').count(), 0);
  assert.equal(await row('a').locator('.card-finish').count(), 0, 'the child is still running');
  assert.equal(await row('a').locator('.card-snooze').count(), 1);
  await page.evaluate(() => { state.byId.get('c').running = false; renderList(); });
  assert.equal(await row('a').locator('.card-finish').innerText(), '✅ Complete family (2)');
  assert.deepEqual(requests, []);
});

test('Section columns keep the cards of a view that is not a work list', async t => {
  const {page} = await board(t);
  // Opening Done fetches the finished items once, which would undo the buckets set below.
  await page.evaluate(() => setView('done'));
  await page.waitForFunction(() => state.boardAllDone);
  await page.evaluate(() => {
    for (const [id, bucket] of [['a', 'todo'], ['b', 'done'], ['c', 'snoozed']]) state.byId.get(id).bucket = bucket;
    renderList();
  });
  await page.locator('.kanban-group button', {hasText:'Section'}).click();
  const cards = view => page.evaluate(name => { setView(name); return [...document.querySelectorAll('.kanban-column')]
    .map(c => [c.querySelector('ul').getAttribute('aria-label'), ...[...c.querySelectorAll('.row')].map(r => r.dataset.itemId)]); }, view);
  assert.deepEqual(await cards('done'), [['Done', 'b']]);
  assert.deepEqual(await cards('snoozed'), [['Snoozed', 'c']]);
  assert.deepEqual(await cards('todo'), [['To do', 'a'], ['Idle', 'd']]);
});
