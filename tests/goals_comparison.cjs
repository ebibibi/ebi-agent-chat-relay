// Run via test_goals_comparison.py against the temporary aiohttp server.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const [, , base, mode] = process.argv;
const endpoint = '/pages/goals-preview/';
const button = (root, name) => root.getByRole('button', { name, exact: true }).first();

async function compare(browser, device, viewport) {
  const errors = [],
    writes = [];
  const pages = [];
  for (const variant of ['legacy', 'provider']) {
    const page = await browser.newPage({ viewport, locale: 'ja-JP', serviceWorkers: 'block' });
    pages.push(page);
    page.on('pageerror', (e) => errors.push(e.message));
    page.setDefaultTimeout(4000);
    await page.route('**/*', (route) => {
      const req = route.request();
      if (!req.url().startsWith(base)) return route.abort();
      if (req.url().includes(endpoint + 'actions')) writes.push(req.postDataJSON());
      return route.continue({ headers: { ...req.headers(), authorization: 'Bearer ' + 't'.repeat(40) } });
    });
    const legacy = variant === 'legacy';
    await page.goto(base + (legacy ? '' : '#page/goals-preview'));
    const selector = legacy
      ? {
          tree: '.gtr-card',
          setup: '.goal-setup',
          empty: '.gd-add-goal',
          dashboard: '.gd-card',
          limit: '.gd-card',
        }[mode]
      : mode === 'setup'
        ? '#page-board form'
        : '#page-board button.primary, #page-board .pb-tree';
    try {
      await page.locator(selector).first().waitFor();
      const root = page.locator(legacy ? '#goals-tree, #goals-dash, .goal-setup' : '#page-board');
      if (!['setup', 'empty'].includes(mode)) {
        await root
          .getByText(/Launch the website/)
          .first()
          .waitFor();
        const last = root.getByText(/Hire someone/).first();
        await last.waitFor();
        const box = await last.boundingBox();
        console.log(mode, device, variant, 'last goal bottom', Math.round(box.y + box.height));
        if (device === 'desktop') assert(box.y + box.height <= viewport.height);
      }
      assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
      await page.screenshot({
        path: path.join(process.env.GOALS_COMPARE, [mode, device, variant].join('-') + '.png'),
      });
    } catch (err) {
      console.error(mode, variant, errors, (await page.locator('body').innerText()).slice(-650));
      throw err;
    }
  }
  const [old, page] = pages;
  const board = page.locator('#page-board');
  const dialog = page.locator('dialog').last();
  const submit = () => dialog.locator('form button.primary').click();
  if (mode === 'setup') {
    await board.locator('input').fill('02_Contexts/Work/focus.md');
    await board.locator('form button.primary').click();
    await board
      .getByText(/Launch the website/)
      .first()
      .waitFor();
    assert.equal(writes[0].id, 'config');
  } else if (mode === 'empty' || mode === 'limit') {
    await board.getByRole('button', { name: /目標を追加|Add goal/ }).click();
    const input = dialog.locator('input').first();
    await input.waitFor();
    assert(await input.evaluate((e) => document.activeElement === e));
    await input.fill('Draft release');
    const title = await input.elementHandle();
    const loaded = page.waitForResponse((r) => r.url().includes(endpoint + 'board'));
    await page.evaluate(() => ConsoleBoards.reload());
    await (await loaded).finished();
    assert(
      await title.evaluate(
        (e) => e.isConnected && e === document.activeElement && e.value === 'Draft release',
      ),
    );
    await dialog.locator('textarea').fill('Reviewed');
    if (mode === 'limit') {
      let message;
      page.once('dialog', async (d) => {
        message = d.message();
        await d.dismiss();
      });
      await submit();
      assert.match(message, /2/);
      assert.equal(writes.length, 0);
      page.once('dialog', (d) => d.accept());
    }
    await submit();
    await board
      .getByText(/Draft release/)
      .first()
      .waitFor();
    assert.deepEqual(
      writes.map((w) => w.id),
      ['add'],
    );
    assert.deepEqual(writes[0].values, { title: 'Draft release', done_when: 'Reviewed', due: '' });
  } else {
    const card = board.locator('[data-node^="p:"]').filter({ hasText: 'Launch the website' }).first();
    const key = await card.getAttribute('data-node');
    const quick = board.getByRole('button', { name: /＋ タスク|＋ Task/ });
    assert.equal(await quick.count(), 2);
    const box = await quick.first().boundingBox();
    assert(box.x >= 0 && box.x + box.width <= viewport.width);
    await quick.first().click();
    assert.equal(await quick.first().getAttribute('aria-expanded'), 'true');
    assert.equal(await quick.first().getAttribute('aria-pressed'), 'true');
    const compose = board.locator('.pb-compose textarea');
    assert(await compose.evaluate((e) => document.activeElement === e));
    await compose.fill('Record a demo');
    await quick.last().click();
    assert.equal(await compose.count(), 1);
    assert.equal(await compose.inputValue(), '');
    await quick.first().click();
    assert.equal(await compose.inputValue(), 'Record a demo');
    await quick.first().click();
    assert.equal(writes.length, 0);
    await button(card, /操作|Manage/).click();
    await dialog
      .getByText(/Ship it/)
      .first()
      .waitFor();
    const link = dialog.locator('.pb-links a');
    assert.equal(await link.getAttribute('href'), 'https://example.org/demo');
    assert.equal(await link.getAttribute('target'), '_blank');
    assert.equal(await link.getAttribute('rel'), 'noopener noreferrer');
    assert.equal(await dialog.locator('iframe').count(), 0);
    assert(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth));
    await page.screenshot({
      path: path.join(process.env.GOALS_COMPARE, mode + '-' + device + '-detail.png'),
    });
    if (mode === 'tree') {
      await button(dialog, /AIに相談|^Ask AI$/).click();
      await dialog.locator('textarea').evaluate((area) => {
        const canvas = document.createElement('canvas');
        const bytes = Uint8Array.from(atob(canvas.toDataURL().split(',')[1]), (c) => c.charCodeAt(0));
        const data = new DataTransfer();
        data.items.add(new File([bytes], 'image.png', { type: 'image/png' }));
        area.dispatchEvent(
          new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }),
        );
      });
      await dialog.locator('.paste-item:not(.busy) img').waitFor();
      await submit();
      await page.locator('dialog.pb-dialog').first().waitFor({ state: 'hidden' });
      assert.equal(writes[1].values.text, '');
      assert.equal(writes[1].values.files.length, 1);
      assert(writes[1].values.files[0].endsWith('.png'));
      assert.equal(writes[1].scope, key);
      const toggle = board.locator('.pb-toggle[aria-pressed=false]').first();
      const focus = await toggle.getAttribute('data-focus');
      await toggle.click();
      await page.reload();
      await board.locator('[data-focus="' + focus + '"][aria-pressed=true]').waitFor();
      await button(card, /操作|Manage/).click();
    }
    if (mode === 'dashboard') {
      await button(dialog, /タスク追加|Add task/).click();
      await dialog.locator('select').selectOption('Work/Client/Website');
      const task = dialog.locator('input');
      await task.fill('Review mockup');
      const loaded = page.waitForResponse((r) => r.url().includes(endpoint + 'board'));
      await page.evaluate(() => ConsoleBoards.reload());
      await (await loaded).finished();
      assert.equal(await task.inputValue(), 'Review mockup');
      assert(await task.evaluate((e) => document.activeElement === e));
      await submit();
      await page.locator('dialog.pb-dialog').first().waitFor({ state: 'hidden' });
      assert.deepEqual(writes[1].values, { path: 'Work/Client/Website', text: 'Review mockup' });
      await button(card, /操作|Manage/).click();
      await dialog
        .getByText(/Review mockup/)
        .first()
        .waitFor();
    }
    await button(dialog, /編集|^Edit$/).click();
    const input = dialog.locator('input').first();
    assert.equal(await input.inputValue(), 'Launch the website');
    await input.fill('Launch revised');
    const handle = await input.elementHandle();
    await input.evaluate((el) => el.setSelectionRange(3, 5));
    const redraw = page.waitForResponse((r) => r.url().includes(endpoint + 'board'));
    await page.evaluate(() => ConsoleBoards.reload());
    await (await redraw).finished();
    assert(
      await handle.evaluate(
        (el) =>
          el.isConnected &&
          el === document.activeElement &&
          el.selectionStart === 3 &&
          el.selectionEnd === 5 &&
          el.value === 'Launch revised',
      ),
    );
    await submit();
    await board
      .getByText(/Launch revised/)
      .first()
      .waitFor();
    assert.deepEqual(
      writes.map((w) => w.id),
      ['detail/' + key, mode === 'tree' ? 'ask' : 'task', 'detail/' + key, 'edit'],
    );
    assert.equal(writes.at(-1).scope, key);
    // A second editor wins. The provider must reload the winner without offering undo.
    await button(
      board.locator('[data-node^="p:"]').filter({ hasText: 'Launch revised' }).first(),
      /操作|Manage/,
    ).click();
    await button(dialog, /編集|^Edit$/).click();
    await input.fill('Stale title');
    const status = await old.evaluate(async () => {
      const path = '/console/api/goals';
      const data = await (await fetch(path)).json();
      const res = await fetch(path, {
        method: 'POST',
        headers: { 'X-Console-Request': '1', 'Content-Type': 'application/json' },
        body: JSON.stringify({
          op: 'update',
          id: data.goals[0].id,
          title: 'Concurrent winner',
          revision: data.note.revision,
        }),
      });
      return res.status;
    });
    assert.equal(status, 200);
    const conflict = page.waitForResponse((r) => r.url().includes(endpoint + 'actions'));
    await submit();
    assert.equal((await conflict).status(), 409);
    await board
      .getByText(/Concurrent winner/)
      .first()
      .waitFor();
    assert.equal(await page.locator('.toast.undo').count(), 0);
    assert.equal(writes.filter((w) => w.id === 'edit').length, 2);
    await old.reload();
    await old
      .getByText(/Concurrent winner/)
      .first()
      .waitFor();
  }
  if (mode === 'dashboard') {
    await page.goto(base + '#focus');
    await page.waitForFunction(() => state.view === 'focus');
    assert.equal(await board.isVisible(), false);
  }
  assert.deepEqual(errors, []);
  await Promise.all(pages.map((p) => p.close()));
}

(async () => {
  const browser = await chromium.launch();
  try {
    await compare(browser, process.argv[4], { width: +process.argv[5], height: +process.argv[6] });
  } finally {
    await browser.close();
  }
})();
