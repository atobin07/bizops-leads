# claude-watch

Watches official Claude / Anthropic sources, alerts you the moment something new
appears, and turns each day's updates into a ready-to-post content pack.

## Every update, simplified

`simplify.py` sends **every** new update to Claude (Opus 5.5) and stores a plain-English
card for it: a simple title, what it means, why it matters, the jargon defined, who it's
for (everyone, power users, developers or admins), how important it is, and how to try
it. Nothing is skipped, not even small fixes. Claude Code changes are tracked one by
one, so none get lost inside a version summary.

It runs automatically inside `watch.py` whenever new updates appear and
`ANTHROPIC_API_KEY` is set, so **alerts arrive already in plain English**, biggest news
first. Cards are saved in `data/seen.db` and `data/simplified.json`.

```bash
python3 simplify.py          # simplify anything pending
python3 simplify.py --show   # read the latest cards
```

## Daily content

`daily.py` runs once a day (`.github/workflows/daily-content.yml`, 13:17 UTC). It takes
every update `watch.py` found in the last 24 hours and has Claude (Opus 5.5, reading the
official docs first) write posts that **explain Claude's technical features (skills,
connectors and MCP, Claude Code, agents, memory, context) in plain English** for
non-technical users. Posts are saved to `content/YYYY-MM-DD.md`.

Each day's file ends with **every update in plain English**, grouped into big news,
worth knowing and small tweaks, plus a "Words to know" glossary. The list is assembled
straight from the stored cards, so nothing can drop out.

- Claude picks the 1-3 updates that teach the most useful idea. Technical updates are
  translated, not skipped; only version bumps, bug fixes and admin-only items are dropped.
- Each post covers: the jargon defined, an everyday analogy, what's new, why it gets you
  better results, how to use it, who has it, and a short version for X and Threads.
- On quiet days it teaches the next concept from the list in `voice.md` (skills, MCP,
  context windows, hooks…), never repeating one until the list runs out.

Everything about audience, topics, tone and post format lives in **`voice.md`**,
including an example post and the concept list. Edit it to sound like you.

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
