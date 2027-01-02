# 功能参考

← 返回 [README](../README.md) · [功能指南](features.md) · **功能参考** · [快速开始与配置](getting-started.md) · [自动化、调度器与 REST API](automation.md) · [架构与项目背景](architecture.md)

## 功能列表

### 交互式聊天

#### 🔗 会话基础
- **纯聊天模式** — 当 `CHAT_ONLY_CHANNEL_IDS` 包含某频道时，只显示 Claude 的文本回复；工具 embed、思维块、会话开始/完成 embed 和待办列表都被隐藏。权限请求和 `AskUserQuestion` 始终显示。适合有非技术用户围观的公开频道。
- **线程 = 会话** — Discord 线程与 Claude Code 会话 1:1 映射
- **线程一周可见** — ccdb 创建线程时都申请 Discord 最长的自动归档时限（7 天），让仍在处理的对话留在频道线程列表中，避免最后回复一小时后从侧栏消失
- **目标跟踪** — `/goal <condition>` 设置一个完成条件；Claude 持续工作直到满足条件。省略条件即查询状态；传入 `clear` 即取消
- **会话持久化** — 通过 `--resume` 跨消息继续对话
- **跨后端对话交接** — 活跃线程在 Claude 与 Codex 间切换时，从上一后端的本地 JSONL 读取限定长度的纯文本来初始化新原生会话，无需手动总结或复制粘贴
- **Codex 自动恢复** — 若恢复的 Codex 会话在输出前反复断开 WebSocket，ccdb 用限长的旧对话纯文本启动替代会话，排除图像和工具载荷
- **并发会话** — 多个并行会话，限制可配置
- **可调度会话队列** — `MAX_CONCURRENT_SESSIONS` 槽位全满时，等待消息带 **⏫ Run this next** / **⏬ Let others go first** 按钮。从任意频道用 `/queue` 查看运行和等待线程，也可 **⏸ 暂停** 运行线程，释放槽位，在让行的线程结束后自动恢复（同一会话，通过 `--resume`）。无人等待时拒绝暂停。`GET /api/slots` 和 `POST /api/slots/{thread_id}/{prioritize|defer|pause}` 提供相同控制。见 [docs/session-queue.md](../../session-queue.md)
- **停止但不清除** — `/stop` 暂停会话，同时保留它以供恢复
- **会话中断** — 向活跃线程发送新消息会向运行中的会话发送 SIGINT，并以新指令重新开始；无需手动 `/stop`
- **[自动生成对话标题](#自动生成对话标题)** — 设置 `THREAD_AUTO_RENAME=true`，即可为新的 Discord 线程和通过 Console 快速记录创建的对话启用。

#### 📡 实时反馈
- **实时状态** — 表情反应：🧠 思考中，🛠️ 读取文件，💻 编辑中，🌐 网络搜索
- **流式文本** — Claude 工作时中间的助手文本实时显示
- **工具结果 embed** — 实时的工具调用结果，已用时间立即显示（0 秒）并每 5 秒递增；单行输出内联显示，多行输出折叠在展开按钮之后
- **扩展思维** — 推理以剧透标签 embed 显示（点击展开）
- **线程仪表板** — 实时固定 embed，显示哪些线程活跃、哪些在等待；需要输入时 @提及 所有者

#### 🤝 人机协作
- **交互式问题** — `AskUserQuestion` 渲染为 Discord 按钮或下拉菜单；会话以你的回答恢复；按钮在 Bot 重启后仍然有效；需要输入时 @提及 请求者
- **计划模式** — 当 Claude 调用 `ExitPlanMode` 时，Discord embed 会显示完整计划及批准/取消按钮；只有批准后 Claude 才继续；提示时 @提及 请求者；5 分钟超时自动取消
- **工具权限请求** — 当 Claude 需要权限执行某工具时，Discord 显示带工具名称和输入的允许/拒绝按钮；@提及 请求者；2 分钟后自动拒绝
- **MCP Elicitation** — MCP 服务器可通过 Discord 请求用户输入（表单模式：最多 5 个来自 JSON schema 的 Modal 字段；URL 模式：URL 按钮 + 完成确认）；@提及 请求者；5 分钟超时
- **TodoWrite 实时进度** — 当 Claude 调用 `TodoWrite` 时，发布一个 Discord embed 并在每次更新时原地编辑；显示 ✅ 已完成、🔄 进行中（带 `activeForm` 标签）、⬜ 待处理项

#### 📊 可观测性
- **Token 用量** — 会话完成 embed 中显示缓存命中率和 token 数量
- **上下文用量** — 会话完成 embed 中显示上下文窗口百分比（输入 + 缓存 token，不含输出）和距自动压缩的剩余容量；超过 83.5% 时 ⚠️ 警告
- **压缩检测** — 上下文压缩发生时在线程内通知（触发类型 + 压缩前的 token 数）
- **硬停滞通知** — 在无活动（扩展思维或上下文压缩）后发一条线程消息；Claude 恢复时自动重置。阈值因模型而异：标准模型 30 秒，Opus 120 秒（其思考停顿更长）
- **超时通知** — 超时时显示带已用时间和恢复指南的 embed
- **StatusLine 显示** — 当 Claude 配置了 `statusLine`（通过 `/statusline-setup`）时，每次会话后在 Discord 中显示当前状态，作为简洁、始终可见的指示器
- **API 提供方指示器** — 每次会话后，一行 `🔗 API: <provider>` 显示 CLI 实际使用的端点（`Anthropic API (direct)`、`AWS Bedrock`、`Google Vertex AI`、`Azure AI Foundry`，或自定义 base URL），由真实子进程环境推导得出，因此 CLI 环境覆盖也会被反映。始终显示——即使没有配置 `statusLine`。
- **线程收件箱** — 当 `THREAD_INBOX_ENABLED=true` 时，仪表板显示一个持久的 📬 收件箱区：每次会话结束后，Claude 通过一次轻量的 `waiting` 调用对最终消息分类（`done` / `ambiguous` / `claude -p`）；等待你回复的线程在 Bot 重启后仍然保留，并会一直呈现直到你回应

#### 🔌 输入与技能
- **附件支持** — 文本文件自动追加到提示（最多 5 个文件，每个 200 KB / 合计 500 KB；超大文件会被截断并附带提示，而非跳过）；图片通过 `--input-format stream-json` 以 Discord CDN URL 发送（最多 4 × 5 MB）；被 Discord 自动转为文件附件（无 `content_type`）的长粘贴消息，通过基于扩展名的检测处理
- **按需文件发送** — 让 Claude "发给我"或"附上"某个文件，它会把路径写入 `.ccdb-attachments`；Bot 读取该文件，并在会话完成时将其作为 Discord 附件发送。本地指令也可以要求把重要的书面交付物保存为 Markdown 并附上。
- **技能执行** — `/skill` 命令，带自动补全、可选参数、线程内恢复；已安装插件中的技能和中继随附的技能也会被自动发现
- **热重载** — 添加到 `~/.claude/skills/` 的新技能会被自动识别（60 秒刷新，无需重启）

### 并发与协调
- **Worktree 指令自动注入** — 每个会话在触碰任何文件前都被提示使用 `git worktree`
- **自动清理工作树** — 需要 `WORKTREE_BASE_DIR`，未设置仍会发出工作树指令，目录会悄悄堆满。设置后，会话结束时移除工作树，机器人启动时清扫孤立工作树。按 `session/{thread_id}` 分支识别，不依赖目录名，因此带额外标签的工作树（`wt-{thread_id}-obsidian`、`wt-obsidian-{thread_id}`）也在清理范围。存在未提交更改的工作树绝不会被自动移除。
  - 对于已配置的 Git Workspace，如果主检出目录的提交历史中不包含工作树的最新提交，或 Git 无法确认这一点，清理时也会保留没有改动的工作树。仅推送无法通过 [Vault 检查](../../vault-guard.md)。
- **活跃会话注册表** — 内存注册表；每个会话看到其他会话正在做什么
- **AI 休息室** — 共享的"休息室"频道；上下文作为后端专属的系统/开发者指令注入（临时性，绝不在历史中累积），因此长时间会话绝不会触发"Prompt is too long"；会话发布意图、阅读彼此状态，并在破坏性操作前检查；人类将其视为实时活动流
- **跨会话可观测性** — `GET /api/sessions` 列出每个会话（活跃与已存储），带其状态、工作目录和最新休息室笔记；`GET /api/threads/{thread_id}/messages` 读取另一个线程的对话。只读，因此会话可以在编辑前查看——包括那些从未向休息室发消息的会话
- **资源占用** — `POST /api/claims` 在工作开始前预占一个仓库、issue 或文件；请求同一资源的第二个会话会收到 409，并附上持有者的线程、备注和实时状态。建议性且受 TTL 约束（默认 2 小时，最长 24 小时），因此一个已死的会话不会永久锁住资源
- **会话间转发** — `POST /api/threads/{thread_id}/message` 让一个会话在已发生碰撞时对另一个会话说话；`queue` 等待接收方的回合，`interrupt` 对其发送 SIGINT。每次转发都发布到线程中（绝非暗箱通道），并包裹在标记中以免被误认为人类，同时受跳数、重复和突发限制约束，因此两个会话不会陷入死循环。Ebi AI Console 对话（无 Discord 频道）在自己的记录中接收转发，排队与中断的含义不变。控制台投递失败返回 4xx/5xx，不会返回 202
- **自动碰撞检测** — `CollisionWatchCog` 每分钟比较各活跃会话实际写入的文件（从 `Write`/`Edit`/`MultiEdit`/`NotebookEdit` 记录）；在 15 分钟内写入同一文件的两个会话会在 AI 休息室和两个线程中被通报。它能捕捉无人通报的重叠；每对会话每 30 分钟一次告警，且绝不打断运行中的回合
- **协调频道** — `COORDINATION_CHANNEL_ID` 环境变量用作 AI 休息室频道的默认回退（不含单独的 Bot 端生命周期事件）

### 定时任务
- **SchedulerCog** — 基于 SQLite 的任务执行器，带 30 秒主循环
- **计划界面** — Console 中的 **🗓 Schedules** 显示接下来要运行什么、每项计划以及所有结果及其对话；可在那里为 AI 创建、编辑、暂停、运行一次或删除工作（参见[计划](../../schedules.md)）
- **自我注册** — 在对话中提出计划，代理就会通过 `POST /api/tasks` 注册
- **星期与日期** — 按间隔运行、在选定的 `weekdays` 运行，或在 `run_at` 运行一次；一次性工作在启动时即视为已用掉，失败后不会重复
- **每次运行的结果** — `GET /api/tasks/{id}/runs` 列出最近各次运行的结束情况及其对话（参见[计划](../../schedules.md)）
- **暂停提议** — 连续三次运行失败后，Console 中会出现一张卡片，询问是否暂停该定期任务；没有你的点按，不会暂停任何任务（参见[持续失败的任务](../../schedules.md#a-task-that-keeps-failing)）
- **随附技能** — `/relay-schedules` 教代理注册和更改计划，并查明运行失败的原因；无法加载它的后端会读取 `GET /api/skills/relay-schedules`
- **私有任务** — 通过私有的 `*.toml` 文件按时运行你自己的命令，不使用 AI，带有时间限制、重试和每次运行的日志；`ccdb jobs serve` 可在 Console 之外运行它们（参见[私有任务](../../private-jobs.md)）
- **标准任务** — 在 Schedules 界面上开启目标一致性检查，或配合可选的 Ebi Workspace 开启 **File notes**（参见[标准任务](../../schedules.md#standard-jobs)）
- **无需修改代码** — 运行时添加、删除或修改任务
- **启用/禁用** — 无需删除即可暂停任务（`PATCH /api/tasks/{id}`）
- **逐任务指定后端和模型** — 用 `backend` / `model` 固定后端及可选模型，未固定任务仍跟随当前 `/backend` 和 `/model`
- **等待** — `POST /api/waits` 允许会话在 CI 运行时结束本轮，ccdb 轮询探针，完成时恢复线程（跨重启持久化，见 `docs/waits.md`）
- **每一轮之后都有下一步** — 如果一轮结束时既没有卡片、完成候选，也没有任何会恢复线程的事项，会自动追问一次，仍无结果则向你发送卡片（见[一轮如何结束](../../turn-endings.md)）

### CI/CD 自动化
- **Webhook 触发** — 从 GitHub Actions 或任何 CI/CD 系统触发 Claude Code 任务
- **自动升级** — 上游包发布时自动更新 Bot
- **DrainAware 重启** — 重启前等待活跃会话完成
- **预约重启** — `POST /api/restart` 冻结会话队列，待所有运行轮次完成后重启（执行 `CCDB_RESTART_COMMAND`，或关闭机器人由进程管理器重启），再按顺序重放全部排队项。`GET` 查看状态，`DELETE` 取消。见 [docs/session-queue.md](../../session-queue.md)
- **自动恢复标记** — 任何关闭时活跃会话都会自动被标记为待恢复（通过 `AutoUpgradeCog` 的升级重启，或通过 `ClaudeChatCog.save_running_turns()` 的任何其他正常关闭）；重启时 Claude 报告其先前状态，并在恢复任何实现工作前与用户再次确认
- **重启审批** — 可选的升级确认机制。在升级线程用 ✅ 反应或点父频道按钮批准。新消息到来时按钮会重新发到底部保持可见。若等待中机器人关闭，移除按钮并在线程告知请求已失效（重新运行 `/upgrade` 应用该版本）
- **手动升级触发** — `/upgrade` 斜杠命令让授权用户直接从 Discord 触发升级流水线（通过 `slash_command_enabled=True` 选择启用）

### 会话管理
- **内置帮助** — `/help` 显示所有可用斜杠命令和基本用法（临时消息，仅调用者可见）
- **会话同步** — 将 CLI 会话导入为 Discord 线程（`/sync-sessions`）；`/sync-settings` 查看或更改同步偏好（线程样式、时间窗口、最少结果数）
- **会话列表** — `/sessions`，可按来源（Discord / CLI / 全部）和时间窗口过滤
- **线程搜索** — `/search <query>` 按关键词匹配持久保存的线程摘要（开场提示）和工作目录，以便于浏览的嵌入消息显示结果，提供 Discord 深层链接，归档后在侧栏隐藏的线程也能重开。可按 `origin`（Discord / CLI）筛选。加 `body:True` 还可搜索完整本地 Claude 记录（`~/.claude/projects`），包括只出现在对话中途的词。正文命中带匹配片段和 `💬` 标记，无 Discord 线程则提供 `claude --resume <id>` 提示代替链接。其他会话和技能可用 `GET /api/search`（加 `body=1`）同样查询。无需 AI 令牌，在已有数据运行 `LIKE` 查询，安全地对磁盘记录执行 `grep`（绝不用 `shell=True`）
- **会话恢复** — `/resume` 显示最近会话的下拉菜单（最多 25 个）并在新线程中恢复所选会话；可选的 `query` 参数用于关键词搜索（匹配摘要和工作目录）；可选的 `filter=orphaned` 只显示来自已删除线程的会话；可从任何频道或线程使用——始终在配置的主频道中创建新线程
- **恢复信息** — `/resume-info` 显示在终端中继续当前会话的 CLI 命令（仅线程内）
- **清除会话** — `/clear` 重置当前线程的 Claude Code 会话，重新开始而不创建新线程
- **启动恢复** — Discord 和 Console 中被中断的会话在 Bot 重启或崩溃后自动重启；`AutoUpgradeCog`（升级重启）、`ClaudeChatCog.save_running_turns()`（所有其他正常关闭）和崩溃恢复（SIGKILL、内存不足）会自动标记它们，或手动使用 `POST /api/mark-resume`
- **程序化派生** — `POST /api/spawn` 从任何脚本或 Claude 子进程创建新的 Discord 线程 + Claude 会话；线程创建后立即返回非阻塞的 201
- **线程 ID 注入** — `DISCORD_THREAD_ID` 环境变量被传递给每个 Claude 子进程，使会话能够通过 `$CCDB_API_URL/api/spawn` 派生子会话
- **StatusLine 显示** — 如果你的 Claude Code `settings.json` 配置了 `statusLine`，其输出会在每次会话响应后显示在 Discord 中
- **Worktree 管理** — `/worktree-list` 显示所有活跃会话 worktree 及其干净/脏状态；`/worktree-cleanup` 移除孤立的干净 worktree（支持 `dry_run` 预览）
- **运行时模型切换** — `/model-show` 显示当前全局模型和每个线程的会话模型；`/model-set` 无需重启即可为所有新会话更改模型
- **运行时工具权限** — `/tools-show` 显示当前允许的工具；`/tools-set` 打开下拉菜单切换工具开/关；`/tools-reset` 恢复到 `.env` 默认值——全部无需重启
- **上下文用量** — `/context` 显示带可视化进度条的上下文窗口百分比；接近 83.5% 自动压缩阈值时 ⚠️ 警告；临时消息（仅调用者可见）
- **速率限制用量** — `/usage` 显示 Claude API 速率限制利用率，带百分比条以及 5 小时和 7 天窗口的重置倒计时；利用率 ≥ 80% 时 ⚠️ 标记
- **对话回退** — `/rewind` 显示过去用户回合的下拉菜单，并在所选点截断会话 JSONL，移除该消息及其之后的一切，让会话从该回合之前的确切状态恢复；保留 Claude 创建的所有工作文件；当会话跑偏时很有用
- **对话分叉** — `/fork` 将当前线程分支为一个新线程，通过 `--fork-session` 从相同会话状态继续，创建一个真正独立的会话副本；让你探索不同方向而不影响原线程

### 上下文链接
- **创建线程时提供项目链接** — 新线程名称匹配配置项目时，`ContextLinksCog` 发布一组简洁的项目链接（笔记、仓库、仪表板）。对线程名做不区分大小写的子串搜索，取**首个**匹配，请按从具体到宽泛排序
- **零配置** — Cog 始终注册，出现配置文件才工作。读取工作目录的 `context_links.json` 或 `CONTEXT_LINKS_CONFIG` 指定路径。文件缺失或格式错误则停用，不抛异常
- **两种链接** — 普通网址用 `{"label": ..., "url": ...}`，`{"label": ..., "obsidian": "path/to/note.md"}` 根据配置中的 `obsidian_vault` 展开
- **为何有些是按钮，有些是文本** — Discord 链接按钮只接受 `http(s)` 网址，`obsidian://` URI 只能在嵌入消息中显示为文本。将 `CCDB_PUBLIC_API_URL` 设为能把 `/open/obsidian?vault=…&file=…` 用 302 重定向到 `obsidian://` URI 的基础网址即可使用按钮。**ccdb 不提供重定向**，请指向自己的端点

```json
{
  "obsidian_vault": "MyVault",
  "projects": [
    {
      "match": ["ccdb", "discord-bridge"],
      "links": [
        { "label": "Repo", "url": "https://github.com/ebibibi/ebi-agent-chat-relay" },
        { "label": "Notes", "obsidian": "Projects/ccdb.md" }
      ]
    }
  ]
}
```

### 安全性
- **无 shell 注入** — 仅使用 `asyncio.create_subprocess_exec`，绝不使用 `shell=True`
- **会话 ID 验证** — 传递给 `--resume` 前进行严格正则验证
- **标志注入防护** — 所有提示前使用 `--` 分隔符
- **密钥隔离** — Bot token 从子进程环境中移除
- **执行环境** — 运维方选择操作系统隔离边界（`bwrap`、代理自身沙箱、容器或其他主机），用户只能用 `/sandbox` 从运维方的白名单选择。见 [docs/execution-environments.md](../../execution-environments.md)
- **用户授权** — `allowed_user_ids` 限制谁能调用 Claude
- **日志注入防护** — 用户提供的 API 值在写入日志前会被净化（移除换行符）
- **凭据文件不纳入跟踪** — `.gitignore` 涵盖 `.env.*` 以及 `.env`，因为运维人员常把带日期的备份（`.env.bak-…`）放在真实文件旁，每份都有有效的机器人令牌。显式重新纳入 `.env.example`，保持模板受跟踪
- **本地模型后端**（可选） — `/backend local` 使用自有硬件上的模型运行线程。ccdb 使用独立的 CLI 主目录，关闭更新检查和分析，否则本地运行仍会联系供应商。缺少这些设置时拒绝启动，见 [docs/local-backend.md](../../local-backend.md)。通过 Discord 用 `/ollama` 管理运行环境，实际模型就是在此选定的模型，没有环境变量会悄悄覆盖它
- **远程 AG-UI 后端**（可选） — `/backend agui` 把现有 Discord/Teams 会话机制连接到任意 HTTP/SSE AG-UI 代理，保留 ccdb 会话台账、渲染、取消和运维控制。见 [docs/agui-backend.md](../../agui-backend.md)
- **pi 后端**（可选） — `/backend pi` 运行 [pi](https://github.com/earendil-works/pi) CLI，通过一个代理统一接入 Anthropic、OpenAI、Google、GitHub Copilot 和兼容 OpenAI 的本地服务器。pi 非交互模式没有沙箱或审批循环，因此部署环境设置 `CCDB_PI_ALLOW_UNSANDBOXED=1` 前 ccdb 拒绝运行本轮（绝不能按线程设置，否则任意 Discord 用户都能自行授权）。默认拒绝项目内 `.pi/` 的设置、技能和扩展，除非设置 `CCDB_PI_APPROVE_PROJECT=1`。见 [docs/pi-backend.md](../../pi-backend.md)
- **`/ask` — 显式升级求助**（可选） — 向强大的外部模型发送一个匿名、自足的问题，不带项目上下文、文件或工具，再在答复中还原真实名称。工具使用空的*允许*列表（`--tools ""`），避免 CLI 每增加工具都要重写拒绝列表，每次启动前验证隔离。本地评判模型先检查替换是否掩盖问题主体，若是则暂停发送（问“`org-002` 的优缺点”匿名得很彻底却无法回答，可用 `force: true` 覆盖）。见 [docs/escalation.md](../../escalation.md)
- **匿名化网关**（可选） — 在提示送达 Claude 或 Codex 前以稳定别名替换可识别组织的词，答复中再还原。本地模型检查遗漏，默认发现遗漏即阻止发送。设置 `CCDB_ANONYMIZE_POLICY=adopt` 则为报告的词生成别名写入映射表并发送，避免新客户名称阻塞命令直到有人手改规则文件。编写规则文件前关闭。见 [docs/anonymization.md](../../anonymization.md)
- **匿名化对话**（可选） — 本地中继替换 Claude Code 或使用 [ChatGPT 登录](../../anonymization.md#codex)的 Codex 发往模型的所有内容中的名称，包括文件、命令输出和工具参数，并在答复中还原。运行 `ccdb anonymize install` 后在 CPU 上查找名称，无法保护的内容会被拒绝。可在 Console 中按上下文或项目开启，或用 `/anonymize on` 为单个对话开启。见 [docs/anonymize-contexts.md](../../anonymize-contexts.md) 和 [docs/anonymization.md](../../anonymization.md#anonymizing-a-whole-conversation)

---

[功能指南](features.md) · **功能参考** · [快速开始与配置](getting-started.md) · [自动化、调度器与 REST API](automation.md) · [架构与项目背景](architecture.md)

## 自动生成对话标题

设置 `THREAD_AUTO_RENAME=true` 后，中继会在后台请 Claude CLI 生成简短标题。Discord 使用开场消息。Console 使用快速记录框首行生成的标签，即使 Discord 已禁用也是如此。通过 API 明确指定的标题保持不变，除非客户端在创建记录时用 `auto_title: true` 将该标签标记为临时标签。在 Console 中编辑标题会停止自动更新。检测到在 Discord 中手动重命名时，也会停止更新。现有标签会保留：在 Discord 上，只有在该设置启用期间由中继根据人工消息开启的线程才符合条件。

Discord 允许每个线程每十分钟重命名两次，标题与状态标记共用这一限额。限额用完后，建议的标题会被跳过，而标记会等待，稍后再应用。

第一条人工回复会开启一个 15 分钟的窗口。在至少收到三条人工回复且经过 15 分钟后，再有回复就会触发检查，判断主题是否改变。中继会在本地会话数据库中保存最多五段 400 字符的摘录，重启后仍会保留。每次检查都会重置该窗口。如果缺少 CLI、请求失败或主题未变，名称保持不变。标题请求遵循该对话的匿名化策略。Teams 保留其会话卡片。
