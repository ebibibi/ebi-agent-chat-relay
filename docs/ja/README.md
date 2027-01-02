> **Note:** This is an auto-translated version of the original English documentation.
> If there are any discrepancies, the [English version](../../README.md) takes precedence.
> **注意:** これは英語のオリジナルドキュメントを自動翻訳したものです。
> 内容に相違がある場合は、[英語版](../../README.md)が優先されます。

# Ebi Agent Chat Relay

[![CI](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/ci.yml)
[![CodeQL](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml/badge.svg)](https://github.com/ebibibi/ebi-agent-chat-relay/actions/workflows/codeql.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![GitHub stars](https://img.shields.io/github/stars/ebibibi/ebi-agent-chat-relay?style=social)](https://github.com/ebibibi/ebi-agent-chat-relay/stargazers)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**すべてのコーディングエージェントを、ひとつのコックピットから。** Claude Code・OpenAI Codex・
ローカルモデル・pi・AG-UI エージェントを並べて動かせます。話しかける場所も自由です。デスクトップでも
スマートフォンでも使える専用の Web コンソール（Entra ID サインイン対応）、Discord、Microsoft Teams のどれからでも。賢いモデルに指揮を任せ、手を動かす
作業は安いモデルに振り、人間は本当に自分が決めるべきところだけ判断します。

**[English](../../README.md)** | **[简体中文](../zh-CN/README.md)** | **[한국어](../ko/README.md)** | **[Español](../es/README.md)** | **[Português](../pt-BR/README.md)** | **[Français](../fr/README.md)**

![Ebi AI Console: Claude Opus のマネージャーが Codex とローカルモデルの子エージェントを指揮している画面](../images/readme/ja/console-family.png)

<sub>この README のスクリーンショットはすべて架空のサンプルデータです。
[`scripts/readme_screenshots.cjs`](../../scripts/readme_screenshots.cjs) を実行すると再生成できます。</sub>

## [6.3](../releases/v6.3.0.md) の新機能

**毎朝、AIに同じことを頼んでいませんか。頼まなくても始まるようにできます。** **🗓 定期実行** の画面で、
次に動くもの、失敗したもの、すべての結果を確認できます。結果からは1回押すだけで会話を開けます。

![定期実行の画面: 確認が必要な失敗、次に動くもの、予定、実行の結果](../images/schedules/schedules.png)

<sub>画像は英語表示です。[日本語表示の画面](../images/schedules/schedules-ja.png)</sub>

- **ひな形から始めるか、会話で頼むだけ。** 「平日の9時に、新しい Issue をまとめて」と話しかけても、
  うまくいった会話を定期実行にしても作れます。やり方のスキルを同梱しているので、AIは最初から使えます。
- **毎日、曜日指定、数時間ごと、1回だけ。** 編集、停止、今すぐ1回、削除も同じ画面でできます。
- **失敗が埋もれません。** まだ確認していない失敗の件数がメニューに出ます。
- **自分のコマンドも。** スクリプトを決まった時刻に動かせます。時間制限、再試行、実行ごとのログが付き、AIは使いません。
  [専用ジョブ](../private-jobs.md)。
- **標準ジョブ。** ゴールの整合性チェックのほか、別売りの [Ebi Workspace](../console.md#optional-ebi-workspace) 2.5 をお持ちなら
  「ノートの取り込み」も、画面からオンにできます。
- **サーバーが無くても始められます。** PCが起きている間に動き、止まっていた間の予定は、次に起動したとき1回だけ動きます。
  毎日決まった時刻に確実に動かしたくなったら、[つけっぱなしの機械を用意します](../always-on.md)。[ガイド](../schedules.md)。

## [6.2](../releases/v6.2.0.md) の新機能

**匿名モードが Codex でも使えます。いつもの ChatGPT のログインのままで動きます。** API キーも別料金も要りません。
ファイル、コマンドの出力、Codex が書くプログラムに含まれる名前も、手元のコンピューターで別名に置き換え、
答えでは実名に戻します。[仕組みと限界](../anonymization.md#codex)。

## [6.1](../releases/v6.1.0.md) の新機能

**顧客の資料に、いちばん賢いモデルを使いたい。でも、顧客の名前は外に出せない。** コンテキストの
🛡️ 匿名モードを一度オンにすると、そこで始めた Claude Code の会話では、名前を手元のコンピューターで仮名に
変えてからモデルへ送り、答えは実名に戻して表示します。

![匿名モードがオンの会話: 見出しに状態と理由が出て、画面には実名が表示される](../images/guide/ja/anonymize-conversation.png)

- **入力した文だけではありません。** エージェントが読んだファイル、コマンドの結果、ツールの引数も対象です。
  手元のファイルとコマンド、Console の画面は実名のままです。
- **CPU だけで動きます。** GPU もほかのサービスも要りません。検出器は `ccdb anonymize install` で一度だけ
  入れます（約3GB）。
- **コンテキストごとにオン・オフ・継承。** 送る前に、状態と理由が見えます。動かせないときは何も送りません。
  [ガイド](../anonymize-contexts.md)。
- **限界を知って使ってください。** 名前を見落とすことがあるので、知っている名前は辞書に入れてください。
  匿名モードの会話では、画像、PDF、Web検索、MCPサーバー、ほかのバックエンドは使えません。Codex は ChatGPT のログインのまま使えます。
  [守れないもの](../anonymization.md#what-it-does-not-protect-1)。

## [6.0](../releases/v6.0.0.md) の新機能

**今日は20件のスレッドを片付けた。そのうち何件が、大事なことに近づく仕事だった？** エージェントを使えば
たくさんの仕事をこなせます。その中には、自分の望む方向へ何もつながらない仕事も含まれます。
半年後、数年後、あるいは人生で実現したいことを[目標](goals.md)に書き、毎日の仕事がそこへ向かっているかを
確かめましょう。単発のタスクに目標は要りません。

![目標: 7日・30日間の会話のうち目標に役立った割合と、各目標の案件・節目・次のアクション](../images/guide/ja/goals-activity.png)

- **🧭 プラグインなしで使える目標。** 目標と達成条件を保存し、「AIと計画する」か「💬 AIに指示・相談」を選びます。
  目標から始めた会話はその目標に紐づいたまま残ります。プラグインも外部のスケジューラーも不要です。
  [Consoleだけで始める](goals.md#consoleだけで始める)。
- **いま手を打つ目標がわかる。** 目標画面と「秘書」のホームに、止まっている、期日を過ぎた、足りない項目がある
  目標を最大3件、理由と次の一手を1つ添えて表示します。AI を使わず、決まったルールで見つけます。
  [仕組み](goals.md#いま手を打つ目標を確認する)。
- **🧭 目標とじっくり向き合う。** 静かな画面で、目標そのものを AI と考え直します。AI は質問を1つずつ出し、
  ほかの作業を始めないよう指示されています。[仕組み](goals.md#目標とじっくり向き合う)。
- **注意を向けた先が見える。** 任意の [Ebi Workspace](../console.md#optional-ebi-workspace) などの目標ノートを接続すると、
  会話を目標ごとに仕分け、7日・30日間の割合を確認し、まったく手を付けていない目標に気づけます。
  「AIと目標を見直す」は、今週注力すること・やめることを提案します。決めるのはあなたです。
- **⚙️ 標準ジョブ。** 「🗓 定期実行」で、[目標と作業の整合性チェック](../routines.md)を1回だけ、または毎日実行します。
  モデルは呼び出しません。運用者は信頼できるジョブを登録でき、利用者はその実行・停止・再試行ができます。
  [ガイド](guide/automation.md#console-の内蔵定期実行)。
- **📣 SNSごとの投稿先の設定。** SNSごとに、1つの言語か、1つの投稿に2言語を選び、独自の指示を追加できます。
  [ガイド](guide/features.md#クイック入力からsnsに投稿する)。
- **「ℹ️ このConsoleについて」** では、動作中のバージョン、更新内容、使い方、不具合の報告・要望のフォームを確認できます。
  その中の **「⏱ 表示にかかった時間」** では、Console を開くのにかかった時間と、遅い API ルートを確認できます。
  [ガイド](../console.md#how-long-the-console-takes)。

5.x からアップグレードする場合は、[アップグレードとロールバックの手順](../releases/v6.0.0.md#upgrade-from-5x)をお読みください。

## 選ばれる理由

| | |
|---|---|
| 🖥️ **エージェントを監督するための GUI** | Ebi AI Console は全エージェントのスレッドを 1 画面に並べ、「いま誰のボールか」で仕分けます。次にやることを示し、返信・ファイル添付・モデル切り替え・一時停止・停止までターミナルを開かずにできます。 |
| 📱 **マルチフロントエンド** | Discord、Microsoft Teams、専用の Web コンソール。どれか 1 つでも、1 つのプロセスで全部同時にでも使えます。組織の Teams テナントにエージェントを招き入れ、コンソールには Entra ID・Google・任意の OIDC プロバイダー・パスキーでサインインできます。 |
| 🔀 **マルチハーネス** | Claude Code、OpenAI Codex、ローカルモデル、pi CLI、AG-UI エージェントを会話ごとに選べ、途中で切り替えられます。会話は引き継がれ、失われません。 |
| 💸 **マルチエージェントでコスト効率よく** | 最上位モデルのマネージャーが、安いモデルや定額プランのモデルで動く子エージェントに仕事を振ります。トリアージは手持ちで一番安いモデル。すでに払っているサブスクリプションが働きます。 |
| 🛡️ **並行しても衝突しない** | 各セッションは自分の git worktree で作業し、他のセッションの動きを見て、触るものを宣言（claim）します。10 体のエージェントが 1 つのリポジトリで動いても作業を壊し合いません。 |

---

<a id="whats-new-in-v5"></a>

## 🖥️ Ebi AI Console — ターミナルの子守りではなく、監督を

![Focus ビュー: 次の一手を選び、エージェントが書いた返信の下書きを表示](../images/readme/ja/console-focus.png)

エージェントを何体も動かすのは簡単です。難しいのは把握し続けること。コンソールはまず
**「いま何をすればいい？」** に答えます。

- **Workspace の目標** — 「今やること」と共通の入力欄に依頼を書きます。目標を選ぶとタスクがその目標に紐づきます。
  「AIがすぐ着手」にチェックを入れると送信と同時に作業が始まり、外したままなら「やること」に保存されます。
  サイドバーの「⚙️ 設定」にある「SNS投稿先の設定」か、「SNS群に投稿」の横の歯車で投稿先を選びます。
  SNSごとに、1つの言語か、1つの投稿に2言語（**英語 → 日本語** など）を選び、✏️ で独自の指示を追加できます。設定はサーバーに保存され、どの端末でも前回の内容から始まります。
  今回の依頼で「SNS群に投稿」にチェックを入れ、送信前に原文・添付件数・投稿先・言語・指示を確認すると、
  AIが着手時に連携済みのSNSに投稿します。結果はスレッドで確認できます。
  「目標と達成条件」では、各目標の達成条件の下にある判断カードにその場で回答できます。
  絞り込みで「すべて」を選ぶと、目標に紐づかないカードを「目標未設定の判断待ち」で確認できます。
  「目標の木」で、「AIの見立てと次の一手」の「全目標の整合性をとる」を選びます。
  確認すると、絞り込み表示中でもすべての目標の進捗とタスクを更新します。
  「AIと目標を見直す」を選んで確認すると、通常の AI 利用枠を使って会話が始まります。
  AI は最近の作業を振り返り、優先することや後回しにできることを提案します。目標ノートを編集する前に承認を求めます。
  ボードには報告とその日時、元の会話へのリンクが表示されます。目標ノートを変更すると、変更前の案件横断の報告は非表示になります。
  毎日の確認を有効にすると、日次の報告も新しい順に最大 3 件表示されます。
  「期限と注力の記録」を開くと、日付と注力の記録をもとに AI を使わずに選んだ進行中の目標を最大 2 件確認できます。
  目標を開くと、達成条件や期限、マイルストーン、関連する Workspace タスクを確認できます。
  タスクのスレッドを開いたり、エージェントに任せたり、完了にしたり、新しいタスクを追加したりできます。
  ノートに書いたダッシュボードはリンクとして表示されます。直近 7 日・30 日の集計は目標に紐づくスレッドの割合を示します。
  作業時間や達成率は測定しません。
- **Focus ビュー** — ツールを持たない安いモデルが更新のあったスレッドを読み、優先度・期限・
  次の一手・場所の制約（📍 事務所、自宅）を埋めます。次の一手は先頭に固定。人が手で設定した値が常に優先されます。
- **集中モード** — 🎯 1つのスレッドだけを全画面で、または 🔁 返事が必要なスレッドを1件ずつ連続で。
  送信すると次のスレッドが開きます。AIが見積もった「あなたの所要時間」（⚡ すぐ／⏱ 少し／🧘 じっくり）で絞れるので、
  5分しかないときは「すぐ」だけを片付けられます。
- **別ウィンドウに切り出す** — 🪟 1つのスレッドだけを専用のウィンドウ（たとえば2台目のモニター）に出しておき、
  メインのコンソールでは別の作業を続けられます。切り出したウィンドウでもメインと同じように出力が流れ、送信もできます。
- **「誰のボールか」で仕分け** — ❓ 回答待ち、👀 レビュー待ち、📋 あなたのタスク、⚠️ 失敗、実行中、
  待機中、完了。エージェントはリレー経由で結果を報告するので、追加のプロンプトなしでボードが正確に保たれます。
  次の一手がないまま終わったターンには、一度だけ続きを促し、それでも決まらなければあなたにカードを送ります。
  [ターンの終わり方](../turn-endings.md)を参照してください。
- **ワンタップで答える** — エージェントがあなたの判断を必要とすると、決定カードが届きます。
  会話の末尾でも状況パネルでも回答でき、入力中のメモは両方に反映されます。
  「何が起きるか」をそのまま書いた選択肢、値の入力（日付・数値など）、複数選択、自由回答に加え、1行のメモも添えられます。
  タップがそのまま完全な回答になるので、エージェントは聞き直さずに進みます。リレーはどんなカードも受け付け、
  崩れたものは補修します。エージェントは `ccdb-ask` でカードを送ります。詳しくは [docs/decision-cards.md](../decision-cards.md)。
- **その場で操作** — ファイル付きで返信、画像・Markdown・HTML・CSV・ログをその場でプレビュー、
  スラッシュコマンドとスキルの補完、実行中の作業の ⏸ 一時停止・■ 停止・▶ 再開。
- **コストを先に見る** — ヘッダーに Claude と Codex の 5 時間枠・週枠の使用量メーター。各スレッドには
  コンテキストウィンドウの使用率（🧠 41%）も表示します。
- **思いついたら即依頼** — タスクを書き留めると、コンソール自身が持つ会話（チャットアプリ不要）で
  エージェントがすぐ取りかかります。
- **検索・共有・まとめて完了** — 会話の中身を検索、スレッドリンクをコピー、複数スレッドをまとめて完了
  （親を完了すると子も完了）。エージェントが終わったと判断したものは、全画面で
  [1件ずつ確認](../console.md#confirming-completion-candidates-one-by-one)でき、キー操作かスワイプで進められます。
  止まっているスレッドと完了候補は [AI に確認を任せる](../console.md#letting-the-ai-check-and-complete)こともできます。
  やり残しのないものは完了にし、それ以外は何が残っているかを示します。
- **[ボードページ](../console-pages.md#board-pages-development-preview)** — **🧪 Development preview → 🧩 Board pages** をオンにすると、
  エージェントやスクリプトが `PUT /api/pages/{slug}/board` で登録した JSON を、数値やツリー、テキスト、リンクとして表示できます。
- **[かんばん表示](../console.md#kanban-layout-development-preview)** — **🧪 Development preview → Kanban** をオンにすると、
  作業の一覧を状態・セクション・プロジェクト・目標ごとの列で表示し、カードから作業を完了したりスヌーズしたりできます。
- **[スマホ向けコンパクトヘッダー](../console.md#compact-phone-header-development-preview)** — **🧪 Development preview → 📱 Compact phone header** をオンにすると、
  スマートフォンの画面で一覧を表示できる範囲が広がります。
- **[Fluent 2 の外観](../console.md#fluent-2-appearance-development-preview)** — **🧪 Development preview → Fluent 2 appearance**（日本語表示では「Fluent 2 の外観」）をオンにすると、
  選択中の項目が見分けやすい、落ち着いた無彩色のダーク配色を試せます。
- **[AIに質問](../console.md#ask-ai-a-short-question-without-a-thread-development-preview)** — **🧪 Development preview → Ask AI**（日本語表示では「AIに質問」）をオンにして **Alt+Q** を押すと、
  スレッドを作らずに短い質問ができます。
- **[draw.io の図](../drawio.md)** — 自分で用意した draw.io エディターを接続すると、Console で `.drawio` ファイルを編集し、
  スレッドの AI に変更を頼めます（開発プレビュー）。

<img src="../images/readme/ja/console-mobile.png" alt="スマートフォンで見たコンソール" width="260" align="right">

**スマートフォンでも。** ホーム画面にインストールでき、モバイルレイアウトでも入力欄に手が届きます。
電車の中からエージェントの様子を見て、詰まっている質問にだけ答えれば、あとは続きをやってくれます。

**最初から安全。** 認証なしでは決して起動しません。標準はパスキー（WebAuthn）で、Microsoft Entra ID・Google・
任意の OIDC プロバイダーでのサインイン、Cloudflare Access、メールアドレスの許可リストも組み合わせられます。`/console/api` 配下の JSON API が契約で、
同梱の Web クライアントはその利用者のひとつです。

コンソールはオプションです。`CCDB_CONSOLE_PORT` を設定しない限り何も待ち受けません。逆にコンソールだけを
使うこともでき、Discord アカウントは不要です（[クイックスタート](#-クイックスタート--2-分でコンソールを動かす)）。詳しくは [docs/console.md](../console.md)。

<br clear="right">

---

<a id="whats-new-in-v4"></a>

## 📱 マルチフロントエンド — いつもの場所からエージェントに話しかける

「どこで話すか」と「どのエージェントが働くか」は独立した選択です。どのフロントエンドでもどのエージェントでも使え、
1 つのリレープロセスで複数のフロントエンドを同時に動かせます（`CCDB_FRONTENDS=discord,teams,console`）。
セッション・スケジューラー・API は共通です。

| フロントエンド × バックエンド | Claude Code | OpenAI Codex | ローカル（Ollama 等） | pi | AG-UI | Antigravity |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Ebi AI Console** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Discord** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Microsoft Teams** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

- **Ebi AI Console** — 上で紹介した専用 GUI。デスクトップでもスマートフォンでも。これだけを使うこともでき、
  チャットのアカウントは要りません。
- **Discord** — 1 スレッド = 1 セッション、絵文字リアクションで状態表示、スラッシュコマンド。個人のサーバーで
  一番手早く始められます。
- **Microsoft Teams** — 組織の Microsoft 365 テナントにエージェントを招き入れます。小さな公開レシーバーが
  Bot Framework のアクティビティを受け取り、エージェントが動く非公開のホストはそれを外向き通信だけで取りに行くので、
  受信ポートを一切開けずに済みます。[セットアップガイド](../teams-setup.md) · [セキュリティモデル](../teams-relay.md)
- **Entra ID サインイン** — コンソールはパスキーに加えて Microsoft Entra ID（または Google・任意の OpenID Connect
  プロバイダー・Cloudflare Access）でサインインでき、許可リストのアドレスだけに制限できます。
  [コンソールの認証](../console.md#optional-sign-in-with-google-entra-id-or-any-openid-connect-provider)

---

## 🔀 マルチハーネス — ひとつの画面で、あらゆるエージェント CLI を

リレーは**公式 CLI** をサブプロセスとして動かすため、各エージェントは自分のツール・スキル・メモリ・
プロジェクト指示をそのまま使えます。ログインは手持ちのものを使い、リレーが API キーを見ることはありません。

- **会話ごとに切り替え** — `/backend`・`/model`・`/effort`（または返信欄の上のピッカー）で、次のターンから
  エージェントが変わります。モデル一覧はその場で取得するので、今朝出たモデルもリレーを更新せずに選べます。
- **やり直しではなく引き継ぎ** — セッション ID は CLI 間で互換性がないため、切り替え時は会話の記録を
  新しいエージェントに渡して続行します。
- **必要なときはローカルで** — `local` バックエンドは手元のハードウェア上のモデルで Codex を動かし、
  CLI が外部に通信してしまう設定なら起動を拒否します。モデル管理は `/ollama`。
- **外部への質問も安全に** — `/ask` は匿名化・隔離した質問を 1 つだけ外部モデルに送ります。

詳細: [バックエンドガイド](../backends.md) · [ローカルバックエンド](../local-backend.md) ·
[pi](../pi-backend.md) · [AG-UI](../agui-backend.md) · [エスカレーション](../escalation.md)

---

## 💸 マルチエージェントでコスト効率よく

すべての作業に一番高いモデルは要りません。リレーでは**考えるモデルと手を動かすモデル**を分けられます。

- **マネージャーと子を別々に設定。** たとえば Claude Opus の親会話が作業を分解し、Codex・小さめの Claude・
  ローカルモデルの子スレッドに委任します。子の既定値は全体でも親ごとでも、コンソールから設定できます。
- **委任した作業が見える。** 親には「委任中の作業」パネルが出て、各子の状態と最新の報告が並びます。
  あなたはマネージャーと話し、マネージャーが子をまとめます。
- **サブスクリプションに負荷を分散。** Claude と Codex は利用枠が別です。マネージャーを片方、作業者を
  もう片方で動かせば、片方を使い切る代わりに 2 つの定額プランを並行して使えます。さらに
  [アカウントプール](../account-pools.md)でログインを切り替えられますが、登録できるのはインスタンス所有者本人のアカウントだけです。
  ある人のターンを別の人の利用枠で処理してはいけません（[ADR-0013](../adr/0013-keep-the-relay-an-interface-layer.md)）。
- **雑務は最安モデルで。** コンソールのトリアージは、そのバックエンドで最も安いモデル（Claude なら Haiku、
  Codex ならカタログ上の最安モデル）を、ツールなし・1 回呼び出しで使います。
- **定期ジョブをモデルに固定。** 夜間の監査やダイジェストは小さいモデルで、対話作業は大きいモデルのまま。
- **同時実行数をその場で変更。** 動いているエージェントの数、つまり請求額を思いどおりに保てます。

```text
Ship storefront v2.0              Claude Opus 5.5     manager: plans, reviews, asks you
 ├─ Implement checkout flow       Codex gpt-6.1-sol   running
 ├─ Write E2E tests               Codex gpt-6.1-sol   running
 ├─ Security review of PR #128    Codex gpt-6.1-sol   done
 └─ Update API reference          Local gpt-oss:120b  waiting for your review
```

---

## 🛡️ 競合なしの並行セッション

各会話は独立した永続的なエージェントセッションです。リレーはバックエンドを問わず、すべてのセッションに
協調の仕組みを注入します。

1. **worktree による分離** — すべてのセッションに git worktree を作り、メインの作業ディレクトリに触れないよう指示します。Git で管理する Workspace では、リレーがターン終了時に[セッションのノートを確認](../vault-guard.md)します。そのターンで新しく書いたノートが未保存・未反映のまま残っていれば、同じエージェントに1回だけ自動で続きを渡し、保存を終わらせます。会話に Git の警告は表示しません。
2. **アクティブセッションの登録簿** — 他に誰がどこで動いているかをセッション同士が確認できます。
3. **AI Lounge** — セッションが行動前に意図を告知する共有の休憩室。再起動や force push など影響の大きい操作の前にも確認します。
4. **リソースの claim** — これから触るリポジトリ・Issue・ファイルを宣言し、2 番目のセッションは重複作業をせずに引き返します。

```
Thread A (feature)    ──→  Claude Code  (worktree-A)  ─┐
Thread B (PR review)  ──→  OpenAI Codex (worktree-B)   ├─→  #ai-lounge
Thread C (docs)       ──→  local model  (worktree-C)  ─┘    "A: auth refactor in progress"
                                                             "B: PR #42 review done (codex)"
                                                             "C: updating README"
```

ほかにも、定期実行の**スケジューラー**、パイプライン完了までセッション枠を空ける **CI 待ち**、再起動後の
**自動再開**、スクリプトや CI からセッションを起動・操作する **REST API**、エージェントを OS の境界で囲む
**実行環境**（bubblewrap・コンテナ・SSH）があります。詳しくは[できること](guide/features.md)へ。

---

## ⚡ クイックスタート — 2 分でコンソールを動かす

Discord も Teams も Bot トークンも不要、Web コンソールだけで始められます。必要なのは Python 3.12+、
[uv](https://docs.astral.sh/uv/)、ログイン済みのエージェント CLI（`claude`・`codex` など）を 1 つ以上。

```bash
git clone https://github.com/ebibibi/ebi-agent-chat-relay.git && cd ebi-agent-chat-relay
uv sync --extra console
printf 'CCDB_FRONTENDS=console\nAPI_PORT=8099\nCCDB_CONSOLE_PORT=8100\n' > .env
uv run ccdb start
```

エージェントは既定でこのチェックアウト内で起動するため、このプロジェクトの開発者向け指示も読み込みます。
自分のフォルダーで作業させるには、フォルダーを作成し、`.env` に `CCDB_WORKING_DIR=/path/to/folder` を追加してください。

<http://localhost:8100> を開き、ログに出る 1 回限りのセットアップコードを入力してパスキーを登録したら、
最初のタスクを書き込むだけ。Discord も使うなら `uv run ccdb setup` を実行すれば、ウィザードがチャンネル一覧を
出して `.env` を書いてくれます。詳しい手順: **[はじめかた](guide/getting-started.md)**

---

## 📚 ドキュメント

| ガイド | 内容 |
|---|---|
| **[はじめかた](guide/getting-started.md)** | Discord Bot のセットアップ、セットアップウィザード、systemd、カスタム Cog、設定、パーミッションモード、Microsoft Teams |
| **[できること](guide/features.md)** | 並行セッション、AI Lounge、claim、セッション間リレー、ingest API、バックエンド切り替え、アカウントプール、サンドボックス |
| **[機能リファレンス](guide/reference.md)** | 全機能の一覧 — チャット、協調、スケジューラー、CI/CD、セッション、セキュリティ |
| **[自動化・スケジューラー・REST API](guide/automation.md)** | GitHub Actions のレシピ、スケジュールタスク、自動アップグレード、REST API |
| **[定期実行](../schedules.md)** ・ [つけっぱなしの機械は要る？](../always-on.md) ・ [専用ジョブ](../private-jobs.md) | 自動で始まる作業: AIに任せるもの、自分のコマンド、つけっぱなしのコンピューターが必要かどうか |
| **[アーキテクチャとプロジェクトの背景](guide/architecture.md)** | 全体構成、設計思想、テスト、このプロジェクトの作り方 |
| [Ebi AI Console](../console.md) · [バックエンド](../backends.md) · [Teams セットアップ](../teams-setup.md) | 詳細解説（英語） |
| [セキュリティ](../SECURITY.md) · [実行環境](../execution-environments.md) · [ADR](../adr/) | 設計判断の理由（英語） |

Discord 経由の ingest では、回答の正本を `ccdb-answer.md` として添付し、プレーンテキストでプレビューできるように同じ内容の `ccdb-answer.txt` も添付します。
ヘッドレスの Console では `result_id` を使ってポーリングし、回答を取得します。詳しくは [ingest API ガイド](guide/features.md)をご覧ください。

---

## 🤝 コントリビュート — 人間もエージェントも歓迎

このプロジェクトは **AI エージェントが書き、人間が方向を決めています**。コード・テスト・ドキュメントはすべて
Claude Code が書きました（[経緯](guide/architecture.md#このプロジェクトの構築方法)）。だからこそ、あなたの
Claude Code や Codex でコントリビュートを試すのにぴったりの場所です。人間からの PR もエージェントからの PR も同じように歓迎します。

- 🌱 **初めての PR なら** [`good first issue`](https://github.com/ebibibi/ebi-agent-chat-relay/labels/good%20first%20issue)
  か [`help wanted`](https://github.com/ebibibi/ebi-agent-chat-relay/labels/help%20wanted) のラベルが付いた Issue からどうぞ。
- 🌍 README とガイドの**翻訳**（中国語・韓国語・スペイン語・ポルトガル語・フランス語）はいつでも大歓迎です。
- 🐛 **macOS や Windows で動かしている方へ。** 本番運用は Linux なので、
  [バグ報告](https://github.com/ebibibi/ebi-agent-chat-relay/issues/new?template=bug_report.md)はとても助かります。
- 💡 **アイデア**は[機能リクエスト](https://github.com/ebibibi/ebi-agent-chat-relay/issues/new?template=feature_request.md)へ。

外部からの PR も歓迎します。**DCO や CLA への署名は不要**で、貢献にはプロジェクトと同じ MIT ライセンスが適用されます。
各 PR で Issue を閉じます。メンテナーが実行を承認すると CI が始まり、マージのたびに自動でリリースされます。

セットアップは `uv sync --dev` の 1 コマンド。Fork からリリースまでの流れは **[CONTRIBUTING.md](CONTRIBUTING.md)** をご覧ください。セキュリティ上の問題は公開 Issue を避け、[非公開で報告](../../.github/SECURITY.md)してください。

---

## 👤 作者について

作者は **胡田昌彦（Masahiko Ebisuda）**（[@ebibibi](https://github.com/ebibibi)）。Microsoft MVP（Azure Hybrid &
Windows Server）を 14 年連続で受賞しています。部下を持つ代わりに AI エージェントのチームに仕事を任せる働き方に
挑戦していて、このリレーはそのために毎日使っている道具です。

- 📺 YouTube: [胡田昌彦 / Windows, Azure, M365, 生成AI](https://www.youtube.com/@ebibibi)（日本語、登録者 1.1 万人以上）
- 🌐 Web サイト: [ebisuda.net](https://ebisuda.net)

---

## ⭐ スター推移

役に立ったら、ぜひスターを。ほかの人がこのリレーを見つけやすくなります。

[![Star History Chart](https://api.star-history.com/svg?repos=ebibibi/ebi-agent-chat-relay&type=Date)](https://star-history.com/#ebibibi/ebi-agent-chat-relay&Date)

*旧称は Claude Code Discord Bridge、その後 Claude & Codex Discord Bridge（[ADR-0001](../adr/0001-adopt-ebi-agent-chat-relay.md)）。
既存の識別子はすべて引き続き使えます。パッケージ名は `claude-code-discord-bridge`、コマンドは `ccdb` です。
リリースノート: [v6.3.0](../releases/v6.3.0.md) · [v6.2.0](../releases/v6.2.0.md) · [v6.1.0](../releases/v6.1.0.md) · [v6.0.0](../releases/v6.0.0.md) · [v5.1.0](../releases/v5.1.0.md) · [v5.0.0](../releases/v5.0.0.md) · [v4.0.0](../releases/v4.0.0.md) ·
[CHANGELOG](../../CHANGELOG.md)*

> **免責事項:** 本プロジェクトは Anthropic および OpenAI とは無関係であり、承認・公式な関係はありません。「Claude」「Claude Code」は Anthropic, PBC の商標、「OpenAI」「Codex」「ChatGPT」は OpenAI の商標です。本ツールは Claude Code CLI および OpenAI Codex CLI と連携する独立したオープンソースツールです。

## ライセンス

MIT
