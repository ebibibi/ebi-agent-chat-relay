// On the goals screen the writing tools (Ebi Workspace, goal, actions) unfold when the box gets
// focus. Unfolding moves the box, so a mouse click's release lands elsewhere and the click event
// goes to a common ancestor outside #capture: that folded the tools right back up.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_goal_capture_click.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

const goals = {slug: 'goals-preview', title: 'Goals', kind: 'board', pull: true, open_count: 0, board_version: '1',
  targets: {}, placements: {}};
const request = {id: 'goal-request', label: 'AIに依頼', token: 'r1', submit: 'AIに依頼',
  form: [{id: 'text', label: 'AIに仕事を依頼', type: 'multiline', required: true},
    {id: 'target', label: '目標（任意）', type: 'choice', options: ['目標A'], goal_ids: ['g1']}]};
const board = {schema: 1, actions: [request], sections: [
  {id: 'request', title: '', widgets: [{type: 'form', action: 'goal-request'}]},
  {id: 's', title: 'Goal list', widgets: [{type: 'text', id: 'w', text: 'line'}]}]};

for (const width of [1440, 390]) {
  test(`${width}px: a mouse click on the goals capture box keeps the Workspace picker open`, {timeout: 60000}, async (t) => {
    const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM);
    const page = await browser.newPage({viewport: {width, height: 844}, locale: 'ja-JP'});
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    t.after(() => assert.deepEqual(errors, []));
    await routeConsole(page, (route, {pathname: p}) => route.fulfill({json:
      p.endsWith('/pages/goals-preview/board') ? {board, updated_at: new Date().toISOString(), sig: 'g'}
      : p.endsWith('/console/api/board') ? {items: [], done_scope: 'all', sig: 's', slots: {}, places: [], pages: [goals], pages_sig: 'p'}
      : p.endsWith('/workspace') ? {available: true, entries: [{path: '02_Contexts/A', kind: 'context', tasks: []}]}
      : {}}));
    await page.addInitScript(() => localStorage.setItem('notify', '0'));
    await page.goto('http://console.test/?lang=ja#goals');
    await page.waitForFunction(() => document.querySelector('.list-pane.goal-capture'));
    const picker = page.locator('#workspace-capture');
    assert.equal(await picker.isVisible(), false, 'folded while reading goals');
    const box = await page.locator('#capture-input').boundingBox();
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    await page.waitForTimeout(200);
    assert.equal(await page.evaluate(() => document.activeElement?.id), 'capture-input');
    assert.equal(await picker.isVisible(), true, 'the Workspace picker stays open after the click');
    // A click elsewhere on the board still folds the tools away.
    await page.getByText('Goal list').click();
    assert.equal(await picker.isVisible(), false, 'folds again after clicking the board');
  });
}
