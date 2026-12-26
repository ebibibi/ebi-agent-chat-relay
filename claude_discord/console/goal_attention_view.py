"""The goals that need the person now, as board widgets with one action each (ADR-0051).

``goal_attention`` decides which goals and why. This half words it and picks the action that
moves the goal on, always one the Goals board already has: editing the goal, checking a task
off, opening or starting a conversation. The Secretary home draws the same section, so both
places offer the same actions with the same tokens.
"""

from __future__ import annotations

import json
from datetime import date
from typing import TYPE_CHECKING, Any

from ..timestamps import parse_timestamp
from . import goal_attention as ga
from .goal_tree_check import subtree
from .unchanged import signature

if TYPE_CHECKING:
    from .goal_inputs import BoardIndex

PREFIX = "attention/"
LATER = "attention-later"
SECTION = "attention"
#: What is only missing from a goal may wait longer than what has stopped.
DETAIL_DAYS = 30


class AttentionView:
    """Mixed into the Goals board's ``View``, whose actions and records it uses."""

    if TYPE_CHECKING:
        ctx: Any
        t: Any
        d: dict[str, Any]
        tree: dict[str, Any]
        raw: list[dict[str, Any]]
        items: dict[str, str]
        index: BoardIndex
        local: dict[str, Any]
        findings: list[dict[str, Any]]
        delivery: dict[str, Any]
        by_pillar: Any
        actions: list[dict[str, Any]]
        sections: list[dict[str, Any]]
        add: Any
        all_rows: Any
        linked: Any
        result: Any
        local_goals: Any
        goal_editor: Any
        run_task: Any
        suggest_args: Any
        metric_args: Any

    async def attention_later(self) -> dict[str, Any]:
        if self.ctx.server._settings_repo() is None:
            return {}
        return json.loads(await self.ctx.get(LATER) or "{}")

    def attention_rows(self, today: date) -> list[dict[str, Any]]:
        """Every active goal with its signals: those of the note, then the Console's own."""
        rows = []
        monthly = self.d.get("monthly", {})
        for g in self.all_rows() if self.d["available"] else ():
            original = self.by_pillar.get(g["id"])
            if original is None:
                continue
            key = "p:" + g["id"]
            goal = {**g, "id": original["id"]}
            scope = subtree(self.tree, key) if key in self.tree.get("nodes", {}) else set()
            signals = ga.note_goal(
                goal,
                today,
                items=self.index.of_threads(self.linked([g])),
                findings=[f for f in self.findings if f.get("node") in scope],
                measured=g["id"] in monthly,
            )
            rows.append(
                dict(
                    key=key,
                    title=g["title"],
                    state=g["state"],
                    focus=g.get("focus"),
                    signals=signals,
                    goal=goal,
                    original=original,
                )
            )
        for key, row in self.local.items():
            rows.append(
                dict(
                    key="local/" + key,
                    title=row["title"],
                    state="done" if row.get("complete") else "active",
                    signals=ga.console_goal(key, row, self.raw, today),
                    local=key,
                )
            )
        return rows

    # -- updates on their way ---------------------------------------------------------------------
    def waiting_records(self, row: dict[str, Any]) -> int:
        """How many records of this goal have an update that is not in the notes folder yet."""
        goal = row.get("goal")
        if not goal or not self.delivery:
            return 0
        entries = [*(goal.get("projects") or ()), *(goal.get("contexts") or ())]
        paths = {e["path"] for e in entries}
        nodes = self.tree.get("nodes", {})
        if row["key"] in nodes:
            paths |= {nodes[k].get("path") for k in subtree(self.tree, row["key"])}
        folders = tuple(f"02_Contexts/{p}/" for p in paths if p)
        return sum(path.startswith(folders) for path in self.delivery)

    def delivery_line(self) -> str:
        """What this screen cannot show yet, or nothing when every record arrived."""
        t = self.t
        found = [v for k, v in self.delivery.items() if k.startswith("02_Contexts/")]
        if not found:
            return ""
        review = sum(v["state"] == "review" for v in found)
        parts = []
        if waiting := len(found) - review:
            parts.append(t(f"反映待ち {waiting}件", f"{waiting} waiting to be saved"))
        if review:
            parts.append(t(f"止まっていて要確認 {review}件", f"{review} stopped, need a look"))
        since = parse_timestamp(min(v["since"] for v in found))
        oldest = since.astimezone().strftime("%Y-%m-%d %H:%M") if since else ""
        return (
            t("📥 この画面に出ていないノートの更新：", "📥 Note updates not shown here yet: ")
            + " · ".join(parts)
            + t(f"（いちばん古いもの {oldest}）", f" (oldest {oldest})")
        )

    # -- words ----------------------------------------------------------------------------------
    def reason(self, s: dict[str, Any]) -> str:
        t = self.t
        days, name, count = s.get("days"), str(s.get("name") or "")[:160], s.get("count")
        when = s.get("date")
        return {
            "goal_overdue": lambda: t(
                f"目標の期限（{when}）を{days}日過ぎています",
                f"The goal's due date ({when}) passed {days}d ago",
            ),
            "milestone_overdue": lambda: t(
                f"節目「{name}」の期日（{when}）を{days}日過ぎています",
                f"Milestone “{name}” was due {when}, {days}d ago",
            ),
            "task_overdue": lambda: t(
                f"期限を過ぎたタスク {count}件：{name}", f"{count} overdue task(s): {name}"
            ),
            "all_finished": lambda: t(
                f"始めた会話 {count}件がすべて終わりました。達成したか、次の一手を決めてください",
                f"All {count} conversation(s) finished. Is the goal achieved, or what comes next?",
            ),
            "task_finished": lambda: t(
                f"会話は終わったのに未完了のままのタスク {count}件：{name}",
                f"{count} task(s) still open though the conversation finished: {name}",
            ),
            "focus_idle": lambda: t(
                f"注力中なのに、しばらく動いていません：{name}",
                f"In focus, but nothing has moved lately: {name}",
            ),
            "idle": lambda: t(
                f"会話が{days}日動いていません" if days else "この目標の仕事が動いていません",
                f"Its conversations have been quiet for {days}d"
                if days
                else "Work on this goal has stopped",
            ),
            "not_started": lambda: t(
                "まだ何も始めていません", "Nothing has been started for it yet"
            ),
            "no_next": lambda: t("次の一手が書かれていません", "It has no next action"),
            "record_stale": lambda: t(
                f"会話より古い記録が {count}件あります：{name}",
                f"{count} record(s) are older than their conversations: {name}",
            ),
            "no_done_when": lambda: t(
                "達成条件がありません", "It does not say when it is achieved"
            ),
            "metric_unknown": lambda: t(
                f"指標の値が分かりません：{name}", f"Its metric has no value yet: {name}"
            ),
            "no_date": lambda: t("期限も日付のある節目もありません", "It has no date to aim for"),
        }[s["kind"]]()

    # -- the one action ---------------------------------------------------------------------------
    def attention_action(self, row: dict[str, Any], today: date) -> list[str]:
        top = row["signals"][0]
        kind = top["kind"]
        if key := row.get("local"):
            if kind == "idle":
                thread = self.items.get(top["thread"])
                return [f"local-thread/{key}/{thread}"]
            if kind == "all_finished":
                return ["local-ai/" + key, "local-status/" + key]
            return [("local-ai/" if kind == "not_started" else "local-edit/") + key]
        t, goal = self.t, row["goal"]
        go = PREFIX + "go/" + row["key"]
        if kind in ("goal_overdue", "no_done_when", "no_date"):
            return [self.goal_editor(row["original"], go)]
        if kind == "metric_unknown":
            return [
                self.attention_start(
                    go, t("AIと指標を決める", "Review metric with AI"), self.metric_args(goal)
                )
            ]
        if kind == "task_finished":
            return [self.check_off(go, top["finding"])]
        if kind in ("milestone_overdue", "record_stale") and self.tree:
            return [self.attention_refresh(go, row)]
        tasks = (goal.get("tasks") or {}).get("list") or []
        task = top.get("task") or (tasks[0] if tasks else None)
        if task and kind != "milestone_overdue":
            return [self.run_task(goal, task, go)]
        targets = [x["path"] for x in (goal.get("tasks") or {}).get("targets") or ()]
        return [
            self.attention_start(
                go,
                t("次の一手をAIに相談", "Ask AI for a next step"),
                self.suggest_args(goal, self.reason(top), targets),
            )
        ]

    def attention_start(self, key: str, label: str, args: dict[str, Any]) -> str:
        return self.add(
            key,
            label,
            signature(args),
            ("start", args),
            confirm=self.t(
                "新しい会話でAIが作業します。開始しますか？",
                "AI works on this in a new conversation. Start?",
            ),
        )

    def attention_refresh(self, key: str, row: dict[str, Any]) -> str:
        t = self.t
        running = self.tree["refreshes"].get(row["key"])
        if running and running.get("thread_id"):
            return self.add(
                key,
                t("🔄 更新中の会話を開く", "🔄 Open the running update"),
                kind="thread",
                target=str(running["thread_id"]),
            )
        label = t("🔄 記録を最新にする", "🔄 Bring records up to date")
        args = dict(node=row["key"], title=f"{label} · {row['title']}"[:180])
        return self.add(
            key,
            label,
            signature(args),
            ("refresh", args),
            confirm=t(
                "AIがこの目標のノート・会話・リポジトリを読み、節目と次の一手を事実に合わせて"
                "書き直します。判断が要ることは質問します。開始しますか？",
                "AI reads this goal's notes, conversations and repositories, updates its "
                "milestones and next actions from them, and asks about decisions. Start?",
            ),
        )

    def check_off(self, key: str, finding: dict[str, Any]) -> str:
        t = self.t
        args = {k: finding[k] for k in ("path", "line", "revision")}
        threads = " / ".join(str(i["title"])[:80] for i in finding["threads"])
        return self.add(
            key,
            t("✓ タスクを完了にする", "✓ Mark the task done"),
            signature(args),
            ("done", dict(**args, done=True)),
            confirm=(
                t("このタスクを完了として記録しますか？", "Mark this task as done?")
                + f"\n{finding['task'][:160]}\n"
                + t("終わった会話：", "Finished conversation: ")
                + threads[:200]
            ),
        )

    # -- the section ------------------------------------------------------------------------------
    def attention_node(self, row: dict[str, Any], today: date) -> dict[str, Any]:
        t = self.t
        top, *others = row["signals"]
        lines = [self.reason(top)]
        goal = row.get("goal") or {}
        tasks = (goal.get("tasks") or {}).get("list") or []
        if top["kind"] in ("focus_idle", "idle") and tasks:
            lines.append(t("次の一手　", "Next step · ") + tasks[0]["text"][:160])
        if others:
            lines.append(
                t("ほかに　", "Also · ") + " / ".join(self.reason(s)[:90] for s in others[:2])
            )
        if count := self.waiting_records(row):
            lines.append(
                t(
                    f"📥 この目標の記録の更新 {count}件が、まだノートに入っていません",
                    f"📥 {count} update(s) to its records are not in the notes yet",
                )
            )
        actions = self.attention_action(row, today)
        if goal:
            detail = "detail/" + row["key"]
            if all(a["id"] != detail for a in self.actions):
                self.add(detail, t("開く", "Open"), "read")  # Its row is filtered out here.
            actions.append(detail)
        if self.ctx.server._settings_repo() is not None:
            actions.append(
                self.add(
                    PREFIX + "later/" + row["key"],
                    t("あとで", "Later"),
                    signature(row["facts"]),
                    ("later", (row["key"], row["facts"], self.later_days(top))),
                )
            )
        return dict(
            id="attention:" + row["key"],
            title=row["title"][:200],
            icon="🧭" if goal else "🎯",
            tone="attention" if top["kind"] in ga.OVERDUE else "accent",
            sub="\n".join(lines)[:500],
            actions=actions,
        )

    @staticmethod
    def later_days(top: dict[str, Any]) -> int:
        detail = top["kind"] in ("record_stale", "no_done_when", "metric_unknown", "no_date")
        return DETAIL_DAYS if detail else ga.LATER_DAYS

    async def attention_section(self, *, home: bool = False) -> dict[str, Any] | None:
        t = self.t
        today = date.today()
        rows = [r for r in self.attention_rows(today) if r["state"] == "active"]
        if not rows:
            return None
        picked = ga.choose(rows, await self.attention_later(), today)
        if home:
            # Secretary lists overdue tasks by themselves (🎯 Goal tasks).
            picked = [r for r in picked if r["signals"][0]["kind"] != "task_overdue"]
        #: Card action → the goal and facts it was offered for (``Goals.act``).
        self.ctx.data["attention"] = {r["key"]: r["facts"] for r in picked}

        def count(kinds):
            return sum(any(s["kind"] in kinds for s in r["signals"]) for r in rows)

        stopped, late = count(ga.STOPPED), count(ga.OVERDUE)
        text = t(
            f"進行中の目標 {len(rows)}件・止まっている {stopped}件・期日を過ぎている {late}件",
            f"{len(rows)} active goal(s) · {stopped} stopped · {late} past a date",
        )
        if self.d["available"] and (line := self.delivery_line()):
            text += "\n\n" + line
        if not picked:
            text += "\n\n" + t("いま知らせることはありません。", "Nothing needs you right now.")
        widgets: list[dict[str, Any]] = [dict(type="text", text=text)]
        nodes = [self.attention_node(r, today) for r in picked[: None if not home else ga.SHOWN]]
        if nodes:
            widgets.append(dict(type="tree", layout="cards", nodes=nodes[: ga.SHOWN]))
        if rest := nodes[ga.SHOWN :]:
            more = dict(
                id="attention-more",
                title=t(f"ほか {len(rest)}件", f"{len(rest)} more"),
                children=rest,
            )
            widgets.append(dict(type="tree", nodes=[more]))
        return dict(
            id=SECTION, title=t("いま手を打つ目標", "Goals that need you now"), widgets=widgets
        )

    async def attention_board(self) -> dict[str, Any]:
        """The section alone, for the Secretary home, with only the actions it shows."""
        await self.local_goals()
        self.sections = []
        found = await self.attention_section(home=True)
        nodes = [n for w in (found or {}).get("widgets", ()) for n in w.get("nodes", ())]
        shown = {a for n in nodes for a in n["actions"]}
        self.actions = [a for a in self.actions if a["id"] in shown]
        self.sections = [found] if found and nodes else []
        return self.result()
