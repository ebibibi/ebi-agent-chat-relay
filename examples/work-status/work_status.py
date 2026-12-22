"""Read-only Console pull board. Install only this file in the providers directory."""

import re
from collections import defaultdict

LIMIT = 30
LABELS = {
    "waiting": ("判断待ち", "Awaiting a decision"),
    "running": ("実行中", "Running"),
    "review": ("確認待ち", "For review"),
    "action": ("操作待ち", "Action required"),
    "error": ("エラー", "Failed"),
    "job": ("外部ジョブ待ち", "Waiting for a job"),
    "queued": ("実行待ち", "Queued"),
    "candidate": ("完了候補", "Ready to close"),
    "todo": ("未着手", "To do"),
    "idle": ("停止中", "Idle"),
    "later": ("後で", "Deferred"),
    "other": ("その他", "Other"),
}


def _group(item):
    status = item["status"]
    if status in {"done", "someday", "standing"}:
        return None
    if status == "running":
        return status
    if item.get("bucket") == "snoozed" or item.get("decision_deferred"):
        return "later"
    if status == "idle":
        if item.get("queued"):
            return "queued"
        if item.get("awaiting_job"):
            return "job"
    return status if status in LABELS else "other"


def _link(item):
    key = item["id"]
    title = " ".join((item.get("title") or "").split())
    title = re.sub(r"[\x00-\x1f\x7f]", "", title).strip()
    label = title[:79] + "…" if len(title) > 80 else title or key
    return {"label": label, "url": f"/#focus/{key}"}


class WorkStatus:
    slug = "work-status"
    title = "作業状況 / Work status"

    async def board(self, ctx):
        groups = defaultdict(list)
        seen = set()
        for item in await ctx.items():
            key = item["id"]
            if key in seen or not re.fullmatch(r"t[0-9]{1,20}|c[0-9a-f]{12}", key):
                continue
            seen.add(key)
            group = _group(item)
            if group:
                groups[group].append(item)

        total = sum(map(len, groups.values()))
        stats = [
            {"type": "stat", "label": label, "value": value}
            for label, value in [
                (ctx.tr("未完了", "Open"), total),
                (ctx.tr(*LABELS["waiting"]), len(groups["waiting"])),
                (ctx.tr(*LABELS["running"]), len(groups["running"])),
            ]
        ]
        sections = [{"id": "summary", "widgets": stats}]
        if not total:
            sections.append(
                {
                    "id": "empty",
                    "widgets": [
                        {
                            "type": "text",
                            "text": ctx.tr("未完了の作業はありません。", "No open work."),
                        }
                    ],
                }
            )
        for key, labels in LABELS.items():
            if not groups[key]:
                continue
            items = sorted(groups[key], key=lambda i: i.get("last_activity_at") or "", reverse=True)
            section = {
                "id": key,
                "title": f"{ctx.tr(*labels)} ({len(items)})",
                "fold": key not in {"waiting", "running", "review", "action", "error"},
                "widgets": [{"type": "links", "items": [_link(i) for i in items[:LIMIT]]}],
            }
            if len(items) > LIMIT:
                section["hint"] = ctx.tr(
                    f"直近の{LIMIT}件を表示", f"Showing the {LIMIT} most recent"
                )
            sections.append(section)
        return {"schema": 1, "count": total, "sections": sections}


def setup():
    return WorkStatus()
