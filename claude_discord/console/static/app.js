// Ebi AI Console web client. No build step, no dependencies.
// Every piece of server data reaches the page through textContent, never innerHTML
// (message Markdown included: markdown.js builds elements, it does not parse HTML).
"use strict";

const API = "/console/api";
const POLL_MS = 8000;
const POLL_HIDDEN_MS = 30000;
// An unanswered poll holds the next one back this long at most: its connection may be dead.
const POLL_GIVE_UP_MS = 60000;
const STALE_RENDER_MS = 60000;
const HISTORY = 100;

const I18N = {
  en: {
    focus: "🎯 Focus", effort: { quick: "Quick", short: "Short", deep: "Deep" }, effort_all: "All", effort_bar: "Your time:", effort_min: (n) => `${n} min`, effort_hint: "AI estimate of your part before the agent can carry on: ⚡ up to 3 min, ⏱ up to 20 min, 🧘 longer", focus_first: "Do this first", focus_next: "Then", focus_waiting: "⏳ Waiting", focus_elsewhere: "📍 Somewhere else", place_new: "New place", add: "Add", delete: "Delete", place_manage: "Manage places", place_hint: "Where this can only be done", place_count: (n) => `${n} open`, place_unlisted: "in use, not listed", place_unlisted_hint: "Used on items (often guessed by AI) but not on your list", place_manage_hint: "Renaming or deleting a place changes it on every item. A deleted place leaves its items doable anywhere.", place_none: "No places yet.", place_delete_confirm: (n, c) => `Remove "${n}" from ${c} open item(s)?`, here: "I am at:", here_hint: "Pick every place you are at; work bound to any of them counts as here", anywhere: "Anywhere", place: "Place", place_ph: "anywhere", no_due: "No due date", bp_backend: "Backend", bp_model: "Model", bp_effort: "Effort", bp_connection: "Runs on (who pays)", bp_kind: { subscription: "Subscription", foundry: "Foundry", bedrock: "Bedrock", vertex: "Vertex", api: "API" }, bp_signed_out: "not signed in", bp_default_route: "deployment default", bp_no_models: "This route serves the models its provider has; type one below.",
    bp_model_other: "other model, Enter", bp_default: "Default", bp_title_thread: "Backend for this conversation",
    bp_title_default: "Default for new conversations", bp_note_thread: "Applies from the next turn of this conversation.",
    bp_note_default: "New conversations start with this; a conversation's own choice wins.", pause: "Pause", stop: "Stop", resume: "Resume", first: "First", later: "Later",
    single_key: "Single-key shortcuts",
    paused: "paused", pause_hint: "Stop this turn now and mark the thread paused; Resume carries on",
    stop_hint: "Stop this turn now", resume_hint: "Ask the agent to carry on from where it was paused",
    freeze_list: "🔄 List updates: on", thaw_list: "⏸ List updates: paused",
    list_paused: "List updates paused", list_pending: "List updates paused. Updates waiting.",
    first_hint: "Start this one before the others waiting", later_hint: "Let the others waiting go first",
    paused_toast: "Paused", stopping: "Stopping…", resumed_toast: "Resumed",
    stop_transcript_not_saved: "The stop was accepted, but its transcript note was not saved. Check the bot log.",
    slots_hint: "Threads running now / the most that may run at once", slots_up: "Allow one more at once",
    slots_down: "Allow one fewer at once", slots_set: (n) => `Up to ${n} at once`, restart_idle: "Accepting work until running, finishing and queued counts reach zero", restart_waiting: "🔄 Update waiting", restart_draining: "🔄 Restarting when the running turns finish", restart_restarting: "🔄 Restarting…", restart_after: (t) => `Restarts once nobody has used the bot for a while (after ${t})`, restart_now: "Restart now", restart_later: "In 1 hour", restart_now_toast: "Restarting as soon as the running turns finish", restart_later_toast: "Postponed by 1 hour", restart_hint: "A merged change needs a restart. It waits until nobody has used the bot for a while, so it never restarts under you. ", pinned_group: "📌 Working on now", standing_group: "📡 Always here", status_filter: "Status:", status_all: "All", pin: "Pin", unpin: "Pinned",
    pin_up: "Move pin up", pin_down: "Move pin down", pin_first: "Move pin to top", pin_last: "Move pin to bottom",
    pin_hint: "Pin as what you are working on now; pinned threads lead the work lists; Recent stays chronological (p)", capture_pin: "📌 Pin", capture_pin_hint: "Pin this request as what you are working on now (this one only)", hide_done_off: "✅ Showing done", hide_done_on: "✅ Done hidden",
    hide_done_hint: "Hide or show finished items in every list (h)", hide_done_in_done: "The Done list and explicit searches for finished items always show them", context_hint: (d) => `Context window used by the last turn: ${d}`, due_over: "overdue", due_in: (x) => `in ${x}`, u_min: "m", u_hour: "h", u_day: "d", focus_ready: "can do now", ready_now: "Can do now", ready_wait: "Waiting", ready_hint: "Whether you can act on this now (click to switch). Dashed: the AI's guess", ready_yours: "Your call. New activity in the conversation hands it back to the AI", ready_back_ai: "Back to the AI's call", focus_from: (d) => `from ${d}`, ai_guess: "AI guess", ai_set: "set by AI", series: (n) => `×${n}`, series_hint: (n) => `${n} items share this title; Focus shows only the newest`,
    guide_title: "🧭 Your next move", guide_unblocks: "▶ Once you answer, the agent carries on", guide_open: "Open",
    guide_reasons: { overdue: "overdue", due_soon: "due within 24h", priority: "high priority", asked: "the agent asked you", review: "a deliverable to review", action: "a step only you can do", error: "the last turn failed" },
    guide_calm: "🌿 Nothing needs you right now.", guide_calm_more: "You can stop here — what remains is moving on its own.",
    guide_counts: (c) => [c.running && `${c.running} running`, c.waiting && `${c.waiting} waiting`, c.candidate && `${c.candidate} to confirm done`].filter(Boolean).join(" · "),
    guide_elsewhere: (n) => `Nothing to do here; ${n} item(s) need another place.`,
    guide_batches: "🧺 Decide together", guide_batch: (t, n) => `${t} — ${n} decisions`,
    guide_drift: "🔍 Records the Console could not write back", guide_task_open: (t) => `finished, but the Workspace task "${t}" is still open`, guide_record_stale: "finished after its project records were last updated",
    me: "Inbox", candidate: "Done?", ai: "Running / waiting", todo: "To do", idle: "Idle", recent: "Recent", goals: "🧭 Goals", tree: "Tree", snoozed: "Snoozed", done: "Done",
    filter: "Filter…", capture: "+ Write down work, Ctrl+Enter to add (c) — lines after the first become a note", capture_ai: "+ Write down work, Ctrl+Enter hands it to AI (c) — lines after the first become a note",
    social: "Post to social networks", social_settings: "Social destinations", settings: "Settings",
    social_hint: "✏️ adds your own instructions for a network. Saved for all your devices. The agent needs posting access to each network.",
    autostart: "AI starts right away", empty: "Nothing here. 🎉",
    activity: (n) => `⚙ Activity (${n})`, details: "Details",
    activity_hint: "Show or hide tool calls, status lines and automatic prompts",
    notify_on: "🔔 Notifications on", notify_off: "🔕 Notifications off",
    notify_finished_on: "✔️ Also on finished turns", notify_finished_off: "➖ Not on finished turns",
    jump: "↓ Latest", jump_new: (n) => `↓ ${n} new`, no_messages: "No messages yet.",
    slots: (r, m, w) => `Running ${r} / limit ${m ?? "∞"}` + (w ? ` · ${w} queued` : ""),
    priority: "Priority", due: "Due", snooze: "Snooze", project: "Project", parent: "Under", tags: "Tags", tags_ph: "tag, tag",
    none: "—", reopen: "Reopen", finish: "Done",
    finish_hint: "Mark this thread done (shortcut e). Undo right after, or Reopen any time.",
    reopen_hint: "Bring this thread back from Done", finished: "Done", undo: "Undo", dismiss: "Dismiss notification", reopened: "Reopened", open_chat: "Open in chat", start: "Hand to AI",
    reply_ph: "Reply… (Ctrl+Enter to send; paste, drop or 📎 to attach files)",
    attach_failed: "Could not attach the file", attach_hint: "Attach files",
    attach_big: (n, max) => `${n} is larger than ${max}`, attach_many: (n) => `At most ${n} files per reply`,
    attach_more: (n) => `Show all ${n} attachments`, attach_less: "Fold attachments",
    paste_wait: "A file is still uploading",
    slash_hint: "Type / for commands", compact_enter_hint: "Enter to compact", compact_done: "Conversation compacted. Context usage will be measured on the next reply.", compacting: "Compacting the conversation… (up to a few minutes)", slash_desc: { backend: "Switch the AI backend for this conversation",
      model: "Choose the model for the current backend", effort: "Set the reasoning effort",
      compact: "Summarize the conversation to free up context", context: "Show context window usage", cost: "Show token usage and cost" }, send: "Send", sending: "Sending…", hour: "1h", tomorrow: "Tomorrow", week: "Next week",
    pressed: (l) => `Pressed: ${l}`,
    clear: "Clear", loading: "Loading…", capturing: "Adding task…", sent: "Sent — the agent will pick it up", sent_live: "Sent into the running turn — the agent reads it while it works", started: "Started", captured: "Added to To do",
    today: "Today", yesterday: "Yesterday",
    saved: "Saved", updated: "updated", no_project: "No project", queued: "queued",
    started_auto: "🤖 Auto", started_auto_hint: "Started by the relay on its own (schedule, spawn, alert, follow-up)",
    sync_reconnecting: "Reconnecting", sync_auth_required: "Sign-in required",
    sync_server_error: "Server error", sync_render_error: "Page update error",
    st: { running: "running", waiting: "waiting for you", review: "to review", action: "your task",
          error: "failed", candidate: "done? (AI thinks so)", done: "done", someday: "someday", todo: "to do", auto_resume: "Waiting to resume automatically", idle: "idle", standing: "always here" },
    help: [["j / k", "next / previous"], ["Enter", "open"], ["Esc", "close"], ["e", "done"],
           ["1–4", "priority P0–P3"], ["s", "snooze until tomorrow"], ["c", "write down work"],
           ["r", "reply"], ["/", "filter"], ["h", "hide / show done"], ["p", "pin / unpin (working on now)"], ["z", "focus mode: only this thread (Esc leaves)"], ["n", "work-through queue: skip to the next"], ["g then f/o/i/c/a/u/t/w/d", "go to a view"], ["Ctrl+K", "⚡ find a thread with AI"], ["?", "this help"]],
  },
  ja: {
    focus: "🎯 今やること", effort: { quick: "すぐ", short: "少し", deep: "じっくり" }, effort_all: "すべて", effort_bar: "かかる時間：", effort_min: (n) => `${n}分`, effort_hint: "AIにターンを返すまでにあなたが使う時間の見積もり：⚡ 3分以内、⏱ 20分以内、🧘 それ以上", focus_first: "まずこれ", focus_next: "次に", focus_waiting: "⏳ 待ち", focus_elsewhere: "📍 別の場所でやること", place_new: "新しい場所", add: "追加", delete: "削除", place_manage: "場所の管理", place_hint: "ここでしかできない場所・端末", place_count: (n) => `未完了 ${n}件`, place_unlisted: "未登録", place_unlisted_hint: "スレッドで使われているが一覧にない場所（多くはAIの推定）", place_manage_hint: "名前の変更・削除はすべてのスレッドに反映されます。削除した場所のスレッドは「どこでも」になります。", place_none: "まだ場所はありません。", place_delete_confirm: (n, c) => `「${n}」を未完了の ${c} 件から外しますか？`, here: "いまいる場所：", here_hint: "いまいる場所を全部選べます。どれかに当てはまるものを「ここでできる」とみなします", anywhere: "どこでも", place: "場所", place_ph: "どこでも", no_due: "期限なし", bp_backend: "バックエンド", bp_model: "モデル", bp_effort: "思考の深さ", bp_connection: "接続先（どこで動き、誰が払うか）", bp_kind: { subscription: "サブスク", foundry: "Foundry", bedrock: "Bedrock", vertex: "Vertex", api: "API" }, bp_signed_out: "未ログイン", bp_default_route: "配備の既定", bp_no_models: "この接続先は、その先にあるモデルだけ使えます。下に入力してください。",
    bp_model_other: "ほかのモデル名（Enter）", bp_default: "既定", bp_title_thread: "この会話のバックエンド",
    bp_title_default: "新しい会話の既定", bp_note_thread: "この会話の次のターンから切り替わります。",
    bp_note_default: "新しく始める会話はこの設定で動きます。会話ごとに選んだものが優先されます。", pause: "一時停止", stop: "停止", resume: "再開", first: "先に", later: "後回し",
    single_key: "1文字のショートカット",
    paused: "一時停止中", pause_hint: "いまのターンを止めて一時停止の印を付けます。「再開」で続きから",
    stop_hint: "いまのターンを止めます", resume_hint: "止めたところから続けるようエージェントに頼みます",
    freeze_list: "🔄 一覧の自動更新: オン", thaw_list: "⏸ 一覧の自動更新: 停止中",
    list_paused: "一覧の自動更新を停止中", list_pending: "一覧の自動更新を停止中。未反映の更新があります。",
    first_hint: "待っているほかのスレッドより先に始めます", later_hint: "待っているほかのスレッドを先にします",
    paused_toast: "一時停止しました", stopping: "停止中…", resumed_toast: "再開しました",
    stop_transcript_not_saved: "停止は受け付けられましたが、履歴メモを保存できませんでした。ボットログを確認してください。",
    slots_hint: "いま実行中の数 / 同時に動かせる上限", slots_up: "同時に動かせる数を1つ増やす",
    slots_down: "同時に動かせる数を1つ減らす", slots_set: (n) => `同時実行の上限を ${n} にしました`, restart_idle: "通常受付中。実行中・結果送信中・順番待ちがすべてゼロで再起動", restart_waiting: "🔄 更新待ち", restart_draining: "🔄 実行中の処理が終わったら再起動します", restart_restarting: "🔄 再起動しています…", restart_after: (t) => `しばらく誰も使っていないときに再起動します（${t} 以降）`, restart_now: "今すぐ再起動", restart_later: "1時間後に", restart_now_toast: "実行中の処理が終わり次第、再起動します", restart_later_toast: "再起動を1時間延ばしました", restart_hint: "マージされた変更の反映に再起動が必要です。使っている最中には再起動せず、しばらく誰も使っていないときに行います。", pinned_group: "📌 いまやってる", standing_group: "📡 常設", status_filter: "ステータス：", status_all: "すべて", pin: "ピン留め", unpin: "ピン中",
    pin_up: "ピンを上へ移動", pin_down: "ピンを下へ移動", pin_first: "ピンを一番上へ移動", pin_last: "ピンを一番下へ移動",
    pin_hint: "いまやってる目印。ピン留めは作業一覧の先頭に表示。「更新順」は日時順のままです（p）", capture_pin: "📌 ピン留め", capture_pin_hint: "この依頼を「いまやってる」としてピン留めします（この1件だけ）", hide_done_off: "✅ 完了も表示", hide_done_on: "✅ 完了を隠す中",
    hide_done_hint: "完了したタスクを全部の一覧で隠す／表示する（h）", hide_done_in_done: "「完了」一覧と完了を指定した検索では常に表示します", context_hint: (d) => `直近のターンで使ったコンテキスト：${d}`, due_over: "超過", due_in: (x) => `あと${x}`, u_min: "分", u_hour: "時間", u_day: "日", focus_ready: "今すぐできる", ready_now: "今できる", ready_wait: "待ち", ready_hint: "いま手を付けられるか（クリックで切り替え）。点線はAIの見立て", ready_yours: "あなたの判断。会話に新しい動きがあればAIの見立てに戻ります", ready_back_ai: "AIの見立てに戻す", focus_from: (d) => `${d}〜`, ai_guess: "AIの見立て", ai_set: "AIが推定", series: (n) => `×${n}`, series_hint: (n) => `同じ名前のスレッド${n}件を、いちばん新しいものにまとめています`,
    guide_title: "🧭 今やる一手", guide_unblocks: "▶ 返すとAIが続きを進めます", guide_open: "開く",
    guide_reasons: { overdue: "期限超過", due_soon: "24時間以内に期限", priority: "優先度が高い", asked: "AIが質問中", review: "成果物の確認待ち", action: "本人しかできない作業", error: "直前のターンが失敗" },
    guide_calm: "🌿 今はあなたの操作は要りません。", guide_calm_more: "残りは自動で進んでいます。今日は終えて大丈夫。",
    guide_counts: (c) => [c.running && `AI作業中 ${c.running}件`, c.waiting && `待ち ${c.waiting}件`, c.candidate && `完了確認 ${c.candidate}件`].filter(Boolean).join("・"),
    guide_elsewhere: (n) => `ここでできることはありません。別の場所で ${n} 件。`,
    guide_batches: "🧺 まとめて判断", guide_batch: (t, n) => `${t} — ${n}件の判断`,
    guide_drift: "🔍 記録を自動で直せなかった会話", guide_task_open: (t) => `会話では完了、Workspaceのタスク「${t}」は未完了`, guide_record_stale: "会話のあとにプロジェクトの記録が更新されていません",
    me: "受信箱", candidate: "完了候補", ai: "実行中・再開待ち", todo: "やること", idle: "止まっている", recent: "更新順", goals: "🧭 目標", tree: "ツリー", snoozed: "スヌーズ中", done: "完了",
    filter: "絞り込み…", capture: "＋ 思いついた仕事を書いて Ctrl+Enter（c）。2行目以降はメモ", capture_ai: "＋ 思いついた仕事を書いて Ctrl+Enter → AIが着手（c）。2行目以降はメモ",
    social: "SNS群に投稿", social_settings: "SNS投稿先の設定", settings: "設定",
    social_hint: "✏️ で媒体ごとの指示を自由に書けます。設定は次回も、ほかの端末でもそのまま使えます。投稿には各SNSへの連携が必要です。",
    autostart: "AIがすぐ着手", empty: "ここには何もありません 🎉",
    activity: (n) => `⚙ 内部の動き（${n}）`, details: "詳細",
    activity_hint: "ツール実行・状態表示・自動プロンプトの表示／非表示",
    notify_on: "🔔 通知オン", notify_off: "🔕 通知オフ",
    notify_finished_on: "✔️ 完了でも鳴らす", notify_finished_off: "➖ 完了では鳴らさない",
    jump: "↓ 最新へ", jump_new: (n) => `↓ 新着 ${n}件`, no_messages: "まだメッセージはありません",
    slots: (r, m, w) => `実行中 ${r} / 上限 ${m ?? "∞"}` + (w ? `・待ち ${w}` : ""),
    priority: "優先度", due: "期限", snooze: "スヌーズ", project: "案件", parent: "親", tags: "タグ", tags_ph: "タグ, タグ",
    none: "なし", reopen: "戻す", finish: "完了",
    finish_hint: "このスレッドを完了にする（ショートカット e）。直後なら「元に戻す」、あとからでも「戻す」で復活できます",
    reopen_hint: "完了から戻す", finished: "完了にしました", undo: "元に戻す", dismiss: "通知を閉じる", reopened: "戻しました", open_chat: "チャットで開く", start: "AIに頼む",
    reply_ph: "返信…（Ctrl+Enter で送信。ファイルは貼り付け・ドロップ・📎で添付）",
    attach_failed: "ファイルを添付できませんでした", attach_hint: "ファイルを添付",
    attach_big: (n, max) => `${n} は ${max} を超えています`, attach_many: (n) => `添付は1回 ${n} 件までです`,
    attach_more: (n) => `添付 ${n} 件をすべて表示`, attach_less: "添付を折りたたむ",
    paste_wait: "ファイルをアップロード中です",
    slash_hint: "/ でコマンド", compact_enter_hint: "Enterで圧縮", compact_done: "会話を圧縮しました。コンテキスト使用量は次の返信後に更新されます。", compacting: "会話を圧縮しています…（数分かかることがあります）", slash_desc: { backend: "この会話のAIバックエンドを切り替える",
      model: "今のバックエンドのモデルを選ぶ", effort: "推論の強さ（effort）を設定する",
      compact: "ここまでの会話を要約してコンテキストを空ける", context: "コンテキストの使用量を見る", cost: "トークン使用量と料金を見る" }, send: "送信", sending: "送信中…", hour: "1時間", tomorrow: "明日", week: "来週",
    pressed: (l) => `押しました: ${l}`,
    clear: "解除", loading: "読み込み中…", capturing: "タスクを登録中…", sent: "送りました。エージェントが拾います", sent_live: "実行中のエージェントに届けました。作業を続けながら読みます", started: "スレッドを開始しました", captured: "「やること」に追加しました",
    today: "今日", yesterday: "昨日",
    saved: "保存しました", updated: "更新", no_project: "案件なし", queued: "待ち",
    started_auto: "🤖 自動", started_auto_hint: "人間の指示ではなく自動で始まったスレッド（定期実行・子スレッド・アラート・後続処理など）",
    sync_reconnecting: "再接続中", sync_auth_required: "再ログインが必要です",
    sync_server_error: "サーバーエラー", sync_render_error: "画面更新エラー",
    st: { running: "実行中", waiting: "あなたの返事待ち", review: "確認待ち", action: "あなたの作業",
          error: "失敗", candidate: "完了候補（AI判断）", done: "完了", someday: "いつか", todo: "やること", auto_resume: "自動再開待ち", idle: "止まっている", standing: "常設" },
    help: [["j / k", "次 / 前"], ["Enter", "開く"], ["Esc", "閉じる"], ["e", "完了"],
           ["1〜4", "優先度 P0〜P3"], ["s", "明日までスヌーズ"], ["c", "仕事を書き留める"],
           ["r", "返信"], ["/", "絞り込み"], ["h", "完了を隠す／表示"], ["p", "ピン留め／解除（いまやってる）"], ["z", "集中モード：このスレッドだけ表示（Escで戻る）"], ["n", "連続処理：スキップして次へ"], ["g → f/o/i/c/a/u/t/w/d", "画面を移動"], ["Ctrl+K", "⚡ AIでスレッドを探す"], ["?", "このヘルプ"]],
  },
};
// ?lang=ja|en pins the language; otherwise the browser's preference decides.
let LANG = (() => {
  const pinned = new URLSearchParams(location.search).get("lang");
  if (["ja", "en"].includes(pinned)) localStorage.setItem("lang", pinned);
  const chosen = localStorage.getItem("lang");
  if (["ja", "en"].includes(chosen)) return chosen;
  return (navigator.languages || [navigator.language || "en"]).some((l) => l.toLowerCase().startsWith("ja")) ? "ja" : "en";
})();
let T = I18N[LANG];
document.documentElement.lang = LANG;

const STATUS_ICON = { running: "⚙️", waiting: "❓", review: "👀", action: "📋", error: "⚠️",
  candidate: "🏁", done: "✅", someday: "💤", todo: "○", auto_resume: "⏳", idle: "·", standing: "📡" };
const VIEWS = [
  { key: "goals" }, { key: "focus", hot: true }, { key: "me", hot: true }, { key: "candidate" }, { key: "ai" }, { key: "todo" }, { key: "idle" },
  { sep: true }, { key: "recent" }, { key: "tree" }, { key: "snoozed" }, { key: "done" },
];
// A built-in list, or a saved view (views.js) — known once the first board arrives.
const isViewKey = (key) => VIEWS.some((v) => v.key === key && (!v.when || v.when())) || window.ConsoleViews.isKey(key) ||
  key === window.ConsoleSecretary.VIEW || key === window.ConsoleSchedules.VIEW || window.ConsoleBoards.isKey(key);
const VIEW_KEYS = { f: "focus", o: "goals", i: "me", c: "candidate", a: "ai", u: "recent", t: "tree", w: "todo", d: "done" };

const state = {
  items: [], byId: new Map(), slots: {}, view: localStorage.getItem("view") || "focus",
  selected: null, open: null, filter: "", collapsed: new Set(JSON.parse(localStorage.getItem("collapsed") || "[]")),
  messages: [], lastSync: null, boardSig: "", renderedAt: 0, pendingG: false, drafts: {},
  // The relay's own tool calls, status lines and automatic prompts stay hidden unless asked for.
  showActivity: localStorage.getItem("showActivity") === "1",
  // Finished items left out of every list but Done. Remembered per browser.
  hideDone: localStorage.getItem("hideDone") === "1",
  // The triage fields (priority, due, project, …) stay folded away unless asked for.
  drawerOpen: localStorage.getItem("drawerOpen") === "1",
  unseen: 0,
};
// Opening the Console starts at the goals dashboard (ADR-0036): first where things stand, then
// the secretary's decisions, then Focus. A link to a view (#focus, #me/…) still opens that view.
let initialBoard = !location.hash.slice(1) && localStorage.getItem("pb-home");
if (!location.hash.slice(1)) state.view = "goals";

// ---------------------------------------------------------------- dom helpers
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") el.className = v;
    // CSSOM, not a style attribute: the CSP forbids inline style attributes.
    else if (k === "style") Object.assign(el.style, v);
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "text") el.textContent = v;
    else if (k === "iconText") el.append(consoleIcon(v));
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}
const $ = (id) => document.getElementById(id);
function templateLanguage() { return (typeof LANG !== "undefined" && LANG === "en") ? "en" : "ja"; }

// Night instructions select the first blank anywhere. HTML briefs select only in the new text.
function insertReplyTemplate(box, text, { includeDraft = false } = {}) {
  const draft = box.value.trimEnd();
  box.value = draft ? `${draft}\n\n${text}` : text;
  box.dispatchEvent(new Event("input", { bubbles: true }));
  box.focus();
  const start = draft && !includeDraft ? draft.length + 2 : 0;
  const ja = box.value.indexOf("［", start);
  const at = ja >= 0 ? ja : box.value.indexOf("[", start);
  if (at < 0) {
    if (!includeDraft) box.setSelectionRange(box.value.length, box.value.length);
    return;
  }
  const close = box.value.indexOf(ja >= 0 ? "］" : "]", at);
  box.setSelectionRange(at, close >= 0 ? close + 1 : at);
}

function toast(msg) {
  if (window.ConsolePress.saidFailure(msg)) return; // the line at the top says it, for longer
  const t = h("div", { class: "toast", role: "status", text: msg });
  showToast(t);
  setTimeout(() => t.remove(), 2600);
}
// Every toast carries its own ✕: one can sit over a button the human wants right now,
// and waiting out its timer is not an option.
function showToast(t) {
  t.append(h("button", { class: "toast-x", type: "button", text: "✕", title: T.dismiss, "aria-label": T.dismiss,
    onclick: (e) => { e.stopPropagation(); t.remove(); } }));
  document.body.append(t);
  placeToasts();
}
// Toasts open below the detail header, never over its buttons (Finish holds its top-right
// corner): at the top of the messages when that is in the upper half, else right under the
// header. renderDetail() re-places them, so the Undo toast that outlives a finished item
// moves out of the way of the next item's Finish. With nothing open the CSS default holds.
function placeToasts() {
  const box = (id) => { const el = $(id); return el && el.offsetParent ? el.getBoundingClientRect() : null; };
  const head = box("d-head"), msgs = box("msgs");
  let top = null;
  if (msgs && msgs.top > 0 && msgs.top < window.innerHeight / 2) top = msgs.top;
  else if (head && head.bottom > 0) top = head.bottom;
  for (const t of document.querySelectorAll("body > .toast")) {
    t.style.top = top === null ? "" : `${Math.round(top) + 8}px`;
  }
}

// ---------------------------------------------------------------- api
// A write that a press started shows a line until it settles (press.js); *quiet* is for
// requests the person did not ask for, or whose own screen already shows the progress.
async function api(path, options = {}) {
  const { method = "GET", quiet = false } = options;
  const job = method === "GET" || quiet ? null : window.ConsolePress.track();
  try {
    const data = await request(path, options);
    // Reading the answer took time too: a press may have started since.
    if (method === "GET" && window.ConsolePress.held()) await window.ConsolePress.released();
    job?.ok();
    return data;
  } catch (err) { job?.fail(err.message); throw err; }
}
async function request(path, { method = "GET", body } = {}) {
  const headers = { Accept: "application/json" };
  // Token mode: the token the human entered once (passkey and Access sign-ins use cookies).
  const token = localStorage.getItem("token");
  if (token) headers.Authorization = `Bearer ${token}`;
  if (method !== "GET") { headers["X-Console-Request"] = "1"; headers["Content-Type"] = "application/json"; }
  const res = await window.ConsoleNet.fetch(API + path, { method, headers, credentials: "same-origin",
    body: body === undefined ? undefined : JSON.stringify(body) });
  let data = null;
  try { data = await res.json(); } catch { /* empty body */ }
  if (res.status === 401) {
    showLogin();
    const err = new Error((data && data.error) || "HTTP 401");
    err.status = 401;
    throw err;
  }
  if (!res.ok) {
    // Callers that care (a 409 carrying the current version) read status and data.
    const err = new Error(window.ConsoleAnonymize?.refused(data) || (data && data.error) || `HTTP ${res.status}`);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

// The polled board leaves out finished items nobody touched for a week (they only ever
// pile up); the views that show finished work, and opening one that is not listed, ask
// for all of them.
function wantsAllDone() {
  if (state.view === "done" || window.ConsoleBoards.wantsHistory()) return true;
  if (window.ConsoleQuery.wantsDone(`${window.ConsoleViews.query() || ""} ${state.filter}`)) return true;
  return Boolean(state.open && state.fetchAllFor === state.open);
}
function boardPath(allDone) {
  const params = new URLSearchParams({lang: LANG, delta: "1"});
  if (allDone) params.set("done", "all");
  // A search hit pushed into state.items locally must still be reconciled, so only a
  // list exactly as the server sent it may be answered with "unchanged".
  if (state.boardSig && state.items.length === state.serverCount) params.set("since", state.boardSig);
  // Where every item sits on a board is most of the answer: ask for it only when it changed.
  if (state.pagesSig) params.set("pages", state.pagesSig);
  const query = params.toString();
  return query ? `/board?${query}` : "/board";
}
// A view or filter that needs the finished items fetches them now, not at the next poll.
function syncBoardScope() {
  if (state.boardAllDone === undefined || state.boardAllDone || !wantsAllDone() || state.scopeQueued) return;
  state.scopeQueued = true;
  setTimeout(() => { state.scopeQueued = false; refresh(); }, 0);
}
// This tab only. Keep checking the board signature until a change is waiting.
// Never advance the signature for rows we have not shown.
let listPaused = false, listPending = false;
function syncListUpdates() {
  $("list-updates").textContent = listPaused ? T.thaw_list : T.freeze_list;
  $("list-updates").classList.toggle("paused", listPaused);
  // Settings may be folded: keep a paused list visible on its toggle.
  const mark = document.querySelector(".nav-settings-paused");
  if (mark) mark.textContent = listPaused ? "⏸" : "";
  const notice = $("list-notice");
  notice.hidden = !listPaused;
  notice.textContent = listPaused ? (listPending ? T.list_pending : T.list_paused) : "";
}
async function backgroundRefresh() {
  if (!listPaused) return refresh(true);
  await Promise.all([
    state.byId.get(state.open)?.thread_id && loadMessages(state.open),
    !listPending && refresh(true),
  ]);
}
// The timer's refresh. Polling on while a slow server has not answered only adds work to it.
let pollStarted = 0;
async function pollBoard() {
  if (pollStarted && Date.now() - pollStarted < POLL_GIVE_UP_MS) return;
  const mine = pollStarted = Date.now();
  try { await backgroundRefresh(); } finally { if (pollStarted === mine) pollStarted = 0; }
}
let boardAsked = 0, boardShown = 0;
// The signature is kept with the pages it describes: an answer that is dropped for another
// refresh must not claim placements this browser never stored.
function holdPages(data) {
  state.pagesSig = data.pages_sig || null;
  window.ConsoleBoards.onBoard(data.pages || []);
}

async function refresh(background = false) {
  let boardResponseReceived = false;
  const mine = ++boardAsked;
  const openWhenAsked = state.open;
  try {
    const allDone = wantsAllDone();
    // The signature is for one scope; switching scope must bring the whole list.
    if (allDone !== state.boardAllDone) state.boardSig = null;
    // Changes apply to the list this request was made from; another refresh may replace it meanwhile.
    const base = window.ConsoleLocal.serverItems(state.items);
    const heldPages = window.ConsoleBoards.pages();
    const data = await api(boardPath(allDone));
    // Requests overlap: an answer older than the list on screen would undo it.
    if (mine < boardShown) return;
    if (background === true && listPaused) {
      if (!data?.unchanged && (data?.delta || Array.isArray(data?.items)) &&
          (!data.sig || data.sig !== state.boardSig)) {
        listPending = true;
        syncListUpdates();
      }
      return;
    }
    boardShown = mine;
    if (data?.pages) data.pages = window.ConsoleBoards.withKept(data.pages, heldPages);
    if (data?.delta) {
      data.items = window.ConsoleBoardDelta.merge(base, data.delta);
      if (!data.items) { state.boardSig = ""; return refresh(background); }
    }
    if (!data || (!data.unchanged && !Array.isArray(data.items))) {
      const err = new Error("The board response is missing its items list");
      err.syncFailureKind = "response";
      throw err;
    }
    boardResponseReceived = true;
    window.ConsoleTiming?.board();
    state.boardAllDone = allDone;
    state.lastSync = new Date();
    $("sync").className = "sync";
    $("sync").textContent = `${T.updated} ${state.lastSync.toLocaleTimeString(LANG, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" })}`;
    // An unchanged poll redraws nothing: rebuilding hundreds of rows every few
    // seconds is what makes a phone stutter. Relative times still tick once a minute.
    if (data.unchanged) {
      // A page that computes itself asks to be read again while the board stays the same.
      if (data.pages) holdPages(data);
      if (Date.now() - state.renderedAt >= STALE_RENDER_MS) { state.renderedAt = Date.now(); render(); }
      return;
    }
    // The open item was left out as old and finished: fetch everything once before closing it.
    if (data.done_scope === "recent" && state.open && !data.items.some((i) => i.id === state.open)) {
      state.fetchAllFor = state.open;
      return refresh(background);
    }
    // Set with the list it describes: a late "unchanged" must not put an older one back.
    $("list-updates").disabled = false;
    if (listPending) { listPending = false; syncListUpdates(); }
    state.boardSig = data.sig || null;
    state.serverCount = data.items.length;
    state.renderedAt = Date.now();
    // The API keeps idle as the turn outcome. Give registered waits a distinct
    // Console status for rows, family panels and filters on full and delta loads.
    data.items = data.items.map((i) =>
      i.status === "idle" && i.awaiting_job && !i.running && !i.queued && !i.paused_at
        ? { ...i, status: "auto_resume" } : i);
    data.items = window.ConsoleLocal.receive(data.items);
    state.items = data.items;
    state.byId = new Map(data.items.map((i) => [i.id, i]));
    window.ConsoleSlots.onBoard(data.items);
    state.slots = data.slots || {};
    state.restart = data.restart || { reserved: false };
    state.places = data.places || [];
    window.ConsoleViews.onBoard(data.views || []);
    window.ConsolePages.onBoard((data.pages || []).filter(window.ConsoleBoards.inMenu));
    if (initialBoard && state.view === "goals" && !state.open &&
        data.pages?.some(p=>p.kind==="board" && p.slug===initialBoard)) state.view=window.ConsoleBoards.keyOf(initialBoard);
    initialBoard=null;
    holdPages(data);
    window.ConsoleSwitches.onBoard();
    window.ConsoleReview.onBoard(data.reviews || []);
    window.ConsoleFocus.setGuide(data.guide || null);
    window.ConsoleSecretary.onBoard(data.secretary || null);
    if (!state.defaultsLoaded) {
      state.defaultsLoaded = true;
      window.ConsoleBackend.loadDefaults();
      if (window.ConsolePush) window.ConsolePush.load();
    }
    // An item opened since the request may be newer than this answer.
    if (state.open === openWhenAsked && !state.byId.has(state.open)) state.open = null;
    // Whatever is on screen is being read.
    if (state.open && !document.hidden) markSeen(state.open);
    pruneSeen();
    render();
    if (!window.ConsoleBoards.active()) window.ConsoleTiming?.drawn(state.view);
    window.ConsoleZen.onBoard();
    window.ConsoleConfirm.onBoard();
    window.ConsoleTidy.onBoard();
    // The main window announces; a popped-out one would ring a second time.
    if (window.ConsoleNotify && !window.ConsoleSolo.active()) window.ConsoleNotify.onBoard(data.items);
    const open = state.open && state.byId.get(state.open);
    if (open && open.thread_id && (open.running || open.queued)) loadMessages(open.id);
  } catch (err) {
    $("sync").className = "sync bad";
    // net.js already words a lost network or an expired proxy sign-in.
    if (err.kind) { $("sync").textContent = err.message; return; }
    const kind = window.ConsoleSyncErrors.classifySyncFailure(err, boardResponseReceived);
    const label = kind === "auth" ? T.sync_auth_required
      : kind === "server" ? T.sync_server_error
        : kind === "render" ? T.sync_render_error : T.sync_reconnecting;
    $("sync").textContent = `${label}: ${err.message}`;
  }
}

// ---------------------------------------------------------------- time
function rel(iso) {
  if (!iso) return "";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  const fmt = new Intl.RelativeTimeFormat(document.documentElement.lang, { numeric: "auto", style: "narrow" });
  const abs = Math.abs(s);
  if (abs < 3600) return fmt.format(-Math.round(s / 60), "minute");
  if (abs < 86400) return fmt.format(-Math.round(s / 3600), "hour");
  return fmt.format(-Math.round(s / 86400), "day");
}
function shortDate(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return d.toLocaleDateString(LANG, { month: "numeric", day: "numeric" }) +
    (d.getHours() || d.getMinutes() ? " " + d.toLocaleTimeString(LANG, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" }) : "");
}
// "Due 10/14 18:00 (in 2d)" on every open row, "No due date" when there is none, so the
// list answers "when is it due?" without opening anything.
// How full the thread's context window is after its last turn: "🧠 45%" in a row,
// "🧠 45% · 90k / 200k" in the detail header. Amber from 70%, red from 90%.
function tokens(n) {
  return n >= 1e6 ? `${(n / 1e6).toFixed(n % 1e6 ? 1 : 0)}M` : `${Math.round(n / 1000)}k`;
}
// Always on screen: it is how full the conversation is, not a setting (#1938).
function contextTag(item, full) {
  const c = item.context;
  if (!c) return null;
  const level = c.pct >= 90 ? " full" : c.pct >= 70 ? " warm" : "";
  const detail = `${tokens(c.used)} / ${tokens(c.window)}`;
  return h("span", { class: (full ? "btn d-ctx" : "ctx") + level, title: T.context_hint(detail) },
    `🧠 ${c.pct}%`, full ? h("span", { class: "d-ctx-more", text: ` · ${detail}` }) : null);
}
function dueLeft(iso) {
  const min = (new Date(iso).getTime() - Date.now()) / 60000;
  if (min < 0) return T.due_over;
  if (min < 60) return T.due_in(`${Math.max(1, Math.round(min))}${T.u_min}`);
  if (min < 1440) return T.due_in(`${Math.round(min / 60)}${T.u_hour}`);
  return T.due_in(`${Math.round(min / 1440)}${T.u_day}`);
}
function dueLabel(item) {
  if (!item.due_at) {
    return item.bucket === "done" ? null : h("span", { class: "due none", text: T.no_due });
  }
  const soon = !item.overdue && new Date(item.due_at).getTime() - Date.now() < 86400000;
  return h("span", { class: "due" + (item.overdue ? " over" : soon ? " soon" : "") + (item.due_by === "ai" ? " ai" : ""),
    title: item.due_by === "ai" ? T.ai_set : null,
    text: `${T.due} ${shortDate(item.due_at)}` + (item.bucket === "done" ? "" : `（${dueLeft(item.due_at)}）`) });
}
function toLocalInput(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
function snoozeTarget(kind) {
  const d = new Date();
  if (kind === "hour") return new Date(d.getTime() + 3600e3);
  const t = new Date(d.getFullYear(), d.getMonth(), d.getDate() + (kind === "week" ? 7 - ((d.getDay() + 6) % 7) : 1), 9, 0);
  return t;
}

// ---------------------------------------------------------------- selection of rows
function matches(item) {
  const saved = window.ConsoleViews.query();
  if (saved !== null) {
    // Like its count in the menu: finished items only when the rule asks for them.
    if (item.bucket === "done" && !window.ConsoleQuery.wantsDone(saved)) return false;
    if (!window.ConsoleQuery.test(item, saved)) return false;
  }
  return !state.filter || window.ConsoleQuery.test(item, state.filter);
}
// Pinned items ("working on now") open every view but Done and Recent, in the saved order, and leave
// their usual place so nothing is listed twice — except in the tree, whose shape needs them.
const isPinned = (i) => Boolean(i.pinned_at) && i.bucket !== "done";
function visibleRows() {
  if (window.ConsoleSchedules.active()) return [];
  if (state.view === window.ConsoleSecretary.VIEW) return window.ConsoleSecretary.rows();
  if (window.ConsoleBoards.active()) return []; // a board page draws itself (pageboard.js)
  const ungrouped = ungroupedRows();
  // Recent is a timeline: family regrouping would pull an older parent above its child.
  // Grouping adds ancestors for context. Exclude finished ancestors before
  // finding roots so a folded group cannot hide its remaining active child.
  const rows = chronologicalView() || ConsoleKanban.active() ? ungrouped : window.ConsoleFamily.groupRows(
    ungrouped, hidingDone() ? state.items.filter(i => i.bucket !== "done") : state.items);
  const pins = rows.filter(r => r.pinId);
  pins.forEach((row, index) => {
    row.pinFirst = index > 0 ? pins[0].pinId : null;
    row.pinLast = index < pins.length - 1 ? pins.at(-1).pinId : null;
    row.pinPrevious = pins[index - 1]?.pinId;
    row.pinNext = pins[index + 1]?.pinId;
  });
  return rows;
}
// The status chips sit on top of every view and narrow it; they count the view as it is
// before narrowing, so switching one on never hides the others it offers.
// Standing conversations (the AI Lounge, Notifications) are feeds, not work: they never sit in a
// work list or count in its chips, and every view but Done opens with them (#1896).
const isStanding = (i) => i.bucket === "standing";
const phoneFocus = matchMedia("(max-width: 900px)");
phoneFocus.addEventListener("change", () => { if (state.view === "focus") renderList(); });
function ungroupedRows() {
  const standing = state.view === "done" ? [] : state.items.filter((i) => isStanding(i) && matches(i));
  const strip = standing.length
    ? [{ group: T.standing_group, cls: "group standing-group" }, ...standing.map((item) => ({ item, depth: 0 }))]
    : [];
  const hide = hidingDone();
  const shown = state.items.filter((i) => !isStanding(i) && matches(i) && !(hide && i.bucket === "done"));
  // The Workspace chips count the view before either filter; the status chips, after it.
  const WF = window.ConsoleWsFilter;
  const everyList = ConsoleKanban.everyList();
  const inView = everyList ? shown.filter((i) => ConsoleKanban.LISTS.includes(i.bucket))
    : isWideView() ? shown : shown.filter((i) => i.bucket === state.view);
  const wsBar = WF.bar(inView);
  const items = WF.apply(shown);
  const SF = window.ConsoleStatusFilter;
  const all = everyList
    ? items.filter((i) => ConsoleKanban.LISTS.includes(i.bucket)).map((item) => ({ item, depth: 0 })) : pinnedFirst(items);
  const bar = SF.bar(all);
  if (ConsoleKanban.active()) return ConsoleKanban.rows(all, [window.ConsoleViews.bar(), wsBar, bar], strip);
  const rows = SF.active() ? pinnedFirst(SF.apply(items)) : all;
  const viewBar = window.ConsoleViews.bar();
  // The next move is the anchor of Focus, above pins and list filters alike.
  const guide = state.view === "focus" ? window.ConsoleFocus.card(items) : null;
  // Keep all controls together when expanded, even above standing conversations and pins.
  const controls = state.view === "focus" && phoneFocus.matches
    ? rows.filter(r => r.node?.matches(".place-bar, .effort-bar")) : [];
  return [...ConsoleKanban.controls(), guide && { node: guide }, viewBar && { node: viewBar },
    state.view === "focus" && { node: window.ConsoleFocus.filters() }, wsBar && { node: wsBar },
    bar && { node: bar }, ...controls, ...strip, ...rows.filter(r => !controls.includes(r))].filter(Boolean);
}
const chronologicalView = () => state.view === "recent" && !window.ConsoleViews.active();
function pinnedFirst(items) {
  if (chronologicalView()) return viewRows(items);
  const pinned = state.view === "done" ? [] : items.filter(isPinned)
    .sort((a, b) => (a.pin_position != null) - (b.pin_position != null) ||
      (a.pin_position ?? 0) - (b.pin_position ?? 0) ||
      (b.pinned_at || "").localeCompare(a.pinned_at || "") || a.id.localeCompare(b.id));
  if (!pinned.length) return viewRows(items);
  const rest = state.view === "tree" ? viewRows(items) : dropEmptyGroups(viewRows(items.filter((i) => !isPinned(i))));
  return [{ group: T.pinned_group, cls: "group pinned-group" }, ...pinned.map((item) => ({ item, depth: 0, pinId: item.id })), ...rest];
}
// A heading whose rows all moved to the pinned strip has nothing left under it.
function dropEmptyGroups(rows) {
  return rows.filter((r, i) => r.group === undefined ||
    rows.slice(i + 1).find((n) => n.group !== undefined || n.item)?.item !== undefined);
}
// Views that list every bucket at once; the others are one bucket each.
const isWideView = () => ["focus", "tree", "recent"].includes(state.view) || window.ConsoleViews.active();
function viewRows(items) {
  if (window.ConsoleViews.active()) return window.ConsoleViews.rows(items);
  if (state.view === "tree") return treeRows(items.filter((i) => i.bucket !== "done"));
  if (state.view === "recent") return window.ConsoleRecent.rows(items);
  if (state.view === "focus") return window.ConsoleFocus.rows(items);
  return window.ConsoleWsFilter.rows(items.filter((i) => i.bucket === state.view));
}
function treeRows(items) {
  const ids = new Set(items.map((i) => i.id));
  const kids = new Map();
  for (const i of items) {
    const p = i.parent_id && ids.has(i.parent_id) ? i.parent_id : null;
    if (!kids.has(p)) kids.set(p, []);
    kids.get(p).push(i);
  }
  const rows = [];
  const walk = (parent, depth) => {
    for (const item of kids.get(parent) || []) {
      const children = kids.get(item.id) || [];
      rows.push({ item, depth, children: children.length });
      if (children.length && !state.collapsed.has(item.id)) walk(item.id, depth + 1);
    }
  };
  // Roots grouped by project, so a tree reads as "case → work → sub-work".
  const roots = kids.get(null) || [];
  const groups = new Map();
  for (const r of roots) {
    const k = r.project || r.workspace_path || "";
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(r);
  }
  const keys = [...groups.keys()].sort((a, b) => (a === "") - (b === "") || a.localeCompare(b));
  for (const k of keys) {
    rows.push({ group: k || T.no_project });
    kids.set(`__${k}`, groups.get(k));
    walk(`__${k}`, 0);
  }
  return rows;
}

// The Done view always shows its items, and so does a query that asks for finished ones;
// everywhere else the switch decides.
function hidingDone() {
  return state.hideDone && !explicitDone();
}
function explicitDone() {
  return state.view === "done" || window.ConsoleQuery.wantsDone(`${window.ConsoleViews.query() || ""} ${state.filter}`);
}
async function togglePin(id) {
  const item = state.byId.get(id);
  if (!item) return;
  await patch(id, { pinned: !item.pinned_at });
}
let pinMoving = false;
async function movePin(id, target, placement, button) {
  if (pinMoving || !target) return;
  pinMoving = true;
  try {
    await api(`/items/${encodeURIComponent(id)}/pin-order`, {
      method: "POST", body: { target_id: target, placement },
    });
    toast(T.saved);
    const keepFocus = document.activeElement === button;
    await refresh();
    if (keepFocus && document.activeElement === document.body) {
      const controls = [...document.querySelectorAll(".pin-order button")]
        .filter(b => b.dataset.pinId === id && !b.disabled);
      (controls.find(b => b.className === button.className) || controls[0])?.focus();
    }
  } catch (err) { toast(err.message); }
  finally { pinMoving = false; }
}
function setHideDone(on) {
  state.hideDone = on;
  localStorage.setItem("hideDone", on ? "1" : "0");
  render();
}
function syncHideDone() {
  const btn = $("hide-done");
  if (!btn) return;
  const inDone = explicitDone();
  const active = state.hideDone && !inDone;
  btn.textContent = active ? T.hide_done_on : T.hide_done_off;
  btn.classList.toggle("on", active);
  btn.setAttribute("aria-pressed", active ? "true" : "false");
  btn.disabled = inDone;
  btn.title = inDone ? T.hide_done_in_done : T.hide_done_hint;
}

// ---------------------------------------------------------------- render
function render() {
  window.ConsoleZen.follow();
  syncHash();
  window.ConsoleViews.syncSaveButton();
  renderNav();
  renderList();
  renderDetail();
  window.ConsoleZen.paint();
  window.ConsoleSolo.paint();
  syncBoardScope();
  window.ConsoleLinks.paint();
}

// A poll between press and click can detach the button under the finger.
// Keep the whole menu stable (including scroll position and custom views)
// until the native click runs. Never synthesize a click for a scroll.
let navPointer = null, navPending = false, navRelease;
function releaseNav() {
  clearTimeout(navRelease);
  navPointer = null;
  if (navPending) renderNav();
}
$("nav-views").addEventListener("pointerdown", (e) => {
  if (!e.isPrimary || e.button !== 0) return;
  clearTimeout(navRelease);
  navPointer = e.pointerId;
}, true);
window.addEventListener("pointerup", (e) => {
  // Some touch browsers delay the compatibility mouse events. A drag
  // that produces no click must also let the menu catch up.
  if (e.pointerId === navPointer) navRelease = setTimeout(releaseNav, 500);
}, true);
window.addEventListener("pointercancel", (e) => {
  if (e.pointerId === navPointer) releaseNav();
}, true);
window.addEventListener("blur", releaseNav);
window.addEventListener("click", () => {
  if (navPointer !== null) {
    clearTimeout(navRelease);
    navRelease = setTimeout(releaseNav, 0);
  }
}, true);

// Open or closed is kept here, not in the DOM: renderNav rebuilds the menu on every refresh.
let settingsOpen = (() => { try { return localStorage.getItem("navSettingsOpen") === "1"; } catch { return false; } })();
function settingsGroup(items) {
  const body = h("div", { class: "nav-settings-body", id: "nav-settings-body", hidden: !settingsOpen }, items);
  const toggle = h("button", { type: "button", class: "nav-settings-toggle", id: "nav-settings-toggle", "aria-controls": "nav-settings-body",
    "aria-expanded": String(settingsOpen), onclick: () => {
      settingsOpen = !settingsOpen;
      try { localStorage.setItem("navSettingsOpen", settingsOpen ? "1" : "0"); } catch { /* private mode */ }
      toggle.setAttribute("aria-expanded", String(settingsOpen));
      body.hidden = !settingsOpen;
    } }, h("span", { text: "⚙️ " + T.settings }),
    h("span", { class: "nav-settings-state" }, window.ConsoleDevPreview?.onBadge(), h("span", { class: "nav-settings-paused", title: T.thaw_list, text: listPaused ? "⏸" : "" }),
      h("span", { class: "nav-settings-caret", "aria-hidden": "true" })));
  return h("div", { class: "nav-settings" }, h("div", { class: "sep" }), toggle, body);
}

function renderNav() {
  if (navPointer !== null) { navPending = true; return; }
  navPending = false;
  const counts = {};
  for (const i of state.items) counts[i.bucket] = (counts[i.bucket] || 0) + 1;
  counts.tree = state.items.filter((i) => i.bucket !== "done").length;
  counts.focus = window.ConsoleFocus.count(state.items);
  counts.goals = window.ConsoleBoards.homeCount();
  const nav = $("nav-views");
  // Moving a focused button into the rebuilt menu drops focus; give it back by id.
  const focused = nav.contains(document.activeElement) ? document.activeElement.id : "";
  nav.replaceChildren(...[
    // Goals, the secretary's decisions, then Focus (#1826): decide first, then do.
    ...VIEWS.filter((v) => !v.when || v.when()).flatMap((v) => [v.key === "focus" ? window.ConsoleSecretary.nav() : v.sep ? window.ConsoleSchedules.nav() : null,
      v.sep ? h("div", { class: "sep" }) : h("button", {
      class: state.view === v.key ? "active" : "",
      "aria-current": state.view === v.key ? "page" : null,
      onclick: () => setView(v.key),
    }, h("span", { iconText: T[v.key] }), h("span", {
      class: "count" + (v.hot && counts[v.key] ? " hot" : ""), text: counts[v.key] || "",
    }))]),
    // Pages next: places a person keeps; then their saved views; automatic tags last.
    window.ConsolePages.nav(),
    window.ConsoleViews.nav(),
    window.ConsoleViews.tagNav(),
    window.ConsoleReview.nav(),
    window.ConsoleSlots.restartBanner(),
    window.ConsoleWorkspace.nav(),
    window.ConsoleNoteSearch.nav(),
    // What is set once and rarely touched folds under one "Settings" entry.
    settingsGroup([
    // The AIs first (the parent, then its children) and how many run at once; then how the AIs work,
    // notifications, display and keys, features, and the account; About last.
    window.ConsoleBackend.nav(),
    window.ConsoleBackend.childNav(),
    window.ConsoleSlots.nav(),
    window.ConsoleBackend.parentNav ? window.ConsoleBackend.parentNav() : null,
    window.ConsoleFollowup ? window.ConsoleFollowup.nav() : null,
    window.ConsoleNotify ? h("button", { class: "nav-notify" + (window.ConsoleNotify.isOn() ? " on" : ""),
      onclick: () => window.ConsoleNotify.toggle() },
      h("span", { iconText: window.ConsoleNotify.isOn() ? T.notify_on : T.notify_off })) : null,
    window.ConsoleNotify && window.ConsoleNotify.isOn() ? h("button", {
      class: "nav-notify" + (window.ConsoleNotify.finishedOn() ? " on" : ""),
      title: LANG === "ja" ? "ふつうのターン完了でも鳴らすか（判断が要るものは常に鳴ります）"
        : "Whether an ordinary finished turn also rings (what needs you always rings)",
      onclick: () => window.ConsoleNotify.toggleFinished() },
      h("span", { iconText: window.ConsoleNotify.finishedOn() ? T.notify_finished_on : T.notify_finished_off })) : null,
    window.ConsolePush ? window.ConsolePush.nav() : null,
    $("list-updates"),
    $("single-key").closest("label"),
    window.ConsoleSwitches.nav(),
    window.ConsoleDevPreview ? window.ConsoleDevPreview.nav() : null,
    $("social-settings"),
    h("button", { class: "nav-auth", onclick: () => window.ConsoleAuth.showDevices() },
      h("span", { iconText: `🔑 ${window.ConsoleAuth.label}` })),
    window.ConsoleAbout ? window.ConsoleAbout.nav() : null,
    ]),
  ].filter(Boolean));
  if (focused) $(focused)?.focus();
  const builtIn = state.view === window.ConsoleSecretary.VIEW ? window.ConsoleSecretary.title() : T[state.view] || window.ConsoleSchedules.title();
  $("view-title").replaceChildren(window.ConsoleViews.title() ||
    (builtIn ? consoleIcon(builtIn) : window.ConsoleBoards.title()));
  $("social-settings").textContent = "⚙️ " + T.social_settings; // ⚙️ as an icon means "running"
  // The count of what waits elsewhere stays out of a goal session's title too (zen.js).
  const hot = window.ConsoleZen.active() === "goals" ? 0 : counts.me || 0;
  // A popped-out window is titled after its thread (solo.js).
  if (!window.ConsoleSolo.active()) document.title = hot ? `(${hot}) Ebi AI Console` : "Ebi AI Console";
}

// Keep filtering and keyboard navigation on the full timeline. Only build
// controls and sync bulk actions for rows actually displayed on the phone.
const RECENT_BATCH = 40;
let recentLimit = RECENT_BATCH;
function mobileRecentRows(rows) {
  if (ConsoleKanban.active() || !chronologicalView() || !matchMedia("(max-width: 900px)").matches) {
    recentLimit = RECENT_BATCH;
    return rows;
  }
  let count = 0, end = 0;
  for (const [index, row] of rows.entries()) {
    if (!row.item) continue;
    if (++count <= recentLimit) end = index + 1;
  }
  if (count <= recentLimit) return rows;
  const more = h("button", {
    class: "btn recent-more", type: "button",
    text: LANG === "ja" ? `さらに表示（残り${count - recentLimit}件）` : `Show more (${count - recentLimit} remaining)`,
    onclick: () => { recentLimit += RECENT_BATCH; renderList(); },
  });
  return [...rows.slice(0, end), { node: h("li", {}, more) }];
}

function renderList() {
  syncHideDone();
  const rows = mobileRecentRows(visibleRows());
  window.ConsoleBulk?.sync(rows);
  document.querySelector(".list-pane").classList.toggle("secretary-view", state.view === window.ConsoleSecretary.VIEW);
  document.querySelector(".list-pane").classList.toggle("board-view", window.ConsoleBoards.active() || window.ConsoleSchedules.active());
  window.ConsoleBoards.paint();
  window.ConsoleSchedules.paint();
  const list = $("list");
  // A checkbox, disclosure or title can cause its own row to be rebuilt. Keep keyboard
  // focus on that occurrence of the thread, even when the order changes.
  const active = document.activeElement;
  const focusedRow = active.closest("#list .row");
  const control = focusedRow && [".bulk-check", "button.tw", "button.title"].find(s => active.matches(s));
  const left = list.querySelector(".kanban-track")?.scrollLeft || 0;
  const top = list.scrollTop;
  const edge = list.getBoundingClientRect().top;
  // Anchor what the reader sees, not the selection (which may be far off-screen).
  // Keeping only scrollTop would still jump when polling inserts/reorders rows above it.
  const anchor = top > 0 && [...list.querySelectorAll(".row")]
    .find((row) => row.getBoundingClientRect().bottom > edge);
  const offset = anchor ? anchor.getBoundingClientRect().top - edge : 0;
  const nodes = [];
  const occurrences = new Map();
  let group = null;
  for (const row of rows) {
    if (row.group !== undefined) { group = null; nodes.push(h("li", { class: row.cls || "group", text: row.group })); continue; }
    if (row.node) { group = null; nodes.push(row.node.matches("li") ? row.node : h("li", {}, row.node)); continue; }
    const occurrence = occurrences.get(row.item.id) || 0;
    const node = rowNode({...row, rowKey: `${row.item.id}:${occurrence}`});
    if (row.treeCls) node.classList.add(...row.treeCls.split(" "));
    node.dataset.occurrence = String(occurrence);
    occurrences.set(row.item.id, occurrence + 1);
    if (row.column) { row.column.append(node); continue; }
    if (row.family) {
      if (group?.id !== row.family.root.id) {
        const shown = rows.filter(r => r.family?.root.id === row.family.root.id && r.depth > 0).length;
        const card = window.ConsoleFamily.listGroup(row.family, shown, row.folded);
        nodes.push(card);
        group = {id:row.family.root.id, list:card.querySelector('.thread-group-rows')};
      }
      group.list.append(node);
    } else { group = null; nodes.push(node); }
  }
  window.ConsoleSecretary.replaceContent(list, ...nodes);
  if (control) {
    const match = [...list.querySelectorAll(".row")].find(row =>
      row.dataset.itemId === focusedRow.dataset.itemId && row.dataset.occurrence === focusedRow.dataset.occurrence);
    match?.querySelector(control)?.focus({ preventScroll: true });
  }
  if (left) list.querySelector(".kanban-track")?.scrollTo(left, 0);
  window.ConsoleBulk?.toolbar();
  const empty = $("empty");
  empty.hidden = rows.some((r) => r.item) || Boolean(list.querySelector(".ws-focus, .ws-focus-plan")) ||
    state.view === window.ConsoleSecretary.VIEW ||
    window.ConsoleSchedules.active() || window.ConsoleBoards.active();
  empty.textContent = T.empty;
  const restored = anchor && [...list.querySelectorAll('.row')].find((row) => row.dataset.itemId === anchor.dataset.itemId && row.dataset.occurrence === anchor.dataset.occurrence);
  list.scrollTop = restored
    ? list.scrollTop + restored.getBoundingClientRect().top - edge - offset
    : top;
}

// Only intentional navigation may bring an off-screen selection into view.
function revealSelection() {
  const sel = $("list").querySelector(".row.sel");
  if (sel) sel.scrollIntoView({ block: "nearest" });
}

function rowNode({ item, depth, children, rowKey, family, pinId, pinPrevious, pinNext, pinFirst, pinLast }) {
  const meta = [];
  const wsTag = window.ConsoleWsBind.badge(item);
  if (wsTag) meta.push(wsTag);
  const anonTag = window.ConsoleAnonymize.badge(item);
  if (anonTag) meta.push(anonTag);
  const familyTag = family && depth > 1 ? h('span', {class:'tag', text:`↳ ${state.byId.get(item.parent_id)?.title || item.parent_id}`}) : null;
  if (familyTag) meta.push(familyTag);
  // In Recent, name the list the item lives in now, unless its status already says so.
  if (state.view === "recent" && item.bucket !== "ai" && T[item.bucket] && T[item.bucket] !== T.st[item.status]) {
    meta.push(h("span", { class: "tag where", text: T[item.bucket] }));
  }
  if ((state.view !== "tree" || ConsoleKanban.active()) && item.project) meta.push(h("span", { class: "tag", text: item.project }));
  for (const tag of window.ConsoleViews.rowTags(item)) {
    meta.push(window.ConsoleVideo.chip(item, tag) || h("span", { class: "tag label", title: `tag:${tag}`, text: `#${tag}` }));
  }
  // Threads the relay started on its own wear a chip and a tinted row (#started_by).
  if (item.started_by === "auto") meta.unshift(h("span", { class: "tag started-auto", title: T.started_auto_hint, text: T.started_auto }));
  const place = window.ConsoleFocus.placeTag(item);
  if (place) meta.push(place);
  const effort = item.focus !== null && item.focus !== undefined ? window.ConsoleFocus.effortTag(item) : null;
  if (effort) meta.push(effort);
  if (state.view === "focus" && item.series > 1) {
    meta.push(h("span", { class: "tag", title: T.series_hint(item.series), text: T.series(item.series) }));
  }
  meta.push(h("span", { class: item.running ? "live" : "", text: T.st[item.status] || item.status }));
  const resumes = window.ConsoleResume.note(item);
  if (resumes) meta.push(h("span", { text: resumes }));
  if (item.queued) meta.push(h("span", { text: T.queued }));
  if (item.paused_at && !item.running) meta.push(h("span", { class: "tag paused", text: `⏸ ${T.paused}` }));
  if (item.last_activity_at) meta.push(h("span", { text: rel(item.last_activity_at) }));
  if (item.working_dir) meta.push(h("span", { text: item.working_dir.split("/").slice(-1)[0] }));
  const ctx = contextTag(item, false);
  if (ctx) meta.push(ctx);
  // A value the model filled in is marked, so a guess never passes for a decision.
  const controls = window.ConsoleSlots.controls(item, true);
  const side = [controls.length ? h("span", { class: "row-slot" }, ...controls) : null,
    h("span", { class: `pri p${item.priority}` + (item.priority_by === "ai" ? " ai" : ""),
    title: item.priority_by === "ai" ? T.ai_set : null, text: `P${item.priority}` })];
  side.push(dueLabel(item));
  // A Kanban card has room for the two everyday moves; a running turn is stopped first, not finished.
  // Done takes the children along, so a running child holds it back too. A standing feed is not work.
  if (ConsoleKanban.active() && !item.running && !["done", "standing"].includes(item.bucket)) {
    const family = window.ConsoleFinish.targets([item.id]);
    const act = (cls, text, title, run) => h("button", { class: `btn card-${cls}`, type: "button", title, text,
      onkeydown: (event) => { if (["Enter", " "].includes(event.key)) event.stopPropagation(); },
      onclick: (event) => { event.stopPropagation(); run(); } });
    side.push(h("span", { class: "card-actions" },
      family.some((id) => state.byId.get(id)?.running) ? null
        : act("finish", `✅ ${window.ConsoleFinish.label(family.length)}`, T.finish_hint, () => window.ConsoleFinish.finish(item.id)),
      act("snooze", `💤 ${T.tomorrow}`, `${T.snooze}: ${T.tomorrow} 9:00`,
        () => patch(item.id, { snoozed_until: snoozeTarget("tomorrow").toISOString() }))));
  }
  if (pinId) side.push(h("span", { class: "pin-order" },
    ...[["first", pinFirst, "before", T.pin_first, "⇈"], ["up", pinPrevious, "before", T.pin_up, "↑"],
      ["down", pinNext, "after", T.pin_down, "↓"], ["last", pinLast, "after", T.pin_last, "⇊"]]
      .map(([direction, target, placement, label, symbol]) => h("button", {
        class: `btn pin-${direction}`, type: "button", title: label, "aria-label": label,
        disabled: !target, "data-pin-id": pinId,
        onkeydown: (event) => { if (["Enter", " "].includes(event.key)) event.stopPropagation(); },
        onclick: (event) => { event.stopPropagation(); movePin(pinId, target, placement, event.currentTarget); },
      }, symbol))));
  const twisty = children
    ? h("button", { class: "tw", type: "button", "aria-expanded": String(!state.collapsed.has(item.id)),
        "aria-label": item.title || item.thread_name || item.id, onclick: (e) => { e.stopPropagation(); toggleCollapse(item.id); },
        text: state.collapsed.has(item.id) ? "▸" : "▾" })
    : (depth ? h("span", { class: "tw", text: "" }) : null);
  return h("li", {
    class: "row" + (family ? (depth ? " family-child" : " family-root") : "") + (window.ConsoleBulk?.has(item.id) ? " bulk-selected" : "") + (state.selected === item.id ? " sel" : "") + (item.bucket === "done" ? " done" : "") +
      (isUnread(item) ? " fresh" : "") + (isPinned(item) ? " pinned" : "") +
      (item.started_by ? ` by-${item.started_by}` : ""),
    "data-item-id": item.id, "aria-current": state.selected === item.id ? "true" : null,
    onclick: (event) => {
      if (window.ConsoleBulk?.click(event, item.id, rowKey)) return;
      // Open the row that was clicked; a child's detail links back to its parent.
      openItem(item.id);
      if (event.detail === 0) $("msgs")?.focus({ preventScroll: true });
    },
  },
    h("span", {class:"row-select"}, window.ConsoleBulk?.checkbox(item,rowKey),
      h("span", { class: "st", role: "img", "aria-label": T.st[item.status] || item.status, title: T.st[item.status], iconText: STATUS_ICON[item.status] || "·" })),
    h("div", { class: "main", style: depth ? { paddingLeft: `${family ? Math.min(depth - 1, 2) * 10 + 12 : depth * 18}px` } : null },
      h("div", { class: "row-heading" }, twisty,
        h("button", { class: "title", type: "button" },
          family ? window.ConsoleFamily.roleTag(depth) : null,
          state.selected === item.id ? h("span", {class:"selection-label",text: document.documentElement.lang === "ja" ? "▶ 選択中" : "▶ Selected"}) : null,
          item.title || item.thread_name || item.id)),
      h("div", { class: "meta" }, ...meta),
      state.view === "focus" ? window.ConsoleFocus.note(item) : null,
      ...window.ConsoleBoards.chips(item),
      window.ConsoleVideo.note(item)),
    h("div", { class: "side" }, ...side),
  );
}

// The detail pane keeps one skeleton per item: header, a collapsible drawer for the
// triage fields, the conversation, the live panel slot and the reply box. A board
// refresh rewrites only the header and drawer, so the conversation never loses its
// scroll position and the reply box never loses what is being typed.
function renderDetail() {
  const pane = $("detail");
  const item = state.open && state.byId.get(state.open);
  $("app").classList.toggle("no-detail", !item);
  pane.hidden = !item;
  if (!item) { pane.replaceChildren(); delete pane.dataset.item; placeToasts(); return; }
  const key = `${item.id}|${item.thread_id ? 1 : 0}|${LANG}`;
  if (pane.dataset.item !== key || !$("msgs")) buildDetail(pane, item, key);

  // Leave the header alone while one of its fields is being edited.
  const active = document.activeElement;
  const editing = active && active.matches("input:not([type=checkbox]), select") &&
    ($("d-head").contains(active) || $("d-drawer").contains(active) || active.matches("#mobile-tools .pb-place"));
  if (!editing) {
    // Finish sits outside the wrapping row so it keeps the top-right corner
    // however many optional controls a thread has. An unchanged Finish stays the same
    // node: swapping it between mousedown and mouseup would swallow the click.
    const head = $("d-head"), finish = window.ConsoleFinish.button(item);
    const row = h("div", { class: "d-head-row" }, ...headParts(item).filter(Boolean));
    const oldRow = head.querySelector(":scope > .d-head-row");
    if (oldRow) oldRow.replaceWith(row); else head.prepend(row);
    const oldFinish = head.querySelector(":scope > .d-finish");
    if (oldFinish !== finish) { if (oldFinish) oldFinish.replaceWith(finish); else head.append(finish); }
    $("d-drawer").replaceChildren(...drawerParts(item).filter(Boolean));
  }
  $("d-drawer").hidden = !state.drawerOpen;
  window.ConsoleMobile.layout(item, !editing);
  window.ConsoleFamily.render(item);
  window.ConsoleWsPane.render(item);
  window.ConsoleSituation.render(item);
  window.ConsoleThreadNotes.render(item);
  window.ConsoleZen.bar(pane);
  placeToasts();
  const msgs = $("msgs");
  if (item.thread_id) fillMessages(msgs);
  else msgs.replaceChildren(item.note
    ? h("div", { class: "msg" }, h("div", { class: "body md" }, MD.render(item.note)))
    : h("div", { class: "empty", text: T.no_messages }));
}

function buildDetail(pane, item, key) {
  pane.dataset.item = key;
  const msgs = h("div", { class: "msgs", id: "msgs", tabindex: "0", onscroll: updateJump });
  const jump = h("button", { class: "jump", id: "jump", type: "button", hidden: true,
    onclick: () => { msgs.scrollTop = msgs.scrollHeight; updateJump(); } });
  const main = [
    h("section", { class: "family", id: "d-family", hidden: true, "aria-label": LANG === "ja" ? "親子スレッド" : "Thread family" }),
    h("section", { class: "ws-pane", id: "d-ws", hidden: true, "aria-label": "Ebi Workspace" }),
    h("section", { class: "tnotes", id: "d-notes", hidden: true }),
    h("div", { class: "msgs-wrap" }, msgs, jump),
    h("div", { class: "live-slot", id: "live-slot" }),
  ];
  const threadAI = item.thread_id && window.ConsoleBackend.forItem(item.id);
  if (item.thread_id) {
    // Drafts survive the refresh and switching between items.
    const box = h("textarea", { id: "reply", placeholder: T.reply_ph, rows: 3,
      oninput: (e) => { state.drafts[item.id] = e.target.value; grow(e.target); },
      onkeydown: (e) => { if (isSendKey(e)) { e.preventDefault(); sendReply(item.id, box); } } });
    const tray = h("div", { class: "paste-tray", hidden: true });
    const meta = h("div", { class: "reply-meta", hidden: true });
    const form = h("form", { class: "reply", onsubmit: (e) => { e.preventDefault(); sendReply(item.id, box); } },
      h("div", { class: "reply-main" }, meta, tray, box),
      h("div", { class: "reply-side" }, window.ConsolePaste.button(item.id), window.ConsoleNight.button(box),
        window.ConsoleHtmlBrief.button(box, item.workspace_path),
        h("button", { class: "btn primary reply-send", type: "submit", text: T.send })));
    main.push(form);
    box.value = state.drafts[item.id] || "";
    window.ConsolePaste.attach(box, item.id, tray);
    window.ConsoleSlash.attach(box, item.id, meta, threadAI);
    window.ConsoleBoxSize.attach(form, box, grow);
    requestAnimationFrame(() => grow(box));
  }
  // The panel beside a thread family sits in .d-side; see situation.js.
  const body = h("div", { class: "d-body", id: "d-body" },
    h("div", { class: "d-tabs", id: "d-tabs", hidden: true }),
    h("div", { class: "d-main", id: "d-main" }, ...main),
    h("aside", { class: "d-side", id: "d-side", hidden: true, "aria-label": LANG === "ja" ? "現在地" : "Where things stand" },
      h("button", { class: "d-side-rail", id: "d-side-rail", type: "button", hidden: true }),
      h("button", { class: "d-side-rail d-side-files", id: "d-side-files", type: "button", hidden: true }),
      h("div", { class: "d-side-core", id: "d-side-core" }),
      h("div", { class: "d-side-reply", id: "d-side-reply" })));
  const nodes = [
    h("div", { class: "d-head", id: "d-head" }),
    h("div", { class: "d-drawer", id: "d-drawer", hidden: true }),
    window.ConsoleBackend.controls(item, threadAI),
    body,
  ];
  pane.replaceChildren(...nodes.filter(Boolean));
  window.ConsoleSituation.attach(body);
  window.ConsoleReadHold.attach(msgs);
}

function headParts(item) {
  const title = h("input", { class: "d-title-input", value: item.title || item.thread_name || "", "aria-label": "title",
    onchange: (e) => patch(item.id, { title: e.target.value || null }) });
  const parts = [
    window.ConsoleSolo.active() ? null : h("button", { class: "icon-btn d-close", "aria-label": "close", onclick: closeItem }),
    h("span", { class: "d-status", role: "img", "aria-label": T.st[item.status] || item.status, title: T.st[item.status], iconText: STATUS_ICON[item.status] || "·" }),
    title,
    h("button", { class: "icon-btn only-narrow detail-nav-toggle", "aria-label": "Menu", onclick: toggleMenu, text: "☰" }),
    window.ConsoleLinks.button(item),
    window.ConsoleZen.button(item),
    window.ConsoleSolo.button(item),
  ];
  if (!item.thread_id) parts.push(h("button", { class: "btn primary", onclick: () => startItem(item.id), text: T.start }));
  const ctx = contextTag(item, true);
  if (ctx) parts.push(ctx);
  const pinned = Boolean(item.pinned_at);
  parts.push(h("button", { class: "btn d-pin" + (pinned ? " on" : ""), type: "button", title: T.pin_hint,
    "aria-pressed": pinned ? "true" : "false", onclick: () => togglePin(item.id),
    text: pinned ? `📌 ${T.unpin}` : `📌 ${T.pin}` }));
  parts.push(window.ConsolePlaces.picker(item));
  parts.push(...window.ConsoleBoards.chips(item));
  const ready = window.ConsoleFocus.readyToggle(item);
  if (ready) parts.push(ready);
  parts.push(window.ConsoleWsBind.control(item));
  parts.push(window.ConsoleAnonymize.control(item));
  // Tool calls and status lines: one click away, never folded into the drawer.
  if (item.thread_id) parts.push(activityToggle());
  parts.push(h("button", { class: "btn d-more" + (state.drawerOpen ? " on" : ""), type: "button",
    "aria-expanded": state.drawerOpen ? "true" : "false", onclick: toggleDrawer,
    text: `${state.drawerOpen ? "▴" : "▾"} ${T.details}` }));
  parts.push(...window.ConsoleSlots.controls(item, false));
  return parts;
}

async function shareBoard(item) {
  const ja = LANG === "ja";
  const question = ja
    ? "一覧全体のタイトル、ID、日時、状態、優先度、親子関係とピン情報を、このスレッドのAIに1回だけ共有しますか？ 取得期限は5分です。取得後は取り消せません。"
    : "Share all list titles, IDs, dates, statuses, priorities, parent links and pin positions with this thread’s AI once? It has five minutes to fetch them. Retrieval cannot be undone.";
  if (!confirm(question + "\n" + item.title)) return;
  try {
    await api("/board/share/" + encodeURIComponent(item.thread_id) + (state.boardAllDone ? "?done=all" : ""), {method:"POST"});
    toast(ja ? "5分以内にこのスレッドで一覧の検証を依頼してください" : "Ask this thread to test the list within five minutes.");
  } catch (e) { toast(e.message); }
}

function drawerParts(item) {
  const pri = h("select", { onchange: (e) => patch(item.id, { priority: Number(e.target.value) }) },
    [0, 1, 2, 3].map((p) => h("option", { value: p, selected: item.priority === p, text: `P${p}` })));
  const due = h("input", { type: "datetime-local", value: toLocalInput(item.due_at),
    onchange: (e) => patch(item.id, { due_at: e.target.value ? new Date(e.target.value).toISOString() : null }) });
  const project = h("input", { type: "text", value: item.project || "", placeholder: T.project, size: 14,
    onchange: (e) => patch(item.id, { project: e.target.value || null }) });
  // Comma-separated; a saved view selects them with tag:<name>.
  const tags = h("input", { type: "text", value: (item.tags || []).join(", "), placeholder: T.tags_ph, size: 16,
    onchange: (e) => patch(item.id, { tags: e.target.value.split(",").map((t) => t.trim()).filter(Boolean) }) });
  const parents = state.items.filter((i) => i.id !== item.id && i.bucket !== "done");
  const parent = h("select", { onchange: (e) => patch(item.id, { parent_id: e.target.value || null }) },
    h("option", { value: "", text: T.none }),
    parents.map((p) => h("option", { value: p.id, selected: item.parent_id === p.id, text: (p.title || p.id).slice(0, 60) })));
  const snooze = ["hour", "tomorrow", "week"].map((k) =>
    h("button", { class: "btn", onclick: () => patch(item.id, { snoozed_until: snoozeTarget(k).toISOString() }), text: T[k] }));
  if (item.snoozed_until) snooze.push(h("button", { class: "btn", onclick: () => patch(item.id, { snoozed_until: null }), text: T.clear }));

  const actions = [];
  if (item.thread_id) actions.push(h("button", { class: "btn share-board", type: "button",
    text: LANG === "ja" ? "一覧をAIに1回共有" : "Share list with AI once", onclick: () => shareBoard(item) }));
  actions.push(window.ConsoleSchedules.threadButton(item));
  if (item.url) actions.push(h("a", { class: "btn", href: item.url, target: "_blank", rel: "noopener", text: T.open_chat }));
  return [
    h("div", { class: "controls" },
      h("label", {}, T.priority, pri), h("label", {}, T.due, due),
      h("label", {}, T.project, project), h("label", {}, T.tags, tags), h("label", {}, T.parent, parent)),
    window.ConsoleFocus.drawerLine(item),
    window.ConsoleVideo.drawerLine(item),
    h("div", { class: "controls" }, h("span", { class: "dim", text: T.snooze }), ...snooze),
    h("div", { class: "controls" }, ...actions),
  ];
}

function toggleDrawer() {
  state.drawerOpen = !state.drawerOpen;
  localStorage.setItem("drawerOpen", state.drawerOpen ? "1" : "0");
  const box = $("msgs");
  const pinned = box && nearBottom(box);
  renderDetail();
  if (pinned) box.scrollTop = box.scrollHeight;
}

// "Jump to latest" appears when the reader has scrolled up; it says so when new
// messages arrived below.
function nearBottom(box) { return box.scrollHeight - box.scrollTop - box.clientHeight < 80; }
function updateJump() {
  const box = $("msgs");
  const jump = $("jump");
  if (!box || !jump) return;
  if (nearBottom(box)) state.unseen = 0;
  jump.hidden = nearBottom(box);
  jump.textContent = state.unseen ? T.jump_new(state.unseen) : T.jump;
  jump.classList.toggle("hot", state.unseen > 0);
}

function activityCount() {
  return state.messagesFor === state.open ? state.messages.filter((m) => m.kind === "activity").length : 0;
}
function activityToggle() {
  const n = activityCount();
  return h("button", { class: "btn d-activity" + (state.showActivity ? " on" : ""), id: "d-activity", type: "button",
    "aria-pressed": state.showActivity ? "true" : "false", hidden: !n && !state.showActivity,
    title: T.activity_hint, onclick: () => setShowActivity(!state.showActivity), text: T.activity(n) });
}
// The count is known once the messages arrive, after the header was drawn.
function syncActivityToggle() {
  const old = $("d-activity");
  if (old) old.replaceWith(activityToggle());
}
function setShowActivity(on) {
  state.showActivity = on;
  localStorage.setItem("showActivity", on ? "1" : "0");
  const box = $("msgs");
  if (box) fillMessages(box, { force: true, toBottom: true });
  renderDetail();
}
// Textareas grow with what is typed, up to the CSS max-height. A reply box the user has
// dragged keeps exactly that height, however long the text (boxsize.js).
function grow(box) {
  const fixed = window.ConsoleBoxSize.fixed(box);
  if (fixed) { box.style.height = `${fixed}px`; return; }
  box.style.height = "auto";
  box.style.height = `${box.scrollHeight + 2}px`;
}

// What a message says on this page: a refusal the relay posted is worded in the page's language.
const wording = (m) => (m.is_bot && window.ConsoleAnonymize?.posted(m.content)) || m.content;

function messageNode(m) {
  const kind = m.kind || (m.is_bot ? "agent" : "human");
  const body = h("div", { class: "body md" });
  const sent = window.ConsoleWsPane.splitMessage(m.content);
  const md = (text) => window.ConsoleNotes.linkify(MD.render(text));
  if (sent) body.append(md(sent.text), window.ConsoleWsPane.sentNote(sent));
  else if (m.content) body.append(md(wording(m) + (m.truncated ? " …" : "")));
  for (const e of m.embeds || []) {
    const card = h("div", { class: "embed" });
    if (e.color != null) card.style.borderLeftColor = `#${e.color.toString(16).padStart(6, "0")}`;
    if (e.title) card.append(h("div", { class: "embed-title", text: e.title }));
    if (e.description) card.append(h("div", { class: "md" }, MD.render(e.description)));
    body.append(card);
  }
  for (const a of m.attachments || []) {
    const remote = /^https:\/\//.test(a.url);
    const diagram = window.ConsoleDrawio?.attachment(a.url, a.filename, state.open);
    if (diagram) body.append(diagram);
    if (remote && isImage(a)) body.append(chatImage(a));
    const P = window.ConsolePreview;
    const look = remote && P && P.kind(a.filename)
      ? h("button", { class: "btn file-look", type: "button", text: `👁 ${P.label}`,
          onclick: () => P.open(a.filename, () => P.fetchBlob(a.url),
            () => window.open(a.url, "_blank", "noopener,noreferrer"), { url: a.url, attachments: m.attachments || [] }) })
      : null;
    body.append(h("div", { class: "file" }, remote
      ? h("a", { href: a.url, target: "_blank", rel: "noopener noreferrer", text: `📎 ${a.filename}` })
      : h("span", { text: `📎 ${a.filename}` }), look, look ? P.copyButton(() => P.fetchBlob(a.url)) : null));
  }
  if ((m.actions || []).length) body.append(actionRow(m));
  return h("div", { class: `msg ${kind}` },
    h("div", { class: "who" }, h("span", { text: m.model ? `${m.author} · ${m.model}` : m.author }),
      h("span", { text: m.created_at ? shortDate(m.created_at) : "" })),
    body);
}

// Buttons a Discord message is waiting on (restart approval, choices, questions).
function actionRow(m) {
  const id = state.open;
  const row = h("div", { class: "msg-actions" });
  for (const a of m.actions) {
    row.append(h("button", { class: `btn act-${a.style}`, type: "button", text: a.label, onclick: async () => {
      for (const b of row.querySelectorAll("button")) b.disabled = true;
      try {
        await api(`/items/${encodeURIComponent(id)}/messages/${m.id}/actions/${encodeURIComponent(a.id)}`, { method: "POST" });
        toast(T.pressed(a.label));
      } catch (err) { toast(err.message); }
      await loadMessages(id);
    } }));
  }
  return row;
}

// Images attached in a chat thread load straight from Discord's CDN (allowed by the CSP for img only).
function isImage(a) {
  if (a.content_type) return a.content_type.startsWith("image/");
  return /\.(png|jpe?g|gif|webp|bmp|avif)$/i.test(a.filename || "");
}
function chatImage(a) {
  const open = () => window.ConsoleLightbox && window.ConsoleLightbox(a.filename, a.url,
    () => window.open(a.url, "_blank", "noopener,noreferrer"));
  const img = h("img", { src: a.url, alt: a.filename, loading: "lazy" });
  const btn = h("button", { class: "file-thumb", type: "button", title: a.filename, onclick: open }, img);
  // The image's height arrives after the messages rendered; a reader at the end stays there.
  img.addEventListener("load", () => {
    const box = $("msgs");
    if (box && box.scrollHeight - box.scrollTop - box.clientHeight - img.offsetHeight < 80) box.scrollTop = box.scrollHeight;
  }, { once: true });
  img.addEventListener("error", () => btn.remove(), { once: true });
  return btn;
}

// Unchanged messages keep their nodes, so a poll leaves a thumbnail, a file row or a text
// selection inside them alone and nothing above the reader changes height. Rebuilding every
// node dropped the thumbnails until they loaded again: the text jumped and came back.
function messageKey(m, background) {
  return JSON.stringify([m.kind, m.is_bot, m.author, m.model, m.created_at, wording(m), m.truncated,
    m.embeds, m.attachments, m.actions, background]);
}
function syncMessages(container, shown, background) {
  const old = new Map();
  for (const node of container.children) if (node.dataset.mid) old.set(node.dataset.mid, node);
  const nodes = shown.map((m, i) => {
    const mid = m.id != null ? String(m.id) : `#${i}`;
    const key = messageKey(m, background.has(m.id));
    const kept = old.get(mid);
    if (kept && kept.dataset.key === key) return kept;
    const node = background.has(m.id) ? window.ConsoleSituation.markBackground(messageNode(m)) : messageNode(m);
    node.dataset.mid = mid;
    node.dataset.key = key;
    return node;
  });
  const wanted = new Set(nodes);
  wanted.add(container.querySelector("#chat-cards"));
  for (const node of [...container.children]) if (!wanted.has(node)) node.remove();
  nodes.forEach((node, i) => {
    if (container.children[i] !== node) container.insertBefore(node, container.children[i] || null);
  });
}

// What the reader is looking at: the first message still showing at the top, and where.
// Putting that message back where it was keeps the text still when something above it
// changes height; a bare scrollTop does not. (Phones turn the browser's own anchoring off.)
function readingAnchor(box) {
  const edge = box.getBoundingClientRect().top;
  for (const node of box.children) {
    const rect = node.getBoundingClientRect();
    if (rect.bottom > edge) return { node, mid: node.dataset.mid, offset: rect.top - edge };
  }
  return null;
}
function restoreAnchor(box, anchor, top) {
  box.scrollTop = top;
  if (!anchor) return;
  const node = anchor.node.parentElement === box ? anchor.node
    : anchor.mid && box.querySelector(`:scope > [data-mid="${CSS.escape(anchor.mid)}"]`);
  if (node) box.scrollTop += node.getBoundingClientRect().top - box.getBoundingClientRect().top - anchor.offset;
}
// Runs a change to the conversation's content: a reader at the end stays at the end,
// anyone else keeps reading the same line.
function holdReading(change) {
  const box = $("msgs");
  if (!box) return change();
  const pinned = nearBottom(box);
  const anchor = pinned ? null : readingAnchor(box);
  const top = box.scrollTop;
  const result = change();
  if (pinned) box.scrollTop = box.scrollHeight;
  else restoreAnchor(box, anchor, top);
  return result;
}

// Keep the card editor connected even while history is loading or empty.
function messagePlaceholder(container, text) {
  const cards = container.querySelector("#chat-cards");
  for (const node of [...container.children]) if (node !== cards) node.remove();
  container.insertBefore(h("div", { class: "empty", text }), cards);
}

function fillMessages(container, { force = false, toBottom = false } = {}) {
  if (state.messagesFor !== state.open) {
    if (!container.dataset.sig) messagePlaceholder(container, T.loading);
    return;
  }
  const shown = state.showActivity ? state.messages : state.messages.filter((m) => m.kind !== "activity");
  // Re-render only when something changed, so a poll does not drop a text selection.
  const sig = `${state.open}|${state.showActivity}|${state.messages.length}|${state.messages.map((m) => m.id).slice(-1)[0]}|` +
    state.messages.map((m) => (m.content || "").length).reduce((a, b) => a + b, 0) + "|" +
    state.messages.map((m) => (m.actions || []).length).join("");
  if (!force && container.dataset.sig === sig && container.childElementCount) return;
  const first = !container.dataset.sig || !container.dataset.sig.startsWith(`${state.open}|`);
  const follow = toBottom || first || nearBottom(container);
  const before = container.dataset.count ? Number(container.dataset.count) : shown.length;
  const anchor = follow ? null : readingAnchor(container);
  const top = container.scrollTop;
  container.dataset.sig = sig;
  container.dataset.count = String(shown.length);
  const background = window.ConsoleSituation.backgroundIds(state.messages);
  if (shown.length) syncMessages(container, shown, background);
  else messagePlaceholder(container, T.no_messages);
  // File rows for new answers right away: added on the next live tick they would land above the reader.
  window.ConsoleLive?.linkFiles();
  if (follow) container.scrollTop = container.scrollHeight;
  else {
    restoreAnchor(container, anchor, top);
    if (shown.length > before) state.unseen = (state.unseen || 0) + shown.length - before;
  }
  updateJump();
}

// ---------------------------------------------------------------- actions
// The address of what is on screen; notes.js and review.js go back to it when they close.
const viewHash = () => window.ConsoleConfirm.isOpen() ? "#confirm"
  : window.ConsoleBoards.active() ? window.ConsoleBoards.hash(state.view, state.open)
  : "#" + state.view + (state.open ? "/" + state.open : "");
let syncedHash = location.hash, hashPending = false;
function syncHash() {
  // A popped-out window keeps its own route (solo.js).
  if (window.ConsoleSolo.active()) return window.ConsoleSolo.syncHash();
  // The note viewer owns #note/… while it is open (notes.js).
  if (location.hash.startsWith("#note/")) return;
  // So does the review screen #review/… (review.js).
  if (location.hash.startsWith("#review/")) return;
  if (hashPending) return;
  const target = viewHash();
  if (location.hash !== target && location.hash !== syncedHash) {
    // Someone just went to another address and its hashchange has not run yet: writing ours
    // now would undo that. Look again once it has.
    hashPending = true;
    setTimeout(() => { hashPending = false; syncedHash = location.hash; syncHash(); }, 50);
    return;
  }
  if (location.hash !== target) history.replaceState(null, "", target);
  syncedHash = target;
}
function readHash() {
  if (location.hash.startsWith("#review/")) return; // review.js opens its own screen
  const page = window.ConsoleBoards.parse(location.hash);
  if (page) { window.ConsoleBoards.open(page); return; }
  const [view, item] = location.hash.slice(1).split("/");
  if (isViewKey(view)) state.view = view;
  if (item) { state.open = item; state.selected = item; }
}
function setView(view) {
  recentLimit = RECENT_BATCH;
  if (matchMedia("(max-width: 900px)").matches) {
    markSeen(state.open); state.open = null; state.drawerOpen = false;
  }
  state.view = view;
  localStorage.setItem("view", view);
  $("nav").classList.remove("open");
  const rows = visibleRows().filter((r) => r.item);
  state.selected = rows.length ? rows[0].item.id : null;
  render();
  revealSelection();
}
// Unread, the way a mailbox means it: something happened in the thread after the
// human last looked at it. "Last looked" is kept per item in this browser; items never
// opened count from a baseline set on first use (a day back, so recent work shows).
const seenAt = JSON.parse(localStorage.getItem("seenAt") || "{}");
const seenBaseline = localStorage.getItem("seenBaseline") || (() => {
  const b = new Date(Date.now() - 864e5).toISOString();
  localStorage.setItem("seenBaseline", b);
  return b;
})();
function isUnread(item) {
  // A running turn keeps moving its activity time; it becomes news when it stops.
  if (item.running || item.queued || !item.last_activity_at || item.id === state.open) return false;
  if (item.bucket === "done" || item.bucket === "snoozed") return false;
  return new Date(item.last_activity_at) > new Date(seenAt[item.id] || seenBaseline);
}
function markSeen(id) {
  if (!id) return;
  seenAt[id] = new Date().toISOString();
  localStorage.setItem("seenAt", JSON.stringify(seenAt));
}
function pruneSeen() {
  let changed = false;
  for (const id of Object.keys(seenAt)) if (!state.byId.has(id)) { delete seenAt[id]; changed = true; }
  if (changed) localStorage.setItem("seenAt", JSON.stringify(seenAt));
}
function toggleCollapse(id) {
  state.collapsed.has(id) ? state.collapsed.delete(id) : state.collapsed.add(id);
  localStorage.setItem("collapsed", JSON.stringify([...state.collapsed]));
  renderList();
}
// keepScroll: opened from something that stays at the top of the list (the Focus guide
// card), so the list must not jump down to the thread's row; the next suggestion is
// right where the human left it once this thread is handled.
async function openItem(id, { keepScroll = false } = {}) {
  // A popped-out window stays on its thread; another one opens in the main window.
  if (window.ConsoleSolo.redirect(id)) return;
  // Trial metric (secretary.js): a thread opened, counted once per opening.
  if (state.open !== id) window.ConsoleSecretary.logOpen(id);
  if (state.open !== id) state.directReply = null;
  if (state.open !== id) state.unseen = 0;
  state.open = id;
  state.selected = id;
  if (state.open && state.open !== id) markSeen(state.open);
  markSeen(id);
  state.messagesFor = null;
  render();
  if (!keepScroll) revealSelection();
  let item = state.byId.get(id);
  if (!item) {
    // Not on the board: just started, or an old finished item the poll leaves out. Fetch, look again.
    if (state.boardAllDone === false) state.fetchAllFor = id;
    await refresh();
    if (state.open !== id) return;
    item = state.byId.get(id);
  }
  if (!item || !item.thread_id) { state.messagesFor = id; state.messages = []; return; }
  await loadMessages(id);
}
async function loadMessages(id) {
  try {
    // The messages on screen are sent back as a signature: while nothing new was
    // written the server answers "unchanged" instead of the whole history.
    const since = state.messagesFor === id && state.messagesSig ? `&since=${encodeURIComponent(state.messagesSig)}` : "";
    const data = await api(`/items/${encodeURIComponent(id)}/messages?limit=${HISTORY}${since}`);
    if (state.open !== id) return;
    if (data.unchanged && state.messagesFor === id) { state.messagesSig = data.sig || null; return; }
    if (!Array.isArray(data.messages)) throw new Error("The messages response is missing its list");
    state.messages = data.messages;
    state.messagesSig = data.sig || null;
    state.messagesFor = id;
    const box = $("msgs");
    if (box) fillMessages(box);
    syncActivityToggle();
  } catch (err) { toast(err.message); }
}
function closeItem() {
  if (window.ConsoleSolo.active()) return; // a popped-out window has nothing to go back to
  // Working through a queue, leaving a thread means "next one" (zen.js).
  if (window.ConsoleZen.onClose(state.open)) return;
  const returnFocus = $("detail").contains(document.activeElement);
  markSeen(state.open); state.open = null; render();
  if (returnFocus) $("list").querySelector(".row.sel button.title")?.focus();
}
// The change shows at once; a refusal puts it back (localchange.js).
async function patch(id, changes, said = T.saved) {
  const shown = window.ConsoleLocal.show(id, changes);
  try {
    await api(`/items/${encodeURIComponent(id)}`, { method: "PATCH", body: changes });
  } catch (err) {
    // The header is not redrawn while its select has the focus; let go so it shows the old value.
    if (document.activeElement?.matches("select")) document.activeElement.blur();
    shown.undo();
    toast(err.message);
    return;
  }
  toast(said);
  await shown.saved(refresh);
}
// Every text box sends on Ctrl/Cmd+Enter; a plain Enter is always a newline.
const isSendKey = (e) => e.key === "Enter" && (e.ctrlKey || e.metaKey) && !e.isComposing;
// Items with a send in flight: repeated Ctrl+Enter or clicks must not post the text twice.
const sending = new Set();
// The reply POST waits for the chat thread to take the message, often seconds; the button
// shows that wait at once, before any request, so a press never looks ignored (#1715).
function setReplyBusy(box, busy) {
  box.disabled = busy;
  const button = box.form?.querySelector(".reply-send");
  if (!button) return;
  button.disabled = busy;
  button.setAttribute("aria-busy", String(busy));
  button.textContent = busy ? T.sending : T.send;
}
async function sendReply(id, box) {
  if (sending.has(id)) return;
  const text = box.value.trim();
  const files = window.ConsolePaste.ready(id);
  if (files === null) { toast(T.paste_wait); return; }
  if (!text && !files.length) return;
  sending.add(id);
  setReplyBusy(box, true);
  try {
    // "/backend codex", "/model opus", "/kb-save …": a command, not a reply.
    if (!files.length && await window.ConsoleSlash.run(id, text)) {
      box.value = "";
      delete state.drafts[id];
      grow(box);
      if (!/^\/(backend|model|effort)\b/.test(text)) { await refresh(); setTimeout(() => loadMessages(id), 1500); }
      return;
    }
    const body = await window.ConsolePaste.prepareText(text, files);
    const sent = await api(`/items/${encodeURIComponent(id)}/reply`, { method: "POST", body });
    box.value = "";
    delete state.drafts[id];
    window.ConsolePaste.clear(id);
    toast(sent && sent.delivery === "injected" ? T.sent_live : T.sent);
    window.ConsoleZen.sent(id);
    await refresh();
    setTimeout(() => loadMessages(id), 1500);
  } catch (err) { toast(err.message); }
  finally { sending.delete(id); setReplyBusy(box, false); box.focus(); }
}
async function startItem(id) {
  try {
    const data = await api(`/items/${encodeURIComponent(id)}/start`, { method: "POST", body: {} });
    toast(T.started);
    await refresh();
    openItem(data.item.id);
  } catch (err) { toast(err.message); }
}
// Goals and Focus share one live form, including its upload tray. Keep a goal
// visible on other lists while it is selected so placement is never implicit.
const goalDraftKey = "capture-goal-draft";
let goalChoices = null;
let ownsGoalDraft = false;
function saveGoalDraft() {
  if (!ownsGoalDraft) return;
  const text = $("capture-input").value, goal = $("capture-goal").value;
  try {
    if (text || goal) sessionStorage.setItem(goalDraftKey, JSON.stringify({text, goal}));
    else sessionStorage.removeItem(goalDraftKey);
  } catch {}
}
function clearGoalDraft() {
  $("capture-goal").value = "";
  saveGoalDraft();
  const action = goalChoices;
  ownsGoalDraft = false;
  goalChoices = null;
  if (document.querySelector(".goal-capture")) syncGoalCapture(action);
  else syncGoalCapture();
}
// A live draft wins. If it collides with a stored one, leave the latter
// untouched until the active request has been accepted.
function restoreGoalDraft(action, field, goal) {
  const input = $("capture-input");
  const key = id => JSON.stringify(["board-draft", "goals-preview", "", action.id, action.token, id]);
  try {
    const saved = JSON.parse(sessionStorage.getItem(goalDraftKey) || "null");
    ownsGoalDraft = !saved;
    if (capturePending || input.value || goal || $("capture-pin").checked || $("capture-social")?.checked ||
        window.ConsoleWorkspace?.path() || window.ConsolePaste.ready(CAPTURE)?.length !== 0) return goal;
    const text = saved?.text ?? sessionStorage.getItem(key("text"));
    const target = sessionStorage.getItem(key("target"));
    if (!text && !saved?.goal && !target) return goal;
    input.value = text || "";
    grow(input);
    goal = saved ? saved.goal : field?.goal_ids[field.options.indexOf(target)] || "";
    ownsGoalDraft = true;
    if (!saved) {
      sessionStorage.setItem(goalDraftKey, JSON.stringify({text: input.value, goal}));
      sessionStorage.removeItem(key("text"));
      sessionStorage.removeItem(key("target"));
    }
  } catch { /* Storage may be unavailable. The live form still works. */ }
  return goal;
}
// Collapse after click, never between pointerdown and click on the board.
document.addEventListener("focusin", e => {
  if (e.target.closest?.(".goal-capture #capture")) {
    e.target.closest(".goal-capture").classList.add("goal-writing");
  }
});
// Unfolding moves the box under the pointer, so the click lands on a common ancestor: judge by the press.
let pressedAt = null;
document.addEventListener("pointerdown", e => { pressedAt = e.target; }, true);
document.addEventListener("click", e => {
  const inside = "#capture,#workspace-capture,#anonymize-capture,.anon-pop";
  if (!e.target.closest?.(inside) && !pressedAt?.closest?.(inside)) {
    document.querySelector(".goal-writing")?.classList.remove("goal-writing");
  }
});
function syncGoalCapture(action) {
  const pane = document.querySelector(".list-pane");
  const select = $("capture-goal");
  const field = action?.form?.find(f => f.id === "target");
  // Older providers still need their own form to resolve display labels.
  const shared = Boolean(action && (!field || field.goal_ids));
  pane.classList.toggle("goal-capture", shared);
  if (!shared) pane.classList.remove("goal-writing");
  if (shared && goalChoices !== action) {
    goalChoices = action;
    let goal = select.value;
    const ids = field?.goal_ids || [];
    const label = field?.label || T.goals;
    const options = ids.map((value, i) => h("option", {value, text: field.options[i]}));
    if (!ownsGoalDraft) goal = restoreGoalDraft(action, field, goal);
    select.setAttribute("aria-label", label);
    select.replaceChildren(h("option", {value:"", text:label}), ...options);
    if (goal && !ids.includes(goal)) {
      select.append(h("option", {value:goal, text:document.documentElement.lang === "ja" ? "目標を選び直してください" : "Choose a goal again"}));
    }
    select.value = goal;
    select.setCustomValidity(goal && !ids.includes(goal) ? select.selectedOptions[0].text : "");
    saveGoalDraft();
  }
  select.hidden = !select.value && !(shared && field);
  return shared;
}

// Capture submission is locked before the first await, including attachment preparation.
let capturePending = false;
function setCapturePending(pending) {
  capturePending = pending;
  $("capture").setAttribute("aria-busy", String(pending));
  $("capture-input").readOnly = pending;
  $("capture-status").textContent = pending ? T.capturing : "";
  for (const control of $("capture").querySelectorAll("button, input, select")) control.disabled = pending;
}
async function capture(text) {
  if (capturePending) return false;
  setCapturePending(true);
  let accepted = false;
  try {
    const start = autostart();
    // First line is the title; anything after it is the note.
    const [first, ...rest] = text.split("\n");
    const body = { title: first.trim().slice(0, 200), auto_title: true, start };
    const goal = $("capture-goal")?.value;
    if (goal) body.tags = ["goal:" + goal];
    if ($("capture-pin").checked) body.pinned = true;
    const workspacePath = window.ConsoleWorkspace?.path();
    if (workspacePath) body.workspace_path = workspacePath;
    const anonymize = window.ConsoleAnonymize?.chosen() ?? null;
    if (anonymize !== null) body.anonymize = anonymize;
    const note = first.trim().length > 200 ? text : rest.join("\n").trim();
    if (note) body.note = note;
    const files = window.ConsolePaste.ready(CAPTURE);
    if (files === null) { toast(T.paste_wait); return false; }
    if (files.length) body.files = files;
    const social = $("capture-social")?.checked ? window.ConsoleSocial : null;
    if (social) {
      await social.ready();
      if (!social.targets().length) { social.edit(); return false; }
      if (!window.confirm(social.confirmText(files.length) + "\n\n" + text)) return false;
      const post = await social.request(text, files, window.ConsolePaste.prepareText);
      Object.assign(body, { title: post.title, note: post.note });
      if (post.files.length) body.files = post.files;
    } else {
      const prepared = await window.ConsolePaste.prepareText(text, files);
      if (prepared.text !== text) body.note = prepared.text;
      if (prepared.files.length) body.files = prepared.files;
    }
    const data = await api("/items", { method: "POST", body });
    accepted = true;
    // A Workspace picked for this capture applies to it only; the next one starts unresolved.
    window.ConsoleWorkspace?.consumed();
    window.ConsoleAnonymize?.consumed();
    window.ConsolePaste.clear(CAPTURE);
    // The pin is for this request only, like the Workspace pick.
    $("capture-pin").checked = false;
    if ($("capture-social")) $("capture-social").checked = false;
    const started = Boolean(data.item.thread_id);
    await refresh();
    // Stay on the view the user is on; the toast says where it went. Select it only when it
    // is in this list, so capturing never moves the first column or the selection elsewhere.
    if (visibleRows().some((r) => r.item?.id === data.item.id)) {
      state.selected = data.item.id;
      renderList();
      revealSelection();
    }
    toast(window.ConsoleAnonymize?.refused(data) || data.start_error || (started ? T.started : T.captured));
    return true;
  } catch (err) { toast(err.message); return accepted; }
  finally { setCapturePending(false); }
}
// The capture box's attachments are kept under this key, apart from each item's reply.
const CAPTURE = "__capture__";
// Captured work goes straight to an agent unless the user turned that off.
function autostart() { return localStorage.getItem("autostart") !== "0"; }
function syncCapture() {
  $("capture-start").checked = autostart();
  $("capture-input").placeholder = autostart() ? T.capture_ai : T.capture;
  $("capture-send").textContent = T.send;
  $("capture-social-label").textContent = T.social;
  $("social-edit").title = T.social_settings;
  $("social-edit").setAttribute("aria-label", T.social_settings);
  $("capture-pin-label").textContent = T.capture_pin;
  $("capture-pin-label").parentElement.title = T.capture_pin_hint;
}

function move(delta) {
  const rows = visibleRows().filter((r) => r.item && !r.repeated);
  if (!rows.length) return;
  let i = rows.findIndex((r) => r.item.id === state.selected);
  i = i < 0 ? 0 : Math.max(0, Math.min(rows.length - 1, i + delta));
  if (chronologicalView() && i >= recentLimit) recentLimit = i + RECENT_BATCH;
  const fromTitle = document.activeElement.matches("#list button.title");
  state.selected = rows[i].item.id;
  if (state.open) openItem(state.selected);
  else { renderList(); revealSelection(); }
  if (fromTitle) $("list").querySelector(".row.sel button.title")?.focus();
}
function showLogin() {
  window.ConsoleTiming?.skip();
  // Startup requests that got a 401 are not retried by refresh(), so the Workspace nav is
  // loaded again here; without it the button stays hidden until the page is reloaded.
  window.ConsoleAuth.showLogin(() => { window.ConsoleWorkspace.load(); window.ConsoleAnonymize.load(); return refresh(); });
}
function showHelp(show) {
  $("help").dataset.mode = "help";
  const help = $("help");
  help.hidden = !show;
  if (show) help.replaceChildren(h("div", { class: "card" }, h("table", {},
    T.help.map(([k, v]) => h("tr", {}, h("td", {}, h("kbd", { text: k })), h("td", { text: v }))))));
}

// ---------------------------------------------------------------- wiring
function setLanguage(language) {
  if (!["ja", "en"].includes(language) || language === LANG) return;
  const messageScroll = $("msgs")?.scrollTop || 0;
  $("nav").classList.remove("open");
  LANG = language;
  T = I18N[LANG];
  localStorage.setItem("lang", LANG);
  document.documentElement.lang = LANG;
  syncListUpdates();
  syncLangToggle();
  const url = new URL(location.href);
  url.searchParams.set("lang", LANG);
  history.replaceState(null, "", url);
  $("single-key-label").textContent = T.single_key;
  $("filter").placeholder = T.filter;
  $("capture-start-label").textContent = T.autostart;
  syncCapture();
  const attach = $("capture").querySelector(".attach");
  if (capturePending) $("capture-status").textContent = T.capturing;
  attach.title = T.attach_hint;
  attach.setAttribute("aria-label", T.attach_hint);
  render();
  if ($("msgs")) $("msgs").scrollTop = messageScroll;
  window.dispatchEvent(new Event("console-language-change"));
  refresh();
}
function singleKeyDisabled(event) {
  return event.key.length === 1 && !$("single-key").checked;
}
function toggleMenu(event) {
  const open = $("nav").classList.toggle("open");
  if (open && event.detail === 0) {
    // Pause stays first for the keyboard while Settings is open; folded, the first visible button takes its place.
    // Never the language toggle: a second Enter would switch the language.
    [$("list-updates"), ...$("nav").querySelectorAll("button:enabled:not([data-lang])")]
      .find(button => !button.disabled && button.getClientRects().length)?.focus();
  }
}
function syncLangToggle() {
  for (const b of $("lang-toggle").children) b.setAttribute("aria-pressed", String(b.dataset.lang === LANG));
}
function wire() {
  $("single-key").checked = localStorage.getItem("singleKey") !== "off";
  $("single-key").onchange = (event) => {
    state.pendingG = false;
    localStorage.setItem("singleKey", event.target.checked ? "on" : "off");
  };
  window.ConsoleQuickAsk.wire();
  $("social-settings").onclick = $("social-edit").onclick = window.ConsoleSocial.edit;
  $("capture-social").onchange = async e => {
    if (!e.target.checked) return;
    await window.ConsoleSocial.load();
    if (e.target.checked && !window.ConsoleSocial.targets().length) window.ConsoleSocial.edit();
  };
  syncListUpdates();
  $("list-updates").onclick = () => {
    listPaused = !listPaused;
    listPending = false;
    syncListUpdates();
    if (!listPaused) { state.boardSig = ""; refresh(); }
  };
  window.ConsoleSocial.migrate();
  $("single-key-label").textContent = T.single_key;
  syncLangToggle();
  $("lang-toggle").onclick = e => setLanguage(e.target.closest("button")?.dataset.lang);
  $("filter").placeholder = T.filter;
  window.ConsoleSearch?.wire();
  window.ConsoleFinder?.wire();
  $("capture-start-label").textContent = T.autostart;
  syncCapture();
  $("capture-start").addEventListener("change", (e) => {
    localStorage.setItem("autostart", e.target.checked ? "1" : "0");
    syncCapture();
  });
  $("filter").addEventListener("input", (e) => {
    state.filter = e.target.value; window.ConsoleViews.syncSaveButton(); renderList();
  });
  $("save-view").addEventListener("click", () => window.ConsoleViews.save());
  $("hide-done").addEventListener("click", () => setHideDone(!state.hideDone));
  const submitCapture = () => {
    const input = $("capture-input");
    const text = input.value.trim();
    if (!text || !$("capture-goal").reportValidity()) return;
    capture(text).then((ok) => { if (ok) { input.value = ""; clearGoalDraft(); grow(input); } });
  };
  window.ConsolePaste.attach($("capture-input"), CAPTURE, $("capture-tray"));
  $("capture-attach").replaceWith(window.ConsolePaste.button(CAPTURE), window.ConsoleNight.shiftButton($("capture-input")));
  $("capture").addEventListener("submit", (e) => { e.preventDefault(); submitCapture(); });
  // Do not let a drop/paste add files to the pending submission's attachment tray.
  for (const type of ["drop", "paste"]) $("capture").addEventListener(type, (e) => {
    if (capturePending) { e.preventDefault(); e.stopImmediatePropagation(); }
  }, true);
  $("capture-input").addEventListener("input", (e) => { grow(e.target); saveGoalDraft(); });
  $("capture-goal").addEventListener("change", e => {
    e.target.setCustomValidity("");
    if (!e.target.value && state.view !== "goals") e.target.hidden = true;
    saveGoalDraft();
  });
  $("capture-input").addEventListener("keydown", (e) => {
    if (isSendKey(e)) { e.preventDefault(); submitCapture(); }
  });
  $("nav-toggle").addEventListener("click", (event) => {
    if (window.ConsoleNavFold?.header()) return;
    toggleMenu(event);
  });
  $("help").addEventListener("click", () => { if ($("help").dataset.mode !== "login") showHelp(false); });

  document.addEventListener("keydown", (e) => {
    // An IME is composing (Japanese input): its Escape cancels the conversion, it is not ours.
    // Blurring here threw the person out of the reply box mid-sentence (#1430).
    if (e.isComposing || e.keyCode === 229) return;
    // A rich editor (contenteditable, possibly inside a shadow root) is typing too.
    const typing = e.target.matches("input, textarea, select, [contenteditable]")
      || e.composedPath().some((n) => n.isContentEditable);
    if (e.key === "Escape") {
      if ($("nav").classList.contains("open") && $("help").hidden) {
        $("nav").classList.remove("open");
        (document.querySelector(".detail-nav-toggle") || $("nav-toggle")).focus();
        return;
      }
      if (typing) { e.target.blur(); return; }
      if (!$("help").hidden) showHelp(false); else if (!window.ConsoleZen.escape()) closeItem();
      return;
    }
    if (e.target.id === "msgs" && ["ArrowDown", "ArrowUp"].includes(e.key)) return;
    if (typing || e.ctrlKey || e.metaKey || e.altKey || singleKeyDisabled(e)) return;
    // A popped-out window has no list to move through: only "reply" and "help" apply.
    if (window.ConsoleSolo.active() && !["r", "?"].includes(e.key)) return;
    // Enter on a button or link presses it; it is not "open the selected row".
    if (e.key === "Enter" && e.target.closest("button, a[href], summary, [role=button]")) return;
    if (state.pendingG) {
      state.pendingG = false;
      if (window.ConsoleBoards.shortcut(e.key)) { e.preventDefault(); return; }
      if (VIEW_KEYS[e.key]) { setView(VIEW_KEYS[e.key]); e.preventDefault(); }
      return;
    }
    const id = state.selected;
    switch (e.key) {
      case "j": case "ArrowDown": move(1); break;
      case "k": case "ArrowUp": move(-1); break;
      case "Enter": if (id) openItem(id); break;
      case "e": if (id && state.byId.get(id)?.bucket !== "done") window.ConsoleFinish.finish(id); break;
      case "p": if (id) togglePin(id); break;
      case "1": case "2": case "3": case "4": if (id) patch(id, { priority: Number(e.key) - 1 }); break;
      case "s": if (id) patch(id, { snoozed_until: snoozeTarget("tomorrow").toISOString() }); break;
      case "c": $("capture-input").focus(); break;
      case "h": if (!explicitDone()) setHideDone(!state.hideDone); break;
      case "r": if ($("reply")) $("reply").focus(); break;
      case "z": window.ConsoleZen.toggle(); break;
      case "n": if (window.ConsoleZen.active() === "queue") window.ConsoleZen.skip(); else return; break;
      case "/": $("filter").focus(); break;
      case "g": state.pendingG = true; setTimeout(() => { state.pendingG = false; }, 1200); break;
      case "?": showHelp(true); break;
      default: return;
    }
    e.preventDefault();
  });

  // A hidden tab keeps polling, more slowly, so a new notification still reaches the human.
  let timer = setInterval(pollBoard, POLL_MS);
  document.addEventListener("visibilitychange", () => {
    clearInterval(timer);
    // Coming back always redraws, so the item on screen is marked read again.
    if (!document.hidden) {
      if (!listPaused) state.boardSig = "";
      backgroundRefresh();
    }
    timer = setInterval(pollBoard, document.hidden ? POLL_HIDDEN_MS : POLL_MS);
  });
}

// Unsent replies of every item, not only the open one, survive a sign-in reload (net.js).
window.ConsoleNet.keep("reply-drafts", () => (Object.keys(state.drafts).length ? state.drafts : null),
  (saved) => { for (const [k, v] of Object.entries(saved || {})) if (typeof v === "string" && !state.drafts[k]) state.drafts[k] = v; });
window.addEventListener("console:reconnected", () => {
  if (!listPaused) state.boardSig = "";
  backgroundRefresh();
});
readHash();
wire();
window.ConsoleLinks.wire();
window.ConsoleWorkspace.load();
window.ConsoleAnonymize.load();
render();
refresh().then(() => { if (state.open) openItem(state.open); });
