// Uses the installed Console the way a new user does. No mocks: real server, real passkey
// ceremony (a virtual authenticator). Called by run.sh:
//   browser.cjs first|basic <state.json> <setup code>
//   browser.cjs again|continue <state.json> <expected turn>
// "basic" and "continue" stay with what every release supports; the others use the newest.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');

const [,, phase, stateFile, argument] = process.argv;
const BASE = 'http://localhost:8100';
const fresh = phase === 'first' || phase === 'basic';
const state = fresh ? {} : JSON.parse(fs.readFileSync(stateFile, 'utf8'));
const pageErrors = [];
let page;

async function check(name, run) {
  try {
    await run();
    console.log(`  ok  ${name}`);
  } catch (error) {
    await page.screenshot({path: `${process.env.SHOTS}/${phase}-failed.png`}).catch(() => {});
    throw new Error(`${name}: ${error.message}`, {cause: error});
  }
}

const api = (path, method = 'GET', body) => page.evaluate(async ([path, method, body]) => {
  const response = await fetch(`/console/api${path}`, {method, body: body && JSON.stringify(body),
    headers: {'X-Console-Request': '1', 'Content-Type': 'application/json'}});
  return {status: response.status, body: await response.json().catch(() => null)};
}, [path, method, body]);

async function reply(turn) {
  await page.locator('#detail').getByText(`Stand-in reply, turn ${turn}.`).first().waitFor();
}

// Always a new page load: up to v5.4.39 a redraw could undo a move within the page.
let visits = 0;
const visit = hash => page.goto(`${BASE}/?visit=${++visits}#${hash}`);

async function openThread() {
  await visit(`focus/t${state.thread}`);
  await page.locator('#reply').waitFor();
}

async function send(text) {
  await page.locator('#reply').fill(text);
  await page.locator('form.reply button[type=submit]').click();
}

async function signedIn() {
  await page.locator('#help').waitFor({state: 'hidden'});
  assert.equal((await api('/me')).status, 200);
}

async function register() {
  const code = page.locator('.auth-enroll input').first();
  await check('a wrong setup code is refused', async () => {
    await code.fill('AAAAA-AAAAA');
    await page.locator('.auth-enroll button').click();
    await page.waitForFunction(() => document.querySelector('.auth-error').textContent);
  });
  await check('the setup code from the log registers a passkey', async () => {
    await code.fill(argument);
    await page.locator('.auth-enroll button').click();
    await signedIn();
  });
}

async function signInAgain(context) {
  await check('the passkey signs in again', async () => {
    await context.clearCookies();
    await page.reload();
    await page.getByRole('button', {name: 'Sign in with a passkey'}).click();
    await signedIn();
  });
}

async function converse() {
  await check('a task written in the box starts an agent', async () => {
    await visit('focus');
    await page.locator('#capture-input').fill('Clean install check');
    await page.locator('#capture-start').check();
    const [response] = await Promise.all([
      page.waitForResponse(r => r.url().endsWith('/console/api/items') && r.request().method() === 'POST'),
      page.locator('#capture-send').click(),
    ]);
    const created = await response.json();
    assert.equal(created.start_error, undefined);
    state.thread = created.item?.thread_id || created.thread_id;
    assert.ok(state.thread, JSON.stringify(created));
    await openThread();
    await reply(1);
  });
  await check('a reply continues the conversation', async () => {
    await send('Go on');
    await reply(2);
  });
}

// Social destinations and About are folded under Settings, which stays as it was left.
async function openSettings() {
  const toggle = page.locator('#nav-settings-toggle');
  if (await toggle.getAttribute('aria-expanded') === 'false') await toggle.click();
}

const goalRow = () => page.locator('[data-node^="local/"]').filter({hasText: 'Clean install goal'});

async function talkAboutGoal() {
  await goalRow().getByRole('button', {name: 'Talk to AI'}).click();
  const dialog = page.locator('dialog.pb-dialog[open]');
  await dialog.locator('textarea').fill('What should I do first?');
  await dialog.getByRole('button', {name: 'Start conversation'}).click();
  await page.locator('#reply').waitFor({timeout: 5000}); // at once, not with the next poll (8 s)
  await reply(1);
  // The tag that links them is bookkeeping, not something a person sorts work by.
  await visit('recent');
  await page.locator('.row').filter({hasText: 'What should I do first?'}).waitFor();
  assert.equal(await page.getByText('#target:').count(), 0);
}

async function newestFeatures() {
  await check('a goal is saved without any plugin', async () => {
    await visit('goals');
    await page.getByRole('button', {name: 'Add goal'}).click();
    const dialog = page.locator('dialog.pb-dialog[open]');
    await dialog.locator('input').first().fill('Clean install goal');
    await dialog.locator('textarea').fill('The README works');
    await dialog.getByRole('button', {name: 'Save', exact: true}).click();
    await goalRow().waitFor();
  });
  await check('the goal asks for its first step without AI', async () => {
    const card = page.locator('[data-section="attention"]').filter({hasText: 'Clean install goal'});
    await card.getByRole('button', {name: 'Plan with AI'}).waitFor();
  });
  await check('a conversation starts from the goal', talkAboutGoal);
  await check('routines start paused, run once and can be enabled', async () => {
    const before = (await api('/automation/routines')).body.routines;
    assert.ok(before.length && before.every(job => !job.enabled));
    await page.locator('.nav-schedules').click();
    await page.locator('.nav-automation').click();
    const job = page.locator('.auto-routines [data-id="goal-check"]');
    await job.getByRole('button', {name: 'Run once'}).click();
    await page.waitForFunction(async () => {
      const response = await fetch('/console/api/automation/routines');
      return (await response.json()).routines[0].history[0]?.status === 'success';
    });
    assert.ok((await api('/automation/routines/goal-check', 'PUT', {enabled: true})).status < 300);
  });
  await check('social destinations are saved', async () => {
    await visit('focus');
    await openSettings();
    await page.locator('#social-edit').click();
    const dialog = page.locator('.social-dialog');
    await dialog.locator('input[value=LinkedIn]').check();
    await dialog.getByLabel('LinkedIn post language').selectOption('en+ja');
    await dialog.getByRole('button', {name: 'Save'}).click();
  });
  await check('About shows the version of the checkout', about);
}

async function about() {
  await openSettings();
  await page.locator('.nav-about').click();
  const version = page.locator('.about-dialog .about-version');
  await page.waitForFunction(() => /^\d+\.\d+\.\d+/.test(document.querySelector('.about-version')?.textContent));
  assert.equal(await version.textContent(), (await api('/me')).body.version);
  await page.screenshot({path: `${process.env.SHOTS}/about.png`});
  await page.locator('.about-dialog').getByRole('button', {name: 'Close'}).click();
}

async function resume(turn) {
  await check('the session cookie survived', async () => assert.equal((await api('/me')).status, 200));
  await check('the earlier conversation is there', async () => {
    await openThread();
    await reply(2);
  });
  await check(`the same agent session continues (turn ${turn})`, async () => {
    await send('Still there?');
    await reply(turn);
  });
}

async function newestFeaturesKept() {
  await check('the goal, routine and social settings were kept', async () => {
    const job = (await api('/automation/routines')).body.routines.find(row => row.id === 'goal-check');
    assert.ok(job.enabled && job.history.length);
    await visit('goals');
    await goalRow().waitFor();
    assert.equal(await page.evaluate(() => localStorage.getItem('socialLanguage:LinkedIn')), 'en+ja');
  });
}

async function main() {
  const browser = await chromium.launch({args: ['--no-sandbox']});
  try {
    const context = await browser.newContext({locale: 'en-US', viewport: {width: 1366, height: 850},
      storageState: state.storage});
    page = await context.newPage();
    page.setDefaultTimeout(15000);
    page.on('pageerror', error => pageErrors.push(error.message));
    const devtools = await context.newCDPSession(page);
    await devtools.send('WebAuthn.enable');
    const {authenticatorId} = await devtools.send('WebAuthn.addVirtualAuthenticator', {options: {
      protocol: 'ctap2', transport: 'internal', hasResidentKey: true, hasUserVerification: true, isUserVerified: true}});
    for (const credential of state.credentials || []) {
      await devtools.send('WebAuthn.addCredential', {authenticatorId, credential});
    }
    await page.goto(BASE);
    if (fresh) {
      await register();
      await signInAgain(context);
      await converse();
      if (phase === 'first') await newestFeatures();
    } else {
      await resume(Number(argument));
      if (phase === 'again') await newestFeaturesKept();
      await signInAgain(context);
    }
    assert.deepEqual(pageErrors, [], 'errors in the page');
    const {credentials} = await devtools.send('WebAuthn.getCredentials', {authenticatorId});
    fs.writeFileSync(stateFile, JSON.stringify({...state, storage: await context.storageState(), credentials}));
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exit(1);
});
