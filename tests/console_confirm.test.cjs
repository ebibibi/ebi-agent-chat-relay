// Which cards the one-by-one confirmation shows and when it warns (confirm.js), without a browser.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const ctx = {window: {addEventListener() {}}, location: {hash: ''},
  document: {documentElement: {lang: 'en'}, addEventListener() {}}};
vm.createContext(ctx);
for (const file of ['bulk', 'confirm']) {
  vm.runInContext(fs.readFileSync(`claude_discord/console/static/${file}.js`, 'utf8'), ctx);
}
const {cardsOf, asksSomething} = ctx.window.ConsoleConfirm;
const cards = (items, ids) => JSON.parse(JSON.stringify(cardsOf(items, ids)));
const c = (id, extra = {}) => ({id, status: 'candidate', bucket: 'candidate', ...extra});

test('a family is one card, newest first; other threads get their own', () => {
  const items = [c('old', {last_activity_at: '2026-12-01T00:00:00Z'}), c('p', {last_activity_at: '2026-12-03T00:00:00Z'}),
    c('k', {parent_id: 'p', last_activity_at: '2026-12-09T00:00:00Z'}), c('new', {last_activity_at: '2026-12-05T00:00:00Z'})];
  assert.deepEqual(cards(items, ['old', 'p', 'k', 'new']), {cards: ['new', 'p', 'old'], skipped: []});
});

test('a parent with a working child is not a card, its finished child is', () => {
  const items = [c('p'), c('k', {parent_id: 'p'}), {id: 'w', parent_id: 'p', status: 'running', bucket: 'ai', running: true}];
  assert.deepEqual(cards(items, ['p', 'k']), {cards: ['k'], skipped: ['p']});
});

test('only the threads the person was looking at', () => {
  assert.deepEqual(cards([c('a'), c('b')], ['b']).cards, ['b']);
});

test('a closing question or request is pointed out, a report is not', () => {
  for (const text of ['できました。\n公開してもいいですか？', '確認をお願いします。', '次も直しましょうか', 'Done.\n\nShall I deploy it?',
    '**この内容で送りますか？**']) assert.equal(asksSomething(text), true, text);
  for (const text of ['', null, '全部終わりました。このスレッドは閉じて大丈夫そうです。', 'All merged. Tests pass.',
    '```\nwhy?\n```\n終わりました。', `なぜか？\n${'a\n'.repeat(8)}`]) assert.equal(asksSomething(text), false, String(text));
});
