# Console 中的目标

代理整天都在完成工作，人很容易一直忙碌，却错过真正重要的事。Goals 帮你检查这一点。写下你希望在六个月后、几年后或一生中实现的状态，再看看每天的工作是否在朝它前进。单个任务不需要目标：直接在对话中提出即可。

一个实用的节奏是每周花十分钟：看看哪些目标得到了关注，决定接下来专注什么，并放下对任何目标都没有帮助的事。只用 Console，就能保存目标以及从目标发起的对话。把其他对话归到目标下、7 天和 30 天占比以及 AI 审查，需要[连接目标笔记](#连接可选的-workspace)。

![连接目标笔记后的 Goals：过去 7 天和 30 天中服务于目标的对话占比，以及每个目标的项目、里程碑和下一步行动](../images/guide/en/goals-activity.png)

<sub>本页所有截图均使用虚构示例数据。可运行
[`scripts/docs_screenshots/run.sh`](../../scripts/docs_screenshots/run.sh) 重新生成。</sub>

| | 仅用 Console | 连接目标笔记 |
|---|---|---|
| 目标保存位置 | Console 设置数据库 | 你选择的 Markdown 笔记 |
| 保存、编辑目标并标记为已达成 | ✅ | ✅（编辑笔记） |
| Plan with AI、Talk to AI、关联对话 | ✅ | ✅ |
| 把其他对话归到目标下 | — | ✅ 按你的选择、项目、父线程或上下文 |
| 7 天和 30 天占比、被忽视的目标 | — | ✅ |
| AI 审查优先级、目标树、里程碑 | — | ✅ |
| 是否需要插件或调度器 | 否 | 否。一个装有 Markdown 笔记的文件夹就够了；[Ebi Workspace](../console.md#optional-ebi-workspace) 可以提供 |

## 打开并设置目标

选择菜单顶部的 **🧭 Goals**，按 **g → o**，或访问 `/#goals`。旧链接 `/#page/goals-preview` 和浏览器保存的偏好仍然有效。URL 未指定视图时，Console 会打开你设为首页的看板。未设置或该看板不可用时，会打开 Goals。

### 仅用 Console 开始

1. 在 **Console goals** 下选择 **＋ Add goal**。输入你希望在几个月或几年内实现的状态，以及如何判断已经实现。例如，“办公室的 IT 不需要我也能运转”的完成条件是“我休假两周，没有人需要打电话找我”。

   ![Add goal 表单：标题和完成条件](../images/guide/en/goal-add.png)
2. 选择 **Save**。使用此 Console 的任何人都能查看和编辑这些目标。保存不会启动 AI 工作。重启后重新打开 Goals，会在 Console 设置数据库中看到相同的记录。

   ![三个 Console 目标，每个都有 Edit、Mark achieved、Talk to AI 和 Plan with AI](../images/guide/en/goals-console.png)
3. 选择 **Plan with AI** 并确认，即可用常规权限和配额开始对话。提示词包含标题和完成条件，并要求先提出计划再行动。此指令不会限制工具。

   ![Plan with AI 打开一个对话，提出计划并等待批准](../images/guide/en/goal-plan-thread.png)

   如果有自己的问题或指令，请使用 **💬 Talk to AI**。你的消息会连同标题和完成条件一起发送。

   ![Talk to AI：写下关于该目标的问题并开始对话](../images/guide/en/goal-talk.png)

   展开目标（▸）即可查看并重新打开关联的对话。

   ![展开的目标列出从它发起的对话](../images/guide/en/goals-console-linked.png)
4. 用 **Edit** 修改记录。满足条件后确认 **Mark achieved**。**Reopen** 可撤销该更改。如果操作已过时，请刷新后重试。

看板最多支持 100 个 Console 目标（含已完成的目标），标题最多 160 个字符，完成条件最多 480 个字符。每个目标最多显示十个关联对话。升级时请保留设置数据库。不需要 Workspace、笔记库、调度器或 Board pages 预览。

将目标标记为已达成后，如需检查是否还有未完成的工作，请在 Automation 中运行
[目标一致性检查](../routines.md#check-a-goal-without-starting-ai)。

### 连接可选的 Workspace

已有的 Console 目标保留在自己的区域。连接笔记不会复制或合并它们。以下各节介绍基于笔记的目标。

设置 Ebi Workspace，输入[目标笔记](../console.md#goals)在库中的路径。**＋ Add goal** 会写入该笔记。要按领域筛选，请在笔记开头按目标编号分组。
每个 `###` 标题就是一个目标。**Done when**、**Due**、**Metric** 和 **Projects** 行按标签读取。

![目标笔记：每个标题是一个目标，带有 Done when、Due、Metric 和 Projects 行](../images/guide/en/note-viewer.png)

```markdown
> **Axes** Work (1, 2), Leisure (3)
```

重新编号后请核对分组。选择 **All** 即可再次查看 AI 总报告。

## 定义完成条件

排在前面的 **Goals and outcomes** 按笔记顺序列出目标。即使有指标，也会显示你写的完成条件。选择 **Open** 查看全文。在详情面板中选择 **Edit**，填写条件，再选 **Save changes**。更改截止日期会替换整个字段，包括备注。

![来自目标笔记的 Goals and outcomes，位于 AI review and next steps 下方](../images/guide/en/goals-note-board.png)

如需帮助，选择 **Open** → **Refine with AI**，AI 会在新对话中列出修改前后的文本。指标含 `?` 时，可用 **Review metric with AI**。在对话中批准修改。

## 委派工作并跟踪进度

目标上的 **💬 Talk to AI** 会为它打开一条空白消息。发送问题或指令，即可开始与该目标关联的对话。如果书写期间看板刷新，草稿仍可发送。

Goals 和 Focus 共用一个输入框。选择工作区或保留自动分配设置。还可以置顶任务、添加附件和选择目标。在 Goals 和 Focus 之间切换时，输入框会保留草稿、附件和所选目标。如不再希望关联任务，请在提交前取消选择目标。

勾选 **AI starts right away** 即可开始工作，不勾选则保存为待办事项。按 Ctrl+Enter（Mac 上按 ⌘+Enter）提交。提交失败时，草稿会保留在输入框中，方便重试。
Focus 中的每一行都会显示所属目标，并提供更改目标的选择器。

![Focus：输入框和每个对话及其目标](../images/guide/en/focus-goals.png)

在对话顶部指定目标，选 **No goal** 停止自动分配，或选 **Automatic** 恢复按项目等规则分配。在各目标的完成条件下或 **Unlinked decisions** 中回答决策卡。

![打开的目标：完成条件、下一里程碑、项目和下一步行动](../images/guide/en/goal-detail.png)

打开目标中的 **Projects and decisions** 查看里程碑和未完成的任务。用 **Check or delegate** 编辑近况或请求，再选 **Send to AI** 启动项目对话。确认 **Check with AI** 后，AI 会在新对话中核对日志和对话记录。能确定所属项目时才显示 **Open milestone note**。

**Next actions** 突出显示三项任务。展开 **more · by project** 并选择一个项目，即可操作其余任意一行。列表较长时，用 **Next** 和 **Previous** 翻页。你可以在每一行更改截止日期、确认完成或打开已有的对话。如果编辑期间原始数据已变更，请刷新页面。

新建对话时，🧑 表示只请 AI 做准备，⏳ 表示请 AI 起草提醒，其他任务可交给 AI 执行。标明由本人处理的 🧑 优先。这些指令用于指导 AI 的行为，不会改变工具权限。本人完成工作后，请将原任务标记为已完成。Secretary 将未完成的任务分为已逾期、今天、未来七天以及更晚或无截止日期四组。

## 切换布局

对于基于笔记的目标，默认使用[目标树](../adr/0042-build-the-goal-tree-from-the-workspace-folders.md)。在活动工具下方用 **Use flat list** 或 **Use goal tree** 更改共享布局。切换视图会保留笔记、文件夹元数据和现有链接。明确调整位置时，可能会向文件夹的 `AGENTS.md` 或 `status.md` 写入一行 `goal:`。

原有的 `console.preview.goal_tree` 设置和 `/console/api/preview/goal-tree` 端点仍然有效。明确设置 `CCDB_CONSOLE_GOAL_TREE=1` 会强制使用目标树。否则以保存的开/关选择为准。没有保存的选择时，`CCDB_CONSOLE_GOAL_TREE=0` 会选择平铺布局。要撤销强制布局，请取消设置该变量，重启后选择所需视图。

## 解读数字

点击计数查看运行中的对话、本周完成的对话（按周一以来更新过的已完成对话估算）或待决策卡。**Thread activity and tools** 显示过去 7 天和 30 天内你发过言的对话中关联目标的比例。这些数字不能反映工时或完成度。
在 **Projects and conversations** 下，每个目标会显示过去 7 天和 30 天内你发过言的对话数、仅由 AI 推进的对话数以及里程碑进度。
显示 **You 7d 0 · 30d 0** 的目标完全没有得到你的关注：请决定是开始、暂停还是放弃它。

使用可选的[本地导入工具](../../examples/monthly/README.md)后，目标详情中的 **Monthly results** 按来源显示每月实绩，还可显示目标线。展开月份可查看覆盖时段和各项数值。能读取目标的人都能看到实绩。

## 更新进度和任务

在目标树中，在 **AI review and next steps** 下选择 **Reconcile all goals**。确认后开始更新。更新范围涵盖所有目标，包括被筛选条件隐藏的目标。AI 会根据日志、对话和代码仓库更新工作区笔记。更新期间，选择 **Open goals reconciliation** 可在同一对话中跟踪进展。

如需仅更新某个维度、上下文或文件夹，请在对应行选择 **Update** 并确认。

## 复核优先级

在 **Manage goals**（建议不可用时为 **AI review and next steps**）中确认 **Review goals with AI**，即可用常规 AI 配额启动跨项目审查。AI 查阅记录并提出目标笔记修改建议。在该对话中批准、拒绝或要求修订。AI 会核对授权并在该对话中编辑笔记。

看板显示 Console 对话中供展示的报告及时间。修改笔记后，旧的总报告会隐藏。每日跟进报告按时间从新到旧最多显示三份。如果某个对话最近 40 条消息中没有适合展示的答复，请查看原对话。

默认折叠的 **Dates and focus** 最多列出两个进行中的目标。优先显示七天内截止或建议开始的目标，其次是已记录的重点，最后是已逾期的目标。若下一里程碑的名称含 `7 consecutive days`，请从截止日倒推，含截止日当天。请核实工作是否已经开始。

若自动分流可用且选择了 **While open**，打开 Goals 时，即使筛选了显示内容，也会使用同一 AI 和常规配额一并审查所有活跃目标。AI 会收到标题、重点、完成条件、日期和限制、指标摘录（含当月截至目前的观测数据）、即将到来的里程碑以及每个目标最多三项相关任务的摘录。建议和分析时间会保留在内存中，直到重启。审查默认为手动。已保存的偏好优先。列表上方显示当前可见的第一条建议。建议不会自动执行。等待期间或建议不可用时，看板会显示记录。设置 `CCDB_CONSOLE_GOAL_ADVICE=0` 可关闭建议。

选择 **Discuss suggestion**，即可在开始与目标关联的对话前编辑消息。如果输入时建议刷新了，只要讨论的目标没变，仍可发送编辑后的消息。

如果建议消失或目标发生变化，表单显示 **Not sent**，草稿仍会保留在对话框中。请在关闭对话框前复制草稿。查看最新的建议和目标，如果仍可选择 **Discuss suggestion**，请再次选择该选项并粘贴草稿。

### 选择审查时间

打开 **AI review and next steps** 中 **Review now** 旁边（或第一条建议下方）的 **Review settings**。设置适用于整个 Console，重启后仍然有效。

![Review settings：自动审查模式、间隔、开始时间和后台触发条件](../images/guide/en/goals-review-settings.png)

**While open** 会在查看时检查是否需要审查，通常每 24 小时一次。**Off** 仅允许手动审查。**On · background** 即使在浏览器关闭时也会使用常规 AI 配额。选择 15 分钟至 24 小时的间隔，也可按服务器当地时间设置每日开始时间。请切换到定期建议要使用的语言后再保存。首次后台检查会在下一轮 Workspace 扫描时进行，通常在一分钟内。自动模式下，审查失败或结果不完整时会在 15 分钟后重试。

在后台模式下，还可以在 Console 中完成关联对话或回答关联决策卡后触发审查。一分钟内的事件会合并处理。审查使用最新记录和事件类型，不转发回答正文。**Last review** 显示上次获得完整结果的时间。**Next review** 显示计划开始时间，可能因操作而提前。**Review now** 跳过等待间隔，若已有审查在进行，则共用该次审查。审查不会启动工作或编辑笔记。

### 告知 AI 有哪些变化

在活跃目标上使用 **Share an update**，替换带日期的最新动态（最多 500 个字符）并重新审查。清空后保存即可删除。此文本在当前 Console 内共享，保存在其设置中，并会用于今后对该目标的审查。笔记库不会被修改。

要处理记录本身，请选择 **Open → Related notes and AI**。可打开目标笔记、项目状态笔记或上下文的 AGENTS.md。在查看器中选择 **Ask AI** 并发送消息，即可开始以该笔记为背景的对话。也可以在从该笔记发起的对话中继续交流。

## 启用每日跟进

即使 **Board pages** 已关闭，仍能使用 Goals。系统不会自行启动定时任务。要使用可选的每日跟进功能，请选择目标树布局，在开发者预览中启用 **Board pages**，并在已设完成条件且符合要求的目标上确认 **Enable daily follow-up**。每日调查和起草使用常规权限与配额。切换到平铺列表或关闭 Board pages 会暂停运行。
