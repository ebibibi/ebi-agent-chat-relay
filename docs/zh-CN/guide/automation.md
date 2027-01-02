# 自动化、调度器与 REST API

← 返回 [README](../README.md) · [功能指南](features.md) · [功能参考](reference.md) · [快速开始与配置](getting-started.md) · **自动化、调度器与 REST API** · [架构与项目背景](architecture.md)

## Console 中的内置定时任务

打开 **🗓 Schedules → ⚙️ AI of your jobs, and check details**；内置定时任务位于顶部。管理员在启动时注册受信任的任务。不需要 Workspace。这里不能输入命令或路径。列表下方的 AI 设置适用于您的[私有任务](../../private-jobs.md#jobs-that-use-an-ai)。

每个 Console 都包含 **Goal consistency check**。它会查找已达成目标上仍未完成的工作以及相互矛盾的记录，不使用 AI，也不编辑任何内容。它初始为暂停状态：先选择 **Run once** 试运行，再选择 **Enable** 让它每 24 小时运行一次。

![Automation：运行一次后的 Goal consistency check，带有 Enable、Run once 和运行历史](../../images/guide/en/automation.png)

<sub>虚构示例数据。可运行 [`scripts/docs_screenshots/run.sh`](../../../scripts/docs_screenshots/run.sh) 重新生成。</sub>

- **Enable** 启动定时运行。**Pause** 停止之后的运行。**Cancel and pause** 还会请求取消正在进行的运行，但无法撤销已经完成的工作。
- **Run once** 在暂停时也能使用。**Refresh** 以设备的本地时间显示下次运行时间和最新结果。展开 **Run history** 可查看开始和结束时间、尝试次数以及超时设置。
- **Pending review** 表示你应检查任务输出。常规定时运行会继续，但不会针对该结果自动重试。运行失败、超时或中断后，请先检查日志和部分结果，再选择 **Retry once**，以免重复产生副作用。如果已有运行正在进行，请刷新而不是再次提交。

## GitHub + Claude Code 自动化

### 示例：自动文档同步

每次推送到 `main`，Claude Code：
1. 拉取最新更改并分析差异
2. 更新英文文档
3. 翻译为日文（或任何目标语言）
4. 创建带双语摘要的 PR
5. 启用自动合并——CI 通过后自动合并

**GitHub Actions：**

```yaml
# .github/workflows/docs-sync.yml
name: Documentation Sync
on:
  push:
    branches: [main]
jobs:
  trigger:
    if: "!contains(github.event.head_commit.message, '[docs-sync]')"
    runs-on: ubuntu-latest
    steps:
      - run: |
          curl -X POST "${{ secrets.DISCORD_WEBHOOK_URL }}" \
            -H "Content-Type: application/json" \
            -d '{"content": "🔄 docs-sync"}'
```

**Bot 配置：**

```python
from claude_discord import WebhookTriggerCog, WebhookTrigger, ClaudeRunner

runner = ClaudeRunner(command="claude", model="sonnet")

triggers = {
    "🔄 docs-sync": WebhookTrigger(
        prompt="Analyze changes, update docs, create a PR with bilingual summary, enable auto-merge.",
        working_dir="/home/user/my-project",
        timeout=600,
    ),
}

await bot.add_cog(WebhookTriggerCog(
    bot=bot,
    runner=runner,
    triggers=triggers,
    channel_ids={YOUR_CHANNEL_ID},
))
```

**安全性：** 提示词在服务端定义。Webhook 只能选择触发器，无法注入任意提示词。

### 示例：自动批准所有者的 PR

```yaml
# .github/workflows/auto-approve.yml
name: Auto Approve Owner PRs
on:
  pull_request:
    types: [opened, synchronize, reopened]
jobs:
  auto-approve:
    if: github.event.pull_request.user.login == 'your-username'
    runs-on: ubuntu-latest
    permissions:
      pull-requests: write
    steps:
      - name: Approve with the workflow token
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          PR_NUMBER: ${{ github.event.pull_request.number }}
        run: gh pr review "$PR_NUMBER" --repo "$GITHUB_REPOSITORY" --approve
      - name: Enable auto-merge as the repository owner
        env:
          GH_TOKEN: ${{ secrets.ADMIN_PAT }}
          PR_NUMBER: ${{ github.event.pull_request.number }}
        run: gh pr merge "$PR_NUMBER" --repo "$GITHUB_REPOSITORY" --auto --squash
```

为 `ADMIN_PAT` 使用权限范围尽量小的所有者令牌，存为仓库 Actions 密钥，像保护其他发布凭据一样保护工作流。启用自动合并的身份最终会成为合并者，因此令牌很重要。归属 `GITHUB_TOKEN` 的合并不会产生 `push` 事件，也不会关闭 `Closes #123` 指定的 issue，归属所有者的合并两者都会做。将合并后操作放到独立工作流，由推送（`push`）到 `main` 触发，避免当前任务持续轮询。实测和取舍见 [docs/merge-events.md](../merge-events.md)。

## 定时任务

在运行时注册周期性 Claude Code 任务，无需改代码或重新部署。关于按星期运行、一次性工作、运行结果以及[针对持续失败任务的询问](../../schedules.md#a-task-that-keeps-failing)，请参见[计划](../../schedules.md)。若要按时运行你自己的命令而不使用 AI，请使用[私有任务](../../private-jobs.md)。

在 Discord 会话中，Claude 可注册任务：

```bash
# Claude calls this inside a session:
curl -X POST "$CCDB_API_URL/api/tasks" \
  -H "Content-Type: application/json" \
  -d '{"name": "outdated-deps", "prompt": "Check for outdated deps and open an issue if found", "interval_seconds": 604800}'
```

或从自己的脚本注册：

```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"name": "security-scan", "prompt": "Weekly security scan", "interval_seconds": 604800}'
```

每 30 秒运行一次的主循环拾取到期任务，自动启动 Claude Code 会话。

### 为任务指定后端和模型

任务触发时使用 `/backend` 解析出的后端。通常这正合心意，部署切换到 Codex，夜间任务也随之切换。但低成本摘要无论人用什么都该跑小模型，而依赖某个代理特定工具名称的任务也不应悄悄换到别的代理。

`backend` 固定后端，`model` 固定其中的模型：

```bash
curl -X POST http://localhost:8080/api/tasks \
  -H "Content-Type: application/json" \
  -d '{"name": "nightly-digest", "prompt": "Summarise today'"'"'s commits",
       "interval_seconds": 86400, "channel_id": 123,
       "backend": "codex", "model": "gpt-5.6-sol"}'
```

- `backend` 必须是 `claude`、`codex`、`local`、`agui`、`pi`、`antigravity` 之一。
- `model` 为自由文本，接受与 `/model set` 相同的 ID，但**必须同时指定后端**，因为模型 ID 属于特定后端。只发模型会返回 `400`，避免任务每晚在碰巧启用的后端上失败。
- 两项都省略则维持原样，和所有已有任务一样跟随线程或全局设置。
- `PATCH /api/tasks/{id}` 设置或更改指定值，`null` 清除。出于同样原因，仍指定模型时不能清除后端。
- `/effort` **不会**固定。取值来自任务最终使用的后端设置，因此调整 effort 仍会影响已固定的任务。

### 将任务匿名化

注册任务时发送 `"anonymize": true`，其对话就会被[匿名化](../../anonymize-contexts.md)。该值必须是布尔值，其他值一律返回 `400`。如果上下文或默认设置已开启匿名化，省略该字段并不会将其关闭。`PATCH` 会忽略 `anonymize`：如需更改，请删除任务后重新注册。只有 `claude` 和 `codex` 后端可以匿名运行；在其他后端上，运行会被拒绝。Codex 需要使用其 [ChatGPT 登录](../../anonymization.md#codex)。

如果注册时 `from_thread` 或 `thread_id` 指向已匿名化的对话，即使发送了 `"anonymize": false`，任务也会被匿名化。用 `PATCH` 更改任务时，`from_thread` 的作用相同。

## 自动升级

在新版本发布时自动升级 Bot：

```python
from claude_discord import AutoUpgradeCog, UpgradeConfig

config = UpgradeConfig(
    package_name="claude-code-discord-bridge",
    trigger_prefix="🔄 bot-upgrade",
    working_dir="/home/user/my-bot",
    restart_command=["sudo", "systemctl", "restart", "my-bot.service"],
    restart_approval=True,       # React ✅ in thread, or click button in channel
    slash_command_enabled=True,  # Enable /upgrade slash command (opt-in, default False)
)

await bot.add_cog(AutoUpgradeCog(bot, config))
```

#### 通过 `/upgrade` 手动触发

当 `slash_command_enabled=True` 时，任何授权用户都可以直接在 Discord 中运行 `/upgrade` 来触发同样的升级流水线——无需 webhook。该命令在文本频道和线程中都能工作（在线程内运行会在父频道中创建升级线程）。它遵守 `upgrade_approval` 和 `restart_approval` 关卡，创建一个进度线程，并优雅地处理并发运行（若升级已在进行中，则以临时消息回复）。

升级线程标题与代理线程使用同样的结果标记：📋 等待批准，✅ 开始重启（或无需重启即完成升级），⚠️ 某步失败。仅预约了重启的升级会保持开启，在该次重启后变为 ✅。控制台中的升级对话也带有同样的标记。若批准前机器人就已重启，遗留提示会以 ✅ 关闭，下次发布再开新线程。这样控制台只列出真正等你处理的升级。

重启前，`AutoUpgradeCog`：

1. **快照活跃会话** — 收集所有带运行中 Claude 会话的线程（鸭子类型：任何带 `_active_runners` 字典的 Cog 都会被自动发现）。
2. **排空** — 等待活跃会话自然完成。
3. **标记为待恢复** — 将活跃线程 ID 保存到待恢复表。下次启动时，这些会话以安全优先的提示恢复：Claude 报告它当时在做什么，并请用户在恢复任何实现工作（代码更改、提交、PR）前再次确认。这可防止上下文压缩可能抹除任务批准状态后发生意外操作。
4. **重启** — 执行配置的重启命令。

任何带 `active_count` 属性的 Cog 都会被自动发现并排空：

```python
class MyCog(commands.Cog):
    @property
    def active_count(self) -> int:
        return len(self._running_tasks)
```

会话标记完全为选择启用——它只在 `setup_bridge()` 已初始化会话数据库（默认）时激活。启用时，会话以 `--resume` 连续性恢复，因此 Claude Code 能从它离开的确切对话点接续。

> **覆盖范围：** `AutoUpgradeCog` 覆盖升级触发的重启。对于*所有其他*关闭（`systemctl stop`、`bot.close()`、SIGTERM），`ClaudeChatCog.save_running_turns()` 提供了第二道自动安全网，对 Discord 线程和 Console 对话同样有效。因崩溃而中断的回合会另行恢复；参见[运行时可靠性](../../runtime-reliability.md#turns-cut-off-by-a-crash)。

## REST API

可选的 REST API，用于通知和任务管理。需要 aiohttp：

```bash
uv sync --extra api
```

### 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/health` | 健康检查 |
| POST | `/api/notify` | 立即通知（`channel_id` 也可为 [Ebi AI Console](../../console.md) 对话 ID，此时移除 Discord 提及并投递到该对话）。目标不可达时，可选的 `kind`（`action` / `incident` / `fyi`）和 `key` 将通知分发为卡片、调查线程或每日摘要，见[通知类型](../../notice-kinds.md) |
| POST | `/api/schedule` | 安排一条通知 |
| GET | `/api/scheduled` | 列出待处理通知 |
| DELETE | `/api/scheduled/{id}` | 取消一条通知 |
| POST | `/api/tasks` | 注册一个定时 Claude Code 任务，可重复运行、在某些 `weekdays` 运行，或用 `run_at` 运行一次（[字段](../../schedules.md#register-through-the-api)）；`anonymize: true` 会[将其对话匿名化](#将任务匿名化) |
| GET | `/api/tasks` | 列出已注册任务 |
| GET | `/api/tasks/{id}/runs` | 列出该任务最近 20 次运行，最新的在前，包含[状态](../../schedules.md#results)、对话和错误 |
| DELETE | `/api/tasks/{id}` | 删除一个任务 |
| PATCH | `/api/tasks/{id}` | 更新一个任务（启用/禁用，更改计划，固定后端/模型） |
| GET | `/api/skills/{name}` | 中继随附的技能，以 Markdown 返回 |
| POST | `/api/spawn` | 创建 Discord 新线程并启动 Claude Code 会话（非阻塞）。传 `auto_start: false` 可将代理推迟到用户首次回复时启动，该回复会[附带开场帖子作为背景](features.md#程序化会话创建)送达代理（会有卡片询问是否开始）；`user_id` 将请求者加入线程，`ai`（`{backend, model, effort, connection}`）为该线程全部轮次指定 AI（见[后端](../../backends.md#choosing-the-ai-per-spawn)）。当 `parent_thread_id` 是不启动其他工作的[目标会话](../goals.md#花时间审视自己的目标)时返回 409 |
| POST | `/api/ingest` | 认证的外部派生（浏览器扩展 / webhook），支持 base64 附件；配置结果检索时返回 `result_id` |
| GET | `/api/ingest/{result_id}` | 轮询派生会话的最终回复（`status`/`result`/`error`/`thread_id`） |
| GET | `/api/ingest/summary` | 读取长摄取线程的滚动摘要和 `marker`，按 `key` 查询（需摄取令牌），客户端只需导出差异 |
| POST | `/api/ingest/summary` | 从会话保存更新的滚动摘要（`result_id` + `summary`），仅限本机控制面，ccdb 根据摄取记录推进 `marker` |
| DELETE | `/api/ingest/summary` | 清除 `key` 的摘要，下次摄取时强制完整重做摘要 |
| POST | `/api/teams/sync/plan` | 查询上游线程镜像的缺失内容，发送 ID 和哈希，返回 `want_messages`/`want_attachments`/`newest_have_mid`（需摄取令牌） |
| POST | `/api/teams/sync/push` | 在知识库下按消息分别存文件，同时保存附件和只追加的 `chain.jsonl` |
| POST | `/api/teams/sync/ignore` | 停止（`ignore: true`）或恢复（`ignore: false`）跟踪线程附件缺口。忽略的文件移出 `pending`/`unavailable`，不再请求，但仍列在 `ignored` 和 README 中 |
| POST | `/api/teams/reply/status` | 只读，需摄取令牌。根据屏幕消息返回线程最新答复状态（`none`、`generating`、`ready`、`unverified`、`stale`、`posted` 或 `failed`）、正文及变化 |
| POST | `/api/teams/reply/done` | 需摄取令牌。人已答复，像控制台 Done 按钮一样关闭为该 Teams 线程创建的全部答复线程。有运行中线程则 409（均不关闭），无对应线程则 404 |
| POST | `/api/teams/reply/stop` | 需摄取令牌。像控制台 Stop 按钮一样停止该 Teams 线程所有答复线程的当前轮次。无运行任务返回 `stopped: []`，无对应线程则 404 |
| POST | `/api/mark-resume` | 标记一个线程在下次 Bot 启动时自动恢复 |
| GET | `/api/lounge` | 读取最近的 AI 休息室消息 |
| POST | `/api/lounge` | 向 AI Lounge 发消息（可选 `label`），超过 200 字符返回 `hint` 字段 |
| GET | `/api/sessions` | 列出每个会话——活跃与已存储——带状态、工作目录和最新休息室笔记（`state=running`、`exclude_thread`、`limit`） |
| GET | `/api/slots` | 会话槽位队列：`max_slots`、占用槽位的线程（`running`）及按启动顺序排列的队列（`waiting`） |
| GET | `/api/restart` | 预约重启状态：`reserved`、`phase`（`idle` / `draining` / `restarting`）、运行数和等待数、`last_error` |
| POST | `/api/restart` | 预约重启：冻结队列，运行数归零后重启，再重放所有排队项（202，已预约则 200） |
| DELETE | `/api/restart` | 取消预约，恢复队列；原定重启后继续的对话，若没有其他事项推动其继续，会收到一张卡片（无预约 404，已在重启 409） |
| POST | `/api/slots/{thread_id}/{action}` | 管理队列：等待线程可 `prioritize` / `defer`，运行线程可 `pause`（状态错误 404，`nothing_waiting` 等冲突 409，未配置上限 503） |
| GET | `/api/search` | 按关键词查历史线程，对摘要和工作目录用 `LIKE`，加 `body=1` 还会搜索本地 Claude 记录（此时每项带 `snippet` 和 `source`）。每项返回 Discord `deep_link`（必填 `q`，可选 `origin`，`limit` 最大 50） |
| GET | `/api/threads/{thread_id}/messages` | 读取另一个线程的对话，最早在前（`limit`） |
| POST | `/api/claims` | 在工作前占用一个资源——获取成功时 201，被占用时 409 并附上持有者 |
| GET | `/api/claims` | 列出活跃占用（可选 `resource` 过滤） |
| DELETE | `/api/claims` | 释放一个占用（`resource`、`thread_id`、可选 `force=true`） |
| POST | `/api/threads/{thread}/board-snapshot` | [与此线程共享的 Console 列表](../../console.md#test-menu-navigation-with-local-data)可通过环回接口获取一次。除所需的 API 身份验证信息外，还要在 `X-Board-Key` 请求头中发送该线程的 `CCDB_BOARD_KEY`。请求来自非本机或密钥无效时返回 403，快照不存在、已过期或已取用时返回 404。 |
| POST | `/api/waits` | CI 运行时结束本轮：注册探针（`thread_id`、`argv`、`pending_exit_codes` 和/或 `done_values`，可选 `interval_seconds`、`timeout_seconds`、`label`、`note`、`cwd`），完成、超时或连续失败 5 次时恢复线程。创建成功 201，同一探针已在等待 200，超限 429，等待功能关闭 503。见 [docs/waits.md](../../waits.md) |
| GET | `/api/waits` | 活跃等待项及上次探测结果（可选 `thread_id`）。`status=undeliverable` 改为列出已结束但结果未能送达任何对话的等待项，原因见 `delivery_error`；除 `active` 外的其他 `status` 返回 400。见[无法送达的等待项](../../waits.md#undeliverable-waits) |
| DELETE | `/api/waits/{id}` | 取消等待（提供 `thread_id`，仅限所属线程） |
| POST | `/api/threads/{thread_id}/message` | 将一条消息从一个会话转发到另一个（`text`、`from_thread`、`mode`、`hop`） |
| POST | `/api/threads/{thread_id}/candidate` | 提议关闭线程，标为完成候选（标题前加 `🏁`，幂等）。只有人能标为完成 |
| POST | `/api/threads/{thread_id}/done` | 同 `/candidate`，保留以兼容现有提示 |
| POST | `/api/threads/{thread_id}/complete` | **仅在用户明确要求时**关闭线程，效果同控制台 Done。请求体 `{"from_thread": <caller>, "user_request": "<the user's words>"}`，调用方可关闭自身或自己派生的任意层级线程。缺少 `user_request` 返回 400，超出调用方家族返回 403，目标仍在运行返回 409 |
| POST | `/api/threads/{thread_id}/waiting` | 标为等待人工回复（标题加前缀 `❓`，替换 `✅`/`⚠️`，下次人工回复时移除，幂等） |
| POST | `/api/threads/{thread_id}/review` | 标为有交付物待人工审查（标题加前缀 `👀`，替换其他结果标记，下次人工回复时移除，幂等） |
| POST | `/api/threads/{thread_id}/action` | 标为等待人在聊天外完成任务，即待办（标题加前缀 `📋`，替换其他结果标记，下次人工回复时移除，幂等） |

四个标记端点返回 `200` 及 `marked` 或 `unchanged`，若因 Discord 限流等待改名则返回 `202` 和 `queued`（后台生效，请勿重试）。

```bash
# Send notification (embed format, default)
curl -X POST http://localhost:8080/api/notify \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"message": "Build succeeded!", "title": "CI/CD"}'

# A notice the person must act on: a card on the Console's secretary home
curl -X POST http://localhost:8080/api/notify \
  -H "Content-Type: application/json" \
  -d '{"message": "Meeting starts in 21 minutes", "kind": "action", "key": "meeting:weekly"}'

# Send plain text notification (no embed)
curl -X POST http://localhost:8080/api/notify \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"message": "Deployment done!", "format": "text"}'

# Send a Discord Poll
curl -X POST http://localhost:8080/api/notify \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Vote now",
    "poll": {
      "question": "Which release track?",
      "answers": ["Stable", "Beta", "Nightly"],
      "duration_hours": 24,
      "allow_multiselect": false
    }
  }'

# Register a recurring task
curl -X POST http://localhost:8080/api/tasks \
  -H "Authorization: Bearer your-secret" \
  -H "Content-Type: application/json" \
  -d '{"name": "daily-standup", "prompt": "Daily standup summary", "interval_seconds": 86400}'
```

---

[功能指南](features.md) · [功能参考](reference.md) · [快速开始与配置](getting-started.md) · **自动化、调度器与 REST API** · [架构与项目背景](architecture.md)
