# Reconcile all goals in one tap

With the goal tree enabled, open 🧭 目標 on a phone or desktop. In AIの見立てと次の一手,
find 🔄 全目標の整合性をとる without expanding 会話の配分と管理. Tap once to start
the whole-tree refresh. Return to Goals and open the same conversation from that button.
In a project panel, 🔄 更新 still asks for confirmation and names just that project.

# Focus navigation check

In the bundled IT-admin scenario, pin two requests and open Focus. The next-move guide
must remain at the top, above the pinned group. Reorder the pins and reload: the guide
stays first and the two pins keep their saved order. Repeat with a narrow phone viewport.
Other lists keep their usual pinned-first layout.

## Every unfinished item in Focus

Scroll Focus to the bottom. The ranking above is unchanged; below it, 📂 その他の未完了,
🤖 AIが作業中, 🏁 完了候補 and 🔍 絞り込みで非表示 each show a count and fold on a tap
(candidates and filtered items start folded). Narrow the time chip to ⚡: the items it drops
are counted under 絞り込みで非表示 and appear on one tap. No unfinished thread is missing and
none is listed twice. Repeat at phone width.

## Complete every candidate at once

Beside 🏁 完了候補 (folded or open), press 🏁 完了候補をすべて完了（N件）. One confirmation lists
the count and the first titles; OK completes them, children before parents, with the same
progress and retry as まとめて完了. A candidate whose child is still working or waiting is
skipped and said so in the confirmation, and that child stays open. The 完了候補 view, or the
status chip narrowed to 🏁 alone, offers the same button in the bulk bar.

## Confirm candidates one by one

Beside the same button, press 🃏 1件ずつ確認して完了. Each candidate fills the screen with the last
request and the end of the answer. Press `→` (on a phone, swipe right or tap ✅ 完了にする) and the
next one appears at once; `↓` leaves one for later, `←` sends it back with a note, `Z` undoes the
last step. A candidate whose child is still working is counted at the end, not shown.

## Decision card cleanup

Open a thread's situation panel or the secretary home and dismiss one obsolete request with
消す. Other cards remain and no reply is sent. With automatic triage enabled, settle a separate
card in ordinary thread conversation: a later explicit human answer should close that card
once the thread is idle. An unrelated message must leave unanswered cards in place.

## Human-action eligibility

Keep a continuing conversation open after acknowledging an answer. It must not become the next
move just because it was updated or its project still has tasks. A distinct unanswered review
should remain eligible after triage. Newly untriaged or stale conversations wait for fresh
assessment; captured tasks continue to work before assessment.

## Put one decision off until later

In the secretary home, press 後回し on one decision. It moves to the end of 今決めること and
stays there after a reload. Press 保留 on one decision: it leaves 今決めること but remains
unanswered in the 保留 section. Another card in the same thread must remain active.
Reload, open 保留 and press 戻す: the original card returns without sending a reply.
Repeat at phone width. If every request in a thread is on hold, its next-move recommendation
must disappear until an active request exists again.

## Situation comment input

Open a family's situation panel and choose 別の答え on a decision card. The comment
editor and the panel's reply composer each provide at least six lines. Type Japanese,
leave a selection in the middle, and let other threads update: focus, composition and
the selection must stay in the connected editor while surrounding progress changes.
Repeat on a phone's situation tab and on the secretary home. Removing or resolving the
request must still remove its editor; an explicit click elsewhere must keep its focus.

## Deliverables in the situation panel

Start one of the passkey family's children (全社のパスキー移行を統括して) from the Console and ask it to
write a short Markdown report and attach it. Open the parent: the panel's 📦 成果物 lists the report
labelled with the child, and 👁 プレビュー opens it. Have the parent declare a link with
`deliverables` (see docs/console.md, "📦 Deliverables") and mark an older file `superseded`: the link
appears with ↗ 開く and the old file folds under 置き換え済み. Repeat on a phone's 現在地 tab. A thread on
its own that produced a file shows the panel with only 📦 成果物.

## ⚡ スレッドを探す（Ctrl+K）

一覧の上の ⚡ を押す（PC では Ctrl+K）。「新入社員のアカウントのやつ」のように話し言葉で書いて探すと、
理由つきの候補が最大5件並び、押すとそのスレッドが開く。スレッドは増えない（一覧の件数が変わらない）。
AIが会話や記録を自分で読んで探すので1〜2分かかることがある。待つ間は経過秒数と「中止」が出て、閉じても止まる。
AIの探索を止めた構成（`CCDB_CONSOLE_FINDER=0`）では、ふつうの検索結果である旨が1行出る。スマホ幅でも同じ。

## Board preview

In an isolated demo, enable Board pages under Development preview. Register a board named
`plan` as in [Console pages](../../../docs/console-pages.md#board-pages-development-preview)
and PUT `board.json` as its snapshot. Substitute the demo threads' decimal IDs for 101 and
102 to show their rows and any open decision. Open `/#page/plan`, jump to the task and submit
a team. The submission stays queued until the demo operator resolves it. The ask box starts
real work when connected to a runner. For a completely mocked walkthrough use the browser
test in the same guide.

## Workspace follow-ups

Open 🧭 目標 → 新入社員が初日から仕事を始められる. The M365運用 project
has six open tasks, including an overdue approval and work due today. Expand the
remaining rows and find the sign-in guide. Compare the AI drafting action with
the preparation offered for an owner decision and a pending reply. Change the
guide's date and check that Ebi Workspace shows the same date on the original row.

With the Ebi Workspace plugin installed, open 🎯 今やること and press 🤖 AIに伝える on a
task. Write これは私の仕事ではないので外して and send it. With a runner connected, the AI
updates the notes and its answer appears under 🤖 AIに伝えたこと above the list.

## Kanban preview

Turn on カンバン表示 in 開発プレビュー. Open 更新順 and choose カンバン.
Find 来期のパソコン更新候補を比較する in the parked column. Compare the
column counts with the status chips, then tap the parked chip to isolate it.
Clear the filter with すべて. On a desktop, narrow the list until the columns
overflow and drag the scrollbar at the bottom of the pane while the first
cards are still visible. On a phone, swipe between columns. Open a card,
return to リスト and turn the preview off. The layout buttons disappear.

Switch to プロジェクト and find the parked request under 端末管理. Switch to
目標 to see cards with explicit goal tags under their goal names and untagged
cards under 目標なし. Select a status chip, reload, then clear the filter.
The grouping stays selected and the column counts follow the filter.

## Phone header

Turn on 📱 スマホのヘッダーを詰める in 開発プレビュー, then open 更新順 on a
phone. The list starts right under one header row of buttons and a
one-line capture box; the status chips wait behind the filter button. Tap 📊 to see every backend's usage,
then ▴ to close it. Tap the filter button, type 端末, and close it again:
the button stays lit and the list stays filtered. Tap the capture box to
bring back its options and 送信.
