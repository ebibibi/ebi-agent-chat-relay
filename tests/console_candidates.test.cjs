// Which threads "Complete all candidates" finishes (bulk.js candidateTargets), without a browser.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const ctx = {window: {}, document: {documentElement: {lang: 'en'}}};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('claude_discord/console/static/bulk.js', 'utf8'), ctx);
const pick = (items, ids) => JSON.parse(JSON.stringify(ctx.window.ConsoleBulk.candidateTargets(items, ids)));
const c = (id, extra = {}) => ({id, status: 'candidate', bucket: 'candidate', ...extra});

test('only candidates are completed; running, queued and other statuses are left alone', () => {
  const items = [c('a'), c('b', {running: true}), c('q', {queued: true}),
    {id: 'w', status: 'waiting', bucket: 'me'}, {id: 'd', status: 'done', bucket: 'done'}];
  assert.deepEqual(pick(items, ['a', 'b', 'q', 'w', 'd']), {ids: ['a'], skipped: []});
});

test('candidate children finish before their candidate parent, even when not listed', () => {
  const items = [c('p'), c('k', {parent_id: 'p'}), c('g', {parent_id: 'k'}),
    {id: 'old', parent_id: 'p', status: 'done', bucket: 'done'}];
  assert.deepEqual(pick(items, ['p']), {ids: ['g', 'k', 'p'], skipped: []});
});

test('a candidate with a child still working or waiting is skipped, the child untouched', () => {
  const items = [c('p'), {id: 'w', parent_id: 'p', status: 'waiting', bucket: 'me'},
    c('p2'), c('mid', {parent_id: 'p2'}), c('run', {parent_id: 'mid', running: true}), c('ok')];
  assert.deepEqual(pick(items, ['p', 'p2', 'ok']), {ids: ['ok'], skipped: ['p', 'mid', 'p2']});
});

test('a candidate child under a parent that is not a candidate is completed alone', () => {
  const items = [{id: 'p', status: 'waiting', bucket: 'me'}, c('k', {parent_id: 'p'}), c('s', {parent_id: 'p'})];
  assert.deepEqual(pick(items, ['k']), {ids: ['k'], skipped: []});
});

test('a parent cycle in the data cannot loop forever', () => {
  const items = [c('x', {parent_id: 'y'}), c('y', {parent_id: 'x'})];
  assert.deepEqual(pick(items, ['x']).ids.sort(), ['x', 'y']);
});
