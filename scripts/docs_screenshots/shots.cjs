// Takes the documentation screenshots from a throwaway Console started by run.sh.
//   node shots.cjs standalone|workspace <en|ja> <outdir>
// DOCS_SHOTS_BASE and DOCS_SHOTS_TOKEN come from run.sh. Every value typed here is fictional.
const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');

const [,, phase, lang, out] = process.argv;
const BASE = process.env.DOCS_SHOTS_BASE || 'http://localhost:18100';
const STATE = process.env.DOCS_SHOTS_STATE; // passkey and cookies, kept between the phases
const SETUP_CODE = process.env.DOCS_SHOTS_SETUP_CODE;
const ja = lang === 'ja';
const T = (en, jp) => (ja ? jp : en);
let page;
let visits = 0;

const visit = async (hash) => {
  await page.goto(`${BASE}/?v=${++visits}#${hash}`);
  await page.addStyleTag({ content: HIDE });
  await page.waitForTimeout(1500);
};
const dialog = () => page.locator('dialog[open]').last();
// The quota strip shows the stand-in's sign-in state, which is not what a page shows.
const HIDE = '#usage{display:none!important}';

async function shot(name, target) {
  const file = path.join(out, `${name}.png`);
  await page.waitForTimeout(600);
  if (target) await target.screenshot({ path: file });
  else await page.screenshot({ path: file });
  console.log('  shot', file);
}

async function shotPage(name, height) {
  const file = path.join(out, `${name}.png`);
  await page.waitForTimeout(600);
  const vp = page.viewportSize();
  await page.screenshot({ path: file, clip: { x: 0, y: 0, width: vp.width, height: height || vp.height } });
  console.log('  shot', file);
}

async function addGoal(title, done, snap) {
  await page.getByRole('button', { name: T('Add goal', '目標を追加') }).first().click();
  const d = dialog();
  await d.locator('input').first().fill(title);
  await d.locator('textarea').first().fill(done);
  if (snap) await shot(snap, d);
  await d.getByRole('button', { name: T('Save', '保存'), exact: true }).click();
  await page.getByText(title, { exact: true }).first().waitFor();
}

const GOALS = [
  [T('The office IT runs without me', '自分がいなくても会社のITが回る'),
   T('I take two weeks off and nobody has to call me', '2週間休んでも、誰からも電話がかからない')],
  [T('Dinner with my family on weekdays', '平日に家族と夕飯を食べる'),
   T('Home by 19:00 on four weekdays a week for three months', '週4日、19時までに帰る生活が3か月続く')],
  [T('Run a half marathon', 'ハーフマラソンを走りきる'),
   T('Finish a half marathon in under 2 hours 15 minutes', 'ハーフマラソンを2時間15分以内で完走する')],
];

// Social destinations and About are folded under Settings, which stays as it was left.
async function openSettings() {
  const toggle = page.locator('#nav-settings-toggle');
  if (await toggle.getAttribute('aria-expanded') === 'false') await toggle.click();
}

async function standalone() {
  await visit('goals');
  await addGoal(...GOALS[0], 'goal-add');
  await addGoal(...GOALS[1]);
  await addGoal(...GOALS[2]);
  await shotPage('goals-console', 420);

  // Plan with AI: the confirmation, then the conversation it starts.
  const first = page.locator('[data-node^="local/"]').filter({ hasText: GOALS[0][0] }).first();
  await first.getByRole('button', { name: T('Plan with AI', 'AIと計画する') }).click();
  await page.locator('#reply').waitFor();
  await page.waitForTimeout(2500);
  await shotPage('goal-plan-thread');

  // Talk to AI: your own words, linked to the goal.
  await visit('goals');
  const second = page.locator('[data-node^="local/"]').filter({ hasText: GOALS[1][0] }).first();
  await second.getByRole('button', { name: T('Talk to AI', 'AIに指示・相談') }).click();
  const d = dialog();
  await d.locator('textarea').fill(T('Which of my meetings could move to the morning?',
    'どの定例なら朝に移せそう？'));
  await shot('goal-talk', d);
  await d.getByRole('button', { name: T('Start conversation', '会話を始める') }).click();
  await page.locator('#reply').waitFor();
  await page.waitForTimeout(2500);

  // The goal keeps its conversations together.
  await visit('goals');
  await page.locator('[data-node^="local/"]').filter({ hasText: GOALS[0][0] }).first()
    .locator('summary, .pb-toggle, [aria-expanded]').first().click();
  await page.waitForTimeout(800);
  await shotPage('goals-console-linked', 520);

  // Automation: the built-in goal check, run once.
  await page.locator('.nav-schedules').click();
  await page.locator('.nav-automation').click();
  const job = page.locator('.auto-routines [data-id="goal-check"]');
  await job.getByRole('button', { name: T('Run once', '1回実行') }).click();
  await page.waitForFunction(async () => {
    const r = await fetch('/console/api/automation/routines');
    return (await r.json()).routines[0].history[0]?.status === 'success';
  });
  await visit('goals');
  await page.locator('.nav-schedules').click();
  await page.locator('.nav-automation').click();
  await page.waitForTimeout(1500);
  await shotPage('automation');

  // About this Console.
  await visit('goals');
  await openSettings();
  await page.locator('.nav-about').first().click();
  await page.locator('.about-dialog .about-version').waitFor();
  await page.waitForTimeout(800);
  await shot('about', page.locator('.about-dialog'));
  await page.locator('.about-dialog').getByRole('button', { name: T('Close', '閉じる') }).click();

  // Social destinations: two languages in one post and an instruction.
  await visit('focus');
  await openSettings();
  await page.locator('#social-edit').click();
  const social = page.locator('.social-dialog');
  await social.locator('input[value=LinkedIn]').check();
  await social.locator('select[name=LinkedIn]').selectOption('en+ja');
  await social.getByRole('button', { name: T('Write instructions for LinkedIn', 'LinkedIn への指示を書く') }).click();
  await social.locator('textarea[data-note=LinkedIn]').fill(T('Keep it under 600 characters. No hashtags.', '600字以内。ハッシュタグは付けない。'));
  await social.locator('input[value=Bluesky]').check().catch(() => {});
  await page.waitForTimeout(500);
  await shot('social-destinations', social);
  await social.getByRole('button', { name: T('Save', '保存') }).click();
}

async function signIn(context) {
  const devtools = await context.newCDPSession(page);
  await devtools.send('WebAuthn.enable');
  const { authenticatorId } = await devtools.send('WebAuthn.addVirtualAuthenticator', { options: {
    protocol: 'ctap2', transport: 'internal', hasResidentKey: true, hasUserVerification: true,
    isUserVerified: true } });
  const saved = STATE && fs.existsSync(STATE) ? JSON.parse(fs.readFileSync(STATE, 'utf8')) : {};
  for (const credential of saved.credentials || []) {
    await devtools.send('WebAuthn.addCredential', { authenticatorId, credential });
  }
  await page.goto(BASE);
  if (saved.credentials) {
    await page.getByRole('button', { name: T('Sign in with a passkey', 'パスキーでサインイン') }).click();
  } else {
    await page.locator('.auth-enroll input').first().fill(SETUP_CODE);
    await page.locator('.auth-enroll button').first().click();
  }
  await page.locator('#help').waitFor({ state: 'hidden' });
  const { credentials } = await devtools.send('WebAuthn.getCredentials', { authenticatorId });
  if (STATE) fs.writeFileSync(STATE, JSON.stringify({ credentials }));
}

// Work started from the capture box, each linked to a goal of the note (or to none).
const TASKS = [
  [T('Draft the release checklist from the last three releases', '直近3回のリリースからチェックリストを下書きして'), 1],
  [T('List the deploy steps that still need my credentials', 'まだ自分の権限が必要なデプロイ手順を洗い出して'), 1],
  [T('Find recurring meetings after 17:30 and suggest new times', '17時半以降の定例を洗い出して、移せる時間を提案して'), 2],
  [T('Compare three beginner half-marathon training plans', '初心者向けのハーフマラソン練習計画を3つ比べて'), 4],
  [T('Summarize this week’s support tickets', '今週の問い合わせをまとめて'), 0],
];

async function capture(text, goalIndex) {
  await visit('goals');
  await page.locator('#capture-input').fill(text);
  if (goalIndex) {
    const select = page.locator('#capture-goal');
    const options = await select.locator('option').allTextContents();
    const label = options.find((o) => o.includes(`${goalIndex}️⃣`) || o.startsWith(String(goalIndex)));
    if (label) await select.selectOption({ label });
    else console.log('  no goal option for', goalIndex, options);
  }
  await page.locator('#capture-start').check();
  await page.locator('#capture-send').click();
  await page.waitForTimeout(2500);
}

async function workspace() {
  for (const [text, goal] of TASKS) await capture(text, goal);
  await visit('goals');
  await page.waitForTimeout(2500);
  await page.setViewportSize({ width: 1280, height: 1100 });
  await shotPage('goals-note-board');
  const section = (en, jp) => page.getByText(T(en, jp), { exact: true }).first();
  await section('Thread activity and tools', '会話の配分と管理').click();
  await page.waitForTimeout(800);
  await section('Projects and conversations', '案件・作業と会話').click();
  await page.waitForTimeout(800);
  await section('Thread activity and tools', '会話の配分と管理').scrollIntoViewIfNeeded();
  await page.evaluate(() => {
    const el = [...document.querySelectorAll('*')].find((n) => n.childElementCount === 0
      && /^(Thread activity and tools|会話の配分と管理)$/.test(n.textContent.trim()));
    el.scrollIntoView({ block: 'start' });
  });
  await page.waitForTimeout(800);
  await shotPage('goals-activity');

  await page.setViewportSize({ width: 1280, height: 860 });
  await visit('goals');
  await page.getByRole('button', { name: T('Review settings', '分析設定') }).first().click();
  await page.waitForTimeout(1000);
  await shot('goals-review-settings', dialog());

  await page.setViewportSize({ width: 1280, height: 1000 });
  await visit('goals');
  await page.getByRole('button', { name: T('Open', '開く'), exact: true }).first().click();
  await page.waitForTimeout(1500);
  await shot('goal-detail', dialog());

  await page.setViewportSize({ width: 1280, height: 860 });
  await visit('focus');
  await page.waitForTimeout(1500);
  await shotPage('focus-goals');

  // The note viewer: any note in the vault, here the goals note itself.
  await visit(`note/${encodeURI(T('02_Contexts/life/goals.md', '02_Contexts/暮らし/目標.md'))}`);
  await page.waitForTimeout(2000);
  await shotPage('note-viewer');

}

async function main() {
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext({
      viewport: { width: 1280, height: 860 }, locale: ja ? 'ja-JP' : 'en-US',
      timezoneId: ja ? 'Asia/Tokyo' : 'UTC', bypassCSP: true,
    });
    page = await context.newPage();
    page.setDefaultTimeout(15000);
    page.on('pageerror', (e) => console.error('page error:', e.message));
    await page.addInitScript((l) => localStorage.setItem('lang', l), lang);
    // Confirmations such as "Plan with AI" are the browser's own dialog: accept them.
    page.on('dialog', (d) => { console.log('  confirm:', d.message().slice(0, 80)); d.accept(); });
    await signIn(context);
    await (phase === 'standalone' ? standalone() : workspace());
  } finally {
    await browser.close();
  }
}

main().catch((e) => { console.error(e); process.exit(1); });
