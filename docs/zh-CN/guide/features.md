# 功能指南

← 返回 [README](../README.md) · **功能指南** · [功能参考](reference.md) · [快速开始与配置](getting-started.md) · [自动化、调度器与 REST API](automation.md) · [架构与项目背景](architecture.md)


### 交互式聊天（移动端 / 桌面端）

在任何能运行 Discord 的地方使用 Claude Code _或_ OpenAI Codex——手机、平板或桌面。每条消息创建或继续一个线程，与持久化的 AI 会话一一对应。随时用 `/backend claude` 或 `/backend codex` 切换后端——可按线程切换，也可全局设为新的默认值。

### 并行开发

同时打开多个线程。每个线程都是独立的 AI 会话——Claude Code 或 Codex——拥有自己的上下文、工作目录和 git worktree。常见用法：

- **功能开发 + 同步审查**：在一个线程用 Claude 开发功能，同时 Codex 在另一个线程审查 PR。
- **多人协作**：不同团队成员各有自己的线程（以及各自偏好的后端）；会话通过 AI 休息室互相了解动态。
- **安全实验**：在线程 A 尝试某种方案，同时线程 B 保持稳定代码。
- **在两种 AI 上 A/B 同一提示**：用相同任务启动两个线程，一个用 `/backend claude`，一个用 `/backend codex`，然后并排比较两者的 diff。

### 定时任务（SchedulerCog）

在对话中提出定期或一次性的工作（例如“每个工作日 9 点汇总新的 issue”），或通过 REST API 注册，无需修改代码、无需重新部署。代理已被告知如何用 `POST /api/tasks` 注册，并会告诉你下次运行的时间。任务存储在 SQLite 中。

每次运行都会保留结果：状态、对话，以及失败时的原因。可通过 `GET /api/tasks/{id}/runs` 读取。一次性工作在启动时即视为已用掉，因此失败或中断的运行不会被意外重复。参见[计划](../../schedules.md)。

在 Console 中，**🗓 Schedules** 在一个界面上显示接下来要运行什么、什么失败了以及所有结果。你可以在那里用模板或进行得顺利的对话为 AI 创建工作。你自己的命令也可以按时运行，不使用 AI：参见[私有任务](../../private-jobs.md)。只有在电脑处于唤醒状态且中继正在运行时，工作才会运行：参见[让计划持续运行](../../always-on.md)。

当定期任务连续失败三次时，Console 会显示一张卡片，询问是否暂停该任务。只有你点按后，任务才会暂停。Discord 和 Teams 不显示此卡片。参见[持续失败的任务](../../schedules.md#a-task-that-keeps-failing)。

```
/skill name:goodmorning         → runs immediately
Claude calls POST /api/tasks    → registers a recurring or one-time task
SchedulerCog (30s master loop)  → fires due tasks automatically
```

### 等待 CI 而不占用槽位（WaitWatcherCog）

监视流水线的轮次会占着并发槽位空等。会话可注册**等待项**（例如 `gh pr checks 12` 这样的探针命令）并结束本轮。ccdb 重跑探针（不用 shell、模型或槽位），完成、超时或持续失败时携结果恢复线程。适用于 GitHub、Azure Pipelines 和任何有状态命令的系统，无需 webhook 或公网入口。见 [docs/waits.md](../../waits.md)。

```
Claude calls POST /api/waits    → registers the probe, ends its turn
WaitWatcherCog (15s loop)       → runs due probes
probe says done                 → "[WAIT FINISHED]" continuation in the same thread
```

### CI/CD 自动化

通过 Discord webhook 从 GitHub Actions 触发 Claude Code 任务。Claude 自主运行——读取代码、更新文档、创建 PR、启用自动合并。

```
GitHub Actions → Discord Webhook → Bridge → Claude Code CLI
                                                  ↓
GitHub PR ←── git push ←── Claude Code ──────────┘
```

**实际案例：** 每次推送到 `main`，Claude 分析差异，更新英文 + 日文文档，创建双语 PR，并启用自动合并。零人工干预。

### 会话同步

已经在直接使用 Claude Code CLI？通过 `/sync-sessions` 将现有终端会话同步到 Discord 线程。它会回填最近的对话消息，让你无需丢失上下文即可从手机继续 CLI 会话。

### AI 休息室（AI Lounge）

一个共享的"休息室"频道，所有并发会话在此通报自己、阅读彼此的更新，并在破坏性操作前进行协调。

每个会话在系统或开发者指令中接收一次休息室规则（Claude 用 `--append-system-prompt`，Codex 用 `developer_instructions`），整个对话期间逐字节不变，保持提示缓存有效。轮次间变化的内容（近期休息室消息、其他活跃会话及其工作目录、压缩后的保护规则）以简短的 `<relay-context>` 块加到本轮消息前，采用增量方式：新会话收到完整快照，恢复轮次只收未读消息及有变化的会话列表。斜杠命令消息不附加此块，增量留到下一条。

```bash
# Sessions post their intentions before starting:
curl -X POST "$CCDB_API_URL/api/lounge" \
  -H "Content-Type: application/json" \
  -d '{"message": "Starting auth refactor on feature/oauth — worktree-A", "label": "feature dev"}'

# Read recent lounge messages (also injected into each session automatically):
curl "$CCDB_API_URL/api/lounge"
```

**简短发言，200 字符，一两行。** 每条休息室消息都会注入随后启动的每个会话，所有会话共同承担长度成本。只发*在做什么*或*改了什么*。根因分析、已合并 PR 列表和经验教训写入 PR 或仓库文档，便于日后检索。会话结束留言也受同样限制。

超长仅提示，仍会**完整**保存（截断可能丢掉唯一关键的一句）。`POST
/api/lounge` 额外返回 `hint` 字段告知发帖者长度及下次应省略什么。仅靠提示规则容易被忽略，所以 API 也会提醒。

休息室频道同时也是人类可见的活动流——在 Discord 中打开它，一眼即可看到每个活跃的 Claude 会话当前正在做什么。

**休息室与协调 API 的分工。** 有了下文跨会话端点，*查询*运行者、阅读其他线程、锁定资源分别用 `GET /api/sessions`、`GET /api/threads/{id}/messages` 和 `POST /api/claims`，结果准确，连没发过言的会话也能发现。休息室负责结构化调用无法表达的内容：**无特定对象的广播**（“正在重启机器人”“发布 v3.2.0”）和**事前通报意图**。把它当公告栏，别当数据库。

**Discord 镜像可选（开/关）。** 代理之间通过数据库支持、注入每个会话提示的休息室交流。镜像到 Discord 频道是单独提供给人的便利功能，由一项设置控制：

- **开** — 将 `COORDINATION_CHANNEL_ID`（或 `lounge_channel_id`）设为某频道，休息室消息就会同步过去供人查看。
- **关** — 留空。休息室和各协调 API 照常工作，只少了 Discord 消息流。配置的频道日后被删除时，镜像会检测到并在本次进程剩余时间内自行停用（数据库休息室不受影响）。

因此没人阅读频道的部署关闭镜像也没有损失。

### 跨会话可观测性

一条休息室笔记只能告诉某个会话"另一个线程存在"。下面这两个只读端点让它可以真正去查看——这样两个从同一任务出发的会话就能发现重叠，而不是各自埋头猛冲。

```bash
# Who else is alive, where are they working, what did they last announce?
curl "$CCDB_API_URL/api/sessions?exclude_thread=$DISCORD_THREAD_ID"

# Read that thread's actual conversation
curl "$CCDB_API_URL/api/threads/1529338965000192110/messages?limit=30"
```

`/api/sessions` 合并三个来源：`sessions` 表（created_at、工作目录、后端）、内存注册表（每个活跃会话*此刻*正在做什么），以及每个线程最新的休息室笔记。当某个会话有一个回合正在进行时，它会以 `"state": "running"` 出现——包括那些根本没有向休息室发过任何消息的会话，而这恰恰是最需要它的时刻。没有正在执行回合的已保存对话会显示为 `"state": "history"`；这表示它是可恢复的历史记录，并不表示代理正在等待工作或用户输入。会话本身没有 Discord token，因此由 Bot 执行读取，端点则保持在 localhost 控制平面上。

### 资源占用（Resource Claims）

可观测性告诉会话冲突*已经发生*。而占用可以从源头预防——无需读取、无需协商、无需 LLM 往返。会话占用它即将处理的对象；下一个请求同一对象的会话在做任何工作之前就会被拒绝。

```bash
# Before starting: claim it
curl -X POST "$CCDB_API_URL/api/claims" \
  -H "Content-Type: application/json" \
  -d '{"resource": "repo:ccdb#issue-123", "thread_id": "'$DISCORD_THREAD_ID'", "note": "fixing the parser"}'
# 201 {"status": "acquired", ...}

# A second session asking for the same resource:
# 409 {"status": "held", "claim": {"thread_id": ..., "note": "fixing the parser",
#      "holder_state": "running", "holder_thread_name": "..."}}

# When done
curl -X DELETE "$CCDB_API_URL/api/claims?resource=repo:ccdb%23issue-123&thread_id=$DISCORD_THREAD_ID"
```

占用是**建议性的**——在 git 或文件系统层面没有任何强制机制——并且每个占用都带有 TTL（默认 2 小时，最长 24 小时），因此一个已死掉的会话不会永久锁住某个资源。409 响应体会报告持有者是否仍在运行，调用方据此决定是等待、转做其他事，还是用 `force=true` 接管。资源名称是自由格式并会被规范化（大小写和空白），因此 `repo:ccdb` 和 `Repo: CCDB` 是同一个占用。

休息室提示会告诉每个会话在开始前占用、在完成后释放。

### 会话间转发（Session-to-Session Relay）

可观测性让会话看见同伴；占用让它们互不干扰。而当两个会话已经发生碰撞时，它们需要真正对话——并且其中一个需要停下来。

```bash
curl -X POST "$CCDB_API_URL/api/threads/<their_thread_id>/message" \
  -H "Content-Type: application/json" \
  -d '{"text": "I started this at 13:02 on branch fix/parser and already pushed 3 commits.",
       "from_thread": "'$DISCORD_THREAD_ID'", "mode": "queue", "hop": 0}'
```

`on_message` 会忽略任何 Bot 写入的内容——正是这道防护阻止了 Bot 自言自语——因此转发改走这个端点，方式与 `/api/spawn` 相同。

- **`mode: "queue"`**（默认）等待接收方当前回合结束。
- **`mode: "interrupt"`** 会对进行中的回合发送 SIGINT，因此"立即停止"能在几秒内送达。它可能让接收方丢失尚未提交的工作，因此仅保留给真正的冲突使用。
- 转发的文本在到达 Claude 之前会**发布到线程中**，因此围观的人类能看到整个 AI 之间的交流。转发绝不是暗箱通道。
- 每条消息都被**包裹在一个标记中**，标明发送线程并声明它不是来自人类——一条未标记的指令会被当作所有者亲自撰写而照办。

真正的风险是循环（两个会话相互回答，无限消耗令牌并彼此打断）。防护机制分别衡量不同风险：

- **声明的转发链：** 最多 2 跳，禁止发给自己。
- **重复消息：** 同一发送者发给同一接收者的文本经空白规范化后相同，60 秒内拦截。不同的后续指令或发给其他执行者的相同指令可立即发送。
- **密集往来：** 每对会话在滚动一分钟内双向合计 20 条。重置 `hop` 或改文字也不能绕过，其他会话对独立计数。
- **发送洪峰：** 跨接收者每滚动一分钟上限 120 条，作为紧急上限，不是只有五条消息的协调配额。

排队和中断请求共享额度。发送前在任何异步查询之前预留容量，分派失败释放。Discord 接受表示已调度投递任务，此后失败仍计数。防护机制只在内存保存文本指纹，跨所有发送者和会话对清除过期状态。限制仅在进程内生效，重启重置。

拒绝时返回 429，含 `error` 和稳定的 `reason`（`duplicate`、`pair_burst`、`sender_burst`、`hop_limit`、`invalid_hop` 或 `self_send`）。临时拒绝还带 `retry_after_seconds` 和 `Retry-After` 头。因跳数或发给自己而遭到的拒绝没有倒计时，不要原样重试。没有强制绕过方式。规则检测重复与突发，不判断消息语义重要性。

休息室提示还给会话一条决胜规则，让对话收敛而不是以互相客气告终：谁有提交或 PR 就胜过仍在调查的一方；否则较早启动的会话继续；平局归线程 ID 较小者。退让的一方先推送自己的分支，并交接它所了解到的内容。

### 自动碰撞检测

休息室和占用都依赖会话*主动说出*某件事。而这个机制能捕捉到无人通报的重叠，其依据是会话*实际做了什么*：如果两个活跃会话在 15 分钟内写入了同一个文件，那么无论谁提没提，它们都在做同一件事。

`EventProcessor` 记录每次写入型工具调用（`Write`、`Edit`、`MultiEdit`、`NotebookEdit`）的路径；`CollisionWatchCog` 每分钟比较各活跃会话之间的这些集合一次。

> 为什么用文件路径而不是工作目录：在单用户主机上，每个会话往往都从同一个家目录启动，因此 `working_dir` 相等会把每一对会话都标记出来，毫无意义。而共享同一个*被编辑的文件*几乎绝不是巧合。读取被刻意忽略——两个会话读取同一文件很正常，会淹没信号。

发现重叠时，监视器会发布：

- 在 **AI 休息室**中发一行，它会以零 token 成本注入每个会话的下一个回合，且不打断任何东西；以及
- 在**每个发生碰撞的线程**中发一条消息，指明对方、共享的文件，以及能解决它的端点。

它绝不会转发进一个运行中的会话——仅凭怀疑就抢占一个回合，代价会比碰撞本身更大。是否升级由会话自己决定，使用上面的转发端点。每一对会话最多每 30 分钟通报一次，因为每分钟重复一次的警告，是所有人都学会忽略的警告。

自动启用；在两个会话真正重叠之前，它始终保持休眠。

### 程序化会话创建

从脚本、GitHub Actions 或其他 Claude 会话创建新的 Claude Code 会话，无需 Discord 消息交互。

```bash
# From another Claude session or a CI script:
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Run security scan on the repo", "thread_name": "Security Scan"}'
# Returns immediately with the thread ID; Claude runs in the background
```

**延迟启动 (`auto_start=false`)** — 打开一个对话并发布种子消息，但不启动代理。用户回复时代理才会启动。在 Discord、Console 和 Teams 上，代理都会先收到回复，然后收到种子消息，后者会标明是背景信息而非指令。种子消息最多包含 80,000 个字符；超出部分会被截断，并告知代理。在 Discord 上，超过单条消息上限的种子消息会分成多条发布，并最多读回首条人工回复之前的 40 条消息。中继在 Teams 上如何保留该帖子，见 [Teams](../../teams.md)。在有人回复之前，该对话会标记为 `❓`，并附有一张询问是否开始工作的卡片。

```bash
# Post a notification; the agent starts when the user replies
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Good morning! Here is your daily summary: ...",
    "thread_name": "Morning Briefing",
    "auto_start": false
  }'
```

这适用于通知型工作流（如每日简报、CI 告警），你希望预先展示信息，让用户决定是否与代理互动。

**将请求者加入线程（`user_id`）** — 机器人创建的线程起初无人关注，只在频道列表等人查找。传入 Discord `user_id`，ccdb 会在首条消息前将用户加入线程，使其出现在已加入列表，从第一行就能看见。

```bash
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Triage the failing nightly build",
    "thread_name": "Nightly Triage",
    "user_id": 123456789012345678
  }'
```

`user_id` 不是正整数属于调用错误，返回 400。Discord 添加成员失败只影响可见性，会被忽略，已创建线程并启动 Claude 的请求绝不会因此报失败。

**区分代理发起的线程（`🤖`）** — 派生线程看起来和人在频道发言创建的线程一样，Discord 不支持逐线程颜色或徽章，只能用标题。ccdb 在调用者选择的名称前加标记，`{"thread_name": "Nightly Triage"}` 变成 **🤖 Nightly Triage**，保留原措辞且在频道列表一目了然。标记不会重复添加，达到 100 字符上限时也保留（裁尾不裁头）。用 `CCDB_SPAWN_THREAD_MARKER` 自定义，空字符串关闭。`/fork` 和会话恢复由人发起且已有前缀（`🔀`、`▶`），保持不变。

**识别子线程*归属*（`parent_thread_id`）** — 只有一个发起者时一个标记就够，多个会话同时派生时，频道列表里满是雷同的 `🤖` 标题，看不出层级。传入调用线程，双方获得相同的两字符**家族代码**，由线程 ID 推导（无需分配，持有 ID 即可重算）：

```bash
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Triage the failing nightly build",
    "thread_name": "Nightly Triage",
    "parent_thread_id": '$DISCORD_THREAD_ID'
  }'
```

- 子线程：**🤖K2 Nightly Triage**
- 父线程首次派生时改名一次：**🌳K2 自身标题**
- 子线程再派生时保留两个标记：**🤖K2 🌳P9 …**，是 K2 的孩子，也是 P9 的根
- 两个线程都收到一行互链，双向均可一键跳转

关联也会记录，管理多个分支的会话无需解析标题。`GET /api/sessions` 为每个线程报告 `parent_thread_id`、`family` 和 `children`。改名、互链和记录均尽力执行，父线程已归档或超过 Discord 每十分钟两次的改名限制，只影响装饰，不影响派生。`CCDB_SPAWN_PARENT_MARKER` 可更改 `🌳`（留空禁用），与 `CCDB_SPAWN_THREAD_MARKER` 对应。

**接收子线程报告（`notify_parent`）** — 派生时加 `"notify_parent": true`，子线程每次标为 `candidate`、`done`、`waiting`、`review` 或 `action` 时，中继会自动在父线程排入简报（标题、状态、查看结果的位置）。`queue` 投递让空闲父线程启动一轮，忙碌时则在当前轮次后读取，父线程可核查结果、追加任务并给用户一份汇总，无需人工逐个转达。只沿派生时中继记录的关联投递。标记无变化或 10 分钟内重复同一状态不会再报。每个子线程最多报告 `CCDB_NOTIFY_PARENT_MAX_PER_CHILD` 次（默认 10），防止父子无限互唤。所有报告经过与 `/api/threads/{id}/message` 相同的转发防护。默认关闭，设置 `CCDB_NOTIFY_PARENT_DEFAULT=1` 可为所有指定父线程且未显式设 `false` 的派生启用。

**父线程模式（默认多代理协作）** — 开启后线程自动充当管理者，把大型工作拆给子线程（派生时带上自己的 `parent_thread_id`），查询、改单个文件等几分钟的小事自己做，跟踪每个子线程的进度、CI 和失败，最后在原线程向人汇报一次。人只与父线程交谈。控制台可逐对话切换（“👪 Parent mode”：开 / 关 / 跟随默认），导航栏“👪 Parent mode default”设置部署默认值和上限。线程提示新增“Parent mode”一节，派生默认 `notify_parent: true`（显式 `false` 仍优先）。`/api/spawn` 会返回 `429` 拒绝派生，条件是父线程已有 `max_children` 个未完成子线程（成为候选、完成或由人关闭即算完成）。子线程不跟随默认，作为执行者收到不得再派生的指令，因此除非明确为某子线程开启，否则树只有一层。运维方开启前默认关闭，`CCDB_PARENT_MODE_DEFAULT=1` 设置初始默认值，`CCDB_PARENT_MODE_MAX_CHILDREN` 设置初始上限（默认 5，范围 1–50）。控制台保存值均优先。[目标会话](../goals.md#花时间审视自己的目标)不受父线程模式影响，将其指定为父线程时 `/api/spawn` 返回 `409`。控制台 API：`GET/POST /console/api/defaults/parent-mode`（`{"enabled", "max_children"}`）及 `GET/POST /console/api/items/{id}/parent-mode`（`{"mode": "on"|"off"|"default"}`）。

**同一家族同一问题只用一张卡** — 多个子线程向人问同一件事时，父线程可用一张卡解决。先列出家族未答卡片（`GET /api/threads/{id}/decisions?family=1`），发送自己的卡，再用 `POST /api/threads/{id}/decisions/{key}/covers` `{"request_ids": [...]}` 覆盖子卡。只能覆盖直接或间接派生的线程卡片，否则整次调用被拒。被覆盖的卡关闭（`close_reason` `bundled:<card id>`），从所有面板消失。用户在控制台或通过秘书回答父卡时，每个被覆盖的子线程都会收到相同答案，注明来自合并卡。父线程以相同键重写卡片时保留覆盖关系。父线程模式会告诉代理何时这样做。

Claude 子进程会以环境变量形式接收 `DISCORD_THREAD_ID`，因此一个运行中的会话可以派生子会话来并行工作。

**管理者会话（内置技能）** — 上述端点提供机制，[`skills/relay-thread-manager`](../../../skills/relay-thread-manager/SKILL.md) 教代理如何用它们工作：何时拆分、如何编写自足的任务说明、通过 `/api/sessions` 的亲缘关系跟踪执行者、在跳数和速率限制内转发追加任务、对照实际 PR 或提交验证报告、交由人判断，以及用 `✅` 结束整棵树。只用普通 `curl`，Claude Code 与 Codex 用法相同。将目录复制或符号链接到代理技能目录即可安装：

```bash
ln -s "$PWD/skills/relay-thread-manager" ~/.claude/skills/relay-thread-manager   # Claude Code
ln -s "$PWD/skills/relay-thread-manager" ~/.codex/skills/relay-thread-manager    # Codex
```

然后请线程“把任务分给三个执行线程并汇报结果”。

线程工作看起来已完成时，代理告知用户可关闭线程并调用 `POST /api/threads/{thread_id}/candidate`（旧 `/done` 效果相同），在标题前加 **🏁**，表示完成候选。这只是一项提议，默认情况下，只有当人将线程完成（✅，控制台 Done），或要求控制台[让 AI 检查并完成](../../console.md#letting-the-ai-check-and-complete)已结束的线程时，线程才会关闭，因此仅凭标记绝不会让未完成请求从列表消失。人再次回复时标记自动移除。`CCDB_CANDIDATE_THREAD_MARKER` 更改 `🏁`（空值同时禁用标记与指令），`CCDB_DONE_THREAD_MARKER` 更改人工的 `✅`。

也可允许附有证据（交付物、验证、范围）的候选在 ccdb 确认没有等待项、决策请求或未完成子线程后自动关闭。绝不会仅因时间流逝而关闭，也不适用于发送、发布或付款。对于使用 Git 管理的 Workspace，[Vault 检查](../../vault-guard.md)也可能阻止候选自动关闭。如果某一轮留下了未保存或未交付的新笔记，中继会让同一代理自动继续一次，完成保存。对话中不显示 Git 警告；笔记合入之前，候选保持开启。自动完成默认关闭，见[基于证据的自动完成](../../auto-complete.md)。

任何一轮都不会让线程停在没有下一步的状态。如果一轮结束时既没有卡片、完成候选，也没有任何会恢复线程的事项，中继会向代理询问一次接下来做什么，仍无结果则向你发送卡片。中继绝不会自行将线程标为完成。此功能默认开启，`CCDB_SETTLE_TURNS=0` 可关闭。见[一轮如何结束](../../turn-endings.md)。

将来有定时任务发消息的线程（用 `thread_id` 注册的后续任务或 `ScheduleWakeup`）在等待期间标题前显示 **⏰**，让会自行恢复的线程不显得被遗忘。调度器每次循环依据任务表核对标记。一次性任务触发或任务禁用、删除时消失，与 `✅` 并存时排在其后，自动改名也保留。有活跃等待（`POST /api/waits`）的线程同样显示 **⏰**，直至等待结束或取消。`CCDB_SCHEDULED_THREAD_MARKER` 更改 `⏰`（空值禁用）。

与 `✅` 同一位置在轮次停止时指明轮到谁：**❓** 表示等你回答，有未答的 AskUserQuestion 或代理需要你决策而调用了 `POST /api/threads/{thread_id}/waiting`；**⚠️** 表示本轮出错。一次只显示一个结果标记（`✅` / `❓` / `👀` / `📋` / `⚠️`），始终位于 `⏰` 前，你下次回复即清除。并非由你发起的轮次（例如等待的结果）会[保留该标记，除非情况有变](../../turn-endings.md#turns-nobody-started)。每条消息都可能变化的状态（如运行中）仍用表情反应。Discord 每线程每十分钟仅允许改名两次，因此标题只放持续超过一轮的状态。遇到限制时端点在数秒内返回 `202 {"status": "queued"}`，限流解除后自动改名，期间请求会合并，只再改一次到最新状态，不重放过期状态。`CCDB_WAITING_THREAD_MARKER` 和 `CCDB_ERROR_THREAD_MARKER` 可更改 `❓` 和 `⚠️`（空值禁用）。

按需要你做的事细分“轮到你”，频道列表也就成了待办清单：**❓** 回复即可（问题、选择、是否继续），**👀** 有交付物待审查（`POST /api/threads/{thread_id}/review`），**📋** 有只能由你在聊天外完成的任务，如界面手动操作、登录/MFA、审批、付款（`POST /api/threads/{thread_id}/action`）。代理在本轮结束时选一项，与 `✅` / `⚠️` 共用唯一的结果位置。`CCDB_REVIEW_THREAD_MARKER` 和 `CCDB_ACTION_THREAD_MARKER` 更改 `👀` 和 `📋`（空值禁用）。

### 带结果检索的认证外部摄取 (`/api/ingest`)

`POST /api/ingest` 是供不受信任的外部客户端（浏览器扩展、移动快捷方式、webhook）使用的**经身份验证、支持附件的会话创建接口**。与 `/api/spawn`（可信、本机）不同，它需要专用 `ingest_token`（设置 `CCDB_INGEST_TOKEN`，独立于 `api_secret`），可携带 base64 附件，写入 `{working_dir}/ingest/{thread_id}/` 供新会话读取。创建真正的 Discord 线程，整个交互可观察。

**用 Entra ID 替代共享令牌。** 设置 `CCDB_INGEST_ENTRA_TENANT_ID`、`CCDB_INGEST_ENTRA_CLIENT_ID` 和 `CCDB_INGEST_ENTRA_ALLOWED_OIDS` 后，相同路由（`/api/ingest*`、`/api/teams/sync/*`）也接受 `Authorization: Bearer <Entra ID v2 access token>`。使用租户签名密钥验证令牌（仅 RS256）。`iss`/`tid` 必须对应租户，`aud` 对应应用（客户端 ID 或 `api://<client ID>`），`scp` 必须包含 `CCDB_INGEST_ENTRA_SCOPE`（默认 `access_as_user`），`oid` 必须在白名单中，即使同一租户其他成员的有效令牌也会被拒绝。静态令牌仍可并用。在应用注册中公开 `access_as_user` 范围，客户端请求 `api://<client ID>/access_as_user`。

会话是**交互式**的（可持续回复的真实 Discord 线程），仍能通过程序获取最终答复。配置结果检索后（由 `setup_bridge()` 自动接入），响应包含 `result_id`，通过 `GET /api/ingest/{result_id}` 轮询最终答复。创建线程的 Discord 摄取会将同一答复作为 `ccdb-answer.md`（正式答复载荷）以及逐字节相同的 `ccdb-answer.txt` 纯文本附件，供预览 Markdown 不保留换行的客户端使用。无头控制台不派生 Discord 线程，仅通过 `result_id` 轮询返回答复。完整往返流程：发布线程和附件 → 等待 → 读取正式答复文件或轮询结果 → 写回自己的系统（如 Teams 线程），Discord 保留历史。

```bash
# Post work (optionally with attachments); returns immediately
curl -X POST "$CCDB_API_URL/api/ingest" \
  -H "Authorization: Bearer $CCDB_INGEST_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"content": "Summarize this thread and draft a reply",
       "attachments": [{"filename": "thread.txt", "data": "<base64>"}]}'
# → {"status": "spawned", "thread_id": "…", "result_id": "ab12…", "attachments_saved": 1}

# Poll for the final reply
curl "$CCDB_API_URL/api/ingest/ab12…" -H "Authorization: Bearer $CCDB_INGEST_TOKEN"
# → {"status": "done", "result": "…", "error": null, "thread_id": "…", "thread_name": "…"}
```

**为创建的内容加标签（`tags`）。** 加入 `"tags": ["monthly-report"]`，线程便在 Ebi AI Console 看板带上这些标签，`tag:monthly-report` 这样的已保存视图可准确列出集成创建的线程。标签为单词（字母、数字、`. _ : / -`），转为小写，最多 20 个，非法标签会在派生前返回 `400`。Teams Channel Exporter 答复草稿请求自动加 `teams-exporter` 标签，见 [docs/console.md](../../console.md#saved-views-and-the-filter-language)。

该端点为可选启用：未配置 `ingest_token` 时，`POST` 返回 `503`。结果检索不可用时，`POST` 仅省略 `result_id`，`GET /api/ingest/{id}` 返回 `503`——派生行为在其他方面不变。请求体和附件**不会**持久化到结果存储中（只存储状态、最终文本和线程 ID）；结果上限为 200 条。

#### Teams 答复草稿从 P0 开始

来自 Teams Channel Exporter 的请求（由固定请求封装识别，见 `claude_discord/teams_exporter.py`）代表 Teams 中有人正等待答复。线程一创建就在控制台看板列为 **P0**，直接写入项目自身的优先级，自动分流不改动，你仍可降低优先级。模型永远不会将其归为已完成。无控制台则不执行此操作。

#### 收到 Zip 包即解压

客户端可将整个线程的文件打成一个 `.zip`，满足每请求 20 个附件和 50 MB 的上限。ccdb 解压到同级 `<name>_files/` 目录，把成员路径交给会话替代压缩包，提示只含路径，会话按需读取。解压限制为 5000 项、解压后 200 MB，跳过会逃出目录的成员。

**只有**实际解压出文件才替换压缩包。`zipfile.is_zipfile()` 在文件*末尾*附近查找中央目录结束记录，不要求*开头*符合压缩包格式，因此大型不透明二进制文件（Windows `.evtx` 日志、内存转储、抓包）可能碰巧被当作空压缩包。这类文件和真正的空 zip 都原样保留，绝不会解压为空后删除。被拒绝或格式错误的压缩包同样不动，接收过程不丢文件。

#### 已验证的附件投递 (`attachments_manifest`)

在客户端一侧丢失的附件过去是不可见的：ccdb 保存它拿到的内容，并报告一个无人能核对的数量，于是会话会表现得好像它拥有一个从未收到的文件。发送一份清单（manifest），ccdb 就会**验证**投递，而不是假定它成功——为你在上游发现的每个附件列出一条记录，用 `status` 告诉 ccdb 它的字节是否包含在本次请求中：

```bash
curl -X POST "$CCDB_API_URL/api/ingest" \
  -H "Authorization: Bearer $CCDB_INGEST_TOKEN" -H "Content-Type: application/json" \
  -d '{"content": "Draft a reply",
       "attachments": [{"filename": "bundle.zip", "data": "<base64>"}],
       "attachments_manifest": [
         {"name": "shot.png",  "status": "embedded", "sha256": "…", "message": "返信 11"},
         {"name": "debug.log", "status": "linked", "url": "https://…", "message": "返信 12",
          "reason": "SharePoint download returned 403"}
       ]}'
# → {"status": "spawned", …, "attachments": {"verified": true, "complete": false,
#      "missing": [], "not_delivered": [{"name": "debug.log", "message": "返信 12", …}]}}
```

| `status` | 含义 |
|---|---|
| `embedded`（默认） | 字节包含在本次请求中——ccdb 期望找到与之匹配的文件 |
| `linked` | 只拿到了一个 URL（没有主机权限、认证墙等） |
| `skipped` | 有意未发送（体积上限、被过滤掉） |
| `failed` | 抓取或下载失败 |

ccdb 将每条 `embedded` 记录与实际送达的文件进行匹配，顺序为：**优先 sha256**，然后是文件名精确匹配，然后是打包器在名称冲突时添加的 `4_image.png` 索引前缀，最后是文件大小——并且每个文件最多被消费一次，因此两个都叫 `image.png` 的附件不可能同时认领唯一送达的那个文件。任何无法核实的内容都会通过四种方式暴露出来：**会话提示词顶部**的 ⚠️ 区块（列出缺失文件，并要求会话不要编造其内容；当丢失发生在最新消息上时会另有提示）、与文件写在一起的 `ATTACHMENTS-REPORT.md` 账本、上面响应中的 `attachments` 结论，以及日志中的一条 `WARNING`。提供 `message` 还会让提示词中的路径列表按上游消息分组，并将最新的一组标记为应当优先阅读。

设置 `CCDB_INGEST_REQUIRE_COMPLETE=1`（或 `ingest_require_complete=True`）可在附件丢失时以 `409` **拒绝**该次摄取，而不是基于不完整的证据启动会话——适用于附件本身*就是*请求内容的场景。完全不发送清单则一切照旧：该次摄取会被报告为 `verified: false`，而绝不会被报告为已验证且完整。

#### 长摄取线程的逐线程滚动摘要（`/api/ingest/summary`）

在同一个**上游**线程持续回复数月的摄取客户端（尤其是 Teams 浏览器扩展），原本每次都要重新导出全部历史。ccdb 的“线程 = 会话”模型每次摄取都派生*全新*的 Discord 线程和 Claude 会话，不记得上游线程。可选择启用精简的**滚动摘要**，以客户端提供的稳定 `summary_key`（如上游线程根消息 ID）为键，存入新表 `thread_summaries`，让客户端只发送**差异**，会话仍能获得完整历史背景：

1. 导出前客户端调用 `GET /api/ingest/summary?key=…`（外部，需摄取令牌）读取已保存的 `summary` 和 `marker`，仅导出比 `marker` 更新的消息。
2. `POST /api/ingest` 接受 `summary_key` 和 `latest_marker`，ccdb 将已存摘要作为上下文注入提示，并要求会话保存更新后的摘要。
3. 会话调用 `POST /api/ingest/summary`（内部控制面，仅本机，信任模型与 `/api/tasks` 相同），传入自己的 `result_id` 和新 `summary`。ccdb 解析键并**从摄取记录**推进 `marker`，只有真正保存摘要才前移读取位置（失败后重新导出相同差异，不跳过消息）。

`DELETE /api/ingest/summary?key=…` 强制完整重做摘要。标记对 ccdb 不透明，会话也从不处理，因此不会偏移。完全向后兼容，零配置：省略 `summary_key` 时摄取行为不变。外部监听器仅开放 `GET`（读取）路由，只有本机可写摘要。`ingest_results` 新增 `summary_key`/`pending_marker` 列（已有数据库自动迁移）。

#### 将上游线程镜像为原始文件（`/api/teams/sync`）

上述滚动摘要保存上游线程的*提炼内容*。若需把**原始对话**存到磁盘，让会话读取原话，也让你能对照核查答案，使用以下一对同步接口。每条消息一个文件，客户端**完全无需保存同步状态**：

1. `POST /api/teams/sync/plan` — 客户端发送所有可见消息的 ID 和内容哈希（无正文，1000 条回复也只需几十 KB）。ccdb 返回 `want_messages` / `want_attachments`，即缺失或哈希不同的子集，另附 `newest_have_mid` 让客户端提前停止滚动。
2. `POST /api/teams/sync/push` — 客户端只上传该子集，附件字节采用 base64。

哈希*改变*与 ID *从未见过*走同一比较流程，自然就能跟踪上游**编辑**，无需独立功能。旧版保存在 `_history/` 下，不会被覆盖。

仅在同一算法内比较哈希。客户端更改算法（`fnv1a:` → `fnv1a2:`）时，原地更新已存消息的键，不写 `_history/`，避免一次客户端升级看起来像数千次编辑。Teams 延迟加载图片，因此即使后续推送未声明某个已落盘的附件，也保留其 `📎` 链接。同名附件声明两次只显示一次。

```
{title}--{root_mid}/
  thread.json      identity, coverage, unresolved attachment gaps
  chain.jsonl      append-only order + revision journal
  README.md        how a session should read this folder
  messages/{mid}.md          one message, YAML frontmatter (author, timestamp, prev, hash, edited, deleted)
  messages/{mid}/…           that message's attachments
  _history/{mid}.{hash}.md   superseded versions
```

有意**不**存储 `next`，否则每条新回复都要改写已有文件。顺序记录在 `chain.jsonl` 中，标识采用上游 Unix 毫秒消息 ID，因此文件名自然按时间排序。

#### 将答复带回上游线程（`/api/teams/reply/status`）

客户端发送 `reply_target: {"thread": …}`，随 `POST /api/ingest` 将本次运行关联到该线程。ccdb 以已存最新消息为运行基准，要求会话将纯文本答复正文保存到线程文件夹下的 `reply-drafts/{result_id}.txt`，后续轮次也一样。

`POST /api/teams/reply/status` 接受与 `/plan` 相同的请求体，附各条消息文本，根据最新关联运行回答。客户端不保留状态，在任意线程重新打开都能得到该线程的答复。

| 状态 | 含义 |
|---|---|
| `none` | 该线程没有关联运行 |
| `generating` | 有轮次进行中，或运行刚开始 |
| `ready` | 已保存正文是最新的 |
| `unverified` | 无正文文件，`draft` 为会话最后一条消息，可能是工作报告，复制前请先展示 |
| `stale` | 有比基准更新的消息，或之前的消息被编辑。`changes` 列出变化，仍返回 `draft` |
| `posted` | 线程内已有正文（允许轻微编辑），之后无新消息 |
| `failed` | 运行结束但无正文，`reason` 说明原因 |

关联失败不会中止会话，`/api/ingest` 的响应会在 `reply_link` 下报告。

人发出答案后，`POST /api/teams/reply/done`（相同请求体和令牌）像控制台 Done 按钮一样关闭 ccdb 为该 Teams 线程派生的全部线程。只能关闭这些线程，不能任意指定线程 ID。若仍有轮次运行，返回 409，全部保持打开；无关联线程返回 404。`/status` 以 `capabilities.reply_done` 公告此路由，客户端在旧服务器上可隐藏按钮。

撰写答复期间若上游线程有新进展，`POST /api/teams/reply/stop`（相同请求体和令牌）像控制台 Stop 按钮一样停止该 Teams 线程派生的全部线程的运行轮次。客户端随后照常同步并请求新答复。没有运行任务也正常（`stopped: []`），可立即重新生成。从未为其派生线程则返回 404。通过 `capabilities.reply_stop` 公告。

目录是唯一事实来源，`plan` 通过读取目录回答。删除消息文件下次同步会重新获取，推送中断下次补齐，连续按两次按钮不会重复操作。无法存储的附件**绝不**报成功，会列在 `thread.json`、文件夹的 `README.md` 和推送响应中，并持续出现在 `want_attachments`，直到实际收到字节。

线程按公司分文件夹归档：`{root}/{company}/{title}--{root_mid}/`。客户端可发送 `thread.org`，但以同步根目录下的 `orgs.json` 为准。这份可手动编辑的 `team GUID → company` 映射优先于客户端，因此修正后一直有效。未知团队从客户端首个标签学习。若无标签，则根据知识库已有内容归档新线程：归入同一团队其他线程所在公司；对于每次派生团队都不同的聊天，归入成员唯一对应的公司（像运维者这样出现在多家公司的人员不计，推断要求磁盘上至少有两家公司）。推断结果与手填值一样记录在 `orgs.json`。有歧义则留在根目录。公司只是标签，不属于标识（`{team}/{root_mid}`），重新归档无需重新上传。手动移入公司文件夹的线程仍会同步，已有扁平知识库可用此法迁移。

线程默认位于 `{working_dir}/teams`，与 `ingest/` 并列。设置 `CCDB_TEAMS_VAULT_ROOT`（或 `teams_vault_root=`）可改到其他位置，例如编辑器里常读的笔记库。两个路由都使用与 `/api/ingest` 相同的摄取 Bearer 令牌，可通过外部监听器访问，不派生会话。

### 衡量你投入的注意力（`/attention`）

代理时间便宜，稀缺的是运维者自己阅读答复、决策和下达指令的时间。中继为 Discord 和 Teams 上每条到达会话的人工消息记录元数据（绝不记录正文），估算每天、每线程占用的人类注意力分钟数：相隔不超过 10 分钟的消息组成一组，耗时为时间跨度加 2 分钟准备时间，按输入字符数分摊到各线程（每个附件算 50 字符）。

```bash
/attention                                   # ephemeral: today, last 7 days, top threads
curl "$CCDB_API_URL/api/attention?group_by=thread&from=2026-09-28&to=2026-10-04"
ccdb attention-backfill --guild <id> --since 2026-09-01   # seed history (owner only)
```

默认开启（`CCDB_ATTENTION_ENABLED=false` 停止记录）。每个数字都标为估算值并报告参数。见 [docs/attention.md](../../attention.md)。

### Ebi AI Console — 在桌面或手机上分流代理工作

独立认证监听器上的 API 优先分流界面。默认 **Focus** 视图回答“我现在该做什么？”快速模型（`/backend` 选定后端中最便宜的模型，单次调用、不用工具）读取有新动态的未关闭线程，补全未手填的优先级、对话中提到的截止日期、下一步、现在能否执行或必须等待，以及是否限定地点或设备（📍 家、办公室、工作电脑）。只有此时此地能做的工作才排在最前，人工值始终优先并固定（`CCDB_CONSOLE_TRIAGE=0` 关闭分流）。同一次调用还判断对话是否适合做成自己频道的视频。适合则添加 `video-idea` 标签（＃ Tags 下的 **🎬 Video ideas**），附暂定标题和要点，打开标签时在各行下显示，排除机密材料，手动移除后不再添加（[详情](../../console.md#video-ideas)）。每个线程还按轮到谁处理分类：**Inbox**（❓ / 👀 / 📋 / ⚠️：轮到你）、**Running / waiting**（正在运行、排队中或等待自动恢复）、**To do**、**Idle**、按项目或父线程组织的 **Tree**、**Snoozed** 和 **Done**。**Recent** 按最后活动展示所有项目（含已完成），支持 P0–P3 优先级、截止日期和稍后提醒。各线程显示上一轮结束后上下文窗口占用率（🧠 45%，70% 起琥珀色，90% 起红色），压缩前即可发现。可以回复、标记完成或记录新工作。快速记录默认立即交给代理（勾选可只保留普通笔记，浏览器分别记忆），在控制台拥有的对话中运行，无聊天线程，复用相同会话运行器，记录存入会话数据库，回复恢复同一会话。状态从 ccdb 已知数据（结果标记、运行轮次、槽位队列、派生关系）推导，代理无需额外操作，新表 `work_items` 仅存优先级、到期日、稍后提醒、项目和父项。线程以 Markdown 渲染，中继自身活动（工具调用、状态行、自动提示）收在“⚙ Activity”按钮后。列宽可调，有新工作等你处理时响铃并可发送桌面通知。图片和文本文件（Markdown、保留自身 CSS 但不运行脚本也不获取外部内容的沙箱 HTML、CSV、JSON、日志、代码）无需下载即可预览。任意文件都能粘贴、拖放或选择加入回复和新任务。回复框自动补全斜杠命令和技能（Codex 对话有真正的 `/compact`）。导航栏显示运行数 / 上限，可用 − / + 即时更改并发上限（跨重启保留）。每个线程可一键 ⏸ Pause、■ Stop 和 ▶ Resume，等待槽位时可用 ⏫ First / ⏬ Later。回复框上方选择器从下一轮切换对话后端、模型和推理强度，导航栏同款选择器设置新对话默认值。桌面可键盘操作，手机可安装到主屏幕。

要在阅读列表时避免其重新排序，请选择菜单顶部的 **Pause list updates**。有更改等待显示时会出现通知，已打开的对话仍会接收消息。它只对一个标签页生效，直到你恢复更新或重新加载页面。见[暂停列表更新](../../console.md#pause-list-updates)。

要按状态、分区、项目或目标分列查看工作列表，请打开 **🧪 Development preview → Kanban**。按分区分列时，侧边栏中的各个工作列表会并排显示。可直接在卡片上将工作标记为完成，或推迟到明天 9:00 再提醒，也可以选中整列一起完成。该功能默认关闭，拖动卡片不会更改任何内容。见[Kanban 布局](../../console.md#kanban-layout-development-preview)。

要让列表在手机屏幕上占用更多空间，请打开 **🧪 Development preview → 📱 Compact phone header**。AI 用量、消息搜索和筛选会变成同一行页眉中的图标，快速记录框在点按之前只显示一行。该功能默认关闭，宽屏显示不变。见[手机紧凑页眉](../../console.md#compact-phone-header-development-preview)。

要试用带有 Fluent 圆角、选中项更清晰的中性深色配色，请打开 **🧪 Development preview → Fluent 2 appearance**。布局保持不变。该功能默认关闭，打开后对服务器上的所有人生效。见 [Fluent 2 外观](../../console.md#fluent-2-appearance-development-preview)。

要在日语和英语之间切换 Console，请使用菜单顶部名称旁的 **JA | EN** 开关。浏览器会记住你的选择。

要在不新建线程的情况下提出简短问题，请打开 **🧪 Development preview → Ask AI**，然后按 **Alt+Q** 或 **Ask AI** 按钮。Claude、Codex、pi 或 agy 会在小窗口中回答。除非选择 **Continue in a thread**，否则不会保存任何内容。该功能默认关闭。见 [Ask AI](../../console.md#ask-ai-a-short-question-without-a-thread-development-preview)。

要在 Console 中编辑 `.drawio` 文件，请将 `CONSOLE_DRAWIO_ORIGIN` 设为你自行托管的 draw.io 编辑器，并打开 **🧪 Development preview → draw.io diagrams**。保存时会检查文件是否已被他人修改，你还可以让线程中的 AI 修改单个图形或整张图表。该功能默认关闭。见[在 Console 中编辑 draw.io 图表](../../drawio.md)。

要清理已停止的线程和完成候选而不逐个打开，请按 **🤖 Let the AI check and complete**。AI 会阅读每个线程是如何结束的，完成没有遗留事项的线程，并列出其余线程还剩什么以及下一步。正在运行或等待的工作以及未决的决策会让线程保持打开，**Reopen** 可撤销完成。见[让 AI 检查并完成](../../console.md#letting-the-ai-check-and-complete)。

#### Goals：检查日常工作是否服务于重要的事

**🧭 Goals** 让你检查日常工作是否服务于你在几个月或几年内想要实现的状态。只用 Console 就能保存目标、与 AI 一起制定计划并关联对话；可选的目标笔记还会加入目标树和 AI 审查。要重新思考目标本身，请选择 **🧭 Take time with your goals**：这是一个[安静的对话](../goals.md#花时间审视自己的目标)，其中的 AI 被要求不启动任何其他工作。见 [Goals](../goals.md)。

![带有 Talk to AI 和 Plan with AI 的 Console 目标](../../images/guide/en/goals-console.png)

在 **🗓 Schedules → Standard jobs** 下，可运行一次或每天运行 **Goal consistency check**，也可运行、暂停或重试运维人员[注册](../../routines.md)的任务。见[内置定时任务](automation.md#console-中的内置定时任务)。

#### 通过快速记录发布到社交网络

你也可以通过快速记录[在社交网络上发帖](../../console.md#post-to-social-networks)。
Console 服务器会记住你选择的发布平台，以及每个平台的语言（一种，或按你选择的顺序在一条帖子中使用两种）和你自己的指示。每台设备都会从最后保存的选择开始，登录此 Console 的所有人共用这些选择。每次提交请求时，你都需要单独授权本次发布。
在菜单中打开 **⚙️ Social destinations**，或点击 **Post to social networks** 旁的齿轮。✏️ 可为单个平台添加指示。

![Social destinations：LinkedIn 先发英语再发日语，并附有自己的指示](../../images/guide/en/social-destinations.png)

#### 关于此 Console

菜单中的 **ℹ️ About this Console** 显示正在运行的版本，并提供代码仓库、发布说明、指南和问题反馈表单的链接。它还会介绍可选的 Ebi Workspace 插件和作者。

![About this Console：版本 6.0.0 和链接](../../images/guide/en/about.png)

如果感觉 Console 较慢，请在其中选择 **⏱ Load times**。它显示最近 7 天打开 Console 所用的时间，以及服务器上最慢的 API 路由。测量数据只保留在你的中继上，仅包含数字和固定列表中的名称（例如路由模式），绝不包含标题、ID 或内容。见[打开 Console 需要多长时间](../../console.md#how-long-the-console-takes)。

#### 不离开 Console 即可阅读笔记

配置 Workspace 后，`#note/<vault path>` 或 **📝 Find a note** 可打开笔记库中的任意笔记，并渲染其中的链接。**Ask AI** 会在笔记旁打开对话：AI 更新笔记时，笔记会重新渲染并标出更改的部分，你也可以随时手动编辑。Secretary 主页上的目标任务也以这种方式打开笔记。使用 Ebi Workspace 插件时，Focus 中 **🗂️ From Ebi Workspace** 下的每个任务都有 **📝 Note** 按钮，可打开源笔记，并标记该任务所在的行；还有 **🤖 Tell the AI**，可用一句话说明该任务应如何处理（例如“这不是我的工作，把它从我的列表中去掉”），需要时可附上文件：AI 会更新笔记或反过来向你提问，其回答显示在列表上方。

![显示目标笔记的笔记查看器](../../images/guide/en/note-viewer.png)

回复框旁的 📄 填入请求，要求把线程总结成单页 HTML 并附上，与 🌃 一样不会直接发送。屏幕宽度不超过 700px 时，它与 📎、🌃 和 **Send** 以 2×2 排列在回复框右侧；只有当这类屏幕的高度也不超过 500px 时（例如横屏的小型手机）才会隐藏。`CCDB_HTML_BRIEF_TEMPLATE_FILE` 替换内置文本，其中的 `{{project}}` 会替换为线程的 Ebi Workspace 项目。

父对话显示可折叠的 **Delegated work** 面板，展示子孙线程状态、最新代理报告和运行中、需关注、已完成的任务数。打开子线程查看，用 **Back to parent** 返回直接父线程或 **Main conversation** 返回根线程。常规请求和决策发给父线程。选择 **Reply directly to this child** 后才显示子线程回复入口。见[控制台指南](../../console.md#parent-conversations-and-delegated-work)。

定时提醒和使用标准通知颜色的 API 通知显示在常规对话视图，包括更新前投递的卡片，无需打开“⚙ Activity”。安排通知只发布提醒，不启动代理轮次，回复才启动代理。见[控制台指南](../../console.md#reading-a-thread)。

```bash
uv add "claude-code-discord-bridge[console] @ git+https://github.com/ebibibi/ebi-agent-chat-relay.git"
CCDB_CONSOLE_PORT=8100                                     # off unless set; passkey sign-in by default
# Optional extras on top of (or instead of) passkeys:
# CCDB_CONSOLE_ACCESS_TEAM_DOMAIN=myteam.cloudflareaccess.com  # Cloudflare Access JWT…
# CCDB_CONSOLE_ACCESS_AUD=<aud tag>
# CCDB_CONSOLE_ALLOWED_EMAILS=me@example.com               # …plus a required allowlist
# CCDB_CONSOLE_TOKEN=...                                   # a 32+ char bearer token for scripts
```

**始终要求身份验证**。默认用**通行密钥**（WebAuthn，要求用户验证）登录，无需第三方账号，支持抵御钓鱼的多因素登录。首个通行密钥使用 ccdb 写入日志的一次性设置码注册，后续设备从已登录设备添加。会话由服务端管理，使用 `HttpOnly`、`SameSite=Strict` Cookie（只存哈希）。通行密钥要求安全来源（`https://…` 或 `http://localhost`，不能用 IP 地址）。`/console/api` 下的 JSON API 定义契约，内置 Web 客户端是调用方之一。见 [docs/console.md](../../console.md)、[ADR-0010](../../adr/0010-add-an-api-first-console-on-its-own-listener.md)、[ADR-0011](../../adr/0011-let-the-console-own-its-conversations.md) 和 [ADR-0012](../../adr/0012-sign-in-to-the-console-with-passkeys-by-default.md)。

### 启动恢复

如果 Bot 在会话进行中重启，Discord 线程和 Console 对话中被中断的会话会在 Bot 重新上线时自动恢复。会话通过四种方式被标记为待恢复：

- **自动（升级重启）** — `AutoUpgradeCog` 会在包升级重启之前对所有活跃会话拍快照，并自动标记它们。
- **自动（正常关闭）** — 每当 Bot 正常关闭（`systemctl stop`、`bot.close()`、SIGTERM 等）时，`ClaudeChatCog.save_running_turns()` 都会标记所有进行中的会话。
- **自动（崩溃）** — 每个运行中的回合在运行期间也会被记录，因此因 SIGKILL 或内存不足而中断的回合会在下次启动时恢复。如果连续两次自动恢复后也都崩溃，或者中断时间超过 5 分钟，则不再恢复，而是告知该对话它已停止并标记 `⚠️`，回复即可继续。参见[运行时可靠性](../../runtime-reliability.md#turns-cut-off-by-a-crash)。
- **手动** — 任何会话都可以直接调用 `POST /api/mark-resume`。

恢复的回合可能会重复被中断的回合已经做过的事情，例如发帖或调用其他服务。恢复提示词会要求代理先报告当前进展。

### 后端切换 — 按需使用 Claude / Codex / 本地 / AG-UI / pi

ccdb 提供四个斜杠命令决定下一次会话使用哪个 AI，无需重启机器人：

- `/backend [name] [scope]` — 显示或切换后端。`name` 为 `claude`、`codex`、`local`、`agui`、`pi` 或 `antigravity`。`scope` 为 `thread`（仅当前线程）或 `global`（服务器级默认值）。省略 `scope` 时，命令会自动判定：在线程中则作用于该线程，否则设置全局默认值。
- `/model [name] [scope]` — 显示或切换**当前**后端的模型。各后端分别记住模型偏好，来回切换仍保留。留空则使用 CLI 自己的默认值（如 Codex 使用 `model` 设置，所在配置文件为 `~/.codex/config.toml`，因此 ccdb 跟随控制台默认值，无需固定版本）。`name` 自动补全支持**实时发现**：ccdb 用 Claude Code CLI 现有凭据向 Anthropic 模型端点查询账号可见模型，因此当天早上发布的模型无需升级 ccdb 就能出现在下拉列表。别名（`opus`、`sonnet` 等）标明当前指向的模型。离线、未认证或使用 Bedrock/Vertex/Foundry 时静默回退到简短静态列表，设置 `CCDB_MODEL_DISCOVERY=0` 可始终使用该列表。Codex 也支持发现，但在本地进行：Codex CLI 不提供模型列表接口，ccdb 读取 CLI 自己已获取的目录（`$CODEX_HOME/models_cache.json`），不调用 OpenAI。`gpt-6-astra` 等新一代模型只要 Codex CLI 见过就会出现。本机从未运行 Codex CLI 则回退到简短静态列表。pi 同理，ccdb 读取 `~/.pi/agent` 中的两份目录（用 `CCDB_PI_HOME` 覆盖目录）：pi 为已知提供商下载的 `models-store.json` 和自行声明提供商（本地 Ollama 端点、网关）的 `models.json`。两者合并以免只能用手动提供商的线程看不到唯一可运行的模型。pi 建议使用全名（`anthropic/claude-opus-5`、`ollama/gpt-oss:120b`），因为 pi 单独的 `--model` 是模糊*模式*，`opus` 会解析为 pi 排名第一的 opus，这个选择不应由 ccdb 替你做。仍可手输任意 ID。
- `/effort [level] [scope]` — 显示或切换当前后端的**推理强度**。有效级别按后端区分：Claude 接受 `low/medium/high/xhigh/max`，Codex 接受 `minimal/low/medium/high/xhigh/max/ultra`（映射到 CLI 的 `model_reasoning_effort`）。Codex 列表是各模型的*并集*，并非单个模型都支持。仅旧版 GPT-5.x 提供 `minimal`，仅 GPT-5.6 和 GPT-6 提供 `max`/`ultra`。Codex CLI 会拒绝所选模型不支持的级别，错误会传回线程。留空使用 CLI 默认值。
- `/ollama status|list|ps|show|pull|rm|use` — 管理 `local` 后端的运行环境。`/backend` 和 `/model` 能选模型，却无法告诉你装了什么、哪些能放得下、哪些常驻内存。云端后端不可用时，这才是关键。`/ollama` 对应 Ollama 自身 API，支持模型参数自动补全。它标出未声明 `tools` 能力的模型（Codex 只能通过工具调用操作，所以这种模型只会*描述*修改而不执行），并拒绝删除当前选中的模型。见 [docs/local-backend.md](../../local-backend.md#managing-the-runtime-ollama)。

**本地模型没有环境变量。** 已移除 `CCDB_LOCAL_MODEL`，因为这个不可见的第二配置来源可能与 Discord 显示的选择不一致。`/ollama use`（或 `/model`）选什么就运行什么，`/ollama list` 用 `▶` 标出它。

四个命令都通过 `SettingsRepository` 持久化到 SQLite，机器人重启后选择仍保留。无参数调用显示当前全局默认值和线程覆盖值。

**已有会话的线程会怎样？** 各 CLI 的会话 ID 不通用，把 Codex rollout ID 交给 `claude --resume`（或 Claude UUID 交给 `codex exec resume`）会在 CLI 层失败。因此线程级和全局切换都会执行**基于文件的对话交接**：

1. 暂时保留旧会话 ID，定位该后端的本地 JSONL（`~/.claude/projects` 或 `~/.codex/sessions`）。
2. 提取限长的用户和助手文本记录，排除系统/开发者指令、隐藏推理、工具调用与结果以及图像载荷。
3. 在新后端启动原生会话，将记录加到第一条新用户消息前，再正常用新会话 ID 替换旧映射。

在已有线程发布的定时后续任务（以 `thread_id` 注册的任务、`ScheduleWakeup`）也执行同样检查。若创建线程会话的后端与本次不同，调度器会交接记录并启动新会话，避免恢复 CLI 找不到的 ID。CLI 拒绝的恢复不会写回线程，因此一次运行失败不会导致此后每轮都标错会话。

若本地 JSONL 缺失或不可读，ccdb 安全回退到新会话并记录未交接。开始跟踪后端归属前写入的记录无法可靠识别来源后端，保留旧版恢复行为。

视觉提示，让你永远不会忘记自己在和谁对话：

- **Claude 会话**以一个蓝紫色（blurple）embed 开场，标题为"🤖 Claude Code session started"。
- **Codex 会话**以一个 OpenAI 青绿色 embed 开场，标题为"🌀 OpenAI Codex session started"。
- 完成 embed 会在通常的时长 / 费用 / token / 上下文指标旁边，前置一个 `🧠 Claude · sonnet` / `🧠 Codex · gpt-5.6-sol` 标签。（当某后端的模型保持为 CLI 默认值时，该标签只显示后端名称。）

具体示例：

```text
/backend codex                        # global → codex (next new sessions use codex)
/model gpt-6-astra                    # global → codex uses GPT-6
/effort xhigh                          # global → codex reasons at xhigh effort
                                       # …open a thread, send a message…
/backend claude scope:thread          # this thread only → switch back to claude
/backend agui scope:thread            # this thread only → configured remote AG-UI agent
/model opus scope:thread              # this thread only → claude/opus
/effort max scope:thread              # this thread only → claude reasons at max
                                       # other threads keep the global codex defaults
```

幕后原理：

- `BackendFactory` — 启动时捕获静态配置（各后端命令路径或 AG-UI 端点、权限模式、工作目录、允许的工具、超时、append-system-prompt、effort、api_port、api_secret），按需新建 `ClaudeRunner`、`CodexRunner` 或 `AgUiBackend`。`api_port` 在 REST API 服务器启动后由 `setup_bridge` 自动接入，因此工厂创建的 CLI 运行器始终会将 `CCDB_API_URL` 注入子进程环境。
- `BackendSettings` — 对 `SettingsRepository` 的薄封装，以**线程 > 全局 > 环境变量**的优先级解析活跃后端，并持久化来自斜杠命令的写入。
- `SessionBackend` 协议 — 两个 runner 都满足的抽象接口。内部管线（cog、embed、view、调度器、webhook 触发器）接收的是 `SessionBackend`，而非某个具体的 runner 类。

**每个后端在哪里认证？** Claude Code 通过 `claude` CLI 的 `claude login` 使用你现有的 Claude Pro/Max 订阅。Codex 通过 `codex` CLI 的 `codex login` 使用你现有的 ChatGPT Plus/Pro/Business 订阅。ccdb 从不接触原始 API 密钥——它只是调用被选中的那个 CLI。

### 账号池 — 每个后端多个登录

一个登录达到用量上限时，该后端所有线程通常都得等到额度重置。如果你有多个登录，将它们列入 TOML 文件，用 `CCDB_ACCOUNT_POOLS_FILE` 指向它，中继就会为每个会话或轮次选择配置（预先登录的 `CLAUDE_CONFIG_DIR` 或 `CODEX_HOME`）：

```toml
[pools.claude]
strategy = "priority"        # priority | sticky | round_robin | most_headroom
[[pools.claude.profiles]]
name = "personal"            # the relay's own login
[[pools.claude.profiles]]
name = "work"
config_dir = "/home/me/.claude-work"
```

- **策略**：`priority` 依次用尽各配置，较早的配置重置后切回；`sticky` 耗尽时切换并保持；`round_robin` 按新会话轮换；`most_headroom` 选择使用率最低的配置。
- **连续性**：线程切换配置时，会话记录复制到新配置并在那里恢复同一会话（Claude Code 2.1.289 和 codex-cli 0.160.0 实测）。无法复制时用对话文本初始化新会话。
- **故障转移**：因配额被拒时，将配置标为耗尽直至重置，并告知线程下一个配置。设置 `retry_on_exhaustion = true` 则直接在那里重跑本轮。
- **可见性**：`/usage` 列出全部配置，完成通知标明本轮使用的配置。

**服务条款。** 你须为池中每个登录遵守相应供应商的条款。该功能只在已有登录间选择，仅设置子进程的一个环境变量，从不读取、复制或存储令牌。

中继环境中的提供商凭据（`ANTHROPIC_API_KEY`、`CLAUDE_CODE_OAUTH_TOKEN`、`OPENAI_API_KEY` 等）优先于各配置的登录，会使账号池失效，请取消设置。中继启动时会警告。

没有配置文件则行为不变。完整参考：[docs/account-pools.md](../../account-pools.md) · 示例：[examples/account-pools.example.toml](../../../examples/account-pools.example.toml)。

### 执行环境 — 代理在哪里运行

默认所有 CLI 后端都在主机以中继自身用户身份运行（`host`，与早期版本相同）。运维方可选择增加操作系统隔离边界。`bwrap`、`container` 和 `ssh` 为**预览版**，`host` 仍为默认。沙箱部署建议使用专用 `CLAUDE_CONFIG_DIR` / `CODEX_HOME`（绝不用自己的 `~/.claude`）：

| 模式 | 作用 |
|---|---|
| `host` | 现有行为，默认 |
| `native` | 代理自己的沙箱：Claude Code 的 `sandbox` 设置通过 `--settings` 传入，Codex 使用 `--sandbox workspace-write`。pi 拒绝运行（没有沙箱） |
| `bwrap`（预览） | bubblewrap：只读系统，**空的 `$HOME`**，仅重新绑定工作目录、代理状态（钩子与配置文件只读）和 CLI 安装目录。无 `sudo`，隐藏中继的 `.env`、用户运行时目录 / D-Bus 和 Docker 套接字。仍共享网络 |
| `container`（预览） | 用你的镜像执行 `docker run --rm -i`，配置和 git 保护与 `bwrap` 相同（[示例 Dockerfile](../../../deploy/agent-container/Dockerfile)） |
| `ssh`（预览） | 在另一台机器运行 CLI，流式传输标准输入输出 |

运维方在环境中设置默认值和白名单（`CCDB_EXECUTION_MODE`、`CCDB_EXECUTION_ALLOWED_MODES`）。`/sandbox` 让用户为单个线程**仅从白名单**选择模式。预检失败（没有 `bwrap`、镜像缺失、主机不可达）会以一句话说明本轮失败，不启动进程。完成通知显示本轮使用的环境。见 [docs/execution-environments.md](../../execution-environments.md) 和 ADR-0008。

### 匿名化对话 — 让名称留在你的电脑上

用 Claude Code 或 Codex 处理客户资料时，你电脑上的中继会替换它在发往模型的所有内容中找到的名称，包括代理读取的文件、命令输出和工具参数。答复中会还原真实名称。默认关闭。

```bash
ccdb anonymize install   # once: the detector, about 3 GB, runs on the CPU
ccdb anonymize status    # can it run here, and if not, why
```

然后在 Console 中将某个上下文或项目设为 **On**，或在单个对话中输入 `/anonymize on`（Discord、Teams 或 Console）。只输入 `/anonymize` 会显示状态和原因。无法运行时，不会发送任何内容。

检测可能漏掉名称，因此请把你知道的名称加入[词典](../../anonymization.md#give-it-a-dictionary)。在运行 Console 的那台电脑上打开 Console 时，你可以添加名称，并[查看最近一次实际发送的文本](../../anonymize-contexts.md#check-the-outgoing-text-and-add-a-name)。这些对话需要 `claude` 后端，或使用 [ChatGPT 登录](../../anonymization.md#codex)的 `codex` 后端，并需要 `host` 执行环境，且不能使用图片、PDF 文件、网页搜索或 MCP 服务器。指南：[docs/anonymize-contexts.md](../../anonymize-contexts.md) · 局限：[docs/anonymization.md](../../anonymization.md#what-it-does-not-protect-1)。

---

**功能指南** · [功能参考](reference.md) · [快速开始与配置](getting-started.md) · [自动化、调度器与 REST API](automation.md) · [架构与项目背景](architecture.md)
