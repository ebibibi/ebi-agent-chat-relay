# Ebi Agent Chat Relay

[![CI](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml)
[![CodeQL](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![GitHub stars](https://img.shields.io/github/stars/ebibibi/ebi-agent-chat-relay?style=social)](https://github.com/ebibibi/ebi-agent-chat-relay/stargazers)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**一個工作台，管理所有程式開發用的 AI Agent。** 讓 Claude Code、OpenAI Codex、本機模型、pi 與 AG-UI Agent 並行工作，並透過電腦或手機上的專屬網頁控制台（支援 Entra ID 登入）、Discord 或 Microsoft Teams 與它們對話。由高階模型負責管理，將執行工作交給成本較低的模型，只有真正需要你做決定時才介入。

**[English](../../README.md)** | **[日本語](../ja/README.md)** | **[简体中文](../zh-CN/README.md)** | 繁體中文（台灣） | **[한국어](../ko/README.md)** | **[Español](../es/README.md)** | **[Português](../pt-BR/README.md)** | **[Français](../fr/README.md)**

![Ebi AI Console：由 Claude Opus 擔任管理者，協調使用 Codex 與本機模型的子 Agent](../images/readme/console-family.png)

<sub>本 README 的所有截圖均採用虛構的範例資料。可執行
[`scripts/readme_screenshots.cjs`](../../scripts/readme_screenshots.cjs) 重新產生截圖。</sub>

## [6.3](../releases/v6.3.0.md) 新功能

**你每天早上都向 AI 提出同樣的要求。不妨讓它主動開始。** **🗓 Schedules** 將即將執行的工作、失敗的工作與所有結果集中在同一個畫面，點一下即可回到對應的對話。

![Schedules 畫面：待查看的失敗項目、接下來要執行的工作，以及排程與執行結果](../images/schedules/schedules.png)

- **從範本開始，或直接開口。** 在對話中說「每個工作日上午 9 點彙整新的 Issue」，或將順利完成的一次對話轉為排程。Agent 知道如何操作，所需的技能已內建。
- **每天、指定星期、每隔幾小時或僅執行一次。** 可在同一畫面編輯、暫停、立即執行一次或刪除排程。
- **失敗不會被忽略。** 選單會統計尚未有人查看的失敗項目。
- **也能執行自己的指令。** 不使用 AI 即可定時執行指令碼，包含執行時間上限、重試與日誌。
  [私人工作](../private-jobs.md)。
- **標準工作。** 啟用目標檢查；若你擁有選用的 [Ebi Workspace](../console.md#optional-ebi-workspace) 2.5，也能啟用 **File notes**。
- **不用架設伺服器就能開始。** 電腦保持喚醒時會執行排程，錯過的工作會在稍後補執行一次。若要每天準時執行，請[讓一台電腦保持開機](../always-on.md)。
  [使用指南](../schedules.md)。

## [6.2](../releases/v6.2.0.md) 新功能

**匿名化對話現在也支援 Codex，直接使用你現有的 ChatGPT 帳號登入即可。** 不需要 API 金鑰，也沒有額外帳單。檔案、指令輸出及 Codex 撰寫的程式中出現的名稱，會先在你的電腦上替換，再於回覆中還原。[運作方式與限制](../anonymization.md#codex)。

## [6.1](../releases/v6.1.0.md) 新功能

**你想用最好的模型處理客戶的文件，但客戶名稱不能離開你的電腦。** 只需為某個情境啟用一次 🛡️ 匿名化。在該情境中，每一段 Claude Code 對話送往模型之前，都會先在你的電腦上替換名稱，再於回覆中還原。

![已啟用匿名化的對話：標題列顯示狀態與原因，控制台中則顯示真實名稱](../images/guide/en/anonymize-conversation.png)

- **不僅涵蓋訊息本身。** Agent 讀取的檔案、指令輸出與工具引數也在涵蓋範圍內。你的檔案、指令及控制台仍保留真實名稱。
- **在自己的 CPU 上執行。** 無需 GPU，也不依賴其他服務。只需執行一次
  `ccdb anonymize install` 安裝偵測器（約 3 GB）。
- **每個情境可選擇 On、Off 或 Inherit。** 送出前就能看到狀態與原因。若無法執行匿名化，便不會送出任何資料。[使用指南](../anonymize-contexts.md)。
- **瞭解限制。** 偵測可能漏掉部分名稱，請在字典中加入你已知的名稱。這類對話會停用圖片、PDF 檔案、網頁搜尋、MCP 伺服器及其他後端；Codex 可使用 ChatGPT 帳號登入。[未涵蓋的保護範圍](../anonymization.md#what-it-does-not-protect-1)。

## [6.0](../releases/v6.0.0.md) 新功能

**今天你完成了二十個對話串，其中有幾個讓你更接近真正重要的事？** Agent 讓人可以輕鬆完成許多工作，但其中也可能有些工作無助於實現你在乎的事。使用 [Goals（目標）](../goals.md)，記下你希望在六個月後、幾年後或人生中實現的狀態，確認自己每天是否朝那些目標前進。個別任務不一定要設定目標。

![Goals：過去 7 天與 30 天內有助於目標的對話占比，以及各目標對應的專案、里程碑與下一步行動](../images/guide/en/goals-activity.png)

- **🧭 不用外掛程式就能使用目標。** 儲存目標與達成條件，再選擇 **Plan with AI** 或 **💬 Talk to AI**。從目標發起的對話會持續與該目標連結。無需外掛程式或外部排程器。[僅使用控制台即可開始](../goals.md#start-with-console-alone)。
- **查看現在哪些目標需要你處理。** Goals 與 Secretary 首頁最多顯示三項停滯、逾期或缺少必要資訊的目標，並為每個目標列出原因及一個下一步行動。這些項目由固定規則找出，不需呼叫 AI。[運作方式](../goals.md#see-what-needs-you-now)。
- **🧭 花時間重新檢視自己的目標。** 在不受干擾的畫面中與 AI 重新思考目標本身。AI 每次只問一個問題，並會收到不啟動其他工作的指示。[運作方式](../goals.md#take-time-with-your-goals)。
- **看清自己的注意力花在哪裡。** 連結一份目標筆記，例如使用選用的 [Ebi Workspace](../console.md#optional-ebi-workspace) 製作的筆記，將對話依目標分類，查看 7 天與 30 天的占比，並找出近期完全未受到關注的目標。**Review goals with AI** 會建議本週應專注或暫緩哪些事項，由你決定。
- **⚙️ 標準工作。** 在 **Schedules** 中執行一次或每天執行一次[目標一致性檢查](../routines.md)，不會呼叫任何模型。維運人員可註冊受信任的工作，你則可執行、暫停與重試。[使用指南](../guide/automation.md#built-in-schedules-in-console)。
- **📣 依社群平台設定發文管道。** 可為一篇貼文選擇一種或兩種語言，並為各平台加上自己的指示。[使用指南](../guide/features.md#post-to-social-networks-from-quick-capture)。
- **ℹ️ About this Console** 顯示目前執行的版本、版本說明、使用指南與 Issue 回報表單。其中的 **⏱ Load times** 則顯示開啟控制台花了多少時間，以及哪些 API 路由速度較慢。[使用指南](../console.md#how-long-the-console-takes)。

從 5.x 升級嗎？請閱讀[升級與回復舊版的步驟](../releases/v6.0.0.md#upgrade-from-5x)。

## 為什麼大家使用它

| | |
|---|---|
| 🖥️ **專為管理 Agent 設計的圖形介面** | Ebi AI Console 將每個 Agent 的對話串集中在同一畫面，依「接下來由誰處理」排序。它會提示你的下一步行動，讓你回覆、附加檔案、切換模型、暫停或停止，不必開啟終端機。 |
| 📱 **多種前端介面** | Discord、Microsoft Teams 或專屬網頁控制台，可擇一使用，也能由同一個程序同時提供全部介面。將 Relay 接入團隊的 Teams 租用戶，並使用 Entra ID、Google、任一 OIDC 供應商或通行金鑰登入控制台。 |
| 🔀 **多種 Agent 執行框架** | Claude Code、OpenAI Codex、本機模型、pi CLI 或任何 AG-UI Agent，每個對話可自行選擇，甚至在對話中途切換。對話內容會交接，不會遺失。 |
| 💸 **多 Agent 協作，兼顧成本** | 讓最好的模型擔任管理者，將工作交給採用較低成本或固定費率模型的子 Agent。分類工作交由你擁有的最低成本模型處理。充分運用你已付費訂閱的服務。 |
| 🛡️ **平行工作互不衝突** | 每個工作階段都在自己的 Git worktree 中運作，可以查看其他工作階段的進度，並宣告自己即將使用的資源。十個 Agent 共用同一個儲存庫，工作也不會互相覆寫。 |

---

<a id="whats-new-in-v5"></a>

## 🖥️ Ebi AI Console — 管理 Agent，不必守著終端機

![Focus 檢視：控制台挑出你接下來最該處理的工作，並顯示 Agent 擬好的回覆](../images/readme/console-focus.png)

同時執行多個 Agent 很容易，難的是掌握所有進度。控制台首先回答一個問題：**「我現在該做什麼？」**

- **工作區目標（Workspace goals）** — 在 Focus 使用的同一個輸入框中輸入要求，並選擇目標將任務與之連結。勾選 **AI starts right away**，送出後就會立即開始工作；若不勾選，則儲存為待辦事項。
  在側邊欄的 **⚙️ Settings** 選擇 **Social destinations**，或點選 **Post to social networks** 旁的齒輪。可為各社群平台選擇一種語言或在同一篇貼文中使用兩種語言（例如 **English → Japanese**），也能透過 ✏️ 加入自己的指示。控制台會在各裝置上保留這些設定。
  為特定要求勾選核取方塊，並確認原文、附件數、目的平台、語言與指示。工作開始後，Agent 會透過其既有整合服務發布貼文，請在對話串中查看結果。
  在 **Goals and outcomes** 中，可直接於各目標的成功條件下回答決策卡片。
  在分類軸篩選器中選擇 **All**，即可在 **Unlinked decisions** 查看未連結目標的工作決策。
  在 **Goal tree** 的 **AI review and next steps** 區域選擇 **Reconcile all goals**，確認後會更新每個目標的進度與任務，即使目前只顯示篩選後的部分目標。
  選擇 **Review goals with AI** 並確認，就會使用平常的 AI 額度開始對話。Agent 會檢視最近的工作，建議應優先處理或暫緩哪些事項，並在編輯你的目標筆記前取得核准。工作看板會顯示附日期的報告與對話連結。變更目標筆記後，先前的跨專案報告會被隱藏。若啟用每日檢視，看板也會顯示最多三份近期的每日報告。
  展開 **Dates and focus**，即可查看最多兩個根據日期及既有專注紀錄選出的進行中目標，此過程不會呼叫 AI。
  開啟目標可查看完成條件、截止日期、里程碑及連結的 Workspace 任務。你可以開啟任務的對話串、委派任務、將任務標記為完成或新增任務。
  筆記中指定的儀表板會以連結呈現。7 天及 30 天的統計反映的是與目標連結的對話串占比，而非投入時間或目標完成進度。
- **Focus 檢視** — 由成本較低且不使用工具的模型讀取每個有新活動的對話串，填入優先順序、截止日期、下一步，以及是否需要在特定場所處理（📍 辦公室、家中）。你的下一步會置頂顯示；任何由人手動設定的內容始終優先。
- **Focus 模式** — 🎯 以全螢幕顯示單一對話串，或 🔁 依序處理所有需要你介入的對話串：送出回覆後便會開啟下一個。每個項目都有預估耗時（⚡ 快速／⏱ 短時間／🧘 深度處理），讓你在僅有五分鐘時先完成快速項目。
- **獨立視窗（Pop out）** — 🪟 將一個對話串放在獨立視窗中（例如放在第二個螢幕），主控制台仍可繼續處理其他事項；獨立視窗如同主視窗一樣支援串流輸出與訊息傳送。
- **依接下來由誰處理排序** — ❓ 等待你回答、👀 待審查、📋 你的任務、⚠️ 失敗，以及執行中、閒置、完成。Agent 透過 Relay 回報結果，讓看板保持正確，不需額外提示。若某個回合結束時沒有下一步，系統會追問一次，再送出一張卡片讓你處理。請參閱[回合如何結束](../turn-endings.md)。
- **點一下即可回答** — Agent 需要你介入時會送出決策卡片。選項會明確說明後續行為，也可填入資料（日期、數字等）、勾選多個項目，或自由輸入答案，並附上單行備註。點選即代表完成回答，Agent 不必再次詢問便會繼續。
  你可在對話結尾或情境面板回答；兩處皆會即時顯示正在輸入的備註。
  Relay 會接收所有卡片並修正格式錯誤；Agent 透過 `ccdb-ask` 傳送卡片。[docs/decision-cards.md](../decision-cards.md)。
- **直接在原處操作** — 回覆時附加檔案；直接預覽圖片、Markdown、HTML、CSV 與日誌；自動完成斜線指令與技能名稱；⏸ 暫停、■ 停止及 ▶ 繼續正在進行的工作。
- **及早掌握成本** — 標題列提供 Claude 與 Codex 的 5 小時及每週額度指標，每個對話串也會顯示目前上下文視窗的使用比例（🧠 41%）。
- **立即記下工作** — 寫下任務後，Agent 立即在控制台管理的對話中開始執行，不需聊天應用程式。
- **搜尋、分享與批次完成** — 搜尋對話內容、複製對話串連結、一次將多個對話串標記完成（父對話串完成時其子對話串也會完成）；或針對 Agent 認為已完成的候選項目，以按鍵或滑動手勢在全螢幕中[逐一確認](../console.md#confirming-completion-candidates-one-by-one)。
  也可以[讓 AI 檢查](../console.md#letting-the-ai-check-and-complete)已停止的對話串與候選項目：沒有剩餘工作便標記完成，並說明其他項目尚有哪些工作。
- **[自訂看板頁面（Board pages）](../console-pages.md#board-pages-development-preview)** — 啟用
  **🧪 Development preview → 🧩 Board pages**，即可查看 Agent 或指令碼透過 `PUT /api/pages/{slug}/board` 以 JSON 發布的數字、樹狀結構、文字與連結。
- **[看板式版面（Kanban layout）](../console.md#kanban-layout-development-preview)** — 啟用
  **🧪 Development preview → Kanban**，即可依狀態、區段、專案或目標，將工作清單以欄位呈現，並直接在卡片上完成或暫緩工作。
- **[手機用精簡標題列（Compact phone header）](../console.md#compact-phone-header-development-preview)** — 啟用
  **🧪 Development preview → 📱 Compact phone header**，即可在手機上保留更多空間給清單。
- **[Fluent 2 外觀](../console.md#fluent-2-appearance-development-preview)** — 啟用
  **🧪 Development preview → Fluent 2 appearance**，試用深色、中性色調的配色，讓選取狀態更清楚。
- **[Ask AI](../console.md#ask-ai-a-short-question-without-a-thread-development-preview)** — 啟用
  **🧪 Development preview → Ask AI**，再按 **Alt+Q**，即可提出簡短問題而不開啟新的對話串。
- **[draw.io 圖表](../drawio.md)** — 連結自行架設的 draw.io 編輯器，在控制台中編輯 `.drawio` 檔案，並請對話串中的 AI 修改圖表（開發預覽）。

<img src="../images/readme/console-mobile.png" alt="手機上的控制台" width="260" align="right">

**手機也能使用。** 將控制台加入主畫面，行動裝置版面會讓訊息輸入框方便觸及。在搭車時也可以查看 Agent 的進度，回答目前阻擋它們的那個問題，讓工作繼續進行。

**預設即具安全性。** 控制台絕不在未驗證身分的情況下運作：內建通行金鑰（WebAuthn），另可選擇使用 Microsoft Entra ID、Google 或任一 OIDC 供應商，以及 Cloudflare Access 配合電子郵件地址允許清單登入。
`/console/api` 的 JSON API 是介面契約；內建的網頁用戶端是使用該 API 的其中一端。

控制台是選用功能，若未設定 `CCDB_CONSOLE_PORT` 就不會有任何服務監聽連接埠。也可以將控制台作為唯一的前端介面，不需要 Discord 帳號（請參閱[快速開始](#-快速開始--2-分鐘啟用-console)）。完整指南：[docs/console.md](../console.md)。

<br clear="right">

---

<a id="whats-new-in-v4"></a>

## 📱 多種前端介面 — 在你平常使用的平台與 Agent 對話

在哪裡對話與由哪個 Agent 工作，兩者可以獨立選擇。任一前端可搭配任一 Agent，同一個 Relay 程序也可同時為多種前端提供服務（`CCDB_FRONTENDS=discord,teams,console`），共用工作階段、排程器和 API。

| 前端 × 後端 | Claude Code | OpenAI Codex | 本機（Ollama 等） | pi | AG-UI | Antigravity |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Ebi AI Console** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Discord** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Microsoft Teams** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

- **Ebi AI Console** — 上方介紹的專屬圖形介面，支援電腦與手機。可作為唯一的前端介面，不需要任何聊天平台帳號。
- **Discord** — 每個工作階段有自己的討論串，提供表情符號狀態反應與斜線指令。若使用個人 Discord 伺服器，這是最快開始的方式。
- **Microsoft Teams** — 將 Agent 接入組織的 Microsoft 365 租用戶。由一個小型公開接收端接收 Bot Framework 的活動，再由私人工作階段主機以僅對外連線的方式主動取得資料。因此，執行 Agent 的主機絕不開放供外部連入的連接埠。
  [設定指南](../teams-setup.md) · [安全模型](../teams-relay.md)。
- **Entra ID 登入** — 除了通行金鑰，控制台也支援 Microsoft Entra ID（或 Google、任一 OpenID Connect 供應商、Cloudflare Access）登入，並以電子郵件地址允許清單限制存取。
  [控制台身分驗證](../console.md#optional-sign-in-with-google-entra-id-or-any-openid-connect-provider)。

---

## 🔀 多種 Agent 執行框架 — 在同一個介面中使用各種 Agent CLI

Relay 透過子程序呼叫各 Agent 的**官方 CLI**，因此每個 Agent 仍保有自己的工具、技能、記憶及專案指示。你使用既有的登入狀態；Relay 本身不會接觸 API 金鑰。

- **依對話切換** — 使用 `/backend`、`/model` 及 `/effort`（或回覆框上方的選擇器），從下一個回合起更換 Agent 的設定。模型清單會即時取得，即使某個模型今天早上才發布，不必升級 Relay 也能選用。
- **交接，而非重新開始** — 不同 CLI 的工作階段 ID 無法直接共用，因此切換時 Relay 會將對話紀錄交接給新的 Agent，接續原本的工作。
- **在需要時使用本機模型** — `local` 後端會讓 Codex 使用你自己硬體上的模型。若 CLI 仍會連線至外部伺服器，就會拒絕啟動。透過 `/ollama` 管理模型。
- **安全地向外部模型提問** — 使用 `/ask`，將單一經匿名化、獨立隔離的問題送給外部模型。

詳細資訊：[後端指南](../backends.md) · [本機後端](../local-backend.md) ·
[pi](../pi-backend.md) · [AG-UI](../agui-backend.md) · [向外部模型求助](../escalation.md)。

---

## 💸 多 Agent 協作，兼顧成本

並非每項任務都需要最昂貴的模型。Relay 讓你決定**由哪個模型思考，哪個模型負責執行**：

- **管理者與子 Agent 可個別設定。** 舉例而言，由 Claude Opus 負責的父對話串可拆分工作，並將工作委派給使用 Codex、較小的 Claude 模型或本機模型的子對話串。直接在控制台設定子 Agent 的全域預設值，或依父對話串個別設定。
- **委派的工作進度清楚可見。** 父對話串的 *Delegated work* 面板會顯示各子 Agent 的狀態與最近的回報。你只需與管理者對話，由它協調子 Agent。
- **分散各訂閱服務的使用量。** Claude 和 Codex 有各自的使用額度。讓管理者使用其中一項服務、執行者使用另一項服務，便可同時妥善運用兩個固定費率方案，而非耗盡單一方案。[帳號集區（Account pools）](../account-pools.md) 可以輪替登入帳號，但僅存放該執行個體擁有者自己的帳號，絕不將一個人的對話回合透過另一人的名額執行（[ADR-0013](../adr/0013-keep-the-relay-an-interface-layer.md)）。
- **使用最低成本的模型進行例行整理。** 控制台的分類工作使用目前後端中成本最低的模型（Claude 使用 Haiku，Codex 使用目錄中最便宜的模型），以單次呼叫完成，不使用工具。
- **為排程工作指定模型。** 夜間稽核與摘要可由較小的模型執行，互動式工作則保留使用大型模型。
- **可即時調整並行執行上限**，讓同時執行的 Agent 數量以及帳單維持在你希望的範圍。

```text
Ship storefront v2.0              Claude Opus 5.5     manager: plans, reviews, asks you
 ├─ Implement checkout flow       Codex gpt-6.1-sol   running
 ├─ Write E2E tests               Codex gpt-6.1-sol   running
 ├─ Security review of PR #128    Codex gpt-6.1-sol   done
 └─ Update API reference          Local gpt-oss:120b  waiting for your review
```

---

## 🛡️ 安心地並行工作

每個對話都是獨立且可持續使用的 Agent 工作階段。不論使用哪個後端，Relay 都會為各工作階段提供下列協調機制：

1. **Worktree 隔離** — 每個工作階段都會收到指示，建立獨立的 Git worktree，絕不碰觸主要工作目錄。若 Workspace 以 Git 管理內容，Relay 也會在每個回合結束時[檢查工作階段筆記](../vault-guard.md)。若回合結束時還有新的筆記尚未儲存或交付，同一個 Agent 會自動取得一次繼續工作的機會，完成儲存。對話中不會顯示 Git 警告。
2. **進行中工作階段登錄表** — 各工作階段可查看其他正在執行的工作階段及其位置。
3. **AI Lounge** — 各工作階段共用的交流空間，會在行動前公布自己的意圖，並在重新啟動、強制推送等可能中斷工作的操作前確認狀況。
4. **資源占用登記** — 工作階段會先登記即將碰觸的儲存庫、Issue 或檔案；第二個工作階段若也要碰觸相同資源，便會被擋下，以免重複施工。

```
Thread A (feature)    ──→  Claude Code  (worktree-A)  ─┐
Thread B (PR review)  ──→  OpenAI Codex (worktree-B)   ├─→  #ai-lounge
Thread C (docs)       ──→  local model  (worktree-C)  ─┘    "A: auth refactor in progress"
                                                             "B: PR #42 review done (codex)"
                                                             "C: updating README"
```

此外，還提供定期執行 Agent 工作的**排程器**、在 CI 流程結束前釋出工作階段名額的 **CI 等待機制**、重新啟動後的**啟動恢復機制**、可由指令碼與 CI 建立工作階段並傳送訊息的 **REST API**，以及透過作業系統層級界線隔開 Agent 的**執行環境**（bubblewrap、容器、SSH）。請參閱[功能說明](../guide/features.md)。

---

## ⚡ 快速開始 — 2 分鐘啟用 Console

不需要 Discord、Teams 或機器人權杖，只需使用網頁控制台。你需要 Python 3.12+、
[uv](https://docs.astral.sh/uv/) 以及至少一個已登入的 Agent CLI（`claude`、`codex` 等）。

```bash
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git && cd ebi-agent-chat-relay
uv sync --extra console
printf 'CCDB_FRONTENDS=console\nAPI_PORT=8099\nCCDB_CONSOLE_PORT=8100\n' > .env
uv run ccdb start
```

預設情況下，Agent 會從此 Git 儲存庫的工作目錄啟動，因此也會讀取本專案的開發者指示。若要讓 Agent 在你自己的資料夾工作，請先建立該資料夾，再將 `CCDB_WORKING_DIR=/path/to/folder` 加入 `.env`。

開啟 <http://localhost:8100>，輸入日誌中的一次性設定代碼，註冊通行金鑰，便可寫下第一個任務。也想使用 Discord 嗎？執行 `uv run ccdb setup`，設定精靈會列出你的頻道，並代為寫入 `.env`。
完整操作步驟：**[開始使用](../guide/getting-started.md)**。

---

## 📚 文件

| 指南 | 內容 |
|---|---|
| **[開始使用](../guide/getting-started.md)** | Discord 機器人設定、設定精靈、systemd、自訂 Cog、組態設定、權限模式與 Microsoft Teams |
| **[功能說明](../guide/features.md)** | 並行工作階段、AI Lounge、資源占用登記、工作階段間的轉送、匯入 API、後端切換、帳號集區與沙箱 |
| **[功能參考](../guide/reference.md)** | 所有功能一覽：聊天、協作、排程器、CI/CD、工作階段與安全性 |
| **[自動化、排程器與 REST API](../guide/automation.md)** | GitHub Actions 的應用範例、排程工作、自動升級與 REST API |
| **[排程](../schedules.md)** · [持續執行](../always-on.md) · [私人工作](../private-jobs.md) | 由 AI 或自訂指令自動開始的工作，以及是否需要一台保持開機的電腦 |
| **[架構與背景](../guide/architecture.md)** | 各部分如何搭配、設計理念、測試方式與專案的建置過程 |
| [Ebi AI Console](../console.md) · [後端](../backends.md) · [Teams 設定](../teams-setup.md) | 深入說明 |
| [安全性](../SECURITY.md) · [執行環境](../execution-environments.md) · [ADR](../adr/) | 採用現行設計的原因 |

使用 Discord 作為後端的匯入工作，會以 `ccdb-answer.md` 作為正式的答案附件，並提供內容相同的 `ccdb-answer.txt`，供純文字預覽使用。
無介面模式的 Console 工作則透過輪詢 `result_id` 回傳答案。詳細資訊請參閱[匯入 API 指南](../guide/features.md)。

---

## 🤝 貢獻 — 歡迎人類與 Agent

本專案**由 AI Agent 撰寫、由人類指導**。整個程式碼庫、測試與文件皆由 Claude Code 完成（[建置方式](../guide/architecture.md#how-this-project-was-built)），很適合嘗試使用自己的 Claude Code 或 Codex 參與貢獻。無論是由人類或 Agent 提出的 PR，都一樣受到歡迎。

- 🌱 **第一次提交 PR？** 選擇標示為
  [`good first issue`](https://github.com/ebibibi/ebi-agent-chat-relay/labels/good%20first%20issue)
  或 [`help wanted`](https://github.com/ebibibi/ebi-agent-chat-relay/labels/help%20wanted) 的 Issue。
- 🌍 一直都很歡迎提供 README 與指南的**翻譯**（中文、韓文、西班牙文、葡萄牙文、法文）。
- 🐛 **在 macOS 或 Windows 上執行嗎？** 正式環境在 Linux 上運作，因此你的
  [錯誤回報](https://github.com/ebibibi/ebi-agent-chat-relay/issues/new?template=bug_report.md) 特別珍貴。
- 💡 有**新點子**嗎？請在[功能需求](https://github.com/ebibibi/ebi-agent-chat-relay/issues/new?template=feature_request.md)中提出。

歡迎外部貢獻者提交 PR，**不需要簽署 DCO 或 CLA**；你的貢獻將採用與本專案相同的 MIT 授權。每個 PR 都需關閉一個 Issue，維護者核准後 CI 才會執行，而每次合併皆會自動發布。

只需一個指令即可完成開發環境的設定（`uv sync --dev`）。從 Fork 到發布的完整流程，請參閱 **[CONTRIBUTING.md](../../CONTRIBUTING.md)**。安全性問題請透過[私人回報機制](../../.github/SECURITY.md)處理，而不是開 Issue。

---

## 👤 關於作者

本專案由 **Masahiko Ebisuda**（[@ebibibi](https://github.com/ebibibi)）打造，他曾連續 14 年獲選為 Azure Hybrid & Windows Server 領域的 Microsoft MVP。他的工作方式是把任務委派給一組 AI Agent，而非管理人員，而這套 Relay 正是他每天使用的工具。

- 📺 YouTube：[胡田昌彦 / Windows, Azure, M365, 生成AI](https://www.youtube.com/@ebibibi)（日文，逾 1.1 萬名訂閱者）
- 🌐 網站：[ebisuda.net](https://ebisuda.net)

---

## ⭐ Star 歷史紀錄

若這套 Relay 能幫你省下時間，給它一顆 Star，讓其他人也能發現這個專案。

[![Star History Chart](https://api.star-history.com/svg?repos=ebibibi/ebi-agent-chat-relay&type=Date)](https://star-history.com/#ebibibi/ebi-agent-chat-relay&Date)

*本專案曾命名為 Claude Code Discord Bridge，後改為 Claude & Codex Discord Bridge，請參閱
[ADR-0001](../adr/0001-adopt-ebi-agent-chat-relay.md)。所有既有識別名稱皆可繼續使用：套件名稱仍為 `claude-code-discord-bridge`，指令仍為 `ccdb`。
版本說明：[v6.3.0](../releases/v6.3.0.md) · [v6.2.0](../releases/v6.2.0.md) · [v6.1.0](../releases/v6.1.0.md) · [v6.0.0](../releases/v6.0.0.md) · [v5.1.0](../releases/v5.1.0.md) · [v5.0.0](../releases/v5.0.0.md) ·
[v4.0.0](../releases/v4.0.0.md) · [CHANGELOG](../../CHANGELOG.md)。*

> **免責聲明：** 本專案並非隸屬於 Anthropic 或 OpenAI，亦未獲兩者背書，與兩者沒有任何官方關係。「Claude」和「Claude Code」為 Anthropic, PBC 的商標；「OpenAI」、「Codex」和「ChatGPT」為 OpenAI 的商標。本專案是獨立的開放原始碼工具，透過 Claude Code CLI 與 OpenAI Codex CLI 運作。

## 授權

MIT
