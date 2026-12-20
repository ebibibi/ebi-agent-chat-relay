// A family's "needed from you" shows its open decision requests as the secretary's cards
// (ADR-0024): a child's question appears once, in the same card, answered from the panel.
// Run: NODE_PATH=<dir with playwright> node tests/console_situation_cards.browser.cjs
const { chromium } = require('playwright');
const {openDecisionPanel} = require('./console_situation_fixtures.cjs');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({headless: true, args: ['--no-sandbox']});
  const {page, asks, errors, sent} = await openDecisionPanel(browser);
  assert.equal(await asks.locator('.sec-card').count(), 1, 'one card for the child question');
  assert.match(await asks.locator('.sec-card').innerText(), /移行前に旧データを書き出すか/);
  // The child with a request is not listed again; the one without is marked as unexplained.
  assert.equal(await asks.locator('.sit-ask', {hasText: 'データ移行'}).count(), 0);
  assert.match(await asks.locator('.sit-ask', {hasText: '古い質問のスレッド'}).innerText(), /説明なし/);
  assert.match(await asks.locator('.sit-ask', {hasText: '古い書き方の質問'}).innerText(), /説明なし/);

  // Answered from the panel, it goes to the child that asked, closing that request.
  await asks.getByRole('button', {name: 'A 消す'}).click();
  await page.locator('#d-side .sec-card.sent').waitFor();
  assert.deepEqual(sent.at(-1), {id: 'c', body: {text: '「移行前に旧データを書き出すか」への回答: A 消す — 追加作業なし', request_id: 21,
    choice: {options: [0], value: '', comment: ''}}});
  assert.deepEqual(errors, []);
  await browser.close();
  console.log('Situation panel cards: one card per request, unexplained apart, answered in place: passed');
})().catch((e) => { console.error(e); process.exit(1); });
