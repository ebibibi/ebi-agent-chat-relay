// The Console's panes are column flex boxes. A row in one that scrolls (even only sideways) has no
// minimum height, so a long list or board beside it can squeeze it away: that hid ☰ on the goals
// screen (#2735). Every view is opened here with far more content than fits, on a small phone.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

// The parts meant to give up height, because the reader scrolls inside them.
const SCROLLS = '#list, #page-board, #capture, .d-body, .msgs, .family, .live-slot, .mobile-tools';
const BUCKETS = ['me', 'ai', 'todo', 'idle', 'candidate', 'snoozed', 'done'];
const items = Array.from({length: 140}, (_, i) => ({id: `t${i}`, thread_id: String(100 + i), title: `作業 ${i} の題名`,
  status: i % 2 ? 'waiting' : 'running', bucket: BUCKETS[i % BUCKETS.length], priority: 2, tags: ['tag'],
  updated_at: new Date().toISOString()}));
const widgets = Array.from({length: 80}, (_, i) => ({type: 'text', id: `w${i}`, text: `line ${i}`}));
const goals = {slug: 'goals-preview', title: 'Goals', kind: 'board', pull: true, open_count: 0, board_version: '1',
  targets: {}, placements: {}};
const messages = Array.from({length: 60}, (_, i) => ({id: i + 1, role: i % 2 ? 'assistant' : 'user', content: `message ${i}`,
  created_at: new Date().toISOString()}));

async function open(t, compact) {
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport: {width: 360, height: 640}, isMobile: true, hasTouch: true, locale: 'ja-JP'});
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  t.after(() => assert.deepEqual(errors, []));
  await routeConsole(page, (route, {pathname: p}) => {
    const json = p.endsWith('/pages/goals-preview/board')
      ? {board: {schema: 1, sections: [{id: 's', title: 'Long board', widgets}]}, updated_at: new Date().toISOString(), sig: 'g'}
      : p.endsWith('/console/api/board') ? {items, done_scope: 'all', sig: 's', slots: {}, places: [], pages: [goals], pages_sig: 'p'}
      : p.endsWith('/preview/compact-phone') ? {enabled: compact, forced: false, chosen: compact, store: true}
      : p.endsWith('/workspace') ? {available: true, entries: []}
      : p.endsWith('/messages') ? {messages} : {};
    return route.fulfill({json});
  });
  await page.addInitScript(() => localStorage.setItem('notify', '0'));
  await page.goto('http://console.test/?lang=ja');
  await page.getByText('Long board').waitFor();
  if (compact) await page.waitForFunction(() => document.documentElement.classList.contains('phone-compact'));
  return page;
}

const squeezed = (page, pane) => page.locator(pane).evaluate((root, scrolls) => [...root.children]
  .filter((el) => !el.matches(scrolls) && el.getClientRects().length && getComputedStyle(el).position !== 'absolute')
  .filter((el) => el.scrollHeight > el.clientHeight + 1)
  .map((el) => `${el.id || el.className}: ${el.clientHeight}px of ${el.scrollHeight}px`), SCROLLS);
// A tap in the middle of the control must land on it, not on something drawn over it.
const reachable = (page, selector) => page.locator(selector).evaluate((el) => {
  const box = el.getBoundingClientRect();
  return box.height >= 40 && el.contains(document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2));
});

for (const compact of [false, true]) {
  test(`phone${compact ? ', compact header' : ''}: no view squeezes a row or hides the menu`, {timeout: 60000}, async (t) => {
    const page = await open(t, compact);
    const views = await page.evaluate(() => [...VIEWS.filter((v) => v.key && (!v.when || v.when())).map((v) => v.key),
      window.ConsoleSecretary.VIEW]);
    assert.ok(views.includes('goals') && views.length > 8, `every view is visited: ${views}`);
    for (const view of views) {
      await page.evaluate((v) => setView(v), view);
      await page.waitForFunction((v) => state.view === v, view);
      assert.deepEqual(await squeezed(page, '.list-pane'), [], `view ${view}`);
      assert.ok(await reachable(page, '#nav-toggle'), `☰ can be tapped in ${view}`);
    }
  });
}

test('phone: a long conversation squeezes neither its header nor the reply box', {timeout: 60000}, async (t) => {
  const page = await open(t, false);
  await page.evaluate(() => { setView('me'); return openItem('t0'); });
  await page.locator('#reply').waitFor();
  assert.deepEqual(await squeezed(page, '#detail'), []);
  assert.ok(await reachable(page, '.detail [aria-label=close]'), 'the way back can be tapped');
});
