> **Note:** This is an auto-translated version of the original English documentation.
> If there are any discrepancies, the [English version](../../CONTRIBUTING.md) takes precedence.
> **注意:** これは英語のオリジナルドキュメントを自動翻訳したものです。
> 内容に相違がある場合は、[英語版](../../CONTRIBUTING.md)が優先されます。

# Ebi Agent Chat Relay へのコントリビューション

コントリビューションに興味を持っていただきありがとうございます！このプロジェクトは Claude Code によって構築されており、人間と AI エージェント両方からのコントリビューションを歓迎します。

## 外部からのプルリクエストも歓迎します

コラボレーターの権限は不要です。バグ修正、テスト、ドキュメントの修正、翻訳は事前相談なしでリポジトリを Fork して PR を開けます。

- **DCO も CLA も不要です。** 署名や `Signed-off-by` 行の追加は不要です。PR を開くと、貢献にもプロジェクトと同じ MIT ライセンスを適用することに同意したものとみなされます。
- **AI が書いた PR も歓迎します。** Claude Code、Codex など、どのツールでも構いません。人が書いた場合と同じく、動作し、テスト済みで、内容を説明できることが条件です。
- **大きな変更**（バックエンドやフロントエンドの追加、セキュリティモデルや公開設定の変更）は、実装に時間をかける前に Issue か [Discussions](https://github.com/ebibibi/ebi-agent-chat-relay/discussions) で設計について合意してください。
- **セキュリティ上の問題は公開 Issue に書かず、非公開で報告してください。** 手順は [`.github/SECURITY.md`](../../.github/SECURITY.md) にあります。

## Fork からリリースまで

| 手順 | 内容 | 担当 |
|---|---|---|
| 1. Issue | `main` 宛ての PR は Issue を閉じる必要があります（`require-linked-issue` チェック）。既存の Issue を選ぶか、問題と完了条件を書いて新規作成します | あなた |
| 2. ブランチ | Fork して `main` からブランチを作ります（命名規則は後述） | あなた |
| 3. PR | `main` 宛てに PR を開き、説明に `Closes #<issue>` を書きます。チェック項目はテンプレートにあります | あなた |
| 4. CI の実行承認 | 安全のため、外部からの Fork では毎回承認が必要です。変更内容の評価とは別の手続きです。数日以上待っている場合は PR にコメントしてください | メンテナー |
| 5. CI | `test (3.12)` と `test (3.13)` で `ruff check`、`ruff format --check`、`pyright`、`pytest`（ブランチカバレッジ 75% 以上）を実行します。ほかに CodeQL（`Analyze`）、`require-linked-issue`、`console-browser` があります。`console-browser` は、すべての [Console のブラウザテスト](#console-のブラウザテスト)と [Console のアクセシビリティ検査](#console-のアクセシビリティ検査)が通ったときだけ成功します。全チェックの通過が必要です | 自動 |
| 6. レビュー | オーナーの PR は自動承認されますが、外部の PR はすべてメンテナーがレビューします。質問や修正依頼が届くことがあります | メンテナー |
| 7. マージ | `main` に squash merge します | メンテナー |
| 8. リリース | バンプ PR が開いている間は、対象のマージを 1 回の自動パッチリリースにまとめます（[バージョニング](#バージョニング)参照）。手動でバージョンを上げる必要はありません | 自動 |

自分の変更と無関係な原因で CI が失敗した場合は、PR にその旨を書いてください。チェックの無効化やカバレッジ基準の引き下げは避けてください。

## ブランチワークフロー

シンプルな PR ベースのワークフローである **GitHub Flow** を使用しています:

```
main (always releasable)
  ├── feature/add-xxx   → PR → CI passes → review → merge
  ├── fix/issue-123     → PR → CI passes → review → merge
  └── (direct push to main is not allowed)
```

### 手順

1. **Issue を作成または選択**（PR で閉じる必要があります）
2. リポジトリを **Fork**（書き込み権限がある場合はブランチを作成）
3. `main` から**ブランチを作成**
   ```bash
   git checkout -b feature/your-feature-name
   ```
4. **変更を加える** — コードを書き、テストを追加
5. ブランチを **Push** し、説明に `Closes #<issue>` を書いて `main` 宛てに **PR を開く**
6. メンテナーが承認すると **CI が実行**され、Python 3.12/3.13 でテスト、lint、型チェックが行われるほか、Console のブラウザテストと CodeQL セキュリティスキャンも行われます
7. CI とレビューを通過すると **main に squash merge** されます

### ブランチ命名

- `feature/description` — 新機能
- `fix/description` または `fix/issue-123` — バグ修正
- `docs/description` — ドキュメントのみ
- `refactor/description` — 動作変更なしのコード整理

## 開発環境のセットアップ

```bash
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git
cd ebi-agent-chat-relay
uv sync --dev
make setup   # register git hooks (one-time per clone)
```

> **`make setup` は必須です** — 新しくクローンするたびに実行してください。`.githooks/` の pre-commit hook を有効化し、ステージされた Python ファイルの自動フォーマットと lint を行います。
> 実行しないと hook が動作せず、不正なコードがローカルで通過してしまいます（CI では検出されますが、予期せぬビルド失敗に驚くことになります）。
>
> `make check-setup` をいつでも実行して、環境が正常かどうか確認できます。

チェックアウトを Claude Code で開いた場合は、`.claude/settings.json` のプロジェクトフックも、プロンプトの送信時に `core.hooksPath` を `.githooks` に設定し、Claude がチェックアウト内の Python ファイルを編集するたびにそのファイルをフォーマットします。フォーマッターには、`PATH` 上の `python3` と、そのチェックアウトで `uv sync --dev` が作成する環境が必要です。どちらかがなければ何もしません。新しいワークツリーでも、それぞれ `uv sync --dev` を実行してください。

## テストの実行

```bash
uv run pytest tests/ -v --cov=claude_discord
```

PR を提出する前にすべてのテストが通過している必要があります。

1 つのテストが 5 分を超えて実行されると、停止したものとして扱われます。pytest は、テストが止まっている行と
何を待っているかを出力してから、テストの実行全体を終了します。CI ログで `Timeout (0:05:00)!` を探してください。
その上で最後に名前が出ているテストが該当のテストです。

### Console のブラウザテスト

CI は `tests/*.browser.cjs` のファイルをすべて実行し、失敗するとマージできません（`console-browser`）。
次の節のパッケージをインストールしたうえで、1 ファイルだけ、またはすべてを実行します。

```bash
node --test tests/console_phone_squeeze.browser.cjs
tests/run_browser_tests.sh
```

失敗したファイルは、単独でもう一度だけ実行されます。2 回失敗するとチェックは失敗し、1 回だけの失敗なら
プルリクエストに警告が表示されます。

`console_phone_squeeze` は、収まりきらない量の内容を入れた状態で、すべてのビューを小さなスマートフォンの画面で開きます。
一覧の上に行を追加するときは `flex-shrink: 0` を指定してください。横にスクロールする行には最小の高さがないため、
長い一覧に押しつぶされて見えなくなります。

### Console のアクセシビリティ検査

Console のマークアップ、スタイル、キーボード操作、一覧の更新処理を変更したら、CI が `console-accessibility` として
実行するブラウザー検査を手元でも実行してください。CI は Node 22 を使います。

```bash
npm install --no-save --ignore-scripts playwright@1.63.0 axe-core@4.14.1
./node_modules/.bin/playwright install --with-deps chromium
node --test tests/console_accessibility.browser.cjs
```

この検査は、README のスクリーンショットに使う画面（Focus、スレッドツリー、スマートフォン表示）をサンプルデータで
英語と日本語の両方で開きます。文字のコントラスト不足、`tests/console_a11y/` に列挙した axe-core の構造とラベルの
ルールへの違反、24px（幅 700px 以下の画面では 44px）より小さい操作部品があると失敗します。キーボードフォーカス、
スマートフォンの操作部品、[一覧の自動更新の停止](../console.md#pause-list-updates)は別のテストで確認します。
操作部品の枠線とフォーカスリングのコントラストは測定しないため、目視で確認してください。検査を追加するには、
`tests/console_a11y/` に `.cjs` ファイルを置きます。自動的に読み込まれます。`node_modules/` は `.gitignore` に
含まれていないので、コミットに入れないでください。

## 稼働中のボットで動作確認する（dev worktree モード）

ユニットテストだけでは Discord 上の挙動をすべて検証できません。このリポジトリからボットを
起動している場合、ボットの読み込み先を worktree に向けることで、本体ツリーではなく自分の
ブランチを読ませられます。再インストールも editable install の切り替えも不要です:

```bash
git worktree add ../wt-my-feature -b feature/my-feature
cd ../wt-my-feature
make dev-on    # write ~/.ccdb-dev-worktree and restart the bot
# ... exercise the change on Discord ...
make dev-off   # remove the marker and restart back onto the main tree
make drift     # is the bot running the newest code on origin/main?
```

`make dev-on` は worktree のパスを `~/.ccdb-dev-worktree` に書き込みます。
`scripts/pre-start.sh` が仕込む import フックがそのマーカーを読み、`claude_discord` /
`claude_code_core` の import を worktree へ横取りします。`dev-on` / `dev-off` は
`discord-bot` という systemd ユニットを再起動するので、デプロイ構成が異なる場合は
Makefile を調整してください。

**dev モードには有効期限がありません。** `make dev-on` を切り忘れると、サイドブランチが
そのまま本番に居座り続け、マージした PR は「デプロイされたように見えて実際は動いていない」
状態になります。`make drift`（`scripts/check-deploy-drift.sh`）はそれを検出します:
worktree とブランチ名を示し、そのコミットが `origin/main` の祖先かどうかを判定し、
結果として動いていないマージ済みコミット数を数え、dev モードが何日続いているかを報告します。
比較対象はリモート参照で、古くなっている可能性のあるローカル `main` は使いません。
`pre-start.sh` は起動のたびに同じレポートを出力します。

**本体ツリーモードもまた古くなります。** dev worktree の質問にだけ答えて他はすべて `OK` を
返すのでは、「そのために書かれたケースだけを報告し、残りは素通しするガード」になってしまいます。
チェックアウトを更新するのは `pre-start.sh` だけなので、再起動していないボットは起動前に
マージされたコードを提供し続けます。しかもこれは dev モードとまったく同じように無言です。
ツリーは `main` と表示され、`git pull` は成功し続けます。そこで `make drift` は
**実行中のプロセス**と `origin/main` も比較します。誠実な指標は「チェックアウトが遅れているか」
ではなく（再起動を伴わない pull は何も変えません）「ボットの起動後にどのコミットが着地したか」で、
これはサービスの `ActiveEnterTimestamp` から求めます。そのうえで報告するのは、動いていない
コミットのうち **最も古いもの** が何日待たされているかです。最新コミットの経過日数ではなく、
実際の待ち時間の長さがこれにあたります。再起動は意図的にまとめて行うものなので
（実行中のセッションは再起動を生き延びません）、初日から報告はしつつ、失敗扱いにするのは
`CCDB_STALE_DAYS`（デフォルト `3`）を超えてからです。systemd がないマシンや、ユニットを
読み取れない場合は、無言で通過させずにその旨を報告します。ユニット名は `CCDB_SERVICE` で
上書きできます（デフォルト `discord-bot`）。

**再起動で実際に変わるコミットだけを数えます。** 再起動は実行中のセッションをすべて殺すので、
再起動を要求するアラートはそれに見合うものでなければなりません。見合わなければ運用者は再起動を
見送り、検査は何日も赤のまま放置され、やがて誰も読まなくなります。`docs/`・`tests/`・
`examples/`・`.github/`・`LICENSE`・トップレベルの `*.md` しか触らないコミットは、ボットの
挙動を1ビットも変えられません。`uv.lock` だけを変更し、更新した依存をすべて
`dependency-type: direct:development` と表明している Dependabot のバンプも同様です。
どちらも数えず、報告する経過日数は**再起動が必要なコミットのうち最も古いもの**から求めます。
それ以外はすべて数えます。変更ファイル一覧を読み取れなかったコミットも数えます。分類できない
ものは「数える」でなければならず、「無害と見なす」にしてはいけません。

終了コード: `0` 最新のコードが動作中、または dev モードだがマージ済みコードを動かしている、
`1` ドリフト（未マージのコードで dev モード、またはマージ済みコミットがしきい値を超えて
未デプロイ）、`2` dev モードが設定されているが使用不能でマーカーの参照先が存在しない
（フックは無言で本体ツリーにフォールバックします）。

本体ツリーへ戻す前に `.env` を確認してください。自分のブランチだけが解釈する値は、
本体ツリーではデフォルトにフォールバックし、エラーを出さないまま挙動が変わります。

## コードスタイル

- **フォーマッター**: `ruff format`
- **リンター**: `ruff check`
- **型ヒント**: すべての関数シグネチャに必須
- **Python**: 3.12+（モダンな構文のために `from __future__ import annotations` を使用）

```bash
uv run ruff check claude_discord/
uv run ruff format claude_discord/
```

## Discord スレッドの作成

`create_thread()` の呼び出しでは、必ず共有の自動アーカイブ期間を渡してください:

```python
from ..thread_policy import THREAD_AUTO_ARCHIVE_MINUTES

thread = await channel.create_thread(
    name=name,
    auto_archive_duration=THREAD_AUTO_ARCHIVE_MINUTES,
)
```

Discord の自動アーカイブ期間はスレッド作成時に確定し、既定値は短めです。アーカイブされたスレッドは
チャンネルのスレッド一覧から消えるため、利用者がまだ作業中だと思っている会話が削除されたように
見えてしまいます。`tests/test_thread_policy.py` は `claude_discord/` と、`examples/ebibot/cogs/` の
サンプル Cog の両方を走査し、キーワードを付け忘れた呼び出しや、定数を使わず数値をハードコードした
呼び出しがあると失敗します。これは Discord の挙動に関するルールであって、どのパッケージに書かれた
呼び出しかは関係ありません。カスタム Cog も同じ規則に従います。

## 個人情報を出荷するソースに残さない

このリポジトリは public であり、`examples/ebibot/` は実在するインスタンスの設定そのものです。つまり、
個人的な事情が紛れ込むのはまさにここです。「なぜこの Cog が存在するのか」を docstring に書くのはごく
自然なことであり、そして自然に書こうとすると、その運用をしている人物の名前を書いてしまいます。

`tests/test_no_personal_identifiers.py` は `claude_discord/`、`claude_code_core/`、`claude_teams/`、
`examples/` を走査し、出荷されるソースが実在の人物名を含んでいると失敗します。このチェックは意図的に
狭く作ってあります — 対象は「名前」であって「話題」ではありません。「日本語を書くな」のような広い
ルールや、誰かが使っていそうなツール名の一覧は誤検知を生み、誤検知は抑制され、抑制されたガードは
もはやガードではないからです。

ある機能がどうしても特定個人の運用ルールを必要とする場合は、それをコードに埋め込むのではなく、
リポジトリの外を指し示してください。`ThreadCompletionCog` がその参照実装です。Cog 側には汎用部分
（バッチ化、セッションと transcript の解決、マニフェストの生成）だけを残し、インスタンス固有の指示は
`THREAD_COMPLETION_PROMPT_FILE` が指すファイルから読み込みます。パスが読めない場合は、処理を落とすの
ではなく汎用プロンプトにフォールバックします。

## プロジェクト構造

- `claude_code_core/` — バックエンド非依存コアライブラリ: `SessionBackend` プロトコル、`ClaudeRunner`、`CodexRunner`、`create_backend()` ファクトリー、パーサー、型定義、SQLite モデル
- `claude_discord/claude/` — `claude_code_core` からの後方互換性のための再エクスポート
- `claude_discord/cogs/` — Discord.py の Cog（chat、skill コマンド、webhook トリガー、自動アップグレード）
- `claude_discord/database/` — SQLite セッションおよび通知の永続化
- `claude_discord/discord_ui/` — Discord UI コンポーネント（status、chunker、embeds）
- `claude_discord/console/` — 認証付き Console API、会話の保存、メッセージ検索、任意の Workspace 連携。`static/` に Web クライアントを配置。[コンソールガイド](../console.md)を参照
- `claude_discord/jobs/` — 専用ジョブ（自分のコマンドの実行）と `ccdb jobs` コマンド。[専用ジョブ](../private-jobs.md)を参照
- `claude_discord/ext/` — オプション拡張（REST API サーバー — aiohttp が必要）
- `tests/` — pytest テストスイート

## 変更の提出

1. リポジトリを Fork してフィーチャーブランチを作成
2. 新機能のテストを書く
3. プッシュ前に CI と同じコマンドをローカルで実行します。
   ```bash
   uv run ruff check claude_discord/ claude_teams/
   uv run ruff format --check claude_discord/ claude_teams/
   uv run pyright claude_discord/ claude_teams/
   uv run pytest tests/ --cov=claude_discord --cov-branch --cov-fail-under=75
   ```
4. 何をなぜ変更したかを明記し、Issue を閉じる PR を提出します（`Closes #123`）
5. メンテナーの承認後に CI が実行されます。 すべてのチェックが通過する必要があります

## バージョニング

このプロジェクトは自動バージョニングを採用しているため、**通常のコントリビューションではバージョンを手動で変更する必要はありません。**

- **自動パッチリリース**: `main` への対象のマージごとにパッチバージョンが自動的にインクリメントされ（例: `1.3.0` → `1.3.1`）、そのバンプをマージすると生成ノート付きのタグ付き GitHub Release（`v1.3.1`）として公開されます。リリース告知はマイナー・メジャーリリース時に行います。文書は英語で更新してください。[翻訳の同期](../translation-sync.md) はリリース時期にかかわらず英語の変更を追跡します。バンプは `main` へ直接コミットされません — `issue-driven-main` ルールセットは bypass リストが空なため、ワークフローが `auto/bump-v<version>` ブランチの PR を開き（ルールセットがすべての PR に Issue の紐付けを要求するため、専用の Issue も作成します）、その PR を他と同じようにマージします。以降のマージは開いているバンプ PR にまとめられます。リリースが進まない場合は、[ワークフローが未マージのバンプ PR を確認する方法](merge-events.md#ワークフローが未マージのバンプ-pr-を確認する方法)を参照してください。
- **手動マイナー/メジャーリリース**: `1.4.0` などのマイナー/メジャーリリースを切る場合は、`pyproject.toml` と `CHANGELOG.md` を手動で更新し、`uv lock` を実行して `uv.lock` の editable エントリを同じバージョンに揃えた上で、PR タイトルに `[release]` を含めます。これによりパッチバンプなしで現在のバージョンが GitHub Release としてタグ付け・公開されます。
- **クリーンな環境でのテスト**: マイナー/メジャーリリースには [`clean-install`](../clean-install-test.md) チェックの成功が必要です。新しいマシンで README の手順をたどり、Console を使い、再起動し、前のリリースからアップグレードしてロールバックします。これが成功しない限り、リリースワークフローは `x.y.0` をタグ付けしません。

## 新しい Cog の追加

1. `claude_discord/cogs/your_cog.py` を作成
2. Claude CLI 実行には `_run_helper.run_claude_with_config(RunConfig(...))` を使用
   （旧 `run_claude_in_thread()` shim も引き続き使えるが、新規コードは `run_claude_with_config` を優先）
3. `claude_discord/cogs/__init__.py` からエクスポート
4. `claude_discord/__init__.py` のパブリック API に追加
5. `tests/test_your_cog.py` にテストを書く

## AI 生成コードについて

このプロジェクトは Claude Code によって書かれました。コントリビューションに Claude Code や他の AI ツールを使うのは全く問題ありません — コードが動作し、テストされており、意味を成すことを確認してください。
