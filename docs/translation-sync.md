# Translating Relay documentation

Edit English for normal feature and documentation work. All seven locales follow
the same English source, including Japanese. Translation corrections are welcome.
Please keep commands, examples, configuration names and screenshots in sync.

## Coverage

The shared collection contains the [README](../README.md), all five
[guides](guide/), [Goals](goals.md), [merge events](merge-events.md) and
[contributing instructions](../CONTRIBUTING.md). These are the pages with an
existing translation or a localized counterpart. The other technical references,
ADRs, release notes and internal maintenance instructions remain in English.
Localized pages link to them directly. Extend the source list in
[scripts/docs_translation.py](../scripts/docs_translation.py) and the push paths
in the translation workflow together when adding coverage.

## When updates run

1. Routine code changes go through English docs sync. A translation pass compares
   the current documents with the pairs in [translations.json](translations.json).
   It does not infer translation needs from the latest Python diff or release tag.
2. A push to a tracked English page on main requests a pass through the Discord
   webhook when configured. The example Relay installation also checks the
   checkout after upstream changes, on startup and every six hours. This path
   uses the primary frontend and works without Discord. An open translation PR
   takes precedence over creating another one.
3. A translation PR updates the translated files and their source and output
   digests. CI checks a changed manifest against the proposed merge. The daily
   audit fails while main has outstanding translations, even if the request was
   delivered or a PR is waiting. Check the pending pairs, open PRs and the
   service log before retrying. Only the merged files clear the audit.

## Reviewing a batch

From the repository root, run the following command to list outstanding pairs.

```sh
python3 scripts/docs_translation.py pending
```

Read each English source and update the corresponding file in the locale.
Screenshots follow the interface language. When `docs/images/<set>/ja/` has an image with the
same name as the English one (for example `images/guide/ja/goals-console.png` for
`images/guide/en/goals-console.png`), Japanese pages use it. The other locales keep the English
images, because the Console interface is available in English and Japanese only.
Regenerate the guide screenshots with `scripts/docs_screenshots/run.sh` and the README ones with
`scripts/readme_screenshots.cjs`. Both use fictional sample data only.
Use the old source digest to locate the previously translated English version
in Git history when working incrementally. Preserve code blocks exactly.
Adjust relative links and heading fragments for the actual destination.
Record each pair **after** reviewing it. For example, after updating the
French feature guide, run the following commands.

```sh
python3 scripts/docs_translation.py record fr docs/guide/features.md
python3 scripts/docs_translation.py check
```

If an English edit genuinely requires no change to the translation, review the
diff, explain why in the PR and pass `--reviewed-unchanged` to that record command.
The checker validates digests, heading levels, fenced examples and local Markdown
links. It cannot judge meaning or translation quality. Review the actual text.
