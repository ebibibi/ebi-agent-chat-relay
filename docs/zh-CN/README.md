# Ebi Agent Chat Relay

[![CI](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml)
[![CodeQL](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![GitHub stars](https://img.shields.io/github/stars/ebibibi/ebi-agent-chat-relay?style=social)](https://github.com/ebibibi/ebi-agent-chat-relay/stargazers)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**一个工作台，管理所有编码代理。** Claude Code、OpenAI Codex、本地模型、pi 和 AG-UI 代理可以并行工作；你可以通过桌面或手机上的专用 Web 控制台（支持 Entra ID 登录）、Discord 或 Microsoft Teams 与它们交流。让能力更强的模型负责规划，把执行工作交给成本更低的模型，只在需要你判断时介入。

**[English](../../README.md)** | **[日本語](../ja/README.md)** | 简体中文 | **[한국어](../ko/README.md)** | **[Español](../es/README.md)** | **[Português](../pt-BR/README.md)** | **[Français](../fr/README.md)**

![Ebi AI Console：Claude Opus 管理 Codex 与本地模型子代理](../images/readme/console-family.png)

<sub>本 README 中的截图使用虚构示例数据。可运行 [`scripts/readme_screenshots.cjs`](../../scripts/readme_screenshots.cjs) 重新生成。</sub>

## [6.3](../releases/v6.3.0.md) 新功能

**你每天早上都向 AI 提出同样的请求。让它自己开始吧。** **🗓 Schedules** 在一个界面上显示接下来要运行什么、什么失败了以及所有结果，从结果按一下即可打开对应的对话。

![Schedules 界面：需要检查的失败、接下来运行的内容、各项计划及其结果](../images/schedules/schedules.png)

- **从模板开始，或者直接开口。** 在对话中说“每个工作日 9 点汇总新的 issue”，或者把一次进行得顺利的对话变成计划。代理知道怎么做：相应的技能已随附。
- **每天、指定日期、每隔几小时或只运行一次。** 可在同一界面编辑、暂停、立即运行一次或删除。
- **失败不会被埋没。** 菜单会显示尚无人检查的失败数量。
- **也能运行你自己的命令。** 按时运行脚本，带有时间限制、重试和日志，不使用 AI。[私有任务](../private-jobs.md)。
- **标准任务。** 开启目标检查；如果你拥有可选的 [Ebi Workspace](../console.md#optional-ebi-workspace) 2.5，还可以开启 **File notes**。
- **开始使用无需服务器。** 计划在你的电脑处于唤醒状态时运行，错过的工作会在之后运行一次。如果需要每天准时运行，请[让一台电脑保持开机](../always-on.md)。[指南](../schedules.md)。

## [6.2](../releases/v6.2.0.md) 新功能

**匿名化对话现在也支持 Codex，直接使用你已有的 ChatGPT 登录即可。** 无需 API 密钥，也没有单独的账单。文件、命令输出以及 Codex 编写的程序中的名称，会在你的电脑上被替换，并在答复中还原。[工作原理与局限](../anonymization.md#codex)。

## [6.1](../releases/v6.1.0.md) 新功能

**你想用最好的模型处理客户的资料，但客户的名称不能离开你的电脑。** 为一个上下文开启一次 🛡️ 匿名化即可。此后在其中进行的每个 Claude Code 对话，都会先在你的电脑上替换名称，再把内容发送给模型，并在答复中还原。

![已开启匿名化的对话：标题栏显示状态和原因，Console 中显示真实名称](../images/guide/en/anonymize-conversation.png)

- **不只是你输入的消息。** 代理读取的文件、命令输出和工具参数也包括在内。你的文件、命令和 Console 中仍是真实名称。
- **在你的 CPU 上运行。** 不需要 GPU，也不需要其他服务。用 `ccdb anonymize install` 安装一次检测器即可（约 3 GB）。
- **每个上下文可选 On、Off 或 Inherit。** 发送前就能看到状态和原因。如果无法运行，则不会发送任何内容。[指南](../anonymize-contexts.md)。
- **了解局限。** 检测可能漏掉名称，因此请把你知道的名称加入词典。这些对话中不能使用图片、PDF 文件、网页搜索、MCP 服务器和其他后端；Codex 使用其 ChatGPT 登录即可。[它不能保护什么](../anonymization.md#what-it-does-not-protect-1)。

## [6.0](../releases/v6.0.0.md) 新功能

**你今天完成了二十个线程。其中有多少让你离重要的事更近了？** 有了代理，做很多事变得很容易，其中也包括不会通向你在意之处的工作。用 [Goals](goals.md) 写下你希望在六个月后、几年后或一生中实现的状态，并检查每天的工作是否在朝它前进。单个任务不需要目标。

![Goals：过去 7 天和 30 天中服务于目标的对话占比，以及每个目标的项目、里程碑和下一步行动](../images/guide/en/goals-activity.png)

- **🧭 无需插件即可使用目标。** 保存目标和完成条件，然后选择 **Plan with AI** 或 **💬 Talk to AI**。从目标发起的对话会一直与它关联。不需要插件或外部调度器。[仅用 Console 开始](goals.md#仅用-console-开始)。
- **看清哪些目标现在需要你处理。** Goals 画面和 Secretary 主页最多显示三个停滞、已过日期或缺少内容的目标，并为每个目标给出原因和一个下一步。它们由固定规则找出，不使用 AI。[工作原理](goals.md#查看现在需要你处理的目标)。
- **🧭 花时间审视自己的目标。** 在安静的画面中与 AI 一起重新思考目标本身。它一次只问一个问题，并且被要求不启动任何其他工作。[工作原理](goals.md#花时间审视自己的目标)。
- **看清注意力花在了哪里。** 连接目标笔记（例如可选的 [Ebi Workspace](../console.md#optional-ebi-workspace) 提供的笔记），即可把对话归到各目标下，查看 7 天和 30 天占比，并发现完全没有得到关注的目标。**Review goals with AI** 会建议本周专注或放下哪些事项。由你决定。
- **⚙️ 标准任务。** 在 **Schedules** 下，运行一次或每天运行[目标一致性检查](../routines.md)。它不调用任何模型。运维人员可以注册受信任的任务；你可以运行、暂停和重试。[指南](guide/automation.md#console-中的内置定时任务)。
- **📣 按平台设置社交发布目标。** 为每个平台选择一种语言或在一条帖子中使用两种语言，并添加你自己的指示。[指南](guide/features.md#通过快速记录发布到社交网络)。
- **ℹ️ About this Console** 显示正在运行的版本、发布说明、指南和问题反馈表单。
  其中的 **⏱ Load times** 显示打开控制台需要多长时间，以及哪些 API 路由较慢。[指南](../console.md#how-long-the-console-takes)。

从 5.x 升级？请阅读[升级和回滚步骤](../releases/v6.0.0.md#upgrade-from-5x)。

## 为什么使用它

| | |
|---|---|
| 🖥️ **专为代理监督打造的 GUI** | Ebi AI Console 将代理会话集中显示，并按*当前轮到谁处理*排序。你可以查看下一步、回复、附加文件、切换模型、暂停或停止，无需打开终端。 |
| 📱 **多个前端** | Discord、Microsoft Teams 和专用 Web 控制台可以单独或同时使用，共享同一个中继进程与会话。可将中继接入团队的 Teams 租户，通过 Entra ID、Google、任意 OIDC 提供商或通行密钥登录控制台。 |
| 🔀 **多个代理运行环境** | Claude Code、OpenAI Codex、本地模型、pi CLI 或 AG-UI 代理都可按会话选择，并在对话中切换。切换时会交接对话，内容不会丢失。 |
| 💸 **兼顾成本的多代理协作** | 管理代理可把任务分给较便宜或固定费率的子代理；分流使用可用模型中最便宜的一个。管理代理用你最好的模型，充分利用已有订阅。 |
| 🛡️ **并行工作而不互相覆盖** | 每个会话使用独立 Git worktree，并能查看其他会话的工作和占用资源。即使十个代理共用一个仓库也不会覆盖彼此的工作。 |

---

<a id="whats-new-in-v5"></a>

## 🖥️ Ebi AI Console — 监督代理，不必守着终端

![Focus 视图：控制台选出下一步并展示代理拟好的回复](../images/readme/console-focus.png)

同时运行多个代理并不难，难的是跟进它们。控制台首先回答一个问题：**“我现在该做什么？”**

- **Workspace 目标** — 在与 Focus 共用的输入框中填写请求。选择目标即可将任务与之关联。勾选 **AI starts right away** 可在提交时立即开始工作，不勾选则保存为待办事项。在侧边栏的 **⚙️ Settings** 下选择 **Social destinations**，或点击 **Post to social networks** 旁的齿轮。可为每个平台选择一种语言，或在一条帖子中使用两种语言（例如 **English → Japanese**），并用 ✏️ 添加你自己的指示。控制台会记住这些设置，在每台设备上都能沿用。为本次请求勾选发布选项，并在提交前确认原文、附件数量、发布平台、语言和指示。开始工作时，代理会通过已有的集成发布内容。请在线程中查看结果。在 **Goals and outcomes** 中，直接在每个目标的成功标准下回答决策卡。在维度筛选器选择 **All**，即可在 **Unlinked decisions** 查看未关联目标的工作。在 **Goal tree** 中，在 **AI review and next steps** 下选择 **Reconcile all goals**。确认后即可更新所有目标的进度和任务，包括被筛选条件隐藏的目标。选择 **Review goals with AI** 并确认，使用常规 AI 配额开始对话。代理会回顾近期工作，建议优先或推迟哪些事项，修改目标笔记前会征求同意。看板会显示带日期的报告和对话链接。修改目标笔记会隐藏上一份跨项目报告。开启每日回顾后，还会展示最近最多三份日报。展开 **Dates and focus** 可根据日期和已记录的重点查看最多两个活跃目标，无需调用 AI。打开目标即可查看完成标准、截止日期、里程碑和关联的 Workspace 任务。可打开任务线程、委派任务、勾选完成或新增任务。笔记中列出的仪表板会显示为链接。7 天和 30 天的统计显示关联目标的线程占比，不代表耗时或完成进度。
- **Focus 视图** — 低成本模型无需工具即可读取有新动态的线程，填写优先级、截止日期、下一步及是否限制地点（📍办公室、家里）。下一步置顶，手动设置始终优先。
- **专注模式** — 🎯 全屏查看一个线程，或 🔁 依次处理所有需要你的线程，发送后自动打开下一条。每项都有预计耗时（⚡ 快速 / ⏱ 短时 / 🧘 深度），只有五分钟也能先处理快的。
- **弹出窗口** — 🪟 将线程留在独立窗口（例如副屏），主控制台继续处理其他工作。独立窗口同样支持流式接收和发送。
- **按轮到谁处理排序** — ❓ 等你回答、👀 待审查、📋 你的任务、⚠️ 失败、运行中、空闲、已完成。代理通过中继报告结果，无需额外提示即可保持看板准确。如果一轮结束时没有下一步，中继会追问一次，仍无结果则向你发送卡片。见[一轮如何结束](../turn-endings.md)。
- **一键回答** — 代理需要你时会发送决策卡，可选明确说明后果的选项、填写日期或数字等值、多选或自由回答，也可加一行备注。点一下就是完整答复，代理直接继续。可在对话末尾或状态面板回答，两处同步显示正在输入的备注。中继接收所有卡片并修复格式错误，代理通过 `ccdb-ask` 发送。详见 [docs/decision-cards.md](../decision-cards.md)。
- **就地操作** — 带附件回复，内嵌预览图片、Markdown、HTML、CSV 和日志，自动补全斜杠命令和技能，⏸ 暂停、■ 停止和 ▶ 恢复工作。
- **提前掌握成本** — 页眉显示 Claude 和 Codex 的 5 小时及每周配额，每个线程显示上下文窗口占用率（🧠 41%）。
- **随手记录任务** — 写下任务，代理立即在控制台管理的对话里开始工作，无需聊天应用。
- **搜索、分享、批量完成** — 搜索对话内容、复制线程链接、一次完成多个线程（完成父线程也会完成子线程）；也可以全屏[逐个确认](../console.md#confirming-completion-candidates-one-by-one)代理认为已完成的工作，用按键或滑动操作。还可以[让 AI 检查](../console.md#letting-the-ai-check-and-complete)已停止的线程和完成候选：它会完成没有遗留事项的线程，并说明其余线程还剩什么。
- **[看板页面](../console-pages.md#board-pages-development-preview)** — 打开 **🧪 Development preview → 🧩 Board pages**，查看代理或脚本通过 `PUT /api/pages/{slug}/board` 以 JSON 发布的数字、树状图、文本与链接。
- **[Kanban 布局](../console.md#kanban-layout-development-preview)** — 打开 **🧪 Development preview → Kanban**，按状态、分区、项目或目标分列查看工作列表，并直接在卡片上完成工作或设置稍后提醒。
- **[手机紧凑页眉](../console.md#compact-phone-header-development-preview)** — 打开 **🧪 Development preview → 📱 Compact phone header**，让列表在手机屏幕上占用更多空间。
- **[Fluent 2 外观](../console.md#fluent-2-appearance-development-preview)** — 打开 **🧪 Development preview → Fluent 2 appearance**，试用选中项更清晰的中性深色配色。
- **[Ask AI](../console.md#ask-ai-a-short-question-without-a-thread-development-preview)** — 打开 **🧪 Development preview → Ask AI**，然后按 **Alt+Q**，无需新建线程即可提出简短问题。
- **[draw.io 图表](../drawio.md)** — 连接你自行托管的 draw.io 编辑器，即可在控制台中编辑 `.drawio` 文件，并让线程中的 AI 进行修改（开发预览）。

<img src="../images/readme/console-mobile.png" alt="手机上的控制台" width="260" align="right">

**手机也能用。** 将控制台安装到主屏幕，移动布局让输入框触手可及。坐车时也能查看代理，回答卡住它们的问题，让工作继续。

**默认安全。** 控制台始终要求身份验证。开箱即用的通行密钥（WebAuthn），可选 Microsoft Entra ID、Google 或任意 OIDC 提供商登录、Cloudflare Access 和邮箱白名单。`/console/api` 下的 JSON API 定义接口契约，内置 Web 客户端只是调用方之一。

控制台可选，未设置 `CCDB_CONSOLE_PORT` 就不会监听。也可只启用它，无需 Discord 账号（见[快速开始](#-快速开始--两分钟启动控制台)）。完整指南见 [docs/console.md](../console.md)。

<br clear="right">

---

<a id="whats-new-in-v4"></a>

## 📱 多前端 — 在你常用的地方与代理交流

聊天地点和执行工作的代理可独立选择。任意前端都能搭配任意代理，一个中继进程能同时服务多个前端（`CCDB_FRONTENDS=discord,teams,console`），共享会话、调度器和 API。

| 前端 × 后端 | Claude Code | OpenAI Codex | 本地（Ollama 等） | pi | AG-UI | Antigravity |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Ebi AI Console** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Discord** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Microsoft Teams** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

- **Ebi AI Console** — 上图的桌面和手机专用 GUI。可以单独使用，无需聊天账号。
- **Discord** — 每个会话一个线程，支持表情状态反馈和斜杠命令。个人服务器最快的入门方式。
- **Microsoft Teams** — 把代理接入组织的 Microsoft 365 租户。小型公开接收端接收 Bot Framework 活动，私有会话主机仅通过出站连接拉取，运行代理的机器无需开放入站端口。[设置指南](../teams-setup.md) · [安全模型](../teams-relay.md)。
- **Entra ID 登录** — 除通行密钥外，控制台支持 Microsoft Entra ID（或 Google、任意 OpenID Connect 提供商、Cloudflare Access），仅限白名单地址。[控制台身份验证](../console.md#optional-sign-in-with-google-entra-id-or-any-openid-connect-provider)。

---

## 🔀 多运行环境 — 一个界面，多个代理 CLI

中继以子进程调用**官方 CLI**，各代理保留自己的工具、技能、记忆和项目指令。使用已有登录，中继接触不到 API 密钥。

- **按对话切换** — `/backend`、`/model` 和 `/effort`（或回复框上方的选择器）从下一轮起切换代理。实时发现模型列表，今天早上刚发布的模型也可直接选，无需升级中继。
- **交接对话** — CLI 之间无法通用会话 ID，切换时中继会将对话记录交给新代理继续处理。
- **按需使用本地模型** — `local` 后端让 Codex 连接自有硬件上的模型，若 CLI 仍会回连外部服务则拒绝启动。用 `/ollama` 管理模型。
- **安全对外提问** — `/ask` 向外部模型发送一个经过匿名化、隔离的问题。

详见[后端指南](../backends.md) · [本地后端](../local-backend.md) · [pi](../pi-backend.md) · [AG-UI](../agui-backend.md) · [升级求助](../escalation.md)。

---

## 💸 多代理并行，并兼顾成本

并非所有任务都需要最贵的模型。中继让你决定**哪个模型思考，哪个模型动手**：

- **分别配置管理代理和子代理。** 例如用 Claude Opus 的父对话拆解工作，委派给运行 Codex、较小 Claude 模型或本地模型的子线程。在控制台全局或按父线程设置子线程默认值。
- **委派工作随时可见。** 父线程的 *Delegated work* 面板显示各子线程状态和最新报告。你与管理代理对话，由它协调子线程。
- **分摊订阅负载。** Claude 与 Codex 配额独立，管理和执行各用一个，可并行利用两份包月订阅，避免耗尽其中一份。[账号池](../account-pools.md)可轮换登录，但仅限实例所有者自己的账号，绝不能用他人的席位处理某人的请求（[ADR-0013](../adr/0013-keep-the-relay-an-interface-layer.md)）。
- **最便宜的模型处理日常事务。** 控制台分流使用后端最便宜的模型（Claude 用 Haiku，Codex 用目录中最便宜的模型），单次调用，无需工具。
- **为定时任务指定模型。** 夜间审计和摘要可用小模型，交互工作继续用大模型。
- **实时调整并发上限**，控制运行中的代理数量和费用。

```text
Ship storefront v2.0              Claude Opus 5.5     manager: plans, reviews, asks you
 ├─ Implement checkout flow       Codex gpt-6.1-sol   running
 ├─ Write E2E tests               Codex gpt-6.1-sol   running
 ├─ Security review of PR #128    Codex gpt-6.1-sol   done
 └─ Update API reference          Local gpt-oss:120b  waiting for your review
```

---

## 🛡️ 安心并行会话

每次对话都是隔离、持久的代理会话。无论后端如何，中继都会注入协调指令：

1. **工作树隔离** — 要求每个会话创建 git worktree，绝不碰主工作目录。对于使用 Git 管理的 Workspace，中继还会在每轮结束时[检查会话笔记](../vault-guard.md)。如果某一轮留下了未保存或未交付的新笔记，中继会让同一代理自动继续一次，完成保存。对话中不显示 Git 警告。
2. **活跃会话登记表** — 会话能看到还有谁在运行、在哪里工作。
3. **AI Lounge** — 共享休息室，会话在行动前通报意图，重启或强制推送等有影响的操作前先查看消息。
4. **资源占用** — 会话先申请占用将处理的仓库、issue 或文件，第二个会话会被拒绝，避免重复劳动。

```
Thread A (feature)    ──→  Claude Code  (worktree-A)  ─┐
Thread B (PR review)  ──→  OpenAI Codex (worktree-B)   ├─→  #ai-lounge
Thread C (docs)       ──→  local model  (worktree-C)  ─┘    "A: auth refactor in progress"
                                                             "B: PR #42 review done (codex)"
                                                             "C: updating README"
```

另外还有处理周期任务的**调度器**、让出会话槽位直到流水线结束的 **CI 等待**、重启后的**启动恢复**、供脚本和 CI 创建会话与发送消息的 **REST API**，以及为代理提供操作系统级隔离的**执行环境**（bubblewrap、容器、SSH）。见[功能指南](guide/features.md)。

---

## ⚡ 快速开始 — 两分钟启动控制台

无需 Discord、Teams 或机器人令牌，只用 Web 控制台即可。需要 Python 3.12+、[uv](https://docs.astral.sh/uv/) 和至少一个已登录的代理 CLI（如 `claude` 或 `codex`）。

```bash
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git && cd ebi-agent-chat-relay
uv sync --extra console
printf 'CCDB_FRONTENDS=console\nAPI_PORT=8099\nCCDB_CONSOLE_PORT=8100\n' > .env
uv run ccdb start
```

代理默认在此检出目录中启动，因此也会读取本项目的开发者指令。要让它们在你自己的文件夹中工作，请创建该文件夹，并在 `.env` 中添加 `CCDB_WORKING_DIR=/path/to/folder`。

打开 <http://localhost:8100>，输入日志中显示的一次性设置码，注册通行密钥，写下第一个任务。也想用 Discord？运行 `uv run ccdb setup`，向导会列出频道并写入 `.env`。完整步骤见 **[快速开始与配置](guide/getting-started.md)**。

---

## 📚 文档

| 指南 | 内容 |
|---|---|
| **[快速开始与配置](guide/getting-started.md)** | Discord 机器人设置、设置向导、systemd、自定义 Cog、配置、权限模式和 Teams |
| **[功能指南](guide/features.md)** | 并行会话、AI Lounge、资源占用、会话转发、摄取 API、后端切换、账号池与沙箱 |
| **[功能参考](guide/reference.md)** | 聊天、协作、定时任务、CI/CD、会话管理和安全功能 |
| **[自动化、调度器与 REST API](guide/automation.md)** | GitHub Actions 示例、定时任务、自动升级和 REST API |
| **[计划](../schedules.md)** · [保持运行](../always-on.md) · [私有任务](../private-jobs.md) | 自动开始的工作：交给 AI 的工作、你自己的命令，以及是否需要一台一直开机的电脑 |
| **[架构与项目背景](guide/architecture.md)** | 架构组成、设计理念、测试、本项目的构建方式 |
| [控制台](../console.md) · [后端](../backends.md) · [Teams 设置](../teams-setup.md) | 深入指南 |
| [安全](../SECURITY.md) · [执行环境](../execution-environments.md) · [ADR](../adr/) | 设计决策与安全信息 |

通过 Discord 摄取时，保留 `ccdb-answer.md` 作为正式答复附件，并附上内容相同的 `ccdb-answer.txt` 供纯文本预览。无头控制台则通过轮询 `result_id` 返回答复。详见[摄取 API 指南](guide/features.md)。

---

## 🤝 贡献 — 欢迎人类与代理

本项目**由 AI 代理编写，人类指导**。全部代码、测试和文档均出自 Claude Code（[构建过程](guide/architecture.md#本项目的构建方式)），很适合尝试用自己的 Claude Code 或 Codex 参与贡献。人类和代理提交的 PR 同样受欢迎。

- 🌱 **首次提交 PR？** 选择带 [`good first issue`](https://github.com/ebibibi/ebi-agent-chat-relay/labels/good%20first%20issue) 或 [`help wanted`](https://github.com/ebibibi/ebi-agent-chat-relay/labels/help%20wanted) 标签的 issue。
- 🌍 始终欢迎**翻译** README 和指南（中、韩、西、葡、法语）。
- 🐛 **在 macOS 或 Windows 上运行？** 生产环境使用 Linux，你的[错误报告](https://github.com/ebibibi/ebi-agent-chat-relay/issues/new?template=bug_report.md)非常宝贵。
- 💡 **有想法？** 请提交[功能请求](https://github.com/ebibibi/ebi-agent-chat-relay/issues/new?template=feature_request.md)。

欢迎外部 PR，**无需签署 DCO 或 CLA**，贡献与项目同用 MIT 许可证。每个 PR 关闭一个 issue，维护者批准后运行 CI，每次合并都会自动发布。

一条命令（`uv sync --dev`）即可完成设置。从 fork 到发布的流程见 **[CONTRIBUTING.md](CONTRIBUTING.md)**。安全问题请走[私密报告渠道](../../.github/SECURITY.md)，不要提 issue。

---

## 👤 作者

项目由 **Masahiko Ebisuda**（[@ebibibi](https://github.com/ebibibi)）创建。他连续 14 年获 Azure Hybrid & Windows Server 领域 Microsoft MVP，日常把工作委派给 AI 代理团队，无需管理人员。这款中继就是他每天使用的工具。

- 📺 YouTube：[胡田昌彦 / Windows、Azure、M365、生成式 AI](https://www.youtube.com/@ebibibi)（日语，订阅人数超过 1.1 万）
- 🌐 网站：[ebisuda.net](https://ebisuda.net)

---

## ⭐ Star 历史

如果这个中继为你节省了时间，欢迎给项目一个 Star，帮助更多人发现它。

[![Star History Chart](https://api.star-history.com/svg?repos=ebibibi/ebi-agent-chat-relay&type=Date)](https://star-history.com/#ebibibi/ebi-agent-chat-relay&Date)

*项目曾名 Claude Code Discord Bridge，后改为 Claude & Codex Discord Bridge，详见 [ADR-0001](../adr/0001-adopt-ebi-agent-chat-relay.md)。兼容标识仍为 `claude-code-discord-bridge` 包名和 `ccdb` 命令。发布记录：[v6.3.0](../releases/v6.3.0.md) · [v6.2.0](../releases/v6.2.0.md) · [v6.1.0](../releases/v6.1.0.md) · [v6.0.0](../releases/v6.0.0.md) · [v5.1.0](../releases/v5.1.0.md) · [v5.0.0](../releases/v5.0.0.md) · [v4.0.0](../releases/v4.0.0.md) · [CHANGELOG](../../CHANGELOG.md)。*

> **免责声明：** 本项目与 Anthropic 或 OpenAI 无隶属或官方关联，也未获其认可。“Claude”和“Claude Code”是 Anthropic, PBC 的商标，“OpenAI”、“Codex”和“ChatGPT”是 OpenAI 的商标。本项目是对接 Claude Code CLI 和 OpenAI Codex CLI 的独立开源工具。

## 许可证

MIT
