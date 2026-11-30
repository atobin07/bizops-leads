# claude-watch

Watches official Claude / Anthropic sources and alerts you the moment something new
appears, so you can publish content while the news is fresh.

## What it watches

| Key | Source | Catches |
|---|---|---|
| `anthropic` | anthropic.com sitemap | New news posts, model launch pages, research, policy pages |
| `platform` | Claude Platform release notes | API features, new models, deprecations, pricing, Console changes |
| `apps` | Claude Help Center release notes | claude.ai, desktop, mobile and Cowork features |
| `code` | Claude Code `CHANGELOG.md` | Every Claude Code version |
| `sdks` | PyPI + npm | New `anthropic`, `@anthropic-ai/sdk`, Claude Code and Agent SDK versions |
| `status` | status.claude.com RSS | Outages and incidents |
| `community` | Hacker News (20+ points) + r/ClaudeAI top of day | Early chatter, leaks, reactions |

Items that mention launches, model names, betas, pricing, deprecations or retirements
are flagged 🔥 and sent as high-priority push notifications.

## Run it

Standard library Python 3.9+, no installs.

```bash
cd claude-watch
python3 watch.py            # check everything; the first run only records a baseline
python3 watch.py --list 20  # show the latest stored items
python3 watch.py --only code --only platform
```

Outputs in `data/`:

- `seen.db`: SQLite of everything seen (dedupe state)
- `new.jsonl`: append-only log of each alert
- `feed.json` / `feed.xml`: the latest 200 items as JSON and RSS (point a reader or your site at it)

## Alerts

Set any of these environment variables (GitHub repo secrets for the scheduled workflow):

- `NTFY_TOPIC`: push to your phone with the free [ntfy](https://ntfy.sh) app. Pick a long random topic name.
- `DISCORD_WEBHOOK_URL`, `SLACK_WEBHOOK_URL`: post to a channel.
- `GENERIC_WEBHOOK_URL`: receive the raw items as JSON (Zapier, Make, n8n, your own API).

## Schedule

`.github/workflows/claude-watch.yml` runs every 10 minutes on GitHub Actions and commits the
updated `data/` folder back to the repo. GitHub's cron can run a few minutes late. For
near-instant alerts, run `watch.py` every 1–2 minutes from any always-on box with
`cron` (`*/2 * * * * cd /path/claude-watch && python3 watch.py`).

## Adding a source

Write a function that returns a list of `Item(source, title, url, published, summary, tags)`,
then register it in `SOURCES`. Dedupe, storage, feeds and alerts work automatically.
