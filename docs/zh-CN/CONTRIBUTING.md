# 为 Ebi Agent Chat Relay 贡献

感谢你有兴趣参与！本项目由 Claude Code 构建，欢迎人类和 AI 代理贡献。

## 欢迎外部拉取请求

无需成为协作者，修复错误、补测试、修正文档或翻译都无需事先询问。直接 fork 仓库并提交拉取请求。

- **无需 DCO 或 CLA。** 无需签署任何文件或添加 `Signed-off-by` 行。项目采用 MIT 许可证，提交 PR 即表示你同意贡献采用相同的 MIT 许可证（入站与出站许可一致）。
- **欢迎 AI 编写的 PR**，无论来自你的 Claude Code、Codex 还是其他工具。标准与人类相同：能用、经过测试、你能解释清楚。
- **较大改动**（新后端、新前端、变更安全模型或公开配置接口）请先开 issue 或发起[讨论](https://github.com/ebibibi/ebi-agent-chat-relay/discussions)，投入时间前先就设计达成一致。
- **安全问题请私下报告**，不要开 issue，见 [`.github/SECURITY.md`](../../.github/SECURITY.md)。

## 从 fork 到发布

| 步骤 | 具体内容 | 负责人 |
|---|---|---|
| 1. Issue | 每个提交到 `main` 的 PR 都必须关闭一个 issue（`require-linked-issue` 检查）。使用已有 issue 或新开一个，说明问题和完成标准 | 你 |
| 2. 分支 | Fork 后从 `main` 建分支（命名见下文） | 你 |
| 3. 拉取请求 | 向 `main` 提交，描述中写 `Closes #<issue>`。模板列出了检查项 | 你 |
| 4. 批准 CI | Fork 的工作流须等维护者批准（所有外部贡献者均需批准）。这是安全措施，与改动评价无关。若等待超过几天请在 PR 留言 | 维护者 |
| 5. CI | `test (3.12)` 和 `test (3.13)` 上运行 `ruff check`、`ruff format --check`、`pyright` 和 `pytest`，分支覆盖率至少 75%。另有 CodeQL（`Analyze`）、`require-linked-issue` 和 `console-browser`；只有所有 [Console 浏览器测试](#console-浏览器测试)和 [Console 无障碍检查](#console-无障碍检查)都通过时，`console-browser` 才会通过。必须全部通过 | 自动 |
| 6. 审查 | 每个外部 PR 都由维护者审查。仅所有者的 PR 自动批准，这是有意设计。可能会有问题或修改请求 | 维护者 |
| 7. 合并 | 压缩合并到 `main` | 维护者 |
| 8. 发布 | 有升版 PR 处于打开状态时，符合条件的合并会一起自动发布为一个补丁版本（见[版本管理](#版本管理)）。无需自行升版 | 自动 |

若 CI 因无关问题失败，请在 PR 中说明。不要为通过构建禁用检查或降低覆盖率门槛。

## 分支工作流

我们采用 **GitHub Flow**，一种简单的基于 PR 的流程：

```
main (always releasable)
  ├── feature/add-xxx   → PR → CI passes → review → merge
  ├── fix/issue-123     → PR → CI passes → review → merge
  └── (direct push to main is not allowed)
```

### 步骤

1. **新建或选择 issue**（必需，PR 必须关闭一个 issue）
2. **Fork** 仓库（有写权限也可直接创建分支）
3. 从 `main` **创建分支**：
   ```bash
   git checkout -b feature/your-feature-name
   ```
4. **进行改动**，编写代码并添加测试
5. **推送**分支并向 `main` **提交 PR**，描述中写 `Closes #<issue>`
6. 维护者批准后 **CI 运行**，在 Python 3.12/3.13 进行测试、静态检查和类型检查，另有 Console 浏览器测试和 CodeQL 安全扫描
7. CI 通过且 PR 经审查后，**压缩合并到 main**

### 分支命名

- `feature/description` — 新功能
- `fix/description` 或 `fix/issue-123` — 修复错误
- `docs/description` — 仅文档
- `refactor/description` — 重构代码，行为不变

## 开发环境设置

```bash
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git
cd ebi-agent-chat-relay
uv sync --dev
make setup   # register git hooks (one-time per clone)
```

> 每次重新克隆后**必须执行 `make setup`**。它配置 git 使用 `.githooks/` 下的 pre-commit 钩子，自动格式化和检查已暂存的 Python 文件。否则钩子不会运行，有问题的代码可能在本地漏过（CI 仍能发现，但会意外构建失败）。
>
> 随时运行 `make check-setup` 可确认环境就绪。

如果在 Claude Code 中打开该检出目录，`.claude/settings.json` 中的项目钩子也会在你发送提示词时将 `core.hooksPath` 设为 `.githooks`，并在 Claude 编辑检出目录中的 Python 文件后格式化该文件。格式化程序需要 `PATH` 中有 `python3`，以及 `uv sync --dev` 在该检出目录中创建的环境；缺少时它不会执行任何操作。每个新的 worktree 中也要运行 `uv sync --dev`。

## 运行测试

```bash
uv run pytest tests/ -v --cov=claude_discord
```

提交 PR 前必须通过所有测试。

单个测试运行超过 5 分钟即视为卡住。pytest 会打印它停在哪一行、正在等待什么，然后结束整个测试运行。请在 CI 日志中查找 `Timeout (0:05:00)!`，其上方最后一个列出名称的测试就是卡住的测试。

### Console 浏览器测试

CI 会运行所有 `tests/*.browser.cjs` 文件，任何失败都会阻止合并（`console-browser`）。安装下一节列出的软件包后，可以运行单个文件或全部文件：

```bash
node --test tests/console_phone_squeeze.browser.cjs
tests/run_browser_tests.sh
```

失败的文件会单独再运行一次。两次都失败则检查失败；只失败一次则在拉取请求上显示警告。

`console_phone_squeeze` 会在小屏手机上打开每个视图，并放入超出屏幕容量的内容。在列表上方添加一行时，请为它设置 `flex-shrink: 0`：可横向滚动的行没有最小高度，较长的列表会把它挤压到看不见。

### Console 无障碍检查

如果你修改了 Console 的标记、样式、键盘操作或列表更新，请运行 CI 中名为 `console-accessibility` 的浏览器检查。CI 使用 Node 22：

```bash
npm install --no-save --ignore-scripts playwright@1.63.0 axe-core@4.14.1
./node_modules/.bin/playwright install --with-deps chromium
node --test tests/console_accessibility.browser.cjs
```

它使用示例数据，以英语和日语打开 README 截图中的界面（Focus、线程树和手机布局）。如果文字对比度过低、违反 `tests/console_a11y/` 中列出的 axe-core 结构和标签规则，或控件小于 24px（在宽度不超过 700px 的屏幕上为 44px），检查就会失败。键盘焦点、手机控件和[暂停列表更新](../console.md#pause-list-updates)由单独的测试覆盖。它不测量控件边框或焦点环的对比度，请目视检查。要添加检查，请将 `.cjs` 文件放入 `tests/console_a11y/`，它会被自动加载。`node_modules/` 不在 `.gitignore` 中，请勿将其纳入提交。

## 使用真实机器人测试（开发工作树模式）

单元测试无法覆盖 Discord 界面的所有行为。如果你从本仓库运行机器人，可让它指向工作树，加载你的分支而非主工作树，无需重装或折腾可编辑安装：

```bash
git worktree add ../wt-my-feature -b feature/my-feature
cd ../wt-my-feature
make dev-on    # write ~/.ccdb-dev-worktree and restart the bot
# ... exercise the change on Discord ...
make dev-off   # remove the marker and restart back onto the main tree
make drift     # is the bot running the newest code on origin/main?
```

`make dev-on` 将工作树路径写入 `~/.ccdb-dev-worktree`，由 `scripts/pre-start.sh` 安装的导入钩子读取标记，将 `claude_discord` / `claude_code_core` 导入重定向到工作树。`dev-on` / `dev-off` 会重启名为 `discord-bot` 的 systemd 单元。部署不同时请调整 Makefile。

**开发模式不会过期。** 忘记关闭 `make dev-on` 会让生产环境一直运行旁支，每个合并的 PR *看似*部署了却没生效。`make drift`（`scripts/check-deploy-drift.sh`）可查明情况：列出工作树和分支，说明该提交是否为 `origin/main` 的祖先，统计因此未运行的已合并提交数量，并报告开发模式已开启多久。比较使用远程引用，因为本地 `main` 也可能过期。`pre-start.sh` 每次启动都打印同样的报告。

**主工作树模式也会过期。** 若只检查开发工作树，其余情况一概返回 `OK`，就会放过其他问题。只有 `pre-start.sh` 拉取代码，因此一直未重启的机器人仍运行启动前合并的版本。这个问题同样悄无声息，工作树显示 `main`，每次 `git pull` 都成功。所以 `make drift` 还比较*运行中的进程*与 `origin/main`。准确的指标是依据服务的 `ActiveEnterTimestamp` 找出机器人启动后合入的提交（只拉取不重启不会改变运行状态），再报告其中**最早**的提交等待了多久，反映实际等待时间而非最新提交的年龄。由于重启会中断所有进行中的会话，系统有意合并重启，从第一天起报告，超过 `CCDB_STALE_DAYS`（默认 `3`）才判失败。没有 systemd 或无法读取单元时会明确说明，不会默默通过。`CCDB_SERVICE` 可覆盖单元名（默认 `discord-bot`）。

**只统计重启确实会改变运行状态的提交。** 重启会终止所有进行中的会话，因此告警必须值得重启。否则运维人员拒绝后，检查会连续多天报红，最终无人理会。仅涉及 `docs/`、`tests/`、`examples/`、`.github/`、`LICENSE` 或顶层 `*.md` 的提交不会改变机器人行为。仅修改 `uv.lock` 且所有更新依赖均标为 `dependency-type: direct:development` 的 Dependabot 升版也一样。两类均跳过，报告按*确实*需要重启的最早提交计算等待时间。其余一律计入，包括无法读取文件清单的提交，无法分类时绝不能假定无害。

退出码：`0` 运行最新代码或开发模式运行已合并代码；`1` 存在偏差，开发模式运行未合并代码或已合并提交超期未部署；`2` 已配置开发模式但不可用，标记指向不存在的位置（钩子静默回退主工作树）。

切回前检查 `.env`，只有分支认识的值在主工作树上会回退默认值，行为变化却不报错。

## 代码风格

- **格式化工具**：`ruff format`
- **静态检查工具**：`ruff check`
- **类型提示**：所有函数签名必填
- **Python**：3.12+（用 `from __future__ import annotations` 启用现代语法）

```bash
uv run ruff check claude_discord/
uv run ruff format claude_discord/
```

## 创建 Discord 线程

每次调用 `create_thread()` 都必须传入统一的自动归档时限：

```python
from ..thread_policy import THREAD_AUTO_ARCHIVE_MINUTES

thread = await channel.create_thread(
    name=name,
    auto_archive_duration=THREAD_AUTO_ARCHIVE_MINUTES,
)
```

Discord 在线程创建时固定时限，默认很短。归档线程会从频道线程列表消失，用户认为尚未结束的对话看起来像被删除了。`tests/test_thread_policy.py` 扫描 `claude_discord/` 和 `examples/ebibot/cogs/` 内的示例 Cog，调用处省略关键字或硬编码数字而未使用常量都会失败。规则针对 Discord 的行为，与调用所在包无关，自定义 Cog 同样适用。

## 发布的源码不含个人信息

本仓库公开，而 `examples/ebibot/` 是真实实例的配置，很容易泄露个人信息。写文档字符串说明 Cog *为何*存在很自然，顺手就会写出它服务于谁的工作流程。

`tests/test_no_personal_identifiers.py` 扫描 `claude_discord/`、`claude_code_core/`、`claude_teams/` 和 `examples/`，发布源码出现真实人名就会失败。检查有意仅针对姓名，避免涉及主题。全面禁止日语或列出某人可能使用的工具会产生误报，导致检查被屏蔽，失去保护作用。

功能确实依赖个人习惯时，请从仓库外引用。参考 `ThreadCompletionCog`：Cog 保留通用部分（批处理、会话与记录解析、清单），从 `THREAD_COMPLETION_PROMPT_FILE` 指定的文件读取实例专用指令。路径不可读时回退到通用提示，不丢弃工作。

## 项目结构

- `claude_code_core/` — 独立于后端的核心库：`SessionBackend` 协议、`ClaudeRunner`、`CodexRunner`、`create_backend()` 工厂、解析器、类型和 SQLite 模型
- `claude_discord/claude/` — 重新导出 `claude_code_core` 的内容以保持向后兼容
- `claude_discord/cogs/` — Discord.py Cog（聊天、技能命令、webhook 触发、自动升级）
- `claude_discord/database/` — SQLite 会话和通知持久化
- `claude_discord/discord_ui/` — Discord UI 组件（状态、分块器、嵌入消息）
- `claude_discord/console/` — 需身份验证的控制台 API、对话存储、消息搜索和可选 Workspace 集成，`static/` 包含 Web 客户端。见[控制台指南](../console.md)
- `claude_discord/jobs/` — 私有命令任务和 `ccdb jobs` 命令。见[私有任务](../private-jobs.md)
- `claude_discord/ext/` — 可选扩展（REST API 服务器，需要 aiohttp）
- `tests/` — pytest 测试套件

## 提交改动

1. Fork 仓库并创建功能分支
2. 为新功能编写测试
3. 推送前在本地运行（与 CI 命令相同）：
   ```bash
   uv run ruff check claude_discord/ claude_teams/
   uv run ruff format --check claude_discord/ claude_teams/
   uv run pyright claude_discord/ claude_teams/
   uv run pytest tests/ --cov=claude_discord --cov-branch --cov-fail-under=75
   ```
4. 提交关闭一个 issue 的 PR（`Closes #123`），清楚说明改动内容及原因
5. 维护者批准后运行 CI，所有检查都必须通过

## 版本管理

项目自动管理版本，常规贡献**无需手动升版**。

- **自动补丁发布**：每次符合条件的 `main` 分支合并 都会触发补丁版本递增（例如 `1.3.0` → `1.3.1`）。升版 PR 合并后发布带标签的 GitHub Release（`v1.3.1`），附自动生成的说明。仅在发布主版本和次版本时发布公告。请用英语更新文档。[翻译同步](../translation-sync.md)会跟踪英文原文的变化，无需等待版本发布。升版不会直接写入 `main`，因为 `issue-driven-main` 规则集的豁免列表为空。工作流会开一个 `auto/bump-v<version>` PR（规则要求每个 PR 关闭一个 issue，因此它也有自己的 issue），按常规流程合并。后续合并共用已打开的升版 PR。如果发布停滞，请参阅[工作流如何检查已打开的升版 PR](merge-events.md#工作流如何检查已打开的升版-pr)。
- **手动发布次版本或主版本**：要发布次版本或主版本（例如 `1.4.0`），手动更新 `pyproject.toml` 和 `CHANGELOG.md`，运行 `uv lock` 让 `uv.lock` 的可编辑条目版本一致，再在 PR 标题加入 `[release]`。这样会标记当前版本并发布 GitHub Release，不递增补丁号。
- **全新机器测试**：次版本或主版本发布需要通过 [`clean-install`](../clean-install-test.md) 检查。该检查在新机器上按照 README 操作，使用 Console，重启 Console，从上一个版本升级，再回滚。缺少该检查时，发布工作流不会为 `x.y.0` 打标签。

## 新增 Cog

1. 创建 `claude_discord/cogs/your_cog.py`
2. 用 `_run_helper.run_claude_with_config(RunConfig(...))` 执行 Claude CLI（旧版 `run_claude_in_thread()` 兼容层仍可用，优先使用 `run_claude_with_config`）
3. 从 `claude_discord/cogs/__init__.py` 导出
4. 加入 `claude_discord/__init__.py` 公开 API
5. 在 `tests/test_your_cog.py` 编写测试

## 关于 AI 生成的代码

本项目由 Claude Code 编写。欢迎使用 Claude Code 或其他 AI 工具贡献，只要代码可用、有测试且合乎逻辑即可。
