// A phone with the keyboard up: answering a card in the conversation must leave its field in
// sight. The thread's head, family list, notes and composer used to fill the whole visible
// height, so the conversation (and the card's field inside it) shrank to nothing.
// Run: NODE_PATH=<dir with playwright> node --test tests/console_card_field_keyboard.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {launchBrowser} = require('./console_browser.cjs');
const {openDecisionPanel} = require('./console_situation_fixtures.cjs');

// Nothing else (the composer, a sticky bar) is painted over the middle of the field.
const inSight = (field) => field.evaluate((n) => {
  const r = n.getBoundingClientRect();
  const hit = document.elementFromPoint(r.left + r.width / 2, r.top + Math.min(r.height / 2, 20));
  return r.height > 0 && r.top >= -1 && r.top + 20 <= innerHeight && (hit === n || n.contains(hit));
});

test('a card field in the conversation stays visible with the keyboard up', async (t) => {
  const browser = await launchBrowser(t);
  const {page, errors, sent, card: childCard, secretary} = await openDecisionPanel(browser);
  // As in the report: the parent's own card, under its family list and above its composer.
  secretary.decide.push({...childCard, request_id: 31, id: 'p', thread_id: 'p', item_title: 'サイト公開をまとめる', parent_id: null});
  // A touch screen: mobile.js counts a focused field under a coarse pointer as the keyboard.
  const cdp = await page.context().newCDPSession(page);
  await cdp.send('Emulation.setTouchEmulationEnabled', {enabled: true, maxTouchPoints: 5});
  // On a phone the thread's own card is drawn in its conversation.
  await page.setViewportSize({width: 390, height: 844});
  await page.evaluate(() => openItem('p'));
  const card = page.locator('#chat-cards .sec-card');
  await card.waitFor();
  await card.getByRole('button', {name: '✏️ 別の答え'}).click();
  const field = page.locator('#chat-cards .sec-reply');
  await field.focus();
  // A keyboard leaves about half the screen (iPhone: 844 → ~420 CSS px).
  await page.setViewportSize({width: 390, height: 420});
  await page.evaluate(() => window.visualViewport.dispatchEvent(new Event('resize')));
  await page.waitForFunction(() => document.documentElement.classList.contains('keyboard-open'));
  await page.waitForTimeout(100);
  assert.ok(await page.locator('#msgs').evaluate((n) => n.getBoundingClientRect().height >= 300),
    'the conversation keeps most of what the keyboard leaves');
  assert.ok(await inSight(field), 'the card field is in sight, not under the composer');
  // Back to the chat box: the usual layout returns.
  await field.evaluate((n) => n.blur());
  await page.locator('#reply').focus();
  assert.equal(await page.locator('form.reply').isVisible(), true, 'composer back when it is the one typed in');
  // The card's own send still lands: pressing it must not move it away from under the finger.
  await field.fill('別の答えです');
  await page.waitForTimeout(100);
  const send = card.locator('.sec-form button[type=submit]');
  const box = await send.boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await page.locator('#chat-cards .sec-card.sent').waitFor({timeout: 3000});
  assert.equal(sent.at(-1)?.body.request_id, 31, 'the answer reached the card it was written in');
  assert.match(sent.at(-1).body.text, /別の答えです/);
  assert.deepEqual(errors, []);
});

// mobile.js keeps the focus in the field while the card's own button is pressed, as Safari does.
test('on a phone, a card button opens its field while the note has the focus', async (t) => {
  const browser = await launchBrowser(t);
  const {page, errors, card: childCard, secretary} = await openDecisionPanel(browser);
  secretary.decide.push({...childCard, request_id: 31, id: 'p', thread_id: 'p', parent_id: null});
  await page.setViewportSize({width: 390, height: 844});
  await page.evaluate(() => openItem('p'));
  const card = page.locator('#chat-cards .sec-card');
  const note = card.locator('.sec-comment').first();
  await note.fill('補足です');
  await note.focus();
  await card.getByRole('button', {name: '✏️ 別の答え'}).first().click();
  await card.locator('.sec-reply').first().waitFor({timeout: 3000});
  assert.equal(await note.inputValue(), '補足です', 'the note survives the redraw');
  assert.deepEqual(errors, []);
});
