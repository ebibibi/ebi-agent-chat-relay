// About: the running version, where the source lives, the optional Ebi Workspace and the author.
// The version comes from /me, so it is known only after sign-in.
// Loaded before app.js; h, T, LANG and api are its globals and are read when called.
"use strict";

window.ConsoleAbout = (() => {
  const REPO = "https://github.com/ebibibi/ebi-agent-chat-relay";
  const TEXT = {
    ja: {
      nav: "ℹ️ このConsoleについて", title: "Ebi AI Console について", version: "バージョン", unknown: "不明",
      lead: "複数のAIエージェントを1つの画面で見守り、任せるための無料のオープンソースソフトウェアです（MITライセンス）。",
      repo: "GitHubリポジトリ", releases: "更新内容", guide: "使い方", issue: "不具合の報告・要望",
      connected: "✅ このConsoleに接続済みです。", optional: "Ebi AI Consoleは、Ebi Workspaceが無くてもすべて使えます。",
      timing: "⏱ 表示にかかった時間", details: "内容・購入方法を見る", author: "作者", name: "胡田昌彦（えびすだ まさひこ）",
      bio: "Microsoft MVP（Azure Hybrid & Windows Server）を14年連続で受賞。部下を持つ代わりにAIエージェントのチームに仕事を任せる働き方に挑戦していて、このConsoleはそのために毎日使っている道具です。",
      site: "Webサイト", close: "閉じる", guide_url: `${REPO}/blob/main/docs/ja/README.md`,
    },
    en: {
      nav: "ℹ️ About this Console", title: "About Ebi AI Console", version: "Version", unknown: "unknown",
      lead: "Free, open-source software for supervising and delegating to several AI agents from one screen (MIT License).",
      repo: "GitHub repository", releases: "Release notes", guide: "Guide", issue: "Report a bug or suggest an idea",
      connected: "✅ Connected to this Console.", optional: "Every feature of Ebi AI Console works without Ebi Workspace.",
      timing: "⏱ Load times", details: "Features and how to buy", author: "The author", name: "Masahiko Ebisuda",
      bio: "A Microsoft MVP for Azure Hybrid & Windows Server for 14 consecutive years, who works by delegating to a team of AI agents instead of managing people. This Console is the tool he uses every day to do it.",
      site: "Website", close: "Close", guide_url: `${REPO}#readme`,
    },
  };
  const L = () => TEXT[LANG === "ja" ? "ja" : "en"];
  const link = (text, href) => h("a", { class: "btn", href, target: "_blank", rel: "noopener noreferrer", text });
  const links = (...items) => h("p", { class: "about-links" }, items);

  async function show() {
    const label = L(), workspace = window.ConsoleWorkspace.intro();
    const version = h("strong", { class: "about-version", text: "…" });
    const dialog = h("dialog", { class: "social-dialog about-dialog", "aria-label": label.title },
      h("form", { method: "dialog" },
        h("h2", { text: label.title }),
        h("p", {}, label.version, " ", version),
        h("p", { text: label.lead }),
        links(link(label.repo, REPO), link(label.releases, `${REPO}/releases`), link(label.guide, label.guide_url),
          link(label.issue, `${REPO}/issues/new/choose`),
          h("button", { type: "button", class: "btn about-timing", text: label.timing, onclick: () => window.ConsoleTimingView.show() })),
        h("h3", { text: "Ebi Workspace" }),
        h("p", { text: workspace.description }),
        h("ul", {}, workspace.features.map(text => h("li", { text }))),
        h("p", { class: "dim", text: window.ConsoleWorkspace.available() ? label.connected : label.optional }),
        links(link(label.details, workspace.url)),
        h("h3", { text: label.author }),
        h("p", {}, h("strong", { text: label.name })),
        h("p", { text: label.bio }),
        links(link("YouTube", "https://www.youtube.com/@ebibibi"), link(label.site, "https://ebisuda.net"),
          link("GitHub", "https://github.com/ebibibi")),
        h("button", { class: "btn primary", value: "close", text: label.close })));
    dialog.onclose = () => dialog.remove();
    document.body.append(dialog);
    dialog.showModal();
    try {
      version.textContent = (await api("/me")).version || label.unknown;
    } catch {
      version.textContent = label.unknown;
    }
  }

  const nav = () => h("button", { type: "button", class: "nav-about", iconText: L().nav, onclick: show });
  return { nav, show };
})();
