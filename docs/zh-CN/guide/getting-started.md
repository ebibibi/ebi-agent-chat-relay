# 快速开始与配置

← 返回 [README](../README.md) · [功能指南](features.md) · [功能参考](reference.md) · **快速开始与配置** · [自动化、调度器与 REST API](automation.md) · [架构与项目背景](architecture.md)

## 快速开始 — 5 分钟在 Discord 中运行 Claude 或 Codex

**前提条件：**

- Python 3.12+
- 以下至少一项：
  - [Claude Code CLI](https://docs.anthropic.com/en/docs/claude-code) — 已安装并认证（`claude login`）。推荐 Anthropic Pro/Max 订阅用户使用。
  - [OpenAI Codex CLI](https://github.com/openai/codex) — `npm install -g @openai/codex` 然后 `codex login`。使用你现有的 ChatGPT Plus/Pro/Business 订阅。
- 两者可同时安装。运行时用 `/backend` 在它们之间切换（见[后端切换](features.md#后端切换--按需使用-claude--codex--本地--ag-ui--pi)）。

**平台支持：** 在 **Linux** 上开发、测试和生产运行，完整的测试套件也在 Linux 上运行。在 **macOS** 和 **Windows** 上，CI 会安装 Console、运行计划并让其自动启动，其中 AI CLI 由替代程序代替。这两个平台的实际使用较少，欢迎报告错误。

### 第一步 — 创建 Discord Bot（一次性，约 2 分钟）

1. 前往 [discord.com/developers/applications](https://discord.com/developers/applications) → **New Application**
2. 导航到 **Bot** → 在 Privileged Gateway Intents 下启用 **Message Content Intent**
3. 复制 Bot **Token**
4. 前往 **OAuth2 → URL Generator**：作用域 `bot` + `applications.commands`，权限：Send Messages, Create Public Threads, Send Messages in Threads, Add Reactions, Manage Messages, Read Message History
5. 打开生成的 URL → 将 Bot 邀请到你的服务器

### 第二步 — 运行设置向导

无需克隆或编辑 `.env`——向导会为你完成一切：

```bash
# With uvx (no install needed):
uvx --from "git+https://github.com/ebibibi/ebi-agent-chat-relay.git" ccdb setup

# Or after cloning:
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git
cd ebi-agent-chat-relay
uv run ccdb setup
```

向导将：
1. 对照 Discord API 验证你的 Bot token
2. **自动列出可用频道**——只需选一个数字（无需复制 ID）
3. 询问你的工作目录和模型偏好
4. 写入 `.env` 并提议立即启动 Bot

```
╔══════════════════════════════════════════════════════╗
║          ccdb setup — interactive wizard             ║
╚══════════════════════════════════════════════════════╝

Step 1 — Claude Code CLI
  ✅  claude found

Step 2 — Discord Bot Token
  Bot Token: [paste here]
  Validating token… ✅  Logged in as MyBot#1234

Step 3 — Discord Channel ID
  Fetching channels via Discord API… ✅  Found 5 text channel(s)

   1. #general        (My Server)
   2. #claude-code    (My Server)
   3. #dev            (My Server)
   ...

  Select channel [1-5]: 2
  ✅  #claude-code (123456789012345678)

  ...

  ✅  Written: .env
  Start the bot now? [Y/n]: y
```

### 启动 / 停止

```bash
ccdb start    # start the bot (reads .env in current dir)
ccdb start --env /path/to/.env   # custom .env location
ccdb start --mode console        # web console only: no Discord, no .env needed
```

在配置的频道发送消息——Claude 将在新线程中回复。

`--mode console` 需要 [`console` extra](../../console.md#enable-it)；见[不使用 Discord 运行](../../console.md#run-without-discord)。

如果 `ccdb start` 立即停止，消息会说明该怎么做：

- **`No .env file found`** — 运行 `ccdb setup` 创建该文件，或仅启动控制台。如果传入了 `--env`，请检查路径：即使使用 `--mode console`，你指定的文件也必须存在。
- **`Port … is already in use`** — ccdb 可能已在运行。停止另一个进程，或将消息中指出的变量（如 `API_PORT`）设为空闲端口。

### 作为 systemd 服务运行（生产环境）

对于生产部署，在 systemd 下运行 Bot，使其开机自启并在失败时自动重启。
如果只运行 Console，或使用 macOS 或 Windows，请参见[让计划持续运行](../../always-on.md#start-by-itself)。

仓库附带了一个可直接改用的模板（`discord-bot.service`）和一个预启动脚本（`scripts/pre-start.sh`）。复制并自定义它们：

```bash
# 1. Edit the service file — replace /home/ebi and User=ebi with your paths/user
sudo cp discord-bot.service /etc/systemd/system/mybot.service
sudo nano /etc/systemd/system/mybot.service

# 2. Enable and start
sudo systemctl daemon-reload
sudo systemctl enable mybot.service
sudo systemctl start mybot.service

# 3. Check status
sudo systemctl status mybot.service
journalctl -u mybot.service -f
```

**`scripts/pre-start.sh` 做什么**（作为 `ExecStartPre` 在 Bot 进程之前运行）：

1. **`git pull --ff-only`** — 从 `origin main` 拉取最新代码
2. **`uv sync`** — 使依赖与 `uv.lock` 保持同步
3. **导入验证** — 验证 `claude_discord.main` 能干净地导入
4. **自动回滚** — 如果导入失败，回退到上一个提交并重试；在失败或成功时发布一条 Discord webhook 通知
5. **Worktree 清理** — 移除崩溃会话遗留的陈旧 git worktree

该脚本动态检测仓库根目录（对 `readlink -f` 使用 `$0`），因此无论用户把仓库克隆到哪里都能工作——脚本本身无需编辑路径。它还会从 `uv` 自动发现 `PATH` 二进制文件；如有需要可通过 `CCDB_UV_BIN` 环境变量覆盖。

脚本需要 `DISCORD_WEBHOOK_URL` 中的 `.env` 变量以发送失败通知（可选——没有它脚本也能工作）。

#### 工具链 PATH — 在 `.env` 中设置

systemd 以一个最小的默认 `PATH`（通常是 `/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin`）启动单元，且从不 source `~/.bashrc` 或 `~/.profile`。Bot 继承那个 `PATH`，它派生的每个 Claude/Codex 会话也一样——会话以 Bot 的环境（减去被剥离的密钥）运行。

结果令人困惑：在你的终端里能用的构建，在 Discord 会话中却失败，或者悄无声息地对着一个较旧的系统级二进制文件运行，因为安装在 `~/.local/bin` 或 `~/.npm-global/bin` 下的工具对该服务是不可见的。

由于该服务通过 `.env` 加载 `EnvironmentFile=`，在那里设置 `PATH` 可以一次性修复 Bot 和每个会话：

```bash
# .env — match your interactive shell's PATH
PATH=/home/you/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/snap/bin
```

重启服务（`sudo systemctl restart mybot.service`），然后从一个 Discord 会话中让 Claude 运行 `which node && node --version` 来确认。

### 自定义 Cog（无需 fork 即可扩展）

将 Python 文件放入一个目录即可添加你自己的功能——无需 fork、无需子类、无需打包：

```bash
ccdb start --cogs-dir ./my-cogs/
# Or: CUSTOM_COGS_DIR=./my-cogs ccdb start
```

目录中的每个 `.py` 文件必须暴露一个 `async def setup(bot, runner, components)`：

```python
from discord.ext import commands

class GreeterCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_join(self, member):
        channel = self.bot.get_channel(self.bot.channel_id)
        await channel.send(f"Welcome {member.mention}!")

async def setup(bot, runner, components):
    await bot.add_cog(GreeterCog(bot))
```

以 `_` 为前缀的文件会被跳过。如果某个 Cog 加载失败，其他 Cog 仍会正常加载。

参见 [`examples/ebibot/`](../../../examples/ebibot)，这是一个完整的真实世界示例，包含提醒、Todoist 看门狗、自动升级和文档同步。

**`examples/ebibot/cogs/` 中的内置示例：**

| Cog | 用途 |
|-----|------|
| `ReminderCog` | 基于 Discord 的提醒调度 |
| `AutoUpgradeCog` | Webhook 触发的包升级 |
| `DocsSyncCog` | 推送时自动同步文档 |
| `AlertResponderCog` | 通用告警监控——将来自监控系统的告警转发到 Discord 并触发一个 Claude Code 调查会话 |
| `JobFailureTriageCog` | 自动调查通过 webhook 嵌入消息发布的调度器任务故障 |
| `ThreadCompletionCog` | 将用户删除线程视为工作完成，批量处理删除事件，根据留存的会话记录归档工作。运行 `/thread-completion on` 前关闭 |

---

### 最小化 Bot（作为包安装）

如果你已经有一个 discord.py Bot，可以将 ccdb 作为包添加，而不必另起炉灶：

```bash
uv add git+https://github.com/ebibibi/ebi-agent-chat-relay.git
```

创建一个 `bot.py`：

```python
import asyncio
import os
from dotenv import load_dotenv
import discord
from discord.ext import commands
from claude_discord import ClaudeRunner, setup_bridge

load_dotenv()

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)
runner = ClaudeRunner(
    command="claude",
    model="sonnet",
    working_dir="/path/to/your/project",
)

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")
    await setup_bridge(
        bot,
        runner,
        claude_channel_id=int(os.environ["DISCORD_CHANNEL_ID"]),
        allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
    )

asyncio.run(bot.start(os.environ["DISCORD_BOT_TOKEN"]))
```

`setup_bridge()` 自动配置所有 Cog。更新到最新版本：

```bash
uv lock --upgrade-package claude-code-discord-bridge && uv sync
```

#### 多频道设置

要将 Bot 部署到多个 Discord 频道，在 `claude_channel_ids` 之外（或替代它）传入 `claude_channel_id`：

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_id=int(os.environ["DISCORD_CHANNEL_ID"]),   # primary (fallback for thread creation)
    claude_channel_ids={
        int(os.environ["DISCORD_CHANNEL_ID"]),
        int(os.environ["DISCORD_CHANNEL_ID_2"]),
    },
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

每个频道都完全独立——任何配置频道中的消息都会派生一个新的 Claude 会话线程，`/skill` 命令也在所有频道中通用。`claude_channel_id` 为向后兼容而保留，并在 `/skill` 命令于配置频道之外被调用时用作线程创建的回退目标。

#### 机器人监听范围 — 免提及频道与点名提及

`claude_channel_ids` 列出**无需提及**的频道：其中及下属线程的所有消息都直接交给 Claude。在服务器其他位置，机器人**仅在有人提及时**回答。

所以配置决定 ccdb 在哪里能*自由发言*。未特意配置的频道默认安静，同时无需改配置就能从任何地方点名召唤机器人。

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111},          # #111: no mention needed, every message runs Claude
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
# Anywhere else in the guild: "@YourBot what do you think?" starts a session; silence otherwise.
```

满足任一条件，Claude 就会响应：

- 消息位于**免提及频道**（或其下的线程），遵循会话流程：频道消息开启线程，线程内回复延续该会话；或者
- **该条消息提到了机器人**。其他地方的*每条*消息都要单独提及，即使线程由 ccdb 自己创建。创建线程不代表一直获得同意，人们仍会在里面彼此交谈，无人要求的运行只会造成干扰。

**提及就地回复。** 不新建线程，在频道提及就在频道回答，在线程提及就在线程回答。另开线程会让回答脱离原来的讨论，在无人阅读的地方留下运行中的会话。若频道或线程已有会话，就恢复它，之后再提及会继续同一项工作。

提及机制从不处理私信，所有地方都先执行用户限制（`allowed_user_ids`）。

若要恢复*仅在配置频道*生效、其他地方提及无效的旧版严格行为，请关闭提及机制：

```
CCDB_MENTION_ANYWHERE=false
```

##### 回答前了解对话背景

被提及时，Claude 往往没看到之前的讨论。ccdb 会在提示前附上**该频道或该线程最近 7 天**的记录，让答复切合实际话题。读完整个线程看似合理，但长达数月的线程会为大量无关内容浪费令牌，因此同时限制时间、消息数（200）和总长度（12,000 字符，从最旧处裁剪，确保保留要回复的轮次）。

```
CCDB_THREAD_CONTEXT_DAYS=7   # 0 disables the transcript entirely
```

在免提及频道内，仅对非 ccdb 创建的线程使用记录。自己的会话线程已看过每轮对话，重发只会浪费令牌。

##### 仅提及频道（旧版）

`mention_only_channel_ids` 将某频道移出免提及集合。启用提及机制后，*不列出*该频道效果相同，因此仅在已列出父频道而需排除一个子频道时有用。

```
MENTION_ONLY_CHANNEL_IDS=222,333
```

#### 内联回复频道

要让 Bot 在特定频道中**直接在频道内响应**（不创建线程）（对个人命令频道很有用，那里线程会增加不必要的杂乱）：

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111, 333},
    inline_reply_channel_ids={333},  # bot replies inline in #333, no thread created
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

或通过环境变量（逗号分隔的频道 ID）：

```
INLINE_REPLY_CHANNEL_IDS=333,444
```

内联回复模式下，Claude 直接在频道发消息，不另开线程。频道本身是连续对话，内部跟踪会话，后续消息恢复同一 Claude 会话，直至 `/clear` 重置。

#### 纯聊天频道

要在特定频道中隐藏技术 UI（工具 embed、思维块、会话开始/完成通知、待办列表）并**只显示 Claude 的文本回复**——对有非技术用户围观的面向公众的频道很有用：

```python
await setup_bridge(
    bot,
    runner,
    claude_channel_ids={111, 444},
    chat_only_channel_ids={444},  # only text shown in #444; tool details hidden
    allowed_user_ids={int(os.environ["DISCORD_OWNER_ID"])},
)
```

或通过环境变量（逗号分隔的频道 ID）：

```
CHAT_ONLY_CHANNEL_IDS=444,555
```

在纯聊天模式下，无论该设置如何，权限请求和 `AskUserQuestion` 提示都**始终显示**——它们需要人类输入且必须可见。

## 配置

有关空闲时限、附件重试、凭据和启动回滚，见[运行时恢复与控制面边界](../../runtime-reliability.md)。

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `DISCORD_BOT_TOKEN` | 你的 Discord Bot token | （必填） |
| `DISCORD_CHANNEL_ID` | Claude 聊天频道 ID | （必填） |
| `CCDB_BACKEND` | 使用的后端：`claude`、`codex`、`local`、`agui`、`pi` 或 `antigravity` | `claude` |
| `CCDB_COMMAND` | CLI 二进制文件的路径或名称（覆盖 `CLAUDE_COMMAND`）。由从 `CCDB_BACKEND` 选出的初始 runner 使用；当 `/backend` 在运行时切换时，由下面两个各后端变量取代。 | _（自动：`claude` 或 `codex`）_ |
| `CCDB_CLAUDE_COMMAND` | Claude CLI 二进制文件的显式路径。每当 `BackendFactory` 活跃时由 `/backend claude` 使用，无论初始 `CCDB_BACKEND` 是什么。回退到 `CLAUDE_COMMAND`，再回退到 `claude`（PATH）。 | （可选） |
| `CCDB_CODEX_COMMAND` | OpenAI Codex CLI 二进制文件的显式路径。在 systemd 下运行 Bot 时必需（默认服务 PATH 不含 `~/.npm-global/bin`）。回退到 `codex`（PATH）。 | （可选） |
| `CCDB_CODEX_SANDBOX_OVERRIDE` | 可选的部署级 Codex `--sandbox` 覆盖值：`read-only`、`workspace-write` 或 `danger-full-access`。未设置则使用 Codex CLI 默认值。仅当信任主机外层隔离且操作系统命名空间限制导致 Codex 沙箱无法启动时才用 `danger-full-access`。有意禁止按线程设置。 | （可选） |
| `CCDB_AGUI_URL` | `/backend agui` 的确切 HTTP(S) 运行端点。拒绝重定向。 | （`agui` 必需） |
| `CCDB_AGUI_TOKEN` | AG-UI 端点的可选 Bearer 令牌。从 Claude/Codex 子进程环境移除。 | （可选） |
| `CCDB_AGY_COMMAND` | Google Antigravity CLI（`agy`）的显式路径，供 `/backend antigravity` 使用。agy 安装在 `~/.local/bin`，systemd 单元的 PATH 通常不含该目录。回退到 `agy`（PATH）。见 [Antigravity](../../backends.md#google-antigravity-agy)。 | （可选） |
| `CCDB_PI_COMMAND` | [pi](https://github.com/earendil-works/pi) CLI 可执行文件的显式路径。回退到 `pi`（PATH）。 | （可选） |
| `CCDB_PI_ALLOW_UNSANDBOXED` | 设为 `1` 才允许 `/backend pi` 启动。pi 非交互模式无沙箱或审批循环，ccdb 默认拒绝本轮，避免无沙箱运行。见 [pi 后端](../../pi-backend.md)。 | `0` （后端拒绝运行） |
| `CCDB_PI_MODEL` | pi 默认模型全名（`anthropic/claude-opus-5`、`ollama/gpt-oss:120b`）。未设时由 pi 自选默认模型，账号凭据未必有权调用。`/model set` 可按线程或全局覆盖。见 [pi 后端](../../pi-backend.md)。 | （可选） |
| `CCDB_PI_HOME` | pi 配置目录非 `~/.pi` 时指定，仅用于查找 `/model` 自动补全读取的模型目录。 | `~/.pi` |
| `CONTEXT_LINKS_CONFIG` | `ContextLinksCog` 读取的上下文链接 JSON 文件路径。文件缺失或格式错误时静默停用。 | `context_links.json` |
| `CCDB_PUBLIC_API_URL` | 将 `/open/obsidian?vault=…&file=…` 重定向到相应 `obsidian://` URI 的 HTTPS 端点基础网址。设置后 Obsidian 上下文链接显示为可点击的 Discord 按钮，取代嵌入文本。ccdb 本身不提供重定向。 | （可选） |
| `CCDB_PI_APPROVE_PROJECT` | 设为 `1` 允许 pi 加载项目内 `.pi/` 设置、技能和扩展。默认关闭，避免检出的仓库重新配置其中运行的代理。 | `0` |
| `CCDB_PI_CLAUDE_PLUGIN_SKILLS` | 将所有已启用的用户级 Claude Code 插件技能通过 `--skill` 传给 pi，让 pi 线程保留 Claude 线程的插件技能。设为 `0` 关闭。 | `1` |
| `PATH` | Bot **及其派生的每个 CLI 会话**的二进制搜索路径——会话继承 Bot 的环境。在 systemd 下运行时应在 `.env` 中设置它，systemd 以最小 PATH 启动单元且从不读取 `~/.bashrc` / `~/.profile`。见[工具链 PATH](#工具链-path--在-env-中设置)。 | （继承自父进程） |
| `CCDB_MODEL` | 使用的模型（覆盖 `CLAUDE_MODEL`） | `sonnet` |
| `CCDB_MODEL_DISCOVERY` | 设为 `0` 使 `/model` 自动补全停止查询 Anthropic 模型端点以获取凭据可见模型，也停止读取 Codex 和 pi CLI 的本地模型目录，始终使用静态建议列表。发现过程只读，复用 Claude Code CLI 身份验证，离线、未认证或使用 Bedrock/Vertex/Foundry 时自动回退 | `1` |
| `CCDB_PERMISSION_MODE` | CLI 权限模式（覆盖 `CLAUDE_PERMISSION_MODE`） | `acceptEdits` |
| `CCDB_STATUS_LANG` | Codex 状态栏标签（`週次` / `クレジット` / `上限到達`）的语言。`en` 将其显示为 `7d` / `credits` / `limit reached`，与其他界面英文一致。未知值回退 `ja`。只影响标签，不影响日文提示和短语匹配。 | `ja` |
| `CCDB_PERMISSION_TIMEOUT_SECONDS` | 权限询问等待回答多久后视为拒绝。参见[权限模式](#权限模式--在--p-模式下哪些有效) | `120` |
| `CCDB_DANGEROUSLY_SKIP_PERMISSIONS` | 跳过所有权限检查——覆盖 `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` | `false` |
| `CCDB_WORKING_DIR` | CLI 工作目录（覆盖 `CLAUDE_WORKING_DIR`） | 当前目录 |
| `CCDB_ALLOWED_TOOLS` | 允许工具的逗号分隔列表（覆盖 `CLAUDE_ALLOWED_TOOLS`） | （可选） |
| `CCDB_CHANNEL_IDS` | 额外的频道 ID，逗号分隔（覆盖 `CLAUDE_CHANNEL_IDS`） | （可选） |
| `CLAUDE_COMMAND` | Claude CLI 二进制文件的路径或名称（旧名称——推荐 `CCDB_COMMAND`）。用于锁定特定版本（例如 `CLAUDE_COMMAND=/usr/local/lib/node_modules/@anthropic-ai/claude-code@2.1.77/cli.js`）——有助于避免较新 CLI 版本中的回归。 | `claude` |
| `CLAUDE_MODEL` | 使用的模型（旧名称——推荐 `CCDB_MODEL`） | `sonnet` |
| `CLAUDE_PERMISSION_MODE` | CLI 权限模式（旧名称——推荐 `CCDB_PERMISSION_MODE`） | `acceptEdits` |
| `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` | 跳过所有权限检查（旧名称——推荐 `CCDB_DANGEROUSLY_SKIP_PERMISSIONS`） | `false` |
| `CLAUDE_WORKING_DIR` | Claude 的工作目录（旧名称——推荐 `CCDB_WORKING_DIR`） | 当前目录 |
| `MAX_CONCURRENT_SESSIONS` | 所有路径（聊天、技能、调度器、webhook）的 Claude CLI 最大并发会话数。在 [Ebi AI Console](../../console.md#running-work) 修改的上限（1–32）会保存，重启后优先于此值 | `3` |
| `SESSION_TIMEOUT_SECONDS` | 会话**空闲**超时秒数，每次输出都重置，因此活跃流可超过该时长。设为 `0` 明确禁用时限 | `300` |
| `CCDB_PR_COMPLETION_OWNER` | 指定 GitHub 所有者，其非草稿 `session/<thread_id>` PR 会触发一次自动完成续接。需要已认证的 `gh`，留空禁用。 | （可选） |
| `DISCORD_OWNER_ID` | Claude 需要输入时 @提及 的用户 ID | （可选） |
| `COORDINATION_CHANNEL_ID` | 用作 AI 休息室频道默认回退的频道 ID | （可选） |
| `CCDB_MENTION_ANYWHERE` | 为真时在服务器任意频道或线程提及即可召唤 Claude，设为 `false` 则只监听配置的频道 | `true` |
| `CCDB_THREAD_CONTEXT_DAYS` | 提及唤醒 Claude 时，在提示前附加所在频道或线程历史的天数（`0` 禁用） | `7` |
| `MENTION_ONLY_CHANNEL_IDS` | 从免提及集合中排除的频道 ID，逗号分隔（旧版，现在不列出频道即可达到同样效果） | （可选） |
| `INLINE_REPLY_CHANNEL_IDS` | Bot 内联回复（不创建线程）的频道 ID，逗号分隔 | （可选） |
| `CHAT_ONLY_CHANNEL_IDS` | 纯聊天模式的频道 ID，逗号分隔——只显示 Claude 的文本回复；所有技术 embed（工具、思维、会话信息、待办）都被隐藏 | （可选） |
| `WORKTREE_BASE_DIR` | 仓库的父目录，用于扫描会话工作树。强烈建议设置：会话始终收到创建 `wt-{thread_id}` 的指令，未设置就永远不会自动清理 | （可选） |
| `CLI_SESSIONS_PATH` | `~/.claude/projects` 的路径，用于发现 CLI 会话（启用 `/sync-sessions`）和搜索记录正文（`/search body:True`、`GET /api/search?body=1`）。默认标准路径 `~/.claude/projects`，运行过 Claude Code 即可零配置搜索正文 | （可选） |
| `CUSTOM_COGS_DIR` | 启动时加载的自定义 Cog 文件目录（见[自定义 Cog](#自定义-cog无需-fork-即可扩展)） | （可选） |
| `CLAUDE_ALLOWED_TOOLS` | Claude CLI 允许工具的逗号分隔列表（旧名称——推荐 `CCDB_ALLOWED_TOOLS`） | （可选） |
| `CLAUDE_CHANNEL_IDS` | 多频道设置的额外频道 ID（逗号分隔）（旧名称——推荐 `CCDB_CHANNEL_IDS`） | （可选） |
| `CCDB_SPAWN_THREAD_MARKER` | 为 `POST /api/spawn` 创建的线程标题添加前缀，以便在频道列表辨认代理发起的线程。空字符串禁用 | `🤖` |
| `CCDB_SPAWN_PARENT_MARKER` | 为派生子线程的线程添加标题前缀，位于自身名称之前。空字符串禁用 | `🌳` |
| `CCDB_DONE_THREAD_MARKER` | 代理报告完成时添加的线程前缀，下次人工回复时移除。空字符串禁用 | `✅` |
| `CCDB_WAITING_THREAD_MARKER` | 本轮结束等待人工回答时添加的前缀（未答的 AskUserQuestion 或 `POST /api/threads/{id}/waiting`）。下次人工回复时移除。空字符串禁用 | `❓` |
| `CCDB_REVIEW_THREAD_MARKER` | 本轮结束有交付物待人工审查时添加的前缀（`POST /api/threads/{id}/review`）。下次人工回复时移除。空字符串禁用 | `👀` |
| `CCDB_ACTION_THREAD_MARKER` | 本轮结束有人必须在聊天外执行的待办时添加的前缀（`POST /api/threads/{id}/action`）。下次人工回复时移除。空字符串禁用 | `📋` |
| `CCDB_ERROR_THREAD_MARKER` | 本轮出错结束时添加的前缀。下次人工回复时移除。空字符串禁用 | `⚠️` |
| `CCDB_SETTLE_TURNS` | 当一轮结束时既没有卡片、完成候选，也没有任何会恢复对话的事项，先向代理询问一次下一步是什么，仍无结果则向人发送卡片。`0` 关闭此功能。见[一轮如何结束](../../turn-endings.md) | `1` |
| `CCDB_SCHEDULED_THREAD_MARKER` | 有定时任务等待向线程发布时添加的前缀（触发、禁用或删除任务时移除）。空字符串禁用 | `⏰` |
| `CCDB_JOBS_DIR` | 存放定义[私有任务](../../private-jobs.md)的 `*.toml` 文件的文件夹 | 中继数据库旁的 `jobs.d` |
| `CCDB_JOBS_HOST` | 由谁运行私有任务：`console`；若由 `ccdb jobs serve` 运行则为 `process`。参见[长时间任务](../../private-jobs.md#long-jobs-run-them-outside-the-console) | Console，直到 `ccdb jobs serve` 运行过一次私有任务 |
| `CCDB_AUTOMATION_JOBS_URL` | 外部调度器任务 JSON 列表的地址，显示在 Schedules 界面上。参见[格式](../../schedules.md#show-the-jobs-of-your-own-scheduler) | （可选） |
| `CCDB_WAIT_CWD_ROOTS` | 等待探针的 `cwd` 必须位于这些目录下（用 `os.pathsep` 分隔，经 `realpath` 解析后检查） | 中继用户主目录 |
| `THREAD_INBOX_ENABLED` | 启用持久线程收件箱（将会话分类为 `waiting`/`done`/`ambiguous`，通过 `claude -p` 执行，显示在线程仪表板） | `false` |
| `THREAD_AUTO_RENAME` | 为新的 Discord 线程和通过 Console 快速记录创建的对话建议简短标题，仅使用 Console 的模式也支持。收到三条人工回复且经过 15 分钟后，后台 Claude CLI 调用可重新考虑标题。明确指定的标题和现有标签始终受到保护。参见[自动生成对话标题](reference.md#自动生成对话标题)。 | `false` |
| `CCDB_ACCOUNT_POOLS_FILE` | TOML 文件路径，按后端列出已登录的 Claude Code / Codex 配置目录及每会话或每轮选择策略。启动时验证，未设置则每个后端保留一个隐式登录。见[账号池](../../account-pools.md) | （可选） |
| `CCDB_CLI_ENV_FILE` | 一个 `KEY=VALUE` 文件的路径，其变量在每次调用时合并到 CLI 子进程环境中。更改立即生效，无需重启 Bot。对临时 API 路由（如 Azure Foundry）很有用 | （可选） |
| `CCDB_LOG_FILE` | 日志文件路径。设置后，将在默认 stdout 处理器旁边添加一个轮转文件处理器（10 MB × 5 个备份）。对监控和告警很有用。 | （可选） |
| `API_HOST` | REST API 绑定地址 | `127.0.0.1` |
| `API_PORT` | REST API 端口（设置后启用 REST API） | （可选） |
| `CCDB_API_SECRET` | 可选的控制面 Bearer 密钥，也会提供给会话运行器。绑定非回环地址时必需 | （可选） |
| `CCDB_CONTROL_PLANE_HOST_GUARD` | 控制面拒绝非本地 Host/Origin 及转发头。明确配置身份验证的代理可用 `0` 关闭 | `1` |
| `CCDB_INGEST_TOKEN` | `POST /api/ingest` 的 Bearer 令牌（独立于 `api_secret`）；未设置时该端点返回 `503` | （可选） |
| `CCDB_INGEST_ENTRA_TENANT_ID` / `CCDB_INGEST_ENTRA_CLIENT_ID` / `CCDB_INGEST_ENTRA_ALLOWED_OIDS` | 摄取和 Teams 同步路由也接受 Entra ID v2 访问令牌作为 Bearer。三项均必需（白名单为逗号分隔的用户对象 ID），配置不全会记录日志并停用。此配置或 `CCDB_INGEST_TOKEN` 均可启用外部监听器 | （可选） |
| `CCDB_INGEST_ENTRA_SCOPE` | 令牌必须在 `scp` 中携带的委托范围 | `access_as_user` |
| `CCDB_INGEST_REQUIRE_COMPLETE` | 设为 `1` 时，若摄取请求存在缺失附件，则以 `409` 拒绝（依据 `attachments_manifest` 判断），避免依据不完整材料启动会话 | `0` |
| `CCDB_TEAMS_VAULT_ROOT` | `POST /api/teams/sync` 镜像上游线程的目录（每条消息一个文件）。由 `CCDB_INGEST_TOKEN` 控制访问 | `{working_dir}/teams` |
| `CCDB_CONSOLE_PORT` | [Ebi AI Console](../../console.md) 监听端口（需要 `console` 扩展）。未设置则关闭，始终要求身份验证（默认通行密钥登录） | （可选） |
| `CCDB_CONSOLE_HOST` | Ebi AI Console 绑定地址。请放在隧道后并保持回环绑定 | `127.0.0.1` |
| `CCDB_CONSOLE_ACCESS_TEAM_DOMAIN` | 控制台验证其 JWT 的 Cloudflare Access 团队域名（`myteam.cloudflareaccess.com`） | （可选） |
| `CCDB_CONSOLE_ACCESS_AUD` | 控制台前方 Cloudflare Access 应用的 AUD 标签 | （可选） |
| `CCDB_CONSOLE_ALLOWED_EMAILS` | 允许通过 Access 的邮箱，逗号分隔。使用 Access 时必填，即使误改 Access 策略也能防止控制台被开放 | （可选） |
| `CCDB_CONSOLE_TOKEN` | 本地客户端 Bearer 令牌（至少 32 字符）。单独使用时仅限私有网络（tailnet、SSH 隧道、回环） | （可选） |
| `CCDB_CONSOLE_PASSKEYS` | `0` 关闭通行密钥登录（此时必须有 Access 或令牌） | `1` |
| `CCDB_CONSOLE_ORIGIN` | 控制台允许的来源，逗号分隔（如 `https://console.example.com`）。代理改写 `Host` 时请设置 | （取自请求） |
| `CONSOLE_DRAWIO_ORIGIN` | 你自行托管的可信 draw.io 编辑器的来源，用于[在 Console 中编辑 draw.io 图表](../../drawio.md)（开发预览）。使用 `https://`；仅 `localhost` / `127.0.0.1` 可使用 `http://` | （可选） |
| `CCDB_CONSOLE_SESSION_DAYS` | 控制台登录有效天数 | `30` |
| `CCDB_CONSOLE_ENROLL` | `1` 启动时即使已有通行密钥也会记录新的一次性设置码（丢失全部通行密钥后恢复） | （可选） |
| `CCDB_CONSOLE_OIDC_ADDS_PASSKEYS` | `1` 允许 Google / Entra ID 会话在 **🔑 Passkeys → Add a device** 邀请新的通行密钥设备（移除仍须通行密钥会话），适用于身份提供商不接受的设备，如未注册 Intune 的设备 | （可选） |
| `CCDB_CONSOLE_TRIAGE` | `0` 关闭控制台[自动分流](../../console.md#automatic-triage)（快速模型推测优先级、截止日期、下一步和地点） | `1` |
| `CCDB_CONSOLE_TRIAGE_MODEL` | Claude 后端分流模型（`claude --model`） | `haiku` |
| `CCDB_CONSOLE_TIDY_MODEL` | Claude 后端上为 [**Let the AI check and complete**](../../console.md#letting-the-ai-check-and-complete) 阅读线程的模型 | `sonnet` |
| `CCDB_CONSOLE_TRIAGE_CODEX_MODEL` | Codex 后端分流模型（`codex exec -m`） | （Codex 目录中最便宜的模型） |
| `EBI_WORKSPACE_NOTES_FOLDER` | 可选的[控制台 Workspace 集成](../../console.md#optional-ebi-workspace)笔记文件夹绝对路径，必须包含 `02_Contexts`。也接受 `CLAUDE_WORKSPACE_NOTES_FOLDER`。未设置时先检查 `${XDG_CONFIG_HOME:-~/.config}/ebi-workspace/notes-folder`，再检查 `env` 下的同名变量（位于 `~/.claude/settings.local.json`）。不猜测默认知识库 | （可选） |

### 权限模式 — 在 `-p` 模式下哪些有效

通过 ccdb 使用时，Claude Code CLI 运行在 **`-p`（非交互）模式**下。CLI 没有可供询问的终端，因此 ccdb 会把它的权限询问转到 Console、Discord 或 Teams，由你在那里允许或拒绝。两分钟内（`CCDB_PERMISSION_TIMEOUT_SECONDS`）无人回答的询问视为拒绝，Claude 会跳过该步骤继续工作。对于你不在时运行的工作，请选择不会询问的模式；参见[计划](../../schedules.md#permissions-when-nobody-is-there)。

| 模式 | 在 `-p` 模式下的行为 | 建议 |
|------|----------------------|------|
| `default` | ⚠️ 编辑和大多数命令执行前会询问 | 当你想逐步决定，并且能在场回答时 |
| `acceptEdits` | ⚠️ Edit/Write 自动批准，大多数 Bash 命令执行前会询问 | 默认值。你能在场回答时适用 |
| `bypassPermissions` | ✅ 所有工具批准 | 可用，但更推荐下面的标志 |
| **`auto`** | ✅ **AI 分类的安全性**——安全操作自动批准，危险操作被阻止 | **推荐**——安全性与可用性的最佳平衡 |
| `plan` | ✅ AI 分类（偏向只读）——类似 auto 但更保守 | 适合读取密集的工作流 |
| **`CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true`** | ✅ **所有工具批准，无安全检查** | 传统的"yolo"模式——当 auto 模式过于严格时使用 |

**我们的建议：** 设置 `CLAUDE_PERMISSION_MODE=auto`。auto 模式使用一个 AI 分类器自动批准安全操作（文件编辑、本地测试、git push 到工作分支），同时阻止危险操作（强制推送、生产部署、凭据泄露）。这让 Claude 在常规开发工作中拥有完全自主权，而没有 yolo 模式"什么都放行"的风险。

**回退到 yolo 模式：** 如果 auto 模式阻止了你需要的操作，改为设置 `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true`。由于 ccdb 通过 `allowed_user_ids` 控制谁能与 Claude 交互，CLI 层的权限检查只会增加摩擦而没有实质安全收益。名称中的"dangerously"反映的是 CLI 的通用警告；在访问已被门控的 ccdb 语境下，它是一个务实的选择。

> **注意：** 当 `CLAUDE_PERMISSION_MODE` 设为 `auto` 或 `plan` 时，`CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS` 会被自动忽略——这些模式有自己的安全分类器，会被 yolo 标志覆盖。

**若需精细控制**，使用 `CLAUDE_ALLOWED_TOOLS` 允许特定工具而不完全绕过权限：

```env
# Example: allow file operations and code execution, but not web access
CLAUDE_ALLOWED_TOOLS=Bash,Read,Write,Edit,Glob,Grep

# Example: read-only mode — Claude can explore but not modify
CLAUDE_ALLOWED_TOOLS=Read,Glob,Grep
```

常见工具名称：`Bash`、`Read`、`Write`、`Edit`、`Glob`、`Grep`、`WebFetch`、`WebSearch`、`NotebookEdit`。使用此项时设置 `CLAUDE_PERMISSION_MODE=default`（其他模式可能覆盖它）。

**通过 Discord 运行时更改：** 使用 `/tools-set` 在运行时更改允许的工具而无需重启 Bot。该设置会被持久化，并立即对所有新会话生效。使用 `/tools-show` 查看当前配置，或用 `/tools-reset` 恢复到 `.env` 默认值。

> **Discord 中的权限按钮：** 当所用模式会询问时（如 `default` 或 `acceptEdits`），Claude 发出 `permission_request` 事件，ccdb 在线程中显示允许/拒绝按钮。stdin 始终保持打开（stream-json 输入模式），以便 Bot 能把响应发回给 Claude。如果你使用 `auto` 或 `plan` 模式，Claude 会自行决定大多数权限。当 `CLAUDE_DANGEROUSLY_SKIP_PERMISSIONS=true`（yolo 模式）时，ccdb 会**立即自动批准**任何 `permission_request` 事件——不显示允许/拒绝按钮。这是针对一个 CLI 回归（v2.1.78+，上游 [#35895](https://github.com/anthropics/claude-code/issues/35895)）的变通方案，该回归导致 `--dangerously-skip-permissions` 无法绕过文件级敏感路径检查。

## Discord Bot 设置

1. 在 [Discord 开发者门户](https://discord.com/developers/applications)创建一个新应用
2. 创建一个 Bot 并复制 token
3. 在 Privileged Gateway Intents 下启用 **Message Content Intent**
4. 以这些权限邀请 Bot：
   - Send Messages
   - Create Public Threads
   - Send Messages in Threads
   - Add Reactions
   - Manage Messages（用于反应清理）
   - Read Message History

## Microsoft Teams

Teams 是生产级**并列**前端。`claude_discord` 和 `claude_teams` 各自实现 `claude_code_core.frontend` 的接口，互不导入，两者都运行相同的一致性契约测试，避免几个月后才由用户发现 Teams 缺少某项功能。

```bash
uv sync --extra teams
python -m claude_teams manifest --out dist/teams-app.zip
```

常规启动器通过 `CCDB_FRONTENDS=discord,teams` 同时运行 Discord 和 Teams。公开接收端验证 Bot Framework 令牌并将活动入队。私有 `ActivityPuller` 通过出站连接消费活动，把每条提示交给与 Discord 相同的会话运行器，再将结果发回 Teams。会话主机无需入站 Teams 监听器。

Teams 体验有独立设计。Discord 分成十五条消息的答复在这里以**一条**送达，每次工具调用产生的一列嵌入消息变成**一张持续更新的卡片**。Teams 限制每个对话每小时 1,800 次操作，照搬 Discord 会把长会话的全部额度花在历史消息上。

提示可直接回答。按卡片按钮会产生 invoke，系统核对原发布对话后唤醒等待中的会话。权限请求无人应答或卡片无法发布都会被拒绝，没人看见的请求不能因被忽略而获得更宽松的处理。

Teams 支持个人聊天文件授权，使用一次性上传网址，传输任何字节前先核对主机是否属于 Microsoft 自有域名。不支持频道文件投递，私有队列中继尚未转发文件授权 invoke。因频道能力差异，一致性契约运行两遍：个人聊天通过全部 18 项检查，频道恰好失败一项，测试会断言具体是哪一项。

与 Discord 相比，Teams 还需要**公开 HTTPS 端点**、Entra 应用、Azure Bot、可安装的 Teams 应用包，以及公私两端之间的队列。配置值因租户而异，无法在仓库提交一份对所有人都安全正确的通用清单。

请按[端到端 Teams 设置指南](../../teams-setup.md)从注册走到首次 Teams → 代理 → Teams 往返。能力详情见 [Teams 界面行为](../../teams.md)，信任边界和实测运行情况见[中继安全模型](../../teams-relay.md)。

---

[功能指南](features.md) · [功能参考](reference.md) · **快速开始与配置** · [自动化、调度器与 REST API](automation.md) · [架构与项目背景](architecture.md)
