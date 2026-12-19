"""Print monthly estimated revenue JSON using an existing authorized user file."""

import json
import os
from datetime import date, timedelta
from decimal import Decimal
from itertools import groupby

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build


def collect(api, today):
    start = today.replace(day=1)
    for _ in range(11):
        start = (start - timedelta(days=1)).replace(day=1)
    rows = (
        api.reports()
        .query(
            ids="channel==MINE",
            startDate=start.isoformat(),
            endDate=(today - timedelta(days=1)).isoformat(),
            metrics="estimatedRevenue",
            currency="JPY",
            dimensions="day",
            sort="day",
            maxResults=400,
        )
        .execute()
        .get("rows", [])
    )
    for _, group in groupby(rows, key=lambda r: r[0][:7]):
        days = list(group)
        end = date.fromisoformat(days[-1][0])
        # Skip incomplete ranges; missing days are not evidence of zero earnings.
        if [date.fromisoformat(r[0]).day for r in days] != list(range(1, end.day + 1)):
            continue
        yield dict(
            source="YouTube",
            through=end.isoformat(),
            observed=today.isoformat(),
            value=round(sum(Decimal(str(r[1])) for r in days)),
            status="estimated",
        )


if __name__ == "__main__":
    credentials = Credentials.from_authorized_user_file(os.environ["YT_AUTHORIZED_USER_FILE"])
    service = build("youtubeAnalytics", "v2", credentials=credentials, cache_discovery=False)
    samples = list(collect(service, date.today()))
    if not samples:
        raise SystemExit("No complete daily series returned")
    print(
        json.dumps(
            dict(
                goal=os.environ["GOAL_ID"],
                metric="Revenue",
                unit="JPY",
                sources=["YouTube"],
                rows=samples,
            )
        )
    )
