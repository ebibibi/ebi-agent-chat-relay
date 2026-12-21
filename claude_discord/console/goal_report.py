"""Read only explicitly delimited summaries from user-authorized Console reviews."""

from datetime import datetime

from .goal_schedule import stamp
from .messages import with_kind
from .unchanged import signature


def key(ctx, note):
    return "report." + signature(
        dict(actor=ctx.actor, path=note["path"], revision=note["revision"])
    )


def extract(messages):
    """The latest report as ``(written at, widget)``, or None."""
    for message in reversed(messages):
        if with_kind(message)["kind"] != "agent":
            continue
        text = message["content"].strip()
        if text.startswith("🧭 GOAL-REPORT") and text.endswith("END-GOAL-REPORT"):
            body = text.removeprefix("🧭 GOAL-REPORT").removesuffix("END-GOAL-REPORT").strip()
            if body and len(body) <= 8000 and "🧭 GOAL-REPORT" not in body:
                at = datetime.fromisoformat(message["created_at"]).timestamp()
                return at, dict(type="text", title=stamp(at), text=body)
    return None


async def daily(repo, cycles, t):
    if repo is None:
        return []
    result = []
    for row in cycles.values():
        if row.get("status") == "changed":
            continue
        for tid in row.get("reports", [])[:2]:
            messages = await repo.history(int(tid), 40)
            found = extract([m.as_dict() for m in messages])
            if found:
                at, report = found
                report["title"] = (
                    t("日次確認", "Daily review") + f" · {row['title'][:105]} · {report['title']}"
                )
                result.append((at, report, tid))
                break
    return [
        widget
        for _, report, tid in sorted(result, key=lambda r: r[0], reverse=True)[:3]
        for widget in (report, dict(type="threads", style="line", ids=[tid]))
    ]


async def widgets(ctx, note):
    repo = ctx.server.conversations
    if repo is None or ctx.server._settings_repo() is None:
        return []
    tid = await ctx.get(key(ctx, note))
    if not tid or not tid.isdecimal() or not await repo.get(int(tid)):
        return []
    messages = await repo.history(int(tid), 40)
    found = extract([m.as_dict() for m in messages])
    return [
        found[1]
        if found
        else dict(
            type="text",
            text=ctx.tr(
                "この会話の掲載用レポートは未確認です。",
                "No complete report found in this conversation yet.",
            ),
        ),
        dict(type="threads", style="line", ids=[tid]),
    ]
