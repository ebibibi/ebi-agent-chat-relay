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
        const title = page.getByText("Launch " + locale,{exact:true});
        await title.waitFor();
        await page.reload();
        await title.waitFor();
        await page.getByText("Publish " + locale).waitFor();
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
        let prompt = "";
        page.once("dialog", async d => {prompt = d.message(); await d.dismiss();});
        await page.getByRole("button",{name:ja?"AIと計画する":"Plan with AI"}).first().click();
        assert.match(prompt, ja?/新しい会話を始めますか/:/start a new conversation/);
        assert.deepEqual(errors, []);
      } catch(e) {
        console.error((await page.locator("body").innerText()).slice(-600),errors);
        throw e;
      } finally {await page.close();}
    }
  } finally {await browser.close();}
})();
