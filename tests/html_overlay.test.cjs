const test = require('node:test');
const assert = require('node:assert/strict');
const {findQuote} = require('../claude_discord/console/static/html_overlay.js');

test('the longest matching context wins even after an insertion', () => {
  const text = 'Same. A Same. B Same. C';
  assert.deepEqual(findQuote(text, {exact: 'Same.', suffix: ' B', start: 0}), {start: 8, end: 13});
  assert.deepEqual(findQuote(text, {exact: 'Same.', prefix: 'X B ', start: 8}), {start: 16, end: 21});
});

test('ties use the nearest original offset, including overlapping matches', () => {
  assert.deepEqual(findQuote('aaaa', {exact: 'aaa', start: 2}), {start: 1, end: 4});
});

test('absent and empty quotes have no placement', () => {
  for (const exact of ['gone', '']) assert.equal(findQuote('text', {exact, start: 0}), null);
});
