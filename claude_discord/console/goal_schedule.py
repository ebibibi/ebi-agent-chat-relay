"""Shared review preferences. Background quota use requires explicit opt-in."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

from ..database.board_schema import BoardError

KEY = "advice.schedule"
DEFAULT = dict(
    mode="open", minutes=1440, morning="06:00", wake=True, done=True, answer=True, language="en"
)


async def load(ctx):
    if ctx.server._settings_repo() is None:
        return DEFAULT.copy()
    return {**DEFAULT, **json.loads(await ctx.get(KEY) or "{}")}


def settings(t, prefs):
    fields = []
    choices = {}

    def select(key, title, values):
        choices[key] = {label: value for value, label in values.items()}
        fields.append(
            dict(
                id=key,
                label=title,
                type="choice",
                required=True,
                initial=values[prefs[key]],
                options=list(choices[key]),
            )
        )

    select(
        "mode",
        t("自動分析（通常のAI利用枠を使用）", "Automatic review (uses AI quota)"),
        {
            "auto": t("ON · 閉じていても分析", "On · background"),
            "open": t("画面を開いている間のみ", "While open"),
            "off": t("OFF · 手動のみ", "Off · manual only"),
        },
    )
    select(
        "minutes",
        t("分析の間隔", "Interval"),
        {n: t(f"{n}分", f"{n} min") for n in (15, 30, 60, 120, 180, 360, 720, 1440)},
    )
    toggle = {True: "ON", False: "OFF"}
    select("wake", t("ON時 · 毎朝の分析", "Background · daily review"), toggle)
    fields.append(
        dict(
            id="morning",
            type="time",
            required=True,
            initial=prefs["morning"],
            label=t("開始時刻（サーバー現地時間）", "Start time (server local)"),
        )
    )
    select(
        "done", t("ON時 · 目標に関連する仕事の完了時", "Background · linked work completed"), toggle
    )
    select(
        "answer",
        t("ON時 · 関連する判断カードへの回答時", "Background · linked card answered"),
        toggle,
    )
    return fields, choices


async def save(ctx, choices, values):
    morning = values.get("morning", "")
    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", morning):
        raise BoardError("Invalid time")
    prefs = {k: m[values[k]] for k, m in choices.items()}
    prefs.update(morning=morning, language=ctx.language)
    await ctx.set(KEY, json.dumps(prefs))


def next_time(prefs, started, last, event):
    if prefs["mode"] == "off":
        return None
    failed = started > last
    due = started + 900 if failed else last + prefs["minutes"] * 60
    if prefs["mode"] == "auto":
        if prefs["wake"] and started:
            hour, minute = map(int, prefs["morning"].split(":"))
            morning = datetime.fromtimestamp(started).replace(
                hour=hour, minute=minute, second=0, microsecond=0
            )
            if morning.timestamp() <= started:
                morning += timedelta(days=1)
            due = min(due, morning.timestamp())
        if event:
            due = min(due, event)
    return due


def stamp(ts):
    dt = datetime.fromtimestamp(ts)
    return dt.strftime("%H:%M" if dt.date() == datetime.now().date() else "%m/%d %H:%M")
