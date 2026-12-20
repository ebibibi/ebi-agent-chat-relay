const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const source = fs.readFileSync('claude_discord/console/static/family.js', 'utf8');
function familyWith(globals) {
  const ctx = {window: {}, ...globals};
  vm.runInNewContext(source, ctx);
  return ctx.window.ConsoleFamily;
}
const F = familyWith();
const items = [
  {id: 'p', title: 'Parent'},
  {id: 'c', parent_id: 'p', status: 'running', running: true},
  {id: 'g', parent_id: 'c', status: 'done', bucket: 'done'},
  {id: 'w', parent_id: 'p', status: 'waiting'},
  {id: 'parked', parent_id: 'p', status: 'someday', bucket: 'done'},
  {id: 'other', status: 'running'},
];
test('a child resolves to its root and includes completed grandchildren', () => {
  const family = F.model(items, 'g');
  assert.equal(family.root.id, 'p');
  assert.equal(family.parent.id, 'c');
  assert.equal(family.rows.length, 4);
  assert.equal(family.rows.find(r => r.item.id === 'g').depth, 1);
  assert.equal(family.counts.running, 1);
  assert.equal(family.counts.attention, 1);
  assert.equal(family.counts.done, 1);
  assert.equal(family.counts.total, 4);
});
test('standalone and missing parents have no phantom family', () => {
  assert.equal(F.model(items, 'other').rows.length, 0);
  assert.equal(F.model([{id: 'x', parent_id: 'missing'}], 'x').root.id, 'x');
  assert.equal(F.model(items, 'missing'), null);
});
test('malformed cycles terminate and keep nodes unique', () => {
  const family = F.model([{id: 'a', parent_id: 'b'}, {id: 'b', parent_id: 'a'}], 'a');
  assert.equal(new Set([family.root.id, ...family.rows.map(r => r.item.id)]).size, 2);
});
test('progress uses agent messages, skips tool and automatic activity', () => {
  const messages = [
    {kind: 'agent', content: 'Tests passed.\nPreparing the result.'},
    {kind: 'tool', content: 'internal command'},
    {kind: 'human', content: 'automatic prompt'},
  ];
  assert.equal(F.excerpt(messages), 'Tests passed. Preparing the result.');
  assert.equal(F.excerpt([{is_bot: true, content: '<img onerror=alert(1)>'}]), '<img onerror=alert(1)>');
  assert.equal(F.excerpt([{kind: 'tool', content: 'command'}]), '');
});
test('deferred-only requests are not an unexplained family attention item', () => {
  assert.equal(F.needsAttention({status:'waiting', decision_deferred:true}), false);
  assert.equal(F.needsAttention({status:'waiting', decision_deferred:false}), true);
});

test('item refresh coalesces requests and retains the last result after a failure', async () => {
  let now = 0, changes = 0;
  const calls = [];
  const family = familyWith({Date: {now: () => now}, api: async path => {
    calls.push(path);
    if (now === 8000) throw Error('offline');
    return {value: 1};
  }});
  const panel = family.itemCache('situation', 8000, () => changes++);
  const files = family.itemCache('deliverables', 60000, () => changes++);
  await Promise.all([panel.load('a/b'), panel.load('a/b'), files.load('a/b')]);
  assert.deepEqual(calls, ['/items/a%2Fb/situation', '/items/a%2Fb/deliverables']);
  for (now of [7999, 8000, 15999, 16000]) {
    await panel.load('a/b');
    await files.load('a/b');
    assert.equal(panel.get('a/b').value, 1);
  }
  assert.equal(calls.length, 4);
  assert.equal(changes, 2);
});

test('each report list loads three at a time and refreshes on activity', async () => {
  let calls = 0, redraws = 0;
  const family = familyWith({api: async () => {
    calls++;
    return {messages: [{kind: 'agent', content: 'ready'}]};
  }});
  const reports = family.reportCache(() => redraws++);
  const members = [1, 2, 3, 4].map(id => ({id, thread_id: id}));
  await Promise.all([reports.load(members), reports.load(members)]);
  assert.equal(calls, 3);
  assert.equal(reports.get(1).text, 'ready');
  await reports.load(members);
  await reports.load(members);
  assert.equal(calls, 4);
  members[0].running = true;
  await reports.load(members);
  assert.equal(calls, 5);
  assert.equal(redraws, 3);
});
