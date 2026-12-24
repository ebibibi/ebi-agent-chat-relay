# できること

> **注意:** これは英語のオリジナルドキュメントを自動翻訳したものです。内容に相違がある場合は英語版が優先されます。

← [README](../README.md) に戻る · **できること** · [機能リファレンス](reference.md) · [はじめかた](getting-started.md) · [自動化・スケジューラー・REST API](automation.md) · [アーキテクチャとプロジェクトの背景](architecture.md)


### インタラクティブチャット（モバイル / デスクトップ）

Discord が動く場所ならどこでも Claude Code _または_ OpenAI Codex を使用 — スマートフォン、タブレット、デスクトップ。各メッセージがスレッドを作成または継続し、永続的な AI セッションと 1:1 でマッピングされます。`/backend claude` または `/backend codex` でいつでもバックエンドを切り替えられます — スレッドごとに設定するか、グローバルに新しいデフォルトとして設定。

### 並行開発

複数のスレッドを同時に開きます。各スレッドは独自のコンテキスト、作業ディレクトリ、git worktree を持つ独立した AI セッション（Claude Code または Codex）です。よくある使い方:

- **機能開発 + レビューの並行**: あるスレッドで Claude が機能を開発しながら、別のスレッドで Codex が PR をレビュー。
- **複数の開発者**: チームメンバーそれぞれが自分のスレッドを持ち（好みのバックエンドも選べる）、AI Lounge でセッションが互いの状況を把握。
- **安全な実験**: スレッド A でアプローチを試しながら、スレッド B を安定したコードで維持。
- **両 AI で同じプロンプトを A/B テスト**: 同じタスクで 2 つのスレッドを立ち上げ、一方を `/backend claude`、もう一方を `/backend codex` に設定し、diff を並べて比較。

### スケジュールタスク（SchedulerCog）

コード変更なし、再デプロイなしで、Discord の会話または REST API から定期的な Claude Code タスクを登録。タスクは SQLite に保存され、設定可能なスケジュールで実行されます。Claude はセッション中に `POST /api/tasks` で自己登録できます。

```
/skill name:goodmorning         → runs immediately
Claude calls POST /api/tasks    → registers a periodic task
SchedulerCog (30s master loop)  → fires due tasks automatically
```

### 枠を占有せずに CI を待つ（WaitWatcherCog）

パイプラインを見張るだけのターンは、何もしていないのに同時実行枠を 1 つ占有します。代わりにセッションは **wait** — `gh pr checks 12` のようなプローブコマンド — を登録してターンを終えます。ccdb がプローブを再実行し（シェルなし・モデルなし・枠なし）、完了・タイムアウト・失敗の連続のいずれかになった時点で、結果を添えてスレッドを再開します。GitHub、Azure Pipelines、その他ステータスを返すコマンドがあれば何でも使え、webhook や公開エンドポイントは不要です。詳細は [docs/waits.md](../../waits.md) を参照。

```
Claude calls POST /api/waits    → registers the probe, ends its turn
WaitWatcherCog (15s loop)       → runs due probes
probe says done                 → "[WAIT FINISHED]" continuation in the same thread
```

### CI/CD 自動化

GitHub Actions から Discord webhook 経由で Claude Code タスクをトリガー。Claude が自律的に動作 — コードを読み、ドキュメントを更新し、PR を作成し、自動マージを有効化します。

```
GitHub Actions → Discord Webhook → Bridge → Claude Code CLI
                                                  ↓
GitHub PR ←── git push ←── Claude Code ──────────┘
```

**実例:** `main` へのプッシュごとに、Claude が diff を分析し、英語・日本語ドキュメントを更新し、バイリンガル PR を作成し、自動マージを有効化します。人間の操作は不要。

### セッション同期

Claude Code CLI を直接使っている場合は `/sync-sessions` で既存のターミナルセッションを Discord スレッドに同期。最近の会話メッセージを補完するので、スマートフォンから CLI セッションの続きを開けます。

### AI Lounge

並行して動くすべてのセッションが開始を知らせ、互いの近況を読み、他に影響する操作の前に調整するための共通の「控え室」チャンネルです。

ラウンジの使い方（ルール）は、バックエンド固有のシステム／開発者指示（Claude は `--append-system-prompt`、Codex は `developer_instructions`）に一度だけ入り、会話の間ずっとバイト単位で同じに保たれるので、プロンプトキャッシュが効き続けます。ターンごとに変わる部分（ラウンジの最近の投稿、稼働中の他セッションと作業ディレクトリ、圧縮後のガードレール）は、そのターンのメッセージの前に付く短い `<relay-context>` ブロックで差分として届きます。新しいセッションには全体を、再開したターンにはまだ見ていない投稿と、変化があったときだけセッション一覧を載せます。スラッシュコマンドのメッセージにはブロックを付けず、差分は次のメッセージに回します。

```bash
# Sessions post their intentions before starting:
curl -X POST "$CCDB_API_URL/api/lounge" \
  -H "Content-Type: application/json" \
  -d '{"message": "Starting auth refactor on feature/oauth — worktree-A", "label": "feature dev"}'

# Read recent lounge messages (also injected into each session automatically):
curl "$CCDB_API_URL/api/lounge"
```

**投稿は短く — 200 文字、1〜2 行まで。** ラウンジのメッセージは、それ以降に開始する
すべてのセッションに注入されます。つまり長さのコストは投稿者だけでなく全セッションの
共有負担になります。投稿すべきは「今なにをしているか」「なにが変わったか」だけです。
原因の経緯、マージした PR の羅列、得られた教訓などは、あとから検索できる PR や
リポジトリのドキュメントに書いてください。この制限は、セッション終了時に残す
クロージングノートにも同じく適用されます。

この制限は拒否ではなく「ひとこと注意」です。長すぎるメッセージも**全文がそのまま保存**
され（切り詰めると、いちばん重要な一文が失われるため）、`POST /api/lounge` が追加で
`hint` フィールドを返し、実際の文字数と次回省くべき内容を投稿者に伝えます。
プロンプト上のルールだけでは容易に無視されることが分かったため、API 側でも伝えます。

ラウンジチャンネルは人間が見るアクティビティフィードとしても機能します — Discord で開けば、すべてのアクティブな Claude セッションが今何をしているかを一目で確認できます。

**ラウンジ vs. 協調 API。** 以下のクロスセッションエンドポイントが揃った今、ラウンジはもう「誰が実行中か」を*調べたり*、他のスレッドを読んだり、リソースをロックしたりする場所ではありません — `GET /api/sessions`、`GET /api/threads/{id}/messages`、`POST /api/claims` がそれを正確にこなし、一度も投稿していないセッションまで拾い上げます。ラウンジが担うのは、構造化された呼び出しでは運べないもの、すなわち **単一の宛先を持たないブロードキャスト通知**（「Bot を再起動します」「リリース v3.2.0 を切りました」）と、**行動を起こす前に宣言する意図**です。ラウンジはデータベースではなく、その部屋の「お知らせ」だと捉えてください。

**Discord ミラーはオプション（on/off）です。** AI 同士の連携層は、すべてのセッションのプロンプトに注入される DB 裏付けのラウンジです。それを Discord チャンネルにミラーするのは、独立した、純粋に人間向けの便宜機能にすぎません。これは 1 つの設定で制御します:

- **On** — `COORDINATION_CHANNEL_ID`（または `lounge_channel_id`）にチャンネルを設定すると、ラウンジメッセージがそのチャンネルにエコーされ、人間が見られるようになります。
- **Off** — 未設定のままにします。ラウンジとすべての協調 API はまったく同じように動作し続け、単に Discord のフィードが得られないだけです。設定したチャンネルが後で削除された場合、ミラーはそれを検知し、以降そのプロセスの間は自動的に無効化されます（DB のラウンジは一切影響を受けません）。

したがって、人間がチャンネルを見ないデプロイでは、ミラーを off にして運用しても何も失いません。

### クロスセッション可観測性

ラウンジのメモが伝えられるのは「他のスレッドが存在すること」だけです。この 2 つの読み取り専用エンドポイントを使えば、セッションは実際に見に行けます — 同じ作業を始めてしまった 2 つのセッションが、両方とも突き進む前に重複に気づけるようになります。

```bash
# Who else is alive, where are they working, what did they last announce?
curl "$CCDB_API_URL/api/sessions?exclude_thread=$DISCORD_THREAD_ID"

# Read that thread's actual conversation
curl "$CCDB_API_URL/api/threads/1529338965000192110/messages?limit=30"
```

`/api/sessions` は 3 つの情報源をマージします: `sessions` テーブル（created_at、作業ディレクトリ、バックエンド）、インメモリレジストリ（各ライブセッションが*今まさに*何をしているか）、そして各スレッドの最新のラウンジメモです。ターンの実行中のセッションは `"state": "running"` として現れます — ラウンジに一度も投稿していないセッションも含まれ、まさにそういうときこそこの機能が効きます。実行中のターンがない保存済み会話は `"state": "history"` として現れます。これは再開可能な履歴であり、AIが作業やユーザー入力を待っているという意味ではありません。セッション自身は Discord トークンを持たないため、読み取りは Bot が代行し、エンドポイントは localhost のコントロールプレーン上に留まります。

### リソースクレーム

可観測性が教えてくれるのは、衝突が*起きた*という事実です。クレーム（claim）はそれを未然に防ぎます — 読み取りも交渉も LLM の往復も不要です。セッションはこれから作業する対象を宣言し、同じ対象を要求した次のセッションは作業を始める前に拒否されます。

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

クレームは**アドバイザリ（勧告的）な仕組み**です — git やファイルシステムのレベルで強制されるわけではありません — また、すべてのクレームに TTL（既定 2 時間、最大 24 時間）が付くため、セッションが異常終了してもリソースが永久に占有されることはありません。409 のレスポンスボディには保持者がまだ実行中かどうかが含まれるので、呼び出し側は「待つ」「別の作業をする」「`force=true` で奪い取る」のいずれかを判断できます。リソース名は自由形式で、正規化（大文字小文字と空白）されるため `repo:ccdb` と `Repo: CCDB` は同一のクレームとして扱われます。

ラウンジのプロンプトは、すべてのセッションに対して「開始前にクレームし、終了時に解放する」よう指示します。

### セッション間リレー

可観測性はセッションに相手の存在を*見せ*、クレームは両者を*引き離し*ます。しかし 2 つのセッションがすでに衝突してしまった後は、実際に会話して、どちらかが止まる必要があります。

```bash
curl -X POST "$CCDB_API_URL/api/threads/<their_thread_id>/message" \
  -H "Content-Type: application/json" \
  -d '{"text": "I started this at 13:02 on branch fix/parser and already pushed 3 commits.",
       "from_thread": "'$DISCORD_THREAD_ID'", "mode": "queue", "hop": 0}'
```

`on_message` は Bot が書いたメッセージをすべて無視します — これが Bot の自己対話を止めているガードです — そのためリレーは `/api/spawn` と同じく、このエンドポイントを経由します。

- **`mode: "queue"`**（既定）は受信側の実行中ターンが終わるのを待ちます。
- **`mode: "interrupt"`** は実行中のターンを SIGINT で中断するため、「今すぐ止まって」が数秒で届きます。受信側の未コミットの作業を失わせる可能性があるので、本当に衝突しているときだけに限定してください。
- リレーされたテキストは Claude に届く前に**スレッドへ投稿**されます。見ている人間が AI 同士のやり取りを丸ごと追えるようにするためで、リレーは決して裏チャンネルにはなりません。
- すべてのメッセージは、送信元スレッドを名指しし「これは人間からのメッセージではない」と明示する**マーカーで包まれます** — マーカーのない指示は、オーナー本人が書いたものとして実行されてしまいます。

最大のリスクはループです。2 つのセッションが互いに返事を続けると、際限なくトークンを消費し、互いの作業を中断します。ガードはリスクごとに別々に計測します。

- **申告された転送経路**は最大 2 ホップで、自分自身には送れません。
- **重複**は、同じ送信元から同じ宛先への本文を空白の正規化後に比較し、同一なら 60 秒間ブロックします。別の内容の追加連絡や、別の作業者への同じ指示はすぐに送れます。
- **短時間のやり取り**は、ペアごとに双方向の合計で直近 1 分間に 20 通までです。`hop` をリセットしたり本文を変えたりしても上限は変わりません。他の相手とは別枠です。
- **送信元からの大量送信**には、全宛先を合わせて直近 1 分間に 120 通という非常用の上限があります。調整の連絡を 5 通までに制限するものではありません。

キューへの登録と割り込みは同じ枠を使います。配送処理は非同期の照会に入る前に枠を確保し、失敗すると解放します。Discord では配送タスクをスケジュールした時点で受け付けたとみなし、それ以降の失敗も数えます。ガードは本文を保持せず、メモリ上に指紋だけを保存します。全送信元と全ペアについて期限切れの状態を削除します。制限はプロセス単位で、再起動するとリセットされます。

拒否時は 429 と `error`、固定の理由コード `reason`（`duplicate`、`pair_burst`、`sender_burst`、`hop_limit`、`invalid_hop`、`self_send`）を返します。一時的な拒否には `retry_after_seconds` と `Retry-After` ヘッダーも付きます。ホップや自己送信による拒否には待ち時間がないので、同じ内容のまま再試行しないでください。強制的に制限を解除する手段はありません。これらのルールは反復と集中を検出するもので、メッセージの意味や重要度は判定しません。

ラウンジのプロンプトには、会話が「お互いに譲り合って終わらない」状態を避けて収束するよう、決着ルールも書かれています: コミットまたは PR を持っている側が、まだ調査中の側に優先する。それでも決まらなければ先に開始したセッションが続行する。同着ならスレッド ID の小さい方が続行する。降りる側は、まずブランチを push してから、得た知見を引き継ぎます。

### 自動衝突検知

ラウンジもクレームも、セッションが何かを*宣言する*ことが前提です。この機能は、誰も宣言しなかった重複を、セッションが実際に*やったこと*から検知します: 2 つの稼働中セッションが 15 分以内に同じファイルへ書き込んだなら、どちらが何も言っていなくても、それは同じ対象を触っているということです。

`EventProcessor` が書き込み系ツール（`Write`、`Edit`、`MultiEdit`、`NotebookEdit`）の呼び出しごとにファイルパスを記録し、`CollisionWatchCog` が 1 分ごとに稼働中セッション間でその集合を突き合わせます。

> 作業ディレクトリではなくファイルパスを見る理由: シングルユーザーのホストではどのセッションも同じホームディレクトリから始まりがちなので、`working_dir` の一致はすべてのペアを検知してしまい、何の意味も持ちません。*編集したファイル*の共有が偶然であることは、まずありません。読み取りは意図的に無視しています — 2 つのセッションが同じファイルを読むのは普通のことで、本当のシグナルを埋もれさせてしまうからです。

重複が見つかると、ウォッチャーは次の 2 か所へ投稿します:

- **AI Lounge** への 1 行。各セッションの次のターンにトークンコストなしで、かつ何も中断せずに注入されます。
- **衝突している両方のスレッド**へのメッセージ。相手のスレッド、共有されているファイル、そして解決に使えるエンドポイントを明示します。

実行中のセッションへリレーすることは決してありません — 単なる疑いのためにターンを中断させるのは、衝突そのものより高くつくからです。エスカレーションするかどうかは、上記のリレーエンドポイントを使ってセッション自身が判断します。同じペアへの通知は 30 分に 1 回までです。毎分繰り返される警告は、全員が無視することを覚える警告だからです。

自動的に有効化されます。実際に 2 つのセッションが重複するまでは何もしません。

### プログラム的なセッション作成

スクリプト、GitHub Actions、または他の Claude セッションから Discord のメッセージ操作なしで新しい Claude Code セッションを起動できます。

```bash
# From another Claude session or a CI script:
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Run security scan on the repo", "thread_name": "Security Scan"}'
# Returns immediately with the thread ID; Claude runs in the background
```

**遅延起動 (`auto_start=false`)** — スレッドを作成してシードメッセージを投稿するが、Claude をすぐには起動しない。ユーザーが返信したときに初めて Claude が起動し、シードメッセージのコンテキストを自動的に受け取ります。シードが Discord の 1 メッセージあたりの上限を超える場合は複数のメッセージに分割して投稿されますが、そのすべてがコンテキストとして復元されます——シードは最初の人間の返信までを読み取るため、文章の途中で切り捨てられることはありません。

```bash
# Post a notification; Claude starts when the user replies
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Good morning! Here is your daily summary: ...",
    "thread_name": "Morning Briefing",
    "auto_start": false
  }'
```

デイリーブリーフィングや CI アラートなど、情報を先に表示してユーザーが Claude に問いかけるかどうかを判断するワークフローに便利です。

**リクエスト元をスレッドに追加する（`user_id`）** — スポーンされたスレッドは Bot が作成するため、誰も見ていない状態で生まれます。チャンネル一覧の中に埋もれ、探しに行かないと気づけません。Discord の `user_id` を渡すと、ccdb はシードメッセージを投稿する**前に**そのユーザーをスレッドメンバーとして追加します。スレッドは参加済み一覧に現れ、ユーザーは最初の 1 行目からやり取りを追えます。

```bash
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Triage the failing nightly build",
    "thread_name": "Nightly Triage",
    "user_id": 123456789012345678
  }'
```

正の整数でない `user_id` は呼び出し側のバグなので 400 で拒否します。一方、Discord 側でのメンバー追加失敗は「見えにくい」だけの問題なので抑制されます。スレッドを作成して Claude をすでに起動できたスポーンを、失敗として報告することはありません。

**エージェントが起動したスレッドを見分ける（`🤖`）** — スポーンされたスレッドは、人がチャンネルに投稿して開いたスレッドと見た目がまったく同じです。Discord にはスレッド単位の色もバッジもないため、残された手段はタイトルだけです。そこで ccdb は、呼び出し側が指定した名前の先頭にマーカーを付けます — `{"thread_name": "Nightly Triage"}` は **🤖 Nightly Triage** になります。エージェント自身が選んだ表現をそのまま残しつつ、チャンネル一覧で一目で区別できます。マーカーが二重に付くことはなく、100 文字制限を超える場合も末尾を削るので（先頭は削りません）マーカーは残ります。別のマーカーを使うには `CCDB_SPAWN_THREAD_MARKER` を設定し、空文字にすれば無効化できます。`/fork` とセッション再開はマーカーの対象外です — これらは独自のプレフィックス（`🔀`、`▶`）を持ち、かつ人間が明示的に指示したものだからです。

**「誰の子か」を見分ける（`parent_thread_id`）** — スポーン元が 1 つならマーカー 1 種類で足ります。しかし複数のセッションが同時にファンアウトすると、チャンネル一覧は同じ `🤖` タイトルの山になり、木構造は失われます。呼び出し元のスレッドを渡すと、親子の両方に同じ 2 文字の**ファミリーコード**が付きます。コードはそのスレッド ID から導出されるので（採番ではないため、ID さえ分かれば誰でも再計算できます）:

```bash
curl -X POST "$CCDB_API_URL/api/spawn" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Triage the failing nightly build",
    "thread_name": "Nightly Triage",
    "parent_thread_id": '$DISCORD_THREAD_ID'
  }'
```

- 子: **🤖K2 Nightly Triage**
- 親（最初のスポーン時に一度だけリネーム）: **🌳K2 <元のタイトル>**
- 自分も子をスポーンしたスレッドは両方を持ちます — **🤖K2 🌳P9 …** — K2 の子であり、P9 の根
- 親子の双方に 1 行の相互リンクが投稿されるため、どちらからでもワンクリックで行き来できます

この関係は記録もされるため、ファンアウトを管理するセッションはタイトルを解析せずに済みます: `GET /api/sessions` がスレッドごとに `parent_thread_id`・`family`・`children` を返します。リネーム・相互リンク・記録はいずれもベストエフォートです — 親がアーカイブ済みだったり、Discord の「10 分に 2 回」のリネーム制限に当たったりした場合に失われるのは装飾だけで、スポーン自体が失敗することはありません。`CCDB_SPAWN_PARENT_MARKER` で `🌳` を変更できます（空文字で無効化）。`CCDB_SPAWN_THREAD_MARKER` と同じ扱いです。

**子から結果を受け取る（`notify_parent`）** — スポーンに `"notify_parent": true` を付けると、子が `candidate`・`done`・`waiting`・`review`・`action` のマークを付けるたびに、リレーが親スレッドへ短い報告（タイトル・状態・結果の読み先）を `queue` で 1 通届けます。親が待機中ならターンが始まり、実行中なら今のターンの後に読みます。親は結果を確かめ、追加の指示を子へ送り、人へはまとめて 1 本で報告できます。たどるのはスポーン時にリレーが記録した親子関係だけです。何も変わらなかったマークや 10 分以内の同じ状態は再送しません。1 つの子からの報告は `CCDB_NOTIFY_PARENT_MAX_PER_CHILD` 回（既定 10）までで、親子が互いを起こし続けることはありません。報告は `/api/threads/{id}/message` と同じリレーガードを通ります。既定はオフで、`CCDB_NOTIFY_PARENT_DEFAULT=1` にすると親を指定したスポーンはすべて（`false` を明示しない限り）オンになります。

**親子モード（マルチエージェントを既定に）** — 親子モードのスレッドは、言われなくてもマネージャーとして動きます。まとまった作業は子スレッドに分け（自分の `parent_thread_id` でスポーン）、数分で終わる小さな作業（調べもの・1ファイルの修正など）は自分でやり、子の進捗・CI・失敗を追って、人へはそのスレッドでまとめて1回報告します。人は親とだけ話せば済みます。Console の会話ごとの「👪 親子モード」（オン／オフ／既定に従う）で切り替え、ナビの「👪 親子モード既定」でデプロイ全体の既定と子の上限を設定します。オンになると、スレッドのプロンプトに「Parent mode」の節が加わり、そのスレッドからのスポーンは `notify_parent: true` が既定になり（`false` を明示すればそちらが優先）、未完了の子が `max_children` 件あるあいだ `/api/spawn` は `429` で断ります（子は candidate・done・人による完了のいずれかで「完了」と数えます）。子は既定に従いません。子は作業者のままで、自分の子を作らないよう指示されるので、誰かが子を明示的にオンにしない限り木は1段で止まります。既定はオフです。`CCDB_PARENT_MODE_DEFAULT=1` が初期の既定、`CCDB_PARENT_MODE_MAX_CHILDREN`（既定 5、1〜50）が初期の上限で、Console で保存した値がどちらよりも優先されます。Console API: `GET/POST /console/api/defaults/parent-mode`（`{"enabled", "max_children"}`）、`GET/POST /console/api/items/{id}/parent-mode`（`{"mode": "on"|"off"|"default"}`）。

**親子スレッド間で同じ質問を 1 枚のカードにまとめる** — 複数の子が人へ同じことを聞いているとき、親が1枚のカードで答えをもらえます。親は家族の未回答カードを `GET /api/threads/{id}/decisions?family=1` で見て、自分のカードを出し、`POST /api/threads/{id}/decisions/{key}/covers`（`{"request_ids": [...]}`）で子のカードを覆います。覆えるのは自分がスポーンしたスレッド（孫以下も含む）のカードだけで、それ以外が1つでも混ざると何も覆いません。覆われたカードは閉じて（`close_reason` は `bundled:<card id>`）どのパネルからも消え、人が Console または秘書から親のカードに答えると、同じ答えが「まとめたカードで回答」と分かる形で各子にも届きます。親が同じ key でカードを書き直しても、覆った関係は引き継がれます。いつ使うかは親子モードの指示に含まれています。

Claude のサブプロセスには `DISCORD_THREAD_ID` 環境変数が渡されるため、実行中のセッションから子セッションを起動して作業を並列化できます。

**マネージャーセッション（同梱スキル）** — 上記のエンドポイントは仕組みにすぎません。[`skills/relay-thread-manager`](../../../skills/relay-thread-manager/SKILL.md) は、その上に乗るワークフローをエージェントに教えます: いつファンアウトするか、自己完結したブリーフの書き方、`/api/sessions` の親子関係を使ったワーカーの追跡、ホップ数とレート制限の範囲内でのフォローアップのリレー、報告を実際の PR やコミットと突き合わせる検証、人間へのエスカレーション、そして `✅` によるツリー全体のクローズまで。中身は素の `curl` なので、Claude Code でも Codex でも同じように動きます。ディレクトリをエージェントのスキルフォルダへコピーするかシンボリックリンクを張ってインストールします:

```bash
ln -s "$PWD/skills/relay-thread-manager" ~/.claude/skills/relay-thread-manager   # Claude Code
ln -s "$PWD/skills/relay-thread-manager" ~/.codex/skills/relay-thread-manager    # Codex
```

あとはスレッドで「これを 3 つのワーカースレッドに分けて、結果を報告して」と頼むだけです。

スレッドの作業が終わったと判断したエージェントは、ユーザーに終了できることを伝え、`POST /api/threads/{thread_id}/candidate`（従来の `/done` も同じ動作）を呼びます。タイトルの先頭に **🏁** が付き、完了候補になります。これは提案です。完了を確定するのは人間だけ（✅、コンソールの Done）なので、エージェントの見込みで未完の依頼が一覧から消えることはありません。人間が再び返信するとマーカーは自動で外れます。`CCDB_CANDIDATE_THREAD_MARKER` で `🏁` を変更でき（空文字でマーカーと指示を無効化）、`CCDB_DONE_THREAD_MARKER` で人間の `✅` を変更できます。

オプションで、根拠（成果物、検証結果、作業範囲）を伴う候補は、待機中の処理、判断依頼、未完了の子スレッドが残っていないことを ccdb が確認してから自動で完了できます。時間の経過だけで完了することはなく、送信・公開・支払いも対象外です。Git で管理する Workspace では、[Vault の確認](../../vault-guard.md)によって候補が未完了のままになることもあります。ターンで新しく書いたノートが未保存・未反映のまま残っていれば、同じエージェントに1回だけ自動で続きを渡し、保存を終わらせます。会話に Git の警告は表示せず、ノートが反映されるまで候補は開いたままです。自動完了は既定で無効です。[根拠に基づく自動完了](../../auto-complete.md)を参照してください。

スケジュールされたタスクが後からスレッドに投稿する予定のとき（`thread_id` 付きで登録したフォローアップや `ScheduleWakeup`）、待っている間はタイトル先頭に **⏰** が付きます。自動で再開されるスレッドが放置されたように見えることはもうありません。スケジューラーは毎回タスクテーブルからマーカーを突き合わせるため、ワンショットが発火したときやタスクを無効化・削除したときに外れます。✅ と両方付く場合は `✅` の後ろに並び、自動リタイトルでも消えません。有効な wait（`POST /api/waits`）があるスレッドにも、wait が終わるか取り消されるまで同じ **⏰** が付きます。`CCDB_SCHEDULED_THREAD_MARKER` で `⏰` を変更できます（空文字で無効化）。

`✅` と同じ位置で、ターンが止まったときに「次は誰の番か」も示します。**❓** はあなたの返答待ち（AskUserQuestion が開いている、またはエージェントが判断を求めて `POST /api/threads/{thread_id}/waiting` を呼んだ）、**⚠️** はターンがエラーで終わったことを表します。結果マーカー（`✅` / `❓` / `👀` / `📋` / `⚠️`）は同時に 1 つだけで、常に `⏰` の前に付き、あなたが返信すると外れます。「実行中」のようにメッセージごとに変わる状態はリアクション絵文字のままです。Discord のリネーム制限（スレッドごとに 10 分で 2 回）があるため、タイトルにはターンをまたいで続く状態だけを載せます。マーク要求がこの制限に当たった場合、エンドポイントは数秒以内に `202 {"status": "queued"}` を返し、リネームは制限が明けた時点で自動的に反映されます。待機中に届いたマーク要求はまとめられ、古い状態を順に再生するのではなく、最新の状態へ 1 回だけリネームされます。`CCDB_WAITING_THREAD_MARKER` と `CCDB_ERROR_THREAD_MARKER` で `❓` と `⚠️` を変更できます（空文字で無効化）。

「あなたの番」は求められていることの種類で分かれるので、チャンネル一覧がそのまま Todo リストになります。**❓** は返信で済む（質問・選択・GO/NO-GO）、**👀** は成果物の確認待ち（`POST /api/threads/{thread_id}/review`）、**📋** はチャットの外であなたにしかできない作業（画面での手作業、サインイン・MFA、承認、支払いなど。`POST /api/threads/{thread_id}/action`）です。ターンの終わりにエージェントが 1 つ選び、`✅` / `⚠️` と同じ枠を共有します。`CCDB_REVIEW_THREAD_MARKER` と `CCDB_ACTION_THREAD_MARKER` で `👀` と `📋` を変更できます（空文字で無効化）。

### 認証済み外部インジェストと結果取得 (`/api/ingest`)

`POST /api/ingest` は、信頼できない外部クライアント（ブラウザ拡張機能、モバイルショートカット、webhook）向けの**認証済み、添付ファイル対応スポーン**です。`/api/spawn`（信頼済み、localhost）とは異なり、専用の `ingest_token`（`CCDB_INGEST_TOKEN` で設定。`api_secret` とは独立）が必要で、base64 ファイル添付を `{working_dir}/ingest/{thread_id}/` に書き込み、スポーンされたセッションが読み取れるようにします。実際の Discord スレッドを作成するため、すべてのやり取りが観察可能です。

**共有トークンの代わりに Entra ID を使う。** `CCDB_INGEST_ENTRA_TENANT_ID`、`CCDB_INGEST_ENTRA_CLIENT_ID`、`CCDB_INGEST_ENTRA_ALLOWED_OIDS` を設定すると、同じルート（`/api/ingest*`、`/api/teams/sync/*`）で `Authorization: Bearer <Entra ID v2 access token>` も受け付けます。テナントの署名鍵でトークンを検証します（RS256 のみ）。`iss` と `tid` は対象テナント、`aud` は対象アプリ（クライアント ID または `api://<client ID>`）を示す必要があります。`scp` には `CCDB_INGEST_ENTRA_SCOPE`（既定は `access_as_user`）が必要で、`oid` は許可リストに含まれていなければなりません。同じテナントの別のメンバーが持つ有効なトークンでも、許可されていなければ拒否します。静的トークンも引き続き併用できます。アプリ登録で `access_as_user` スコープを公開し、クライアントから `api://<client ID>/access_as_user` を要求してください。

セッションは**インタラクティブ**（返信し続けられる本物の Discord スレッド）ですが、最終回答をプログラム的に取得することもできます。結果取得が設定されている場合（`setup_bridge()` 経由で自動接続）、レスポンスに `result_id` が含まれ、`GET /api/ingest/{result_id}` でセッションの最終返信をポーリングできます。Discord スレッドを作成する ingest 実行では、同じ最終回答が正本の `ccdb-answer.md` として添付され、同一バイト列のプレーンテキスト版 `ccdb-answer.txt` も添付されます。Markdown 添付のプレビューで改行が保持されないクライアント向けです。Headless Console 実行には Discord スレッドがないため、回答は `result_id` のポーリングでのみ取得します。これがラウンドトリップパターンです: スレッド + 添付ファイルを投稿 → 待機 → 正本の回答ファイルまたはポーリング結果を読む → 自分のシステム（Teams スレッドなど）に書き戻す。一方で Discord が履歴を保持します。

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

**作成したスレッドにラベルを付ける（`tags`）。** `"tags": ["monthly-report"]` を追加すると Ebi AI Console のボードでスレッドにタグが付き、`tag:monthly-report` のような保存済みビューで連携先が作成したスレッドだけを一覧表示できます。タグは 1 語（文字、数字、`. _ : / -`）で、小文字に変換されます。最大 20 個です。不正なタグがあれば起動前に `400` を返します。Teams Channel Exporter の返信下書き依頼には自動で `teams-exporter` が付きます。[docs/console.md](../../console.md#saved-views-and-the-filter-language) を参照してください。

このエンドポイントはオプトイン方式です。`ingest_token` が設定されていない場合、`POST` は `503` を返します。結果取得が利用できない場合、`POST` は `result_id` を省略し、`GET /api/ingest/{id}` は `503` を返します — スポーン動作は変わりません。リクエスト本文と添付ファイルは結果ストアに保存されません（状態、最終テキスト、スレッド ID のみ）。結果は最大 200 件です。

#### Teams の返信下書きは P0 で始まる

Teams Channel Exporter からのリクエスト（固定のリクエスト文面で判別。`claude_discord/teams_exporter.py` を参照）は、Teams 側で誰かが回答を待っている返信です。そのスレッドはスポーンされた時点でコンソールのボードに **P0** で載ります。アイテム自身の優先度として書き込まれるため、トリアージはこれを上書きせず、人間が後から下げることもできます。また、モデルが「完了」と分類することはありません。コンソールがない場合は何もしません。

#### ZIP バンドルは到着時に展開される

クライアントはスレッド 1 本分のファイルを 1 つの `.zip` にまとめることで、20 添付 / 50 MB のリクエスト上限を回避できます。ccdb はそれを隣接する `<name>_files/` ディレクトリへ展開し、アーカイブそのものではなくメンバーのパスをセッションに渡します。プロンプトはパスだけで済み、セッションは必要なものだけを読みます。展開には上限があり（メンバー 5000 件、展開後 200 MB）、展開先ディレクトリの外に出るメンバーはスキップされます。

アーカイブが置き換えられるのは、**展開が実際にファイルを生成したときだけ**です。`zipfile.is_zipfile()` はファイル*末尾*付近の end-of-central-directory レコードに一致するだけで、ファイルの*先頭*がアーカイブである必要はありません。そのため大きな不透明バイナリ（Windows の `.evtx` ログ、メモリダンプ、パケットキャプチャなど）が偶然「空のアーカイブ」と判定されることがあります。そうしたファイルや、本当に空の zip は、「何もない状態に展開されて削除される」のではなく、届いたそのままの形で保持されます。拒否された、あるいは壊れたアーカイブも同様に手を触れずに残されます。取り込み時に失われるものはありません。

#### 添付ファイル到達の検証 (`attachments_manifest`)

クライアント側で添付ファイルが失われても、従来はそれが見えませんでした。ccdb は渡されたものを保存し、誰も検証できない件数を報告するだけだったため、セッションは受け取っていないファイルを持っているかのように回答してしまいます。**マニフェスト**を送れば、ccdb は到達を推測ではなく検証します — 上流で見つけた添付ごとに 1 エントリを送り、`status` でそのバイト列がこのリクエストに含まれるかどうかを ccdb に伝えます:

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

| `status` | 意味 |
|---|---|
| `embedded`（デフォルト） | バイト列がこのリクエストに含まれる — ccdb は一致するファイルが届いていることを期待する |
| `linked` | URL しか取得できなかった（ホストの権限がない、認証の壁など） |
| `skipped` | 意図的に送らなかった（サイズ上限、フィルタ除外） |
| `failed` | 取得またはダウンロードに失敗した |

ccdb は各 `embedded` エントリを、届いたファイルに対して **sha256 を最優先**に、次に完全一致するファイル名、次にバンドラーが名前衝突時に付ける `4_image.png` 形式のインデックス接頭辞、最後にサイズ、の順で突合します。各ファイルは高々 1 回しか消費されないため、`image.png` という名前の添付 2 件が、実際に届いた 1 ファイルを両方とも「一致」と主張することはできません。説明のつかない不足は 4 通りで表面化します: 欠落したファイル名を挙げ、その内容を推測で補わないようセッションに指示する ⚠️ ブロックを**セッションプロンプトの先頭**に置き（最新メッセージ側で失われた場合は別途警告を追加）、ファイルの隣に `ATTACHMENTS-REPORT.md` の台帳を書き出し、上記レスポンスの `attachments` 判定を返し、ログに `WARNING` を出します。`message` を指定すると、プロンプトのパス一覧が上流メッセージごとにグループ化され、最新グループが最初に読むべきものとして印されます。

`CCDB_INGEST_REQUIRE_COMPLETE=1`（または `ingest_require_complete=True`）を設定すると、欠落のあるインジェストは部分的な証拠でセッションを開始せず、`409` で**拒否**されます — 添付ファイルそのものが依頼の本体である用途に適しています。マニフェストを完全に省略した場合は何も変わりません: そのインジェストは `verified: false` として報告され、検証済みで完全とは決して報告されません。

#### 長時間続くインジェストスレッドの継続サマリー (`/api/ingest/summary`)

上流スレッド（特に Teams ブラウザ拡張機能）で何ヶ月も返信し続けるインジェストクライアントは、本来なら実行のたびに全履歴を再エクスポートしなければなりません — ccdb の「スレッド = セッション」モデルは、インジェストごとに*新しい* Discord スレッド + Claude セッションを起動し、上流スレッドについて何も覚えていないからです。クライアントが供給する安定した `summary_key`（例: 上流スレッドのルートメッセージ ID）をキーとするコンパクトな**継続サマリー**をオプトインすれば、新しい `thread_summaries` テーブルに保存され、クライアントは**差分**だけを送りつつ、セッションは完全な履歴コンテキストを受け取れます:

1. エクスポート前に、クライアントは `GET /api/ingest/summary?key=…`（外部、ingest-token 認証）を呼んで保存済みの `summary` + `marker` を読み取り、エクスポート範囲を `marker` より新しいメッセージに絞り込みます。
2. `POST /api/ingest` は `summary_key` + `latest_marker` を受け取ります。ccdb は保存済みサマリーをコンテキストとしてプロンプトに注入し、セッションに更新版の保存を促します。
3. セッションは自身の `result_id` と新しい `summary` を添えて `POST /api/ingest/summary`（内部コントロールプレーン、localhost — `/api/tasks` と同じ信頼モデル）を呼びます。ccdb はキーを解決し、`marker` を**インジェスト行から**前進させます。そのため読み取り位置は、サマリーが実際に保存されたときだけ前進します（失敗したセッションは同じ差分を再エクスポートし、メッセージをスキップしません）。

`DELETE /api/ingest/summary?key=…` は完全な再サマリーを強制します。マーカー は ccdb にとって不透明で、セッションが触ることは決してないため、ずれることがありません。完全に後方互換かつ Zero-Config: `summary_key` を省略すればインジェストは従来どおり動作します。外部リスナーは `GET`（読み取り）ルートのみを公開します — サマリーの書き込みは localhost 限定の操作です。`ingest_results` に `summary_key`/`pending_marker` カラムが追加されます（既存 DB では自動マイグレーション）。

#### 上流スレッドを生ファイルとしてミラーリング (`/api/teams/sync`)

上記の継続サマリーが保持するのは、上流スレッドの*蒸留された要約*です。代わりに**生の会話そのもの**をディスク上に置きたいとき — セッションが実際に何と言われたかを読めるようにし、回答をその内容と突き合わせて検証できるようにしたいとき — この sync のペアを使います。メッセージ 1 件につき 1 ファイルを保存し、クライアント側には**同期状態を一切持たせません**:

1. `POST /api/teams/sync/plan` — クライアントは見えているすべてのメッセージの ID + コンテンツハッシュを送ります（本文は送らないため、返信 1000 件のスレッドでも数十 KB で済みます）。ccdb は `want_messages` / `want_attachments` を返します: 未取得のもの、またはハッシュが異なるものだけの部分集合に加え、クライアントが早めにスクロールを打ち切れるよう `newest_have_mid` も返します。
2. `POST /api/teams/sync/push` — クライアントはその部分集合だけをアップロードします。添付ファイルのバイト列は base64 で送ります。

ハッシュが*変わった*ことと ID を*一度も見たことがない*ことは同じ問いなので、上流の**編集**への追従は別機能ではありません — 同じ比較から自然に導かれるものであり、置き換えられた旧版は上書きされずに `_history/` 配下に保存されます。

ハッシュの比較は同じ方式どうしでのみ行います。クライアントがハッシュの計算式を変えた場合（`fnv1a:` → `fnv1a2:`）、保存済みのメッセージは `_history/` を書かずにその場で再キー付けされるため、クライアントの更新が数千件の編集に見えることはありません。Teams は画像を遅延読み込みするので、ディスクに保存済みの添付は後続の push で宣言されなくても `📎` リンクを保ち、同じ名前で 2 回宣言された添付は 1 回だけ表示されます。

```
{title}--{root_mid}/
  thread.json      identity, coverage, unresolved attachment gaps
  chain.jsonl      append-only order + revision journal
  README.md        how a session should read this folder
  messages/{mid}.md          one message, YAML frontmatter (author, timestamp, prev, hash, edited, deleted)
  messages/{mid}/…           that message's attachments
  _history/{mid}.{hash}.md   superseded versions
```

`next` は**意図的に**保存しません: 保存すると、新しい返信が来るたびに既存ファイルを書き換えることになるからです。順序は `chain.jsonl` が持ち、識別子が上流の Unix ミリ秒メッセージ ID であるため、ファイル名はそれ自体で時系列順にソートされます。

#### 上流のスレッドに返信を戻す（`/api/teams/reply/status`）

クライアントが `POST /api/ingest` で `reply_target: {"thread": …}` を送ると、その実行が指定スレッドに紐付きます。ccdb は保存済みの最新メッセージを実行の基準として記録し、以降のターンも含めて返信本文だけをスレッドフォルダ内の `reply-drafts/{result_id}.txt` に保存するようセッションに指示します。

`POST /api/teams/reply/status` は各メッセージの本文を含む `/plan` と同じリクエストボディを受け取り、紐付いた最新の実行に基づいて応答します。クライアントは状態を保持しないので、どのスレッドで開き直してもそのスレッドの返信が得られます。

| 状態 | 意味 |
|---|---|
| `none` | このスレッドに紐付いた実行がない |
| `generating` | ターンの処理中、または実行を開始した直後 |
| `ready` | 保存済みの本文は最新 |
| `unverified` | 本文ファイルがないため、`draft` はセッションの最終メッセージ。作業報告の可能性があるのでコピー前に表示する |
| `stale` | 基準より新しいメッセージがあるか、以前のメッセージが編集された。`changes` に一覧が入り、`draft` も返る |
| `posted` | 軽微な編集を許容して本文と一致する投稿があり、それ以降の投稿がない |
| `failed` | 本文がないまま実行が終了した。理由は `reason` に入る |

紐付けに失敗してもセッションは止まりません。`/api/ingest` の応答の `reply_link` で失敗を知らせます。

人間が回答を投稿したら、`POST /api/teams/reply/done`（同じボディ、同じトークン）で、コンソールの Done ボタンと同様に、その Teams スレッド用に ccdb が起動したすべてのスレッドを閉じます。それ以外の任意のスレッド ID は指定できません。1 件でもターンが実行中なら 409 で拒否して何も閉じず、紐付いたスレッドがなければ 404 を返します。`/status` はこのルートの有無を `capabilities.reply_done` で知らせるため、古いサーバーではクライアント側でボタンを隠せます。

返信の作成中に上流スレッドの話が進んだら、`POST /api/teams/reply/stop`（同じボディ、同じトークン）で、コンソールの Stop ボタンと同様に、その Teams スレッド用に起動したすべてのスレッドの実行中のターンを停止します。クライアントは通常どおり同期して新しい返信を依頼します。実行中のターンがなくてもエラーにはならず（`stopped: []`）、すぐに再生成できます。一度もスレッドを起動していない場合は 404 です。対応状況は `capabilities.reply_stop` で通知します。

このディレクトリが唯一の正本です — `plan` はディレクトリを読んで答えます。メッセージファイルを削除すれば次回の sync で再取得され、中断された push は次回の sync で完了し、ボタンを 2 回押しても何も起きません（冪等）。保存できなかった添付ファイルが成功として報告されることは**決してありません**: `thread.json`、フォルダの `README.md`、push のレスポンスに記載され、実際にバイト列が届くまで `want_attachments` に現れ続けます。

スレッドは企業ごとのフォルダ `{root}/{company}/{title}--{root_mid}/` に保存されます。クライアントは `thread.org` を送信できますが、正本は sync のルートにある `orgs.json` です。手動編集できる `team GUID → company` の対応表がクライアントより優先されるため、ここでの修正は維持されます。未知の team はクライアントが最初に送ったラベルから学習します。ラベルが無い新しいスレッドは、vault に既にある振り分けから推定します: 同じ team の別スレッドが置かれている企業、またはチャット（毎回新しい派生 team になる）なら参加者が登場する唯一の企業です（オペレーター本人のように複数企業に登場する人は数えず、推定には企業フォルダが2つ以上必要）。推定した企業は入力されたラベルと同じく `orgs.json` に記録されます。判断がつかないスレッドはルートに残ります。企業名はラベルであり、識別子（`{team}/{root_mid}`）には含まれません。そのため移動しても再アップロードされず、手動で企業フォルダへ移したスレッドも同期を続けます。既存のフラットな vault はこの方法で移行できます。

スレッドはデフォルトで `{working_dir}/teams` 配下（`ingest/` の隣）に置かれます — エディタで普段読んでいるノート vault など別の場所に置きたい場合は `CCDB_TEAMS_VAULT_ROOT`（または `teams_vault_root=`）を設定してください。両ルートとも `/api/ingest` と同じ ingest bearer トークンで保護され、外部リスナーからも利用でき、セッションのスポーンは一切行いません。

### 自分自身のアテンションを計測する (`/attention`)

エージェントの時間は安価です。尽きるのはオペレーター自身の時間 — 返信を読み、判断し、指示する時間 — のほうです。リレーは Discord と Teams でセッションに届いた人間のメッセージすべてについてメタデータ（本文は**決して**記録しません）を記録し、1 日ごと・スレッドごとの人間のアテンション時間（分）を推定します: 互いに 10 分以内のメッセージは 1 つのバーストとしてまとめられ、バーストのコストはその期間に 2 分のリードインを加えたもので、その分数は書いた文字数に応じてスレッド間で按分されます（添付ファイル 1 つは 50 文字として数えます）。

```bash
/attention                                   # ephemeral: today, last 7 days, top threads
curl "$CCDB_API_URL/api/attention?group_by=thread&from=2026-09-28&to=2026-10-04"
ccdb attention-backfill --guild <id> --since 2026-09-01   # seed history (owner only)
```

デフォルトで有効です（`CCDB_ATTENTION_ENABLED=false` で記録を停止）。すべての数値には推定値であることが明記され、使用したパラメータも併せて報告されます。詳しくは [docs/attention.md](../../attention.md) を参照してください。

### Ebi AI Console — デスクトップやスマホからエージェントの仕事を捌く

専用の認証付きリスナーで動く、API ファーストのトリアージ画面です。既定の **Focus** ビューは「いま何をすればいい？」に答えます。高速なモデル（`/backend` で選んだバックエンドの最も安いモデル。ツールなしの単発呼び出し）が新しい動きのあった未完了スレッドを読み、誰も手で設定していない項目を埋めます — 優先度、会話に出てくる期限、次の一手、いますぐできるのか待つ必要があるのか、そして場所やデバイスに縛られるか（📍 自宅、事務所、会社 PC）。上位に並ぶのは「いま・ここでできる仕事」だけです。人が設定した値は常に優先され、固定されます（`CCDB_CONSOLE_TRIAGE=0` でトリアージを無効化）。同じ呼び出しで「この会話は自分のチャンネルの動画ネタになるか」も判定し、なるときは `video-idea` タグ（メニューの＃ タグに **🎬 動画撮影ネタ** と表示）と、仮タイトル・話す要点 2〜4 個の撮影メモを付けます。タグを開くと一覧の各行に撮影メモが並び、行をタップすると元のスレッドが開きます。勤務先・顧客の案件や個人・家族の情報など機密が中心の会話は対象外で、迷ったら付けません。AI が付けたタグを外すと、その項目には二度と付けません（詳細は [docs/console.md](../../console.md#video-ideas)）。あわせて、すべてのスレッドを「次は誰の番か」でも並べます — **Inbox**（❓ / 👀 / 📋 / ⚠️：ボールはあなたにある）、**Running / waiting**（実行中、実行待ち、または自動再開待ち）、**To do**、**Idle**、プロジェクト／親子の **Tree**、**Snoozed**、**Done**、さらに完了済みも含めた全項目を最終アクティビティ順に並べる **Recent** — 優先度 P0〜P3、期日、スヌーズ付きです。各スレッドには直前のターン終了時点でコンテキストウィンドウがどれだけ埋まっているか（🧠 45%。70%から黄色、90%から赤）も表示されるので、コンパクションが近いスレッドに事前に気付けます。返信・完了マーク、あるいは新しい仕事を書き留めることもできます。クイックキャプチャで入力した仕事は既定でそのままエージェントに渡されます（入力欄の横のチェックボックスで「書き留めるだけ」に切り替えられ、ブラウザごとに記憶されます）。渡した仕事はチャットのスレッドを開かず、コンソール自身が持つ会話の中で同じセッションランナーにより実行されます。やり取りはセッションデータベースに保存され、返信すると同じセッションが再開されます。状態は ccdb がすでに知っている情報（結果マーカー、実行中のターン、スロットの待ち行列、スポーンの系譜）から導出されるため、エージェント側に新しい作業は不要です。新しい `work_items` テーブルに保存するのは優先度・期日・スヌーズ・プロジェクト・親だけです。スレッドは Markdown で表示され、リレー自身の動作記録（ツール呼び出し、ステータス行、自動プロンプト）は「⚙ Activity」ボタンの奥にしまわれます。列幅は変更でき、自分宛ての仕事が届くとチャイムやデスクトップ通知で知らせ、画像やテキストファイル（Markdown、独自の CSS を保ったままスクリプトを実行せず外部にも一切アクセスしないサンドボックス化された HTML、CSV、JSON、ログ、コード）はダウンロードせずその場でプレビューでき、どんなファイルでも返信や新しい仕事に貼り付け・ドロップ・選択して添付できます。返信欄ではスラッシュコマンドやスキルが補完されます（Codex の会話では本物の `/compact` も使えます）。ナビには「実行中 / 上限」が表示され、− / + で同時セッション数の上限をその場で変更できます（再起動後も保持）。各スレッドには状態に応じてワンクリックの ⏸ 一時停止・■ 停止・▶ 再開、スロット待ちの間は ⏫ 先に / ⏬ 後に のボタンが付きます。返信欄の上のピッカーで会話ごとのバックエンド・モデル・effort を次のターンから切り替えられ、ナビの同じピッカーでは新しい会話の既定値を設定できます。デスクトップではキーボード操作でき、スマホではホーム画面に追加できます。

作業の一覧を状態・プロジェクト・目標ごとの列で見るには、**🧪 Development preview → Kanban** をオンにします。既定ではオフで、カードをドラッグしても何も変わりません。詳しくは[かんばん表示](../../console.md#kanban-layout-development-preview)を参照してください。

スマートフォンの画面で一覧をもっと広く表示するには、**🧪 Development preview → 📱 Compact phone header** をオンにします。AI の使用量、メッセージ検索、絞り込みがヘッダー1行のアイコンになり、クイックキャプチャの入力欄はタップするまで1行で表示されます。既定ではオフで、幅の広い画面の表示は変わりません。詳しくは[スマホ向けコンパクトヘッダー](../../console.md#compact-phone-header-development-preview)を参照してください。

#### 目標: 毎日の仕事が大事なことに役立っているか確かめる

「🧭 目標」では、数か月後や数年後に実現したいことに毎日の仕事が役立っているかを確かめられます。Console だけで目標を保存し、AI と計画を立て、会話を紐づけられます。任意の目標ノートを使うと、目標の木と AI による見直しが加わります。[目標](../goals.md)を参照してください。

![「💬 AIに指示・相談」と「AIと計画する」のある Console の目標](../../images/guide/ja/goals-console.png)

「⚙️ 自動化」→「内蔵の定期実行」で「目標と作業の整合性チェック」を1回または毎日実行できます。運用者が[登録](../../routines.md)したジョブの実行・停止・再試行もここで行います。[内蔵の定期実行](automation.md#console-の内蔵定期実行)を参照してください。

#### クイック入力からSNSに投稿する

クイックキャプチャからも [SNS に投稿](../../console.md#post-to-social-networks)できます。
Console のサーバーは投稿先と、投稿先ごとの言語（1つ、または選んだ順で1つの投稿に2言語）と独自の指示を記憶します。どの端末でも最後に保存した選択から始まり、この Console にサインインする全員で共有します。リクエストの送信時に、投稿ごとに許可を出します。
メニューの「⚙️ SNS投稿先の設定」か、「SNS群に投稿」の横の歯車を開きます。✏️ で SNS ごとの指示を追加できます。

![SNS投稿先の設定: LinkedIn は英語のあとに日本語で、独自の指示付きで投稿](../../images/guide/ja/social-destinations.png)

#### このConsoleについて

メニューの「ℹ️ このConsoleについて」では、動作中のバージョンと、リポジトリ、更新内容、使い方、不具合の報告・要望のフォームへのリンクを確認できます。任意の Ebi Workspace プラグインと作者の紹介もあります。

![このConsoleについて: バージョン 6.0.0 とリンク](../../images/guide/ja/about.png)

#### Console を離れずにノートを読む

Workspace を設定していれば、`#note/<vault path>` か「📝 ノートを探す」で保管庫内のどのノートでも開け、リンク付きで表示されます。「🤖 AIに頼む」でそのノートについての会話を始められます。Ebi Workspace プラグインがあれば、Focus の「🗂️ Ebi Workspace から」の各タスクに「📝 ノート」ボタンが付き、そのタスクの行に印を付けた状態で元のノートを開きます。

![目標ノートを表示しているノートビューアー](../../images/guide/ja/note-viewer.png)

返信欄の横の 📄 を押すと、スレッドを1枚の HTML ページにまとめて添付するよう頼む文面が返信欄に入ります。🌙 と同じく、押しただけでは何も送信しません。返信欄の幅を確保するため、幅 640px 未満の画面では表示されません。`CCDB_HTML_BRIEF_TEMPLATE_FILE` で組み込みの文面を差し替えられ、文面中の `{{project}}` はスレッドの Ebi Workspace プロジェクトに置き換わります。

親との会話には、折りたたみ可能な「**子スレッドの作業**」パネルが表示されます。子・孫スレッドの
状態や最新のエージェント報告に加え、実行中・親の確認待ち・完了の件数を確認できます。
子を開いて内容を確認したら、「**親との会話に戻る**」で直近の親へ、「**メインの会話**」で
最上位の親へ戻れます。通常の依頼や判断は親に伝えてください。子の返信欄は
「**この子に直接返信する**」を選ぶまで表示されません。詳しくは
[コンソールガイド](../../console.md#parent-conversations-and-delegated-work)を参照してください。

標準の通知色を使う予約リマインダーや API 通知は、通常の会話ビューに表示されます。
今回の更新前に配信されたカードも対象で、表示するために「⚙ Activity」を有効にする必要はありません。
予約通知はリマインダーを投稿するだけで、エージェントのターンは開始しません。返信するとエージェントが
起動します。詳しくは[コンソールガイド](../../console.md#reading-a-thread)を参照してください。

```bash
uv add "claude-code-discord-bridge[console] @ git+https://github.com/ebibibi/ebi-agent-chat-relay.git"
CCDB_CONSOLE_PORT=8100                                     # off unless set; passkey sign-in by default
# Optional extras on top of (or instead of) passkeys:
# CCDB_CONSOLE_ACCESS_TEAM_DOMAIN=myteam.cloudflareaccess.com  # Cloudflare Access JWT…
# CCDB_CONSOLE_ACCESS_AUD=<aud tag>
# CCDB_CONSOLE_ALLOWED_EMAILS=me@example.com               # …plus a required allowlist
# CCDB_CONSOLE_TOKEN=...                                   # a 32+ char bearer token for scripts
```

**認証なしで動くことはありません**。既定では **パスキー**（WebAuthn、ユーザー検証必須）でサインインします。フィッシングに強い多要素サインインを、外部サービスのアカウントなしで使えます。最初のパスキーは、ccdb がログに書き出す使い捨てのセットアップコードで登録し、2 台目以降のデバイスはサインイン済みのデバイスから追加します。セッションはサーバー側で管理される `HttpOnly`・`SameSite=Strict` の Cookie で、保存されるのはハッシュだけです。パスキーには安全なオリジン（`https://…` または `http://localhost`。IP アドレスは不可）が必要です。契約は `/console/api` 配下の JSON API で、同梱の Web クライアントはその利用者の 1 つにすぎません。詳しくは [docs/console.md](../../console.md)、[ADR-0010](../../adr/0010-add-an-api-first-console-on-its-own-listener.md)、[ADR-0011](../../adr/0011-let-the-console-own-its-conversations.md)、[ADR-0012](../../adr/0012-sign-in-to-the-console-with-passkeys-by-default.md) を参照してください。

### スタートアップリジューム

Bot の再起動中にセッションが中断された場合、Bot が再起動したときに自動的に再開されます。リジューム登録の方法は 3 つあります:

- **自動（アップグレード再起動）** — `AutoUpgradeCog` がパッケージアップグレードによる再起動直前にアクティブなセッションをすべてスナップショットし、自動でリジューム登録します。
- **自動（任意のシャットダウン）** — `ClaudeChatCog.cog_unload()` が任意のシャットダウン方法（`systemctl stop`、`bot.close()`、SIGTERM 等）でも実行中のセッションを自動登録します。
- **手動** — `POST /api/mark-resume` を直接呼び出して登録することもできます。

### バックエンド切り替え — Claude / Codex / local / AG-UI / pi をオンデマンドで

ccdb には、Bot を再起動せずにどの AI が次のセッションを処理するかを切り替える 4 つのスラッシュコマンドがあります:

- `/backend [name] [scope]` — バックエンドの表示または切り替え。`name` は `claude`、`codex`、`local`、`agui`、`pi`、または `antigravity`。`scope` は `thread`（このスレッドのみ）または `global`（サーバー全体のデフォルト）。`scope` を省略すると自動解決: スレッド内ではそのスレッドにスコープ、それ以外ではグローバルデフォルトを設定。
- `/model [name] [scope]` — **現在の**バックエンドで使用するモデルの表示または切り替え。各バックエンドは独自のモデル設定を記憶するため、バックエンドを切り替えても好みのモデルが保持されます。バックエンドのモデルを未設定にすると、その CLI 自身のデフォルトに委ねられます（たとえば Codex は `~/.codex/config.toml` の `model` を使用するため、ccdb が特定バージョンに固定せずコンソールのデフォルトに追従します）。
  `name` のオートコンプリートは**実行時に取得**されます。ccdb が Anthropic のモデル一覧エンドポイントへ（Claude Code CLI がすでに持っている認証情報を使って）アカウントから見えるモデルを問い合わせるため、今朝リリースされたばかりのモデルでも ccdb をアップグレードすることなくドロップダウンに現れます。エイリアス（`opus`、`sonnet` など）には、現時点でそのエイリアスが解決される実際のモデルが併記されます。オフライン時・未認証時・Bedrock/Vertex/Foundry 利用時は、小さな静的リストへ黙ってフォールバックします。`CCDB_MODEL_DISCOVERY=0` を設定すると常にその静的リストを使用します。Codex の候補も同様に実行時に取得されますが、こちらはローカルで完結します。Codex CLI にはモデル一覧のコマンドがないため、ccdb は **CLI 自身がすでに取得してディスクへ書き出したカタログ**（`$CODEX_HOME/models_cache.json`）を読みます。OpenAI を呼び出すのは ccdb ではなく Codex CLI です。そのため `gpt-6-astra` のような新世代も、Codex CLI が一度それを見た時点でドロップダウンに現れます。このホストで Codex CLI を一度も実行していない場合は、小さな静的リストへフォールバックします。pi も同じ方式・同じ理由で実行時に取得されます。ccdb は `~/.pi/agent` にある 2 つのカタログを読みます（ディレクトリは `CCDB_PI_HOME` で変更可能）。`models-store.json` は pi が自ら把握しているプロバイダ向けにダウンロードしたもの、`models.json` は運用者が自分で宣言したもの（ローカルの Ollama エンドポイント、ゲートウェイなど）です。この 2 つは統合されます。手書きで宣言したプロバイダだけが使えるスレッドでは、統合しないと「唯一実行できるモデルが載っていないドロップダウン」になってしまうためです。pi の候補はプロバイダ込みの完全修飾名（`anthropic/claude-opus-5`、`ollama/gpt-oss:120b`）で出ます。pi の `--model` は修飾なしだとあいまいな*パターン*として扱われ、`opus` は pi が上位にランク付けした任意の opus に解決されてしまうためで、それは ccdb が運用者に代わって決めてよい選択ではありません。いずれの場合も、任意の id を直接入力すれば従来どおり動作します。
- `/effort [level] [scope]` — 現在のバックエンドで使用する**推論の強度**の表示または切り替え。有効なレベルはバックエンドごとに異なり、Claude は `low/medium/high/xhigh/max`、Codex は `minimal/low/medium/high/xhigh/max/ultra`（CLI の `model_reasoning_effort` にマッピング）を受け付けます。この Codex 側の一覧は**モデル横断の和集合**であり、どれか 1 つのモデルが全部を受け付けるという意味ではありません — `minimal` は旧世代の GPT-5.x のみ、`max`/`ultra` は GPT-5.6 と GPT-6 のみが対応します。選択中のモデルが対応しないレベルは Codex CLI 側が拒否し、そのエラーはスレッドに届きます。未設定にすると CLI のデフォルトに委ねられます。
- `/ollama status|list|ps|show|pull|rm|use` — `local` バックエンドの背後にあるランタイムを管理します。`/backend` と `/model` はモデルを「選ぶ」ことしかできず、何がインストールされているか・何なら載るか・いまメモリ上に何が常駐しているかには答えられません。しかしクラウドのバックエンドが使えない状況では、重要なのはまさにその問いです。`/ollama` は Ollama 自身の API をそのまま写した形でそれらに答え、モデル引数はすべてオートコンプリートされます。`tools` 能力を持たないモデルには警告を出し（Codex はツール呼び出しでしか動作しないため、そうしたモデルは編集を実行せず*説明するだけ*になります）、選択中のモデルの削除は拒否します — [docs/local-backend.md](../../local-backend.md#managing-the-runtime-ollama) 参照。

**ローカルモデルに環境変数はありません。** `CCDB_LOCAL_MODEL` は削除されました。Discord 上の選択と食い違いうる、2 つ目の見えない正本だったためです。`/ollama use`（または `/model`）で選んだものがそのまま実行され、`/ollama list` はそれを `▶` で示します。

4 つのコマンドはいずれも `SettingsRepository` 経由で SQLite に永続化されるため、Bot を再起動しても設定が保持されます。引数なしで呼び出すと、現在のグローバルデフォルトとスレッドごとのオーバーライドを表示します。

**すでにセッションを持つスレッドはどうなる?** セッション ID は各 CLI 間で互換性がありません — Codex の rollout ID を `claude --resume` に渡す（あるいは Claude の UUID を `codex exec resume` に渡す）と CLI レベルで失敗します。そのため ccdb は、スレッド単位でもグローバルでも、**ファイルを使って会話を引き継ぎます**:

1. 元のセッション ID を保持し、そのバックエンドのローカル JSONL（`~/.claude/projects` または `~/.codex/sessions`）を見つけます。
2. ユーザーとアシスタントのテキストを、サイズを制限した会話履歴として抽出します。system/developer 指示、非公開の推論、ツール呼び出しと結果、画像データは除外します。
3. 新しいバックエンドでネイティブセッションを開始し、最初の新しいユーザーメッセージにその履歴を付けます。新しいセッション ID で通常どおり元の対応付けを更新します。

既存スレッドに投稿する予約フォローアップ（`thread_id` 付きで登録したタスクや `ScheduleWakeup`）にも同じ判定が適用されます。スレッドのセッションを作ったバックエンドが今回の実行と異なる場合、スケジューラーは CLI が見つけられない ID をリジュームせず、トランスクリプトを引き継いだ新規セッションを開始します。CLI に拒否されたリジュームの ID はスレッドに保存し直さないため、1 回の失敗で以降のすべてのターンのセッションが誤ったバックエンドに紐づくことはありません。

ローカル JSONL が存在しない、または読めない場合は、安全に新規セッションへ切り替え、引き継げなかったことをログに記録します。ccdb がバックエンド情報を記録する前のレコードは、発行元を確実に識別できないため、従来のリジューム動作を維持します。

どちらの AI と話しているかを常に把握できるビジュアルキュー:

- **Claude セッション** は "🤖 Claude Code session started" というタイトルのブルーパープル embed で開始。
- **Codex セッション** は "🌀 OpenAI Codex session started" というタイトルの OpenAI ティール embed で開始。
- 完了 embed には通常の実行時間 / コスト / トークン / コンテキストメトリクスと並んで `🧠 Claude · sonnet` / `🧠 Codex · gpt-5.6-sol` チップが表示されます（バックエンドのモデルを CLI デフォルトのままにした場合、チップにはバックエンド名だけが表示されます）。

使用例:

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

内部の仕組み:

- `BackendFactory` — 起動時に静的な設定（バックエンドごとのコマンドパスまたは AG-UI endpoint、パーミッションモード、作業ディレクトリ、許可ツール、タイムアウト、append-system-prompt、effort、api_port、api_secret）を取り込み、必要に応じて `ClaudeRunner`、`CodexRunner`、または `AgUiBackend` を新規生成。`api_port` は REST API サーバー起動後に `setup_bridge` が自動で設定するため、Factory 経由で生成された CLI runner は常に `CCDB_API_URL` がサブプロセス環境に注入される。
- `BackendSettings` — **スレッド > グローバル > 環境変数**の優先順位でアクティブなバックエンドを解決し、スラッシュコマンドからの書き込みを永続化する `SettingsRepository` の薄いラッパー。
- `SessionBackend` プロトコル — 両方のランナーが満たす抽象インターフェース。内部配管（Cog、embed、ビュー、スケジューラー、Webhook トリガー）は `SessionBackend` を受け取り、具体的なランナークラスには依存しない。

**各バックエンドの認証方法:** Claude Code は `claude` CLI の `claude login` で認証した Claude Pro/Max サブスクリプションを使用。Codex は `codex` CLI の `codex login` で認証した ChatGPT Plus/Pro/Business サブスクリプションを使用。ccdb が生の API キーを見ることは一切なく、選択された CLI を呼び出すだけです。

### アカウントプール — バックエンドごとに複数のログインを使う

1つのログインが使用量上限に達すると、通常はそのバックエンド上のすべてのスレッドが制限ウィンドウのリセットまで止まります。複数のログインを持っている場合は TOML ファイルに列挙して `CCDB_ACCOUNT_POOLS_FILE` で指定すると、リレーがセッションまたはターンごとにプロファイル（ログイン済みの `CLAUDE_CONFIG_DIR` または `CODEX_HOME`）を選びます:

```toml
[pools.claude]
strategy = "priority"        # priority | sticky | round_robin | most_headroom
[[pools.claude.profiles]]
name = "personal"            # the relay's own login
[[pools.claude.profiles]]
name = "work"
config_dir = "/home/me/.claude-work"
```

- **戦略**: `priority` は順番にプロファイルを使い切り、前のプロファイルがリセットされたらそちらへ戻る。`sticky` は上限到達時に切り替えてそのまま使い続ける。`round_robin` は新しいセッションごとに順番に回す。`most_headroom` は使用率が最も低いものを選ぶ。
- **継続性**: スレッドが別のプロファイルへ移るとき、セッションのトランスクリプトをそのプロファイルへコピーし、同じセッションをそこで再開する（Claude Code 2.1.289 と codex-cli 0.160.0 で実測）。それが不可能な場合は、会話のテキストを新しいセッションに渡して引き継ぐ。
- **フェイルオーバー**: クォータ超過で拒否されると、そのプロファイルをリセット時刻まで「使い切り」とマークし、次に使うプロファイルをスレッドに通知する。`retry_on_exhaustion = true` にすると、そのターンを次のプロファイルで再実行する。
- **可視化**: `/usage` で全プロファイルを一覧表示。完了通知にはそのターンを処理したプロファイル名が表示される。

**利用規約について。** プールに入れる各ログインについて、各ベンダーの利用規約を守る責任は利用者にあります。この機能はすでに持っているログインの中から選ぶだけで、子プロセスに環境変数を1つ設定するのみです。トークンを読み取り・コピー・保存することは一切ありません。

リレーの環境にあるプロバイダー認証情報（`ANTHROPIC_API_KEY`、`CLAUDE_CODE_OAUTH_TOKEN`、`OPENAI_API_KEY` など）は各プロファイルのログインより優先され、プールが機能しなくなります。これらは設定解除してください（起動時に警告が出ます）。

ファイルを置かなければ何も変わりません。詳細リファレンス: [docs/account-pools.md](../../account-pools.md) · サンプル: [examples/account-pools.example.toml](../../../examples/account-pools.example.toml)

### 実行環境 — エージェントをどこで動かすか

既定では、すべての CLI バックエンドはホスト上でリレーと同じユーザーとして実行されます
（`host`。従来のバージョンと同じです）。運用者は OS による隔離を追加できます。
`bwrap`、`container`、`ssh` は**プレビュー**で、既定は引き続き `host` です。
sandbox を使うデプロイでは、専用の `CLAUDE_CONFIG_DIR` / `CODEX_HOME` を推奨します
（自分の `~/.claude` は使わないでください）:

| モード | 動作 |
|---|---|
| `host` | 従来の動作。既定値 |
| `native` | エージェント自身の sandbox。Claude Code は `--settings` 経由の `sandbox` 設定、Codex は `--sandbox workspace-write` を使用。pi は sandbox を持たないため拒否 |
| `bwrap`（プレビュー） | bubblewrap: システムは読み取り専用。**空の `$HOME`** に作業ディレクトリ、エージェントの状態（hook・設定ファイルは読み取り専用）、CLI のインストール先だけを再度 bind。`sudo` は使用不可。リレーの `.env`、ユーザーの runtime ディレクトリ / D-Bus、Docker socket は非表示。ネットワークは共有 |
| `container`（プレビュー） | 自分のイメージを `docker run --rm -i` で実行。設定・git の保護は `bwrap` と同じ（[サンプル Dockerfile](../../../deploy/agent-container/Dockerfile)） |
| `ssh`（プレビュー） | 別のマシンで CLI を実行し、stdin/stdout をストリーミング |

運用者が環境変数（`CCDB_EXECUTION_MODE`、`CCDB_EXECUTION_ALLOWED_MODES`）で既定値と
allowlist を設定します。利用者は `/sandbox` で、**その allowlist にあるモードだけ**を
スレッドごとに選べます。事前検査に失敗した場合（`bwrap` がない、イメージ未指定、ホストに
接続できないなど）は、1 文の説明とともにターンを失敗させ、プロセスを起動しません。
完了通知には、そのターンを処理した実行環境が表示されます。
[docs/execution-environments.md](../../execution-environments.md) と ADR-0008 を参照してください。

---

**できること** · [機能リファレンス](reference.md) · [はじめかた](getting-started.md) · [自動化・スケジューラー・REST API](automation.md) · [アーキテクチャとプロジェクトの背景](architecture.md)
