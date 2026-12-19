# Monthly goal results

Use one private SQLite file per trusted, single-owner Console workspace.
Set CCDB_GOAL_MONTHLY_DB to its absolute path in both Console and the importer.
Keep the file outside the vault, repository and web root. Everyone who can
read that Console goal can see these results. There is no HTTP write route.
Leaving the variable unset disables the integration.

Pass one object on stdin to `python -m claude_discord.console.goal_monthly`.

```json
{"goal":"practice","metric":"Practice","unit":"min","sources":["home","studio"],"rows":[{"source":"home","through":"2025-10-20","observed":"2025-10-21","value":80}]}
```

Use the pillar ID in tree mode or the part after p: in the flat board node ID.
Each goal has one metric with up to six additive sources. Supply cumulative
monthly totals in whole units (0 to 1 billion), never increments. Include all
source names every time. The through date sets the month. Observed means
when the figure was collected. Older or shorter coverage cannot overwrite
a sample. Status defaults to estimated. Set status to final to prevent later
estimates from replacing it. Use optional target (positive integer) to draw
a goal line, null to remove it. Omission keeps the current target.
Open the goal details and expand any month for coverage and source values.

## Optional example

Install google-api-python-client and google-auth in the collector environment.
Set YT_AUTHORIZED_USER_FILE to a private Google authorized-user JSON file with
YouTube Analytics monetary read access, and GOAL_ID to the destination pillar.
Run from the checkout with the same database variable as above.

```sh
python examples/monthly/youtube.py | python -m claude_discord.console.goal_monthly
```

The example uses YouTube alone and JPY, re-fetches up to twelve months of
daily estimates and skips months with gaps. Run again to pick up reporting
delays. No scheduling or credential provisioning is included.
