// A card's own buttons still show what they open while the card's note field has the focus.
// Safari never moves the focus to a tapped button, so the note keeps it through the tap.
// Run: NODE_PATH=<dir with playwright> node tests/console_card_tap_with_note_focus.browser.cjs
const {runBrowser} = require('./console_browser.cjs');
const {openDecisionPanel} = require('./console_situation_fixtures.cjs');
const assert = require('node:assert/strict');
runBrowser(async browser => {
  const {page, asks, errors, card} = await openDecisionPanel(browser);
  const note = asks.locator('.sec-comment');
  // As Safari does: the click lands without taking the focus from the field.
  const tap = (name) => asks.getByRole('button', {name}).evaluate((b) => b.click());
  const focusNote = async (text) => { await note.fill(text); await note.focus(); };

  await focusNote('補足です');
  await tap('✏️ 別の答え');
  await asks.locator('.sec-reply').waitFor({timeout: 2000});
  assert.equal(await asks.getByRole('button', {name: '✏️ 別の答え'}).getAttribute('aria-expanded'), 'true');
  assert.equal(await note.inputValue(), '補足です', 'the note survives the redraw');
  await note.focus();
  await tap('✏️ 別の答え');
  await asks.locator('.sec-reply').waitFor({state: 'detached', timeout: 2000});

  // A choice that asks for a value opens its field the same way.
  card.card.options[1].input = 'date';
  await page.evaluate(() => refresh());
  await asks.getByRole('button', {name: 'B 書き出す ✎'}).waitFor();
  await focusNote('');
  await tap('B 書き出す ✎');
  await asks.locator('.sec-value').waitFor({timeout: 2000});

  // Unfolding the detail repeats the controls under it.
  await note.focus();
  await asks.locator('.sec-detail').evaluate((d) => { d.open = true; });
  await asks.locator('.sec-controls-below').waitFor({timeout: 2000});

  assert.deepEqual(errors, []);
  return 'Card buttons with the note focused: own answer, value field and detail: passed';
});
