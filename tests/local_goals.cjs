// Authenticated temporary Console from test_pull_goals.py. No external requests.
const {chromium} = require("playwright");
const assert = require("node:assert/strict");

(async () => {
  const browser = await chromium.launch({args: ["--no-sandbox"]});
  try {
    for (const locale of ["ja-JP", "en-US"]) {
      const ja = locale.startsWith("ja");
      const page = await browser.newPage({locale, viewport: {width: 320, height: 640}});
      page.setDefaultTimeout(5000);
      const errors = [];
      page.on("pageerror", e => errors.push(e.message));
      await page.route("**/*", route => route.request().url().startsWith(process.argv[2])
        ? route.continue({headers:{...route.request().headers(),authorization:"Bearer "+"t".repeat(40)}})
        : route.abort());
      try {
        await page.goto(process.argv[2] + (ja ? "#goals" : "#page/goals-preview"));
        await page.getByRole("button",{name:ja?"目標を追加":"Add goal"}).click();
        const dialog = page.locator("dialog.pb-dialog[open]");
        await dialog.locator("input").first().fill("Launch " + locale);
        await dialog.locator("textarea").fill("Publish " + locale);
        await dialog.getByRole("button",{name:ja?"保存":"Save", exact:true}).click();
        const row = page.locator('[data-section="local"]');
        const title = row.getByText("Launch " + locale,{exact:true});
        await title.waitFor();
        await page.reload();
        await title.waitFor();
        await page.getByText("Publish " + locale).waitFor();
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
        let prompt = "";
        page.once("dialog", async d => {prompt = d.message(); await d.dismiss();});
        await page.getByRole("button",{name:ja?"AIと計画する":"Plan with AI"}).first().click();
        assert.match(prompt, ja?/新しい会話を始めますか/:/start a new conversation/);
        // The Secretary home names the same goal, and Later takes it off there (ADR-0051).
        await page.goto(process.argv[2] + "?home#secretary");
        const card = page.locator(".sq-attention .pb-card").filter({hasText:"Launch " + locale});
        await card.waitFor();
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
        await card.getByRole("button",{name:ja?"あとで":"Later",exact:true}).click();
        await card.waitFor({state:"detached"});
        await page.goto(process.argv[2] + "?back#goals");
        await title.waitFor();
        // Exercise the real scheduler endpoints on this same standalone server.
        await page.locator(".nav-schedules").evaluate(b => b.click());
        await page.locator(".nav-automation").click();
        const panel = page.locator(".auto-routines");
        const check = panel.locator('[data-id="goal-check"]');
        const button = (en, jp) => panel.getByRole("button",{name:ja?jp:en,exact:true});
        await button("Enable","有効にする").click();
        await button("Pause","停止").click();
        await button("Enable","有効にする").waitFor();
        await button("Run once","1回実行").click();
        await button("Refresh","更新").click();
        await check.getByText(ja?/成功/:/Succeeded/).first().waitFor();
        await check.locator("summary").click();
        assert.equal(await check.locator("li").count(), ja ? 1 : 2);
        assert(await button("Enable","有効にする").isVisible());
        assert.deepEqual(errors, []);
      } catch(e) {
        console.error((await page.locator("body").innerText()).slice(-600),errors);
        throw e;
      } finally {await page.close();}
    }
  } finally {await browser.close();}
})();
