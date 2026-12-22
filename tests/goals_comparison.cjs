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
  for (const variant of ['home', 'provider']) {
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
    await page.goto(base + (variant === 'home' ? '' : '#page/goals-preview'));
    const selector = mode === 'setup'
        ? '#page-board form'
        : '#page-board button.primary, #page-board .pb-tree, #page-board [data-section="week"]';
    try {
      await page.locator(selector).first().waitFor();
      const root = page.locator('#page-board');
      assert.equal(await page.evaluate(() => state.view), 'goals');
      assert.equal(await page.locator('#nav-views button').first().getAttribute('aria-current'), 'page');
      assert.equal(await page.locator('#nav-views button').filter({hasText:/🧭/}).count(), 1);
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
  if (mode === 'header') {
    for (const [lang, title, auto, none, reason, chosen] of [
      ['ja', '🧭 目標', '自動', '目標なし', 'プロジェクトから', 'あなたが選択'],
      ['en', '🧭 Goals', 'Automatic', 'No goal', 'from the project', 'your choice'],
    ]) {
      await page.goto(base + '?lang=' + lang + '#focus');
      await page.waitForFunction(() => state.items.length > 0);
      const header = page.locator(device === 'phone' ? '#mobile-tools' : '#d-head');
      const slot = header.locator('.pb-slot').first();
      const picker = slot.locator('select');
      async function showHeader() {
        await page.evaluate(() => openItem(state.items[0].id));
        if (device === 'phone') await page.locator('#d-head .d-more').click();
        await slot.waitFor();
      }
      async function select(label) {
        const moved = page.waitForResponse(r => r.url().includes(endpoint + 'place'));
        await picker.selectOption({label});
        assert.equal((await moved).status(), 200);
      }
      await showHeader();
      assert.equal(await picker.getAttribute('aria-label'), title);
      assert.equal(await slot.getAttribute('title'), reason);
      await select(none);
      await slot.getByText(title + ' · ' + none, {exact:true}).click();
      await board.locator('[data-node="unlinked"].pb-mark').waitFor();
      await showHeader();
      assert.equal(await slot.getAttribute('title'), chosen);
      assert.equal(await picker.inputValue(), 'none');
      await select(auto);
      await slot.getByText(title + ' · Launch the website', {exact:true}).click();
      await board.locator('[data-node^="p:"].pb-mark').first().waitFor();
    }
  } else if (mode === 'tasks') {
    await button(board, /^開く$|^Open$/).click();
    await dialog.getByText(/ほか 4 件|4 more/).waitFor();
    await page.screenshot({
      path: path.join(process.env.GOALS_COMPARE, mode + '-' + device + '-detail.png'),
    });
    const taskRows = (section) => dialog.locator(`[data-section="${section}"] [data-node^="task"]`);
    const rows = taskRows('tasks');
    assert.equal(await rows.count(), 3);
    const other = dialog.locator('[data-section="other"]');
    assert.equal(await other.locator('.pb-node').count(), 0);
    await other.locator('.pb-section-head button').click();
    await other.locator('button.pb-node').first().click();
    assert.equal(await taskRows('other').count(), 4);
    await other.locator('.pb-section-head button').click();
    assert(await rows.evaluateAll((els) => els.every((e) => e.scrollWidth <= e.clientWidth + 1)));
    assert(await dialog.evaluate((e) => e.scrollWidth <= e.clientWidth + 1));
    assert.match(await dialog.innerText(), /7件|[(]7[)]/);
  } else if (mode === 'branches') {
    const section = board.locator('[data-section="all"]');
    await section.locator('.pb-section-head button').first().click();
    const nodes = section.locator('[data-node]');
    assert.deepEqual(await nodes.locator('.pb-name').allInnerTexts(), [
      'Launch the website',
      'Support',
      '未分類',
    ]);
    for (const [index, title] of ['Prepare release', 'Customer feedback', 'Random question'].entries()) {
      await nodes.nth(index).locator('.pb-detail-btn').click();
      await section.getByText(title, { exact: true }).waitFor();
    }
    await page.screenshot({
      path: path.join(process.env.GOALS_COMPARE, mode + '-' + device + '-detail.png'),
    });
    await page.evaluate(() => openItem('t1'));
    if (device === 'phone') await page.locator('#d-head .d-more').click();
    const slot = page.locator((device === 'phone' ? '#mobile-tools' : '#d-head') + ' .pb-slot').first();
    await page.screenshot({ path: path.join(process.env.GOALS_COMPARE, mode + '-' + device + '-head.png') });
    await slot.waitFor();
    assert.match(await slot.locator('button').innerText(), /Launch the website/);
    const pick = slot.locator('select');
    const before = await pick.boundingBox();
    assert(before.x >= 0 && before.x + before.width <= viewport.width);
    await pick.focus();
    await page.evaluate(() => renderDetail());
    const retained = await pick.evaluate((e) => e === document.activeElement);
    assert.deepEqual(await pick.boundingBox(), before);
    await slot.locator('button').click();
    await board.waitFor();
    assert(retained, 'header placement picker lost focus during renderDetail');
  } else if (mode === 'structure') {
    await board.locator('[data-section="tree"] .pb-section-head button').first().click();
    const folder = board.locator('[data-node="f:Work/Client"]');
    const child = board.locator('[data-node="f:Work/Client/Website"]');
    await folder.waitFor();
    assert.equal(await child.count(), 0);
    await folder.locator('.pb-node').click();
    await child.waitFor();
    assert.match(await child.innerText(), /Ship it/);
    await page.screenshot({
      path: path.join(process.env.GOALS_COMPARE, mode + '-' + device + '-detail.png'),
    });
    await button(child, /^開く$|^Open$/).click();
    await button(dialog, /移動|Move/).click();
    const select = dialog.locator('input[type=search]');
    const options = await dialog.locator('datalist option').evaluateAll((els) => els.map((e) => e.value));
    assert.equal(options.length, 5);
    assert(options.some((o) => o.includes('Hire someone')));
    await select.fill('Hire');
    const handle = await select.elementHandle();
    const redraw = page.waitForResponse((r) => r.url().includes(endpoint + 'board'));
    await page.evaluate(() => ConsoleBoards.reload());
    await (await redraw).finished();
    assert(await handle.evaluate((e) => e.isConnected && e.value === 'Hire' && e === document.activeElement));
    const exclude = options.find((o) => /対象外|Exclude/.test(o));
    await select.fill(options.find((o) => o.includes('Hire someone')));
    await submit();
    const undo = page.locator('.toast.undo button.btn');
    await undo.waitFor();
    await board
      .locator('.pb-card')
      .filter({ hasText: 'Hire someone' })
      .locator('[data-node="f:Work/Client/Website"]')
      .waitFor();
    await undo.click();
    await board
      .locator('.pb-card')
      .filter({ hasText: 'Launch the website' })
      .locator('[data-node="f:Work/Client/Website"]')
      .waitFor();
    assert.deepEqual(
      writes.map((w) => w.id),
      ['detail/f:Work/Client/Website', 'place', 'follow'],
    );
    await button(child, /^開く$|^Open$/).click();
    await button(dialog, /移動|Move/).click();
    await select.fill(exclude);
    const result = await old.evaluate(async () => {
      const path = '/console/api/goals/tree';
      const tree = await (await fetch(path)).json();
      const node = tree.nodes['f:Work/Client/Website'];
      return (
        await fetch(path, {
          method: 'POST',
          headers: { 'X-Console-Request': '1', 'Content-Type': 'application/json' },
          body: JSON.stringify({ path: node.path, revision: node.revision, value: 'top' }),
        })
      ).status;
    });
    assert.equal(result, 200);
    const conflict = page.waitForResponse((r) => r.url().includes(endpoint + 'actions'));
    const reload = page.waitForResponse((r) => r.url().includes(endpoint + 'board'));
    await submit();
    assert.equal((await conflict).status(), 409);
    await (await reload).finished();
    assert.equal(await page.locator('.toast.undo').count(), 0);
    await board.locator('.pb-card [data-node="f:Work/Client/Website"].head').waitFor();
    assert.equal(writes.filter((w) => w.id === 'place').length, 2);
  } else if (mode === 'threads') {
    const section = board.locator('[data-section="all"]');
    await section.locator('.pb-section-head button').first().click();
    const row = section.locator('[data-node^="all:"]').first();
    await row.locator('.pb-detail-btn').click();
    const list = section.locator('.pb-threads').first();
    await list.getByText('Prepare release', { exact: true }).waitFor();
    await list.locator('details summary').first().click();
    await list
      .locator('details')
      .getByText(/Review copy/)
      .first()
      .waitFor();
    const childCopies = await list
      .getByText(/Review copy/)
      .filter({ visible: true })
      .count();
    await page.screenshot({
      path: path.join(process.env.GOALS_COMPARE, mode + '-' + device + '-children.png'),
    });
    const done = list.getByRole('button', { name: /完了|Done/ }).last();
    assert.equal(await list.getByText('Old draft', { exact: true }).count(), 0);
    await done.click();
    await list.getByText('Old draft', { exact: true }).waitFor();
    await page.screenshot({
      path: path.join(process.env.GOALS_COMPARE, mode + '-' + device + '-detail.png'),
    });
    await page.reload();
    await list.getByText('Old draft', { exact: true }).waitFor();
    await done.click();
    assert.equal(await list.getByText('Old draft', { exact: true }).count(), 0);
    assert.equal(writes.length, 0);
    const picker = list.locator('.row[data-item-id="t1"] select.pb-place').first();
    const other = await picker.locator('option').filter({ hasText: 'Hire someone' }).getAttribute('value');
    const moved = page.waitForResponse((r) => r.url().includes(endpoint + 'place'));
    await picker.selectOption(other);
    const response = await moved;
    assert.equal(response.status(), 200);
    const sent = response.request().postDataJSON();
    assert.equal(sent.item, 't1');
    assert.equal(sent.node, other);
    assert(sent.token);
    assert.equal(childCopies, 1, 'the child belongs under its parent exactly once');
  } else if (mode === 'archive') {
    const changes = [];
    await page.route(/\/items\/t[56]\/(done|reopen)$/, (route) => {
      const req = route.request();
      changes.push([req.method(), new URL(req.url()).pathname.split('/').slice(-2).join('/')]);
      return route.fulfill({ json: {} });
    });
    const toggle = board.locator('[data-section="all"] .pb-section-head button').first();
    await toggle.click();
    const lost = board.locator('[data-node="lost0"]');
    assert.match(await lost.innerText(), /Work\/Client\/_archive\/Survey/);
    await page.reload();
    await lost.waitFor();
    assert.equal(await toggle.getAttribute('aria-expanded'), 'true');
    await lost.getByRole('button').first().click();
    const finish = dialog.getByRole('button', { name: /完了.*1.*2|Finish.*1.*2/ });
    await finish.waitFor();
    assert(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth));
    await page.screenshot({
      path: path.join(process.env.GOALS_COMPARE, mode + '-' + device + '-detail.png'),
    });
    const decide = async (accept) => {
      const prompt = page.waitForEvent('dialog');
      const click = finish.click();
      const d = await prompt;
      assert.match(d.message(), /Survey 5/);
      assert.match(d.message(), /Survey 6/);
      await (accept ? d.accept() : d.dismiss());
      await click;
    };
    await decide(false);
    assert.deepEqual(changes, []);
    await decide(true);
    const handoff = page.locator('dialog.handoff-dialog');
    await handoff.getByText('Survey 5', { exact: true }).waitFor();
    await handoff.getByText('Survey 6', { exact: true }).waitFor();
    assert.deepEqual(changes, []);
    await button(handoff, /確認して完了|Confirm and finish/).click();
    const undo = page.locator('.toast.undo button.btn');
    await undo.waitFor();
    assert.deepEqual(changes, [
      ['POST', 't5/done'],
      ['POST', 't6/done'],
    ]);
    // Exercise reopen even when the modal blocks Undo, then fail on the obstruction.
    const reachable = await undo.evaluate((e) => {
      const r = e.getBoundingClientRect();
      return e.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2));
    });
    if (!reachable) await page.keyboard.press('Escape');
    const reopened = page.waitForResponse('**/items/t6/reopen');
    await undo.click();
    await reopened;
    assert.deepEqual(changes.slice(2), [
      ['POST', 't5/reopen'],
      ['POST', 't6/reopen'],
    ]);
    assert(reachable, 'Undo must be clickable without closing another dialog');
  } else if (mode === 'setup') {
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
    const toggle = board.locator('[data-section="tree"] .pb-section-head button').first();
    if ((await toggle.getAttribute('aria-expanded')) === 'false') await toggle.click();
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
    await quick.first().click();
    await compose.fill('Record a demo\nPortrait');
    const started = page.waitForResponse((r) => r.url().includes(endpoint + 'actions'));
    await board.locator('.pb-compose button.primary').click();
    assert.equal((await started).status(), 200);
    await compose.waitFor({ state: 'hidden' });
    assert.deepEqual(
      writes.map((w) => w.id),
      ['quick/' + key],
    );
    assert.deepEqual(writes.shift().values, { text: 'Record a demo\nPortrait' });
    await button(card, /^開く$|^Open$/).click();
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
      const pasteImage = async () => {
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
      };
      await pasteImage();
      assert.equal(writes[1].values.text, '');
      assert.equal(writes[1].values.files.length, 1);
      assert(writes[1].values.files[0].endsWith('.png'));
      assert.equal(writes[1].scope, key);
      await board.locator('[data-section="summary"] .pb-section-head button').first().click();
      await button(board, /目標ノート全体をAIに相談|Ask AI about all goals/).click();
      await pasteImage();
      const whole = writes.pop();
      assert.equal(whole.id, 'ask');
      assert.equal(whole.scope, undefined);
      assert.equal(whole.values.files.length, 1);
      assert.equal(whole.values.text, '');
      const project = board.locator('[data-node="f:Work/Client/Website"]');
      const active = board.locator('[data-focus="facet:state/active"]');
      await project.waitFor();
      await active.click();
      assert.equal(await project.count(), 0);
      assert.match(await board.locator('.pb-notice').innerText(), /1/);
      const more = board.locator('.pb-more').first();
      await more.click();
      await project.waitFor();
      assert.equal(await more.getAttribute('aria-expanded'), 'true');
      await more.click();
      assert.equal(await project.count(), 0);
      await active.click();
      await project.waitFor();
      assert.equal(await board.locator('.pb-notice').count(), 0);
      const toggle = board.locator('.pb-toggle[aria-pressed=false]').first();
      const focus = await toggle.getAttribute('data-focus');
      await toggle.click();
      await page.reload();
      await board.locator('[data-focus="' + focus + '"][aria-pressed=true]').waitFor();
      await button(card, /^開く$|^Open$/).click();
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
      await button(card, /^開く$|^Open$/).click();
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
      /^開く$|^Open$/,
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
    await old.locator('#page-board')
      .getByText(/Concurrent winner/)
      .first()
      .waitFor();
  }
  if (mode === 'dashboard') {
    await page.goto(base + '#focus');
    await page.waitForFunction(() => state.view === 'focus');
    assert.equal(await board.isVisible(), false);
    await page.goto(base + '#goals');
    await board.waitFor();
    await page.evaluate(() => localStorage.setItem('pb-home','goals-preview'));
    await page.goto(base);
    await board.waitFor();
    assert.equal(await page.evaluate(() => state.view), 'goals');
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
