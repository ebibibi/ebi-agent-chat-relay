// A review deck opens from the menu, is answered by swipe, buttons and keys, and the answers
// reach the server as one submission. Agent content stays inert: Markdown is sanitized and
// HTML sits in an empty sandbox. Run: NODE_PATH=<dir with playwright> node tests/console_review.browser.cjs
const {runBrowser} = require('./console_browser.cjs');
const {routeConsole} = require('./console_static.cjs');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const shots = process.env.REVIEW_SHOTS || '';
// A stored image needs the sign-in, so it is fetched and shown as data: (the CSP has no blob:).
const STORED = '/console/api/reviews/files/' + 'a'.repeat(32) + '/shot.png';
const PNG = fs.readFileSync(require('node:path').resolve(__dirname, '../docs/images/readme/console-focus.png'));
const deck = {
  id: '0123456789abcdef', thread_id: '1576734515441696819', title: '設定画面のリデザイン確認', state: 'open',
  cards: [
    {id: 'header', title: 'ヘッダー', check: 'タイトルが1行に収まっていること', reasons: ['layout', 'wording', 'spec', 'data', 'other'],
     image: STORED, markdown: '', html: '', url: ''},
    {id: 'copy', title: '保存ボタンの文言', check: 'ボタンが「保存」になっていること（「送信」ではない）',
     reasons: ['wording', 'too long'], image: '', html: '',
     markdown: '**保存** と表示 <img src=x onerror="window.pwned=1"> [link](https://example.com)', url: 'https://example.com/settings'},
    {id: 'page', title: '描画されたページ', check: '要素が重なっていないこと', reasons: ['layout', 'other'], image: '', markdown: '',
     html: '<h1>Hello</h1><script>parent.pwned=2</script><p>本文</p>', url: ''},
  ],
};
const posts = [];
runBrowser(async browser => {
  for (const viewport of [{width: 390, height: 844}, {width: 1280, height: 900}]) {
    const page = await browser.newPage({viewport, locale: 'ja-JP', hasTouch: viewport.width < 640});
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    let state = 'open';
    await routeConsole(page, async (route, {request, url}) => {
      if (url.pathname === STORED) {
        assert.equal(request.headers()['authorization'], 'Bearer test-token');
        return route.fulfill({contentType: 'image/png', body: PNG});
      }
      let data = {};
      if (url.pathname.endsWith('/board')) {
        data = {items: [], slots: {}, places: [], pages: [],
          reviews: state === 'open' ? [{id: deck.id, thread_id: deck.thread_id, title: deck.title, count: 3}] : []};
      } else if (url.pathname.endsWith(`/reviews/${deck.id}`)) data = {deck: {...deck, state}};
      else if (url.pathname.endsWith(`/reviews/${deck.id}/submit`)) {
        assert.equal(request.headers()['x-console-request'], '1');
        posts.push(request.postDataJSON()); state = 'submitted';
        return route.fulfill({status: 202, contentType: 'application/json', body: JSON.stringify({status: 'delivered'})});
      }
      return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
    }, 'image/svg+xml');
    await page.goto('http://console.test/');
    await page.evaluate(() => { localStorage.clear(); localStorage.setItem('lang', 'ja'); localStorage.setItem('token', 'test-token'); });
    await page.reload();
    await page.waitForFunction(() => document.querySelector('.nav-review'));
    if (viewport.width < 640) await page.locator('#nav-toggle').click();
    await page.locator('.nav-review').click();
    await page.locator('.review-card').waitFor();
    assert.equal(await page.evaluate(() => location.hash), `#review/${deck.id}`);
    assert.equal(await page.locator('.review-card-title').textContent(), 'ヘッダー');
    await page.waitForFunction(() => document.querySelector('.review-image')?.src.startsWith('data:image/png'));
    await page.waitForFunction(() => document.querySelector('.review-image').complete);
    if (shots && viewport.width < 640) await page.screenshot({path: `${shots}/1-card.png`});

    // The image is small inside the card, and the card swipes, so a tap opens it full screen:
    // fit first, then actual size or bigger, scrollable; Escape returns to the same card.
    await page.locator('.review-image').click();
    await page.locator('.review-zoom').waitFor();
    await page.waitForFunction(() => document.querySelector('.review-zoom-img')?.complete);
    assert.ok(await page.locator('.review-zoom-stage.is-fit').count(), 'opens fitted to the screen');
    const natural = await page.evaluate(() => document.querySelector('.review-zoom-img').naturalWidth);
    await page.locator('.review-zoom-in').click(); await page.locator('.review-zoom-in').click();
    await page.locator('.review-zoom-in').click(); await page.locator('.review-zoom-in').click();
    const zoomed = await page.evaluate(() => {
      const stage = document.querySelector('.review-zoom-stage');
      return {width: document.querySelector('.review-zoom-img').getBoundingClientRect().width,
        scrolls: stage.scrollWidth > stage.clientWidth, fit: stage.classList.contains('is-fit')};
    });
    assert.equal(zoomed.fit, false);
    assert.ok(zoomed.scrolls, 'a zoomed image scrolls inside the viewer');
    assert.ok(zoomed.width > viewport.width || zoomed.width >= natural * 0.99, `zoomed to ${zoomed.width}px`);
    if (shots && viewport.width < 640) await page.screenshot({path: `${shots}/1b-zoomed.png`});
    await page.locator('.review-zoom-fit').click();
    assert.ok(await page.locator('.review-zoom-stage.is-fit').count(), 'the fit button goes back');
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('.review-zoom').count(), 0);
    assert.equal(await page.locator('.review-card-title').textContent(), 'ヘッダー', 'closing the viewer keeps the card and its answer');
    assert.equal(await page.evaluate(() => location.hash), `#review/${deck.id}`);

    // Card 1: swipe right (mouse drag on a computer, the same pointer events on a phone).
    const box = await page.locator('.review-card').boundingBox();
    const y = box.y + 60;
    if (viewport.width < 640) {
      await page.mouse.move(box.x + box.width / 2, y); await page.mouse.down();
      await page.mouse.move(box.x + box.width / 2 + 160, y, {steps: 8});
      if (shots) await page.screenshot({path: `${shots}/2-swiping.png`});
      await page.mouse.up();
    } else await page.keyboard.press('ArrowRight');
    await page.waitForFunction(() => document.querySelector('.review-card-title')?.textContent === '保存ボタンの文言');
    // Markdown is sanitized: no image, no handler ran.
    await page.locator('.review-doc strong').waitFor();
    assert.equal(await page.locator('.review-doc img').count(), 0);

    // Card 2: send back with a reason chip and a word.
    if (viewport.width < 640) {
      const b2 = await page.locator('.review-card').boundingBox();
      await page.mouse.move(b2.x + b2.width / 2, b2.y + 60); await page.mouse.down();
      await page.mouse.move(b2.x + b2.width / 2 - 160, b2.y + 60, {steps: 8}); await page.mouse.up();
    } else await page.keyboard.press('ArrowLeft');
    await page.locator('.review-sheet').waitFor();
    assert.deepEqual(await page.locator('.review-chip').allTextContents(), ['文言が違う', 'too long']);
    await page.locator('.review-sheet .btn.primary').click(); // nothing chosen: refused
    assert.equal(await page.locator('.review-sheet').count(), 1);
    await page.locator('.review-chip').first().click();
    await page.locator('.review-sheet textarea').fill('「保存する」に');
    if (shots && viewport.width < 640) await page.screenshot({path: `${shots}/3-send-back.png`});
    await page.locator('.review-sheet .btn.primary').click();

    // Card 3: HTML in an empty sandbox; undo goes back to card 2, then answer again.
    await page.locator('.review-frame').waitFor();
    assert.equal(await page.locator('.review-frame').getAttribute('sandbox'), '');
    await page.locator('.review-undo').click();
    await page.waitForFunction(() => document.querySelector('.review-card-title')?.textContent === '保存ボタンの文言');
    // The earlier answer is gone: send it back again, this time with the second reason only.
    await page.locator('.review-ng').click();
    await page.locator('.review-sheet').waitFor();
    assert.equal(await page.locator('.review-chip.on').count(), 0);
    await page.locator('.review-chip').nth(1).click();
    await page.locator('.review-sheet .btn.primary').click();
    await page.locator('.review-frame').waitFor();
    await page.locator('.review-instruct').click();
    await page.locator('.review-sheet textarea').fill('ダークテーマでも確認したい');
    await page.locator('.review-sheet .btn.primary').click();

    // Summary, then send.
    await page.locator('.review-summary').waitFor();
    assert.match(await page.locator('.review-counts').textContent(), /承認 1 ・ 差し戻し 1 ・ 指示 1 ・ 未確認 0/);
    await page.locator('.review-summary textarea').fill('全体的にOK');
    if (shots && viewport.width < 640) await page.screenshot({path: `${shots}/4-summary.png`});
    await page.locator('.review-send').click();
    await page.waitForFunction(() => document.querySelector('.review-note')?.textContent.includes('送りました'));
    const sent = posts.at(-1);
    assert.deepEqual(sent, {
      answers: [
        {card_id: 'header', verdict: 'approve'},
        {card_id: 'copy', verdict: 'reject', reasons: ['too long'], comment: ''},
        {card_id: 'page', verdict: 'instruct', comment: 'ダークテーマでも確認したい'},
      ],
      instructions: '全体的にOK',
    });
    assert.equal(await page.evaluate(() => window.pwned), undefined);
    assert.equal(await page.evaluate((id) => localStorage.getItem(`review:${id}`), deck.id), null);
    await page.locator('.review-close').click();
    assert.equal(await page.locator('#review-panel').isHidden(), true);
    assert.deepEqual(errors, []);
    await page.close();
  }
  // Withdrawing: the person drops an open deck; it leaves the menu and nothing is submitted.
  {
    const page = await browser.newPage({viewport: {width: 390, height: 844}, locale: 'ja-JP', hasTouch: true});
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    let state = 'open';
    let answeredElsewhere = true;
    const withdrawn = [];
    await routeConsole(page, async (route, {request, url}) => {
      let data = {};
      if (url.pathname.endsWith('/board')) {
        data = {items: [], slots: {}, places: [], pages: [],
          reviews: state === 'open' ? [{id: deck.id, thread_id: deck.thread_id, title: deck.title, count: 3}] : []};
      } else if (url.pathname.endsWith(`/reviews/${deck.id}`)) data = {deck: {...deck, state}};
      else if (url.pathname.endsWith(`/reviews/${deck.id}/withdraw`)) {
        assert.equal(request.headers()['x-console-request'], '1');
        if (answeredElsewhere) {
          state = 'submitted';
          return route.fulfill({status: 409, contentType: 'application/json', body: JSON.stringify({error: 'answered meanwhile'})});
        }
        withdrawn.push(deck.id); state = 'withdrawn';
        data = {withdrawn: true};
      } else if (url.pathname.endsWith(`/reviews/${deck.id}/submit`)) throw new Error('withdraw must not submit');
      return route.fulfill({contentType: 'application/json', body: JSON.stringify(data)});
    }, 'image/svg+xml');
    await page.goto('http://console.test/');
    await page.evaluate(() => { localStorage.clear(); localStorage.setItem('lang', 'ja'); localStorage.setItem('token', 'test-token'); });
    await page.reload();
    await page.evaluate((id) => { location.hash = `#review/${id}`; }, deck.id);
    await page.locator('.review-card').waitFor();
    if (shots) await page.screenshot({path: `${shots}/5-withdraw.png`});
    // Answered on another device meanwhile: the panel shows that instead of pretending.
    page.once('dialog', (d) => d.accept());
    await page.locator('.review-withdraw').click();
    await page.locator('.review-note').waitFor();
    assert.equal(await page.locator('.review-withdraw').count(), 0);
    assert.deepEqual(withdrawn, []);
    state = 'open'; answeredElsewhere = false;
    await page.locator('.review-close').click();
    await page.evaluate((id) => { location.hash = `#review/${id}`; }, deck.id);
    await page.locator('.review-card').waitFor();
    page.once('dialog', (d) => d.accept());
    await page.locator('.review-withdraw').click();
    await page.waitForFunction(() => document.querySelector('#review-panel')?.hidden);
    assert.deepEqual(withdrawn, [deck.id]);
    assert.deepEqual(errors, []);
    await page.close();
  }
  return 'console_review: ok';
}, {executablePath: process.env.CONSOLE_TEST_CHROMIUM});
