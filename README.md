# claude-watch

Watches official Claude / Anthropic sources, alerts you the moment something new
appears, and turns each day's updates into a ready-to-post content pack.

## Daily content

`daily.py` runs once a day (`.github/workflows/daily-content.yml`, 13:17 UTC). It takes
every update `watch.py` found in the last 24 hours and has Claude (Opus 5.5, reading the
help pages first) write **short, plain-language posts for non-technical Claude users**,
saved to `content/YYYY-MM-DD.md`.

- Claude picks the 1-3 updates that help everyday users and skips developer-only ones.
- Each post covers: what's new, why it helps you, a prompt or steps to try it, who has
  it, and a short version under 280 characters for X and Threads.
- On days with nothing useful, it explains an existing Claude feature instead.

Everything about tone, audience, which updates count and the post format lives in
**`voice.md`**, including an example post. Edit it to sound like you.

```bash
pip install anthropic
export ANTHROPIC_API_KEY=...
python3 daily.py             # write today's pack
python3 daily.py --dry-run   # see exactly what gets sent to Claude
python3 daily.py --hours 72  # cover a longer window (e.g. Monday after a weekend)
```

Each pack is one Opus 5.5 call plus a few web searches; roughly $0.10–0.50 a day.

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
`cron` (`*/2 * * * * cd /path/to/repo && python3 watch.py`).

## Adding a source

Write a function that returns a list of `Item(source, title, url, published, summary, tags)`,
then register it in `SOURCES`. Dedupe, storage, feeds and alerts work automatically.
