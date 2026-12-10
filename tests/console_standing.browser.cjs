// Standing conversations (the AI Lounge) are a fixed strip on top, never a work row (#1896).
// Run: node --test tests/console_standing.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../claude_discord/console/static');

async function open(t, view) {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const page = await browser.newPage({viewport: {width: 1280, height: 900}, locale: 'ja-JP'});
  await page.addInitScript((v) => localStorage.setItem('view', v), view);
  await page.route('http://console.test/**', async route => {
    const p = new URL(route.request().url()).pathname;
    if (p === '/' || p.startsWith('/static/')) {
      const file = p === '/' ? 'index.html' : path.basename(p);
      return route.fulfill({body: fs.readFileSync(path.join(root, file)), contentType:
        file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html'});
    }
    let data = {};
    if (p.endsWith('/board')) data = board();
    else if (p.endsWith('/workspace')) data = {available: false, entries: []};
    else if (p.endsWith('/messages')) data = {messages: []};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto(`http://console.test/#${view}`);
  await page.locator('#list .row').first().waitFor();
  return page;
}

const item = (id, over = {}) => ({id, thread_id: id, title: `Item ${id}`, status: 'idle', bucket: 'idle',
  priority: 2, last_activity_at: '2026-12-10T10:00:00Z', ...over});
const board = () => ({slots: {}, places: [], items: [
  item('lounge', {title: '💬 AI Lounge', status: 'standing', bucket: 'standing', standing: 'lounge',
    last_activity_at: '2026-12-10T12:00:00Z'}),
  item('quiet', {title: 'Quiet thread'}),
  item('ask', {title: 'Asked you', status: 'waiting', bucket: 'me'}),
]});

const rows = (page) => page.$$eval('#list > *', els => els.map(e =>
  e.classList.contains('row') ? e.dataset.itemId : e.classList.contains('standing-group') ? '#standing' : null)
  .filter(Boolean));

for (const view of ['idle', 'me', 'recent']) {
  test(`the lounge sits once, on top, in the ${view} view`, {timeout: 30000}, async t => {
    const page = await open(t, view);
    const shown = await rows(page);
    assert.deepEqual(shown.slice(0, 2), ['#standing', 'lounge']);
    assert.equal(shown.filter(id => id === 'lounge').length, 1);
  });
}

test('in the idle view the lounge is only in the strip, the stopped threads follow it', {timeout: 30000}, async t => {
  const page = await open(t, 'idle');
  assert.deepEqual((await rows(page)).filter(id => id !== '#standing'), ['lounge', 'quiet']);
});
