// The reply-side 📄 opens a panel with one row of buttons per blank that lists its options
// (［A／B］ or [A / B]); Insert fills the box with the picks, the thread's project in place of
// {{project}}, the first blank left selected, and sends nothing. A template without such blanks
// goes in straight away. It fits beside 🌙 and Send; on a phone 📄 is hidden.
// NODE_PATH=<playwright node_modules> node --test tests/console_html_brief.browser.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../claude_discord/console/static');
const TEMPLATE = 'Brief for {{project}}\n\nScope: [everything / one topic]\nReader：［自分用／チーム］\n' +
  'Save to: [project {{project}} / here]\nNote: [what to add]\nKeep [src/app] as is.\n';

async function openThread(t, {width, project = null, template = TEMPLATE}) {
  const browser = await chromium.launch({headless: true, executablePath: process.env.CONSOLE_TEST_CHROMIUM, args: ['--no-sandbox']});
  t.after(() => browser.close());
  const page = await browser.newPage({viewport: {width, height: 844}, locale: 'ja-JP'});
  const seen = {posts: 0, fetched: 0};
  const item = {id: 'c1', thread_id: '1', title: 'Thread', status: 'idle', running: false, bucket: 'idle', priority: 2,
    workspace_path: project};
  await page.route('http://console.test/**', async (route) => {
    const p = new URL(route.request().url()).pathname;
    if (p === '/' || p.startsWith('/static/')) {
      const file = p === '/' ? 'index.html' : path.basename(p);
      return route.fulfill({body: fs.readFileSync(path.join(root, file)),
        contentType: file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html'});
    }
    if (route.request().method() === 'POST') seen.posts++;
    if (p.endsWith('/html-brief')) { seen.fetched++; return route.fulfill({contentType: 'application/json', body: JSON.stringify({template})}); }
    const data = p.endsWith('/board') ? {items: [item], slots: {}, places: []} : p.endsWith('/messages') ? {messages: []} : {};
    return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
  });
  await page.goto('http://console.test/#focus/c1');
  await page.waitForSelector('#reply');
  return {page, seen, box: page.locator('#reply'), button: page.locator('.reply-side .html-brief'),
    pop: page.locator('.html-brief-pop')};
}

const selected = (box) => box.evaluate((el) => el.value.slice(el.selectionStart, el.selectionEnd));
const inside = async (locator, width) => {
  const b = await locator.boundingBox();
  assert.ok(b && b.x >= 0 && b.x + b.width <= width && b.y >= 0, `inside the screen at ${width}px: ${JSON.stringify(b)}`);
};

for (const [width, project, shown] of [[1440, 'Personal/Relay', 'Personal/Relay'], [1100, null, '［プロジェクト］']]) {
  test(`📄 picks the choices with buttons and inserts at ${width}px without sending`, {timeout: 30000}, async (t) => {
    const {page, seen, box, button, pop} = await openThread(t, {width, project});
    await box.fill('memo [keep]');
    await button.click();
    await pop.waitFor();
    assert.equal(await box.inputValue(), 'memo [keep]', 'the box is untouched while choosing');
    // A row per blank with two or more options; [what to add] and [src/app] are no choices.
    assert.deepEqual(await pop.locator('.hb-label').allTextContents(), ['Scope', 'Reader', 'Save to']);
    assert.deepEqual(await pop.locator('.hb-row').nth(2).locator('.seg').allTextContents(), [`project ${shown}`, 'here']);
    assert.deepEqual(await pop.locator('.seg.on').allTextContents(), ['everything', '自分用', `project ${shown}`],
      'the first option starts picked');
    await pop.getByRole('radio', {name: 'one topic'}).click();
    await pop.getByRole('radio', {name: 'チーム'}).click();
    assert.equal(await pop.getByRole('radio', {name: 'チーム'}).getAttribute('aria-checked'), 'true');
    assert.equal(await pop.getByRole('radio', {name: '自分用'}).getAttribute('aria-checked'), 'false');
    await inside(pop, width);
    await pop.locator('.hb-insert').click();
    const expected = `memo [keep]\n\nBrief for ${shown}\n\nScope: one topic\nReader：チーム\n` +
      `Save to: project ${shown}\nNote: [what to add]\nKeep [src/app] as is.\n`;
    await page.waitForFunction((v) => document.querySelector('#reply').value === v, expected);
    assert.equal(await pop.count(), 0, 'the panel closes');
    // The first blank still left in the inserted text (a missing project is one), not one already there.
    assert.equal(await selected(box), project ? '[what to add]' : shown);
    await box.fill('');
    await button.click();
    await pop.locator('.hb-insert').click();
    await page.waitForFunction(() => document.querySelector('#reply').value.startsWith('Brief for'));
    assert.match(await box.inputValue(), /Scope: everything\n/, 'a fresh panel starts from the first options');
    assert.equal(seen.fetched, 1, 'the text is fetched once');
    assert.equal(seen.posts, 0, 'nothing is sent');
    const boxes = await Promise.all(['.reply-side .night', '.reply-side .html-brief', '.reply button[type="submit"]']
      .map((s) => page.locator(s).boundingBox()));
    const apart = (a, b) => a.x + a.width <= b.x || b.x + b.width <= a.x || a.y + a.height <= b.y || b.y + b.height <= a.y;
    assert.ok(apart(boxes[0], boxes[1]) && apart(boxes[1], boxes[2]), JSON.stringify(boxes));
    for (const b of boxes) assert.ok(b.x >= 0 && b.x + b.width <= width, `inside the screen at ${width}px`);
  });
}

test('Esc, Cancel, a click outside and a second 📄 close the panel and leave the box alone', {timeout: 30000}, async (t) => {
  const {page, seen, box, button, pop} = await openThread(t, {width: 1280});
  await box.fill('draft');
  await button.click();
  await pop.waitFor();
  await page.keyboard.press('Escape');
  assert.equal(await pop.count(), 0, 'Esc closes it');
  assert.equal(await page.evaluate(() => document.activeElement.classList.contains('html-brief')), true, 'focus goes back to 📄');
  await button.click();
  await pop.locator('.hb-cancel').click();
  assert.equal(await pop.count(), 0, 'Cancel closes it');
  await button.click();
  await pop.waitFor();
  await page.mouse.click(5, 5);
  assert.equal(await pop.count(), 0, 'a click outside closes it');
  await button.click();
  await pop.waitFor();
  await button.click();
  assert.equal(await pop.count(), 0, 'a second press of 📄 closes it');
  assert.equal(await box.inputValue(), 'draft');
  assert.equal(seen.posts, 0);
});

test('a replaced template without choices goes in at once; its own choices get buttons', {timeout: 30000}, async (t) => {
  const plain = 'Our brief for {{project}}\nTopic: [which topic]\n';
  const own = await openThread(t, {width: 1280, project: 'Team/Docs', template: plain});
  await own.button.click();
  await own.page.waitForFunction(() => document.querySelector('#reply').value.startsWith('Our brief'));
  assert.equal(await own.box.inputValue(), 'Our brief for Team/Docs\nTopic: [which topic]\n');
  assert.equal(await own.pop.count(), 0, 'no panel when nothing is to be picked');
  assert.equal(await selected(own.box), '[which topic]');

  const custom = '形式：［A4一枚／スライド風／長文］\n\n締め：［なし／あり］\n';
  const other = await openThread(t, {width: 1280, template: custom});
  await other.button.click();
  await other.pop.waitFor();
  assert.deepEqual(await other.pop.locator('.hb-label').allTextContents(), ['形式', '締め']);
  await other.pop.getByRole('radio', {name: 'スライド風'}).click();
  await other.pop.locator('.hb-insert').click();
  await other.page.waitForFunction(() => document.querySelector('#reply').value.startsWith('形式'));
  assert.equal(await other.box.inputValue(), '形式：スライド風\n\n締め：なし\n');
});

test('on a phone 📄 is hidden, the reply box keeps its width and the panel still fits', {timeout: 30000}, async (t) => {
  const {page, box, button, pop} = await openThread(t, {width: 390});
  assert.equal(await button.isVisible(), false, '📄 is not shown on a phone');
  const width = async () => box.evaluate((el) => el.getBoundingClientRect().width);
  const shown = await width();
  await page.addStyleTag({content: '.reply-side .html-brief { display: inline-flex !important; }'});
  assert.ok(shown > await width(), 'hiding 📄 gives the reply box its width back');
  await button.click();
  await pop.waitFor();
  await inside(pop, 390);
  for (const seg of await pop.locator('.seg').all()) await inside(seg, 390);
});
