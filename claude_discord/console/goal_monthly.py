"""Optional instance-local monthly observations. Only the local CLI writes."""

import hashlib
import json
import os
import sqlite3
import sys
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

ENV = "CCDB_GOAL_MONTHLY_DB"


def workspace_db(root: Path) -> Path:
    """Keep local samples outside synced notes and separate between vaults."""
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    key = hashlib.sha256(os.fsencode(root.resolve())).hexdigest()
    return base / "ebi-workspace" / f"monthly-{key}.db"


def label(s, size):
    return isinstance(s, str) and 0 < len(s) <= size and s.isprintable() and s.strip() == s


def register(config, rows):
    goal, metric, unit, sources, target = (
        config.get(k) for k in ("goal", "metric", "unit", "sources", "target")
    )
    if not (
        label(goal, 40)
        and label(metric, 30)
        and label(unit, 10)
        and isinstance(sources, list)
        and 1 <= len(sources) <= 6
        and all(label(s, 24) for s in sources)
        and len(set(sources)) == len(sources)
        and (target is None or type(target) is int and 0 < target <= 10**9)
    ):
        raise ValueError("Invalid monthly configuration")
    path = Path(os.environ[ENV])
    path.touch(mode=0o600, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS series(goal TEXT PRIMARY KEY, "
            "metric TEXT, unit TEXT, sources TEXT, target INTEGER)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS samples(goal TEXT, source TEXT, "
            "month TEXT, through TEXT, observed TEXT, amount INTEGER, estimated INTEGER, "
            "PRIMARY KEY(goal,source,month))"
        )
        db.execute("BEGIN IMMEDIATE")
        old = db.execute(
            "SELECT metric,unit,sources,target FROM series WHERE goal=?", (goal,)
        ).fetchone()
        if old and old[:2] != (metric, unit):
            raise ValueError("Metric or unit mismatch")
        if old:
            if not set(json.loads(old[2])).issubset(sources):
                raise ValueError("Include all previously configured sources")
            if "target" not in config:
                target = old[3]
        db.execute(
            "INSERT OR REPLACE INTO series VALUES (?,?,?,?,?)",
            (goal, metric, unit, json.dumps(sources), target),
        )
        for r in rows:
            source, value = r.get("source"), r.get("value")
            through = date.fromisoformat(r["through"])
            observed = date.fromisoformat(r["observed"])
            status = r.get("status", "estimated")
            if (
                source not in sources
                or type(value) is not int
                or not 0 <= value <= 10**9
                or through > observed
                or observed > date.today()
                or status not in ("estimated", "final")
            ):
                raise ValueError("Invalid monthly sample")
            db.execute(
                """INSERT INTO samples VALUES (?,?,?,?,?,?,?)
                ON CONFLICT(goal,source,month) DO UPDATE SET through=excluded.through,
                observed=excluded.observed,amount=excluded.amount,estimated=excluded.estimated
                WHERE excluded.observed>=samples.observed AND excluded.through>=samples.through
                  AND excluded.estimated<=samples.estimated""",
                (
                    goal,
                    source,
                    through.isoformat()[:7],
                    through.isoformat(),
                    observed.isoformat(),
                    value,
                    status == "estimated",
                ),
            )


def read(t, today=None, *, root: Path | None = None):
    path = os.getenv(ENV)
    if not path:
        if root is None or not workspace_db(root).is_file():
            return {}
        path = str(workspace_db(root))
    day = (today or date.today()).replace(day=1)
    months = []
    for _ in range(12):
        months.insert(0, day.isoformat()[:7])
        day = (day - timedelta(days=1)).replace(day=1)
    try:
        with closing(
            sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=0.1)
        ) as db:
            return {
                goal: widget(db, t, months, goal, metric, unit, json.loads(names), target)
                for goal, metric, unit, names, target in db.execute("SELECT * FROM series")
            }
    except (sqlite3.Error, OSError):
        return {}


def widget(db, t, months, goal, metric, unit, names, target):
    data = {
        (s, m): (v, end, seen, est)
        for s, m, end, seen, v, est in db.execute(
            "SELECT source,month,through,observed,amount,estimated "
            "FROM samples WHERE goal=? AND month>=?",
            (goal, months[0]),
        )
    }
    history = []
    for month in months:
        parts = []
        lines = []
        for name in names:
            row = data.get((name, month))
            parts.append(row[0] if row else 0)
            if row:
                v, end, seen, est = row
                kind = t("推定", "estimated") if est else t("確定", "final")
                lines.append(
                    t(
                        f"{name}  {v:,} {unit}（{end}まで・{seen}取得・{kind}）",
                        f"{name}  {v:,} {unit} (through {end}, updated {seen}, {kind})",
                    )
                )
            else:
                lines.append(name + t(" 未取得", " missing"))
        present = sum((s, month) in data for s in names)
        amount = sum(parts)
        value = f"{amount:,} {unit}" if present else "—"
        if present and present < len(names):
            value += t("（一部）", " (partial)")
        history.append(dict(month=month, parts=parts, value=value, details="\n".join(lines)))
    latest = history[-1]
    result = dict(
        type="stat",
        label=metric + " · " + months[-1],
        value=latest["value"],
        hint=latest["details"][:500],
        history=history,
    )
    if target:
        result.update(target=f"{target:,} {unit}", threshold=target)
        if present == len(names) and len({data[s, month][1] for s in names}) == 1:
            left = max(0, target - amount)
            result["change"] = f"{amount / target:.1%} · " + t(
                f"あと{left:,} {unit}", f"{left:,} {unit} left"
            )
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--workspace", type=Path, help="Use the local store for this workspace root"
    )
    args = parser.parse_args()
    if args.workspace:
        if not (args.workspace / "02_Contexts").is_dir():
            parser.error("Expected a workspace with 02_Contexts")
        destination = workspace_db(args.workspace)
        destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.environ[ENV] = str(destination)
    elif not os.environ.get(ENV):
        parser.error(f"Specify --workspace or {ENV}")
    payload = json.load(sys.stdin)
    register(payload, payload["rows"])
