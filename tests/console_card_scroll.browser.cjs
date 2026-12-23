// Run with Playwright installed: node --test tests/console_card_scroll.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');

const date = '2026-10-14T10:00:00Z';
const item = {id: 't42', title: 'Draft', thread_id: '42', status: 'idle', bucket: 'idle',
  priority: 2, last_activity_at: date};
// Opening the side panel wraps this history onto more lines on a wide screen.
const messages = Array.from({length: 40}, (_, i) => ({id: String(i), kind: 'agent', is_bot: true,
  content: `Progress ${i}. ` + 'Checking the draft for the weekly team meeting. '.repeat(3), created_at: date}));
const decision = {request_id: 1, id: item.id, thread_id: item.thread_id, item_title: item.title,
  kind: 'waiting', detail: {about: 'Monday'}, since: date, card: {title: 'Which draft?', context: 'For Monday.', deadline: 'Today',
    options: [{label: 'Short', effect: 'One page'}, {label: 'Long', effect: 'Two pages'}]}};

for (const width of [1440, 390]) {
  test(`chat decision card at width ${width}`, async t => {
    const browser = await launchBrowser(t, process.env.CONSOLE_TEST_CHROMIUM);
    for (const pinned of [true, false]) {
      await t.test(pinned ? 'follow the end' : 'keep the reading position', async t => {
        const page = await browser.newPage({viewport: {width, height: 844}, locale: 'en-US'});
        t.after(() => page.close());
        const errors = [];
        page.on('pageerror', e => errors.push(e.message));
        const secretary = {decide: [], review: [], working: [], unexplained: [], done_today: []};
        await routeConsole(page, async (route, {pathname}) => {
          if (pathname.endsWith('/events')) return route.fulfill({status: 204});
          const json = pathname.endsWith('/board') ? {items: [item], slots: {}, places: [], secretary}
            : pathname.endsWith('/messages') ? {messages} : {};
          return route.fulfill({json});
        });
        await page.goto('http://console.test/');
        await page.waitForFunction(() => state.items.length === 1);
        await page.evaluate(() => { setView('idle'); return openItem('t42'); });
        await page.locator('#msgs .msg').last().waitFor();
        const read = () => page.evaluate(async () => {
          await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
          const box = $('msgs'), rect = box.getBoundingClientRect();
          const marker = box.querySelector('[data-mid="5"]');
          const card = box.querySelector('.sec-card')?.getBoundingClientRect();
          const buttons = box.querySelector('.sec-buttons')?.getBoundingClientRect();
          return {gap: box.scrollHeight - box.clientHeight - box.scrollTop, jump: !$('jump').hidden,
            anchor: marker.getBoundingClientRect().top,
            top: card?.top - rect.top, bottom: rect.bottom - card?.bottom,
            buttons: rect.bottom - buttons?.bottom, height: card?.height};
        });
        await page.evaluate(pinned => {
          const box = $('msgs');
          box.scrollTop = pinned ? box.scrollHeight : box.querySelector('[data-mid="5"]').getBoundingClientRect().top
            - box.getBoundingClientRect().top + box.scrollTop + 20;
        }, pinned);
        const before = await read();
        assert.equal(before.jump, !pinned);
        secretary.decide = [structuredClone(decision)];
        await page.evaluate(() => refresh());
        const arrival = await read();
        const extra = ['Appendix', 'Summary', 'Both', 'Neither'];
        secretary.decide[0].card.options.push(...extra.map(label => ({label, effect: 'Revise'})));
        await page.evaluate(() => refresh());
        const growth = await read();
        assert.ok(growth.height > arrival.height);
        for (const [phase, result] of Object.entries({arrival, growth})) {
          const info = phase + " " + JSON.stringify(result);
          assert.equal(result.jump, !pinned, info);
          if (pinned) {
            assert.ok(result.gap <= 1, info);
            assert.ok(result.top >= -1 && result.bottom >= -1 && result.buttons >= -1, info);
          } else assert.ok(Math.abs(result.anchor - before.anchor) <= 1, info);
        }
        assert.deepEqual(errors, []);
      });
    }
  });
}
