// A goal session (#2517): only the conversation is on screen, after a reload too, and other
// threads stay silent until the person goes back to the full console.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

const thread = (id, title, extra = {}) => ({id, thread_id: id.slice(1), title, status: 'waiting', bucket: 'me',
  priority: 1, tags: [], last_activity_at: '2026-12-26T01:00:00Z', ...extra});

for (const width of [1280, 390]) test(`quiet screen for a goal session ${width}`, async (t) => {
  const items = [thread('t1', 'Time with my goals', {tags: ['goal-session', 'goal:none']}), thread('t2', 'Fix the footer')];
  const browser = await launchBrowser(t);
  const page = await browser.newPage({viewport: {width, height: 800}, isMobile: width < 900, hasTouch: width < 900});
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  t.after(() => assert.deepEqual(errors, []));
  await routeConsole(page, async (route, {pathname}) => {
    if (pathname.endsWith('/t1/done')) Object.assign(items[0], {bucket: 'done', status: 'done'});
    const data = pathname.endsWith('/board') ? {items, slots: {}, places: []}
      : pathname.endsWith('/messages') ? {messages: [{id: '1', kind: 'agent', content: 'Which goal is on your mind?'}]} : {};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  const mode = () => page.evaluate(() => window.ConsoleZen.active());
  await page.goto('http://console.test/?lang=en#goals/t1');
  await page.waitForFunction(() => document.body.classList.contains('zen-goals'));
  await page.getByText('Which goal is on your mind?').waitFor();
  for (const hidden of ['.nav', '.list-pane', '#d-head', '#usage']) {
    assert.equal(await page.locator(hidden).isVisible(), false, hidden);
  }
  assert.ok(await page.locator('#reply').isVisible());
  assert.equal(await page.title(), 'Ebi AI Console');
  if (process.env.GOAL_SESSION_SHOTS) await page.screenshot({path: `${process.env.GOAL_SESSION_SHOTS}/session-${width}.png`});

  // Another thread asking for a reply does not interrupt.
  items.push(thread('t3', 'Loud news'));
  await page.evaluate(() => refresh());
  assert.equal(await page.locator('.toast', {hasText: 'Loud news'}).count(), 0);

  // Back to the full console: it stays there while this thread is open, and 🎯 returns.
  await page.locator('.zen-exit').click();
  await page.evaluate(() => refresh());
  assert.equal(await mode(), null);
  assert.ok(await page.locator('#d-head').isVisible());
  await page.locator('body').press('z');
  assert.equal(await mode(), 'goals');

  // Another thread is an ordinary one; coming back is quiet again.
  await page.evaluate(() => openItem('t2'));
  assert.equal(await mode(), null);
  await page.evaluate(() => openItem('t1'));
  assert.equal(await mode(), 'goals');

  // Ending it asks nothing more and goes back to Goals; the record is an ordinary thread.
  await page.locator('.zen-done').click();
  await page.waitForFunction(() => !state.open);
  assert.equal(await mode(), null);
  await page.evaluate(() => openItem('t1'));
  assert.equal(await mode(), null);
});
