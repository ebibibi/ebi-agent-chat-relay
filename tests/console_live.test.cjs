const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const source = fs.readFileSync('claude_discord/console/static/live.js', 'utf8');

// The page as live.js sees it while conversation "a" is open and nothing is running.
async function reloads(messages) {
  let tick;
  const loaded = [];
  const document = {hidden: false, documentElement: {lang: 'en'}, getElementById: () => null,
    querySelectorAll: () => [], addEventListener: () => {}};
  vm.runInNewContext(source, {window: {}, document, localStorage: {getItem: () => null},
    holdReading: change => change(), setInterval: fn => { tick = fn; },
    state: {open: 'a', byId: new Map([['a', {id: 'a', thread_id: '1'}]]), messagesFor: 'a', messages},
    api: async () => ({running: false}), refresh: async () => {}, loadMessages: id => loaded.push(id)});
  await tick();
  await new Promise(setImmediate);
  return loaded;
}

test('a conversation opened before its first message was stored fills in', async () => {
  assert.deepEqual(await reloads([]), ['a']);
});
test('an unanswered message is read again, an answered one is left alone', async () => {
  assert.deepEqual(await reloads([{is_bot: false}]), ['a']);
  assert.deepEqual(await reloads([{is_bot: true}]), []);
  const note = {is_bot: true, kind: 'activity'};
  assert.deepEqual(await reloads([{is_bot: false, kind: 'human'}, note]), ['a'], 'a note is no answer');
  assert.deepEqual(await reloads([{is_bot: true, kind: 'agent'}, note]), []);
});
