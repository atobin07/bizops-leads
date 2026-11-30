#!/usr/bin/env python3
"""daily.py: turn the last day of Claude updates into short, plain-language posts.

    python3 daily.py              # write content/YYYY-MM-DD.md and send a notification
    python3 daily.py --hours 48   # look back further
    python3 daily.py --dry-run    # print the prompt instead of calling Claude

Uses the updates watch.py logged to data/new.jsonl. On a day with no updates it
picks an older Claude app feature from data/seen.db to explain instead, so
there is a post every day. Your voice, audience and formats live in voice.md.

Needs ANTHROPIC_API_KEY (pip install anthropic).
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from watch import DB_PATH, DATA, ROOT, clip, fetch, post_json, strip_tags

MODEL = "claude-opus-5-5"
CONTENT = ROOT / "content"

SYSTEM = """You write daily posts that help non-technical people get better results from Claude.
You are the bridge between Anthropic's technical release notes and everyday users.

Rules:
- Use only facts from the provided updates and from pages you read with web search or
  web fetch. Never invent features, buttons, menus, steps, plans, dates or prices.
  If a detail is unclear, leave it out or point to the help article.
- Decide which updates actually help an everyday user, following the creator's brief.
  Most developer-only updates should be skipped.
- Follow the creator's brief exactly for reading level, tone and post format.
- Output GitHub-flavored Markdown only, in this order:
  1. "## Today's pick" - one sentence on which update(s) you chose and why.
  2. The posts, one per chosen update, in the brief's format.
  3. "## Skipped" - a one-line list of updates you left out and why (e.g. "developer only").
  4. "## Sources" - the URLs you relied on."""


def recent_updates(hours: int) -> list[dict]:
    path = DATA / "new.jsonl"
    if not path.exists():
        return []
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    out = []
    for line in path.read_text().splitlines():
        try:
            it = json.loads(line)
            seen = datetime.strptime(it["first_seen"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except (ValueError, KeyError):
            continue
        if seen >= cutoff:
            out.append(it)
    # Hot items first, then official sources before community chatter.
    rank = {"platform": 0, "anthropic": 0, "apps": 1, "code": 1, "sdks": 2, "status": 2, "community": 3}
    out.sort(key=lambda i: ("hot" not in i.get("tags", []), rank.get(i["source"], 4)))
    return out


def pick_spotlight() -> dict | None:
    """A notable older feature that hasn't been covered yet (for quiet days)."""
    con = sqlite3.connect(DB_PATH)
    con.execute("CREATE TABLE IF NOT EXISTS featured (uid TEXT PRIMARY KEY, day TEXT)")
    row = con.execute(
        "SELECT uid, source, title, url, published, summary FROM items "
        "WHERE source='apps' AND uid NOT IN (SELECT uid FROM featured) "
        "ORDER BY rowid LIMIT 1 OFFSET "
        "(ABS(RANDOM()) % MAX(1, (SELECT COUNT(*) FROM items WHERE source='apps') / 3))").fetchone()
    if not row:
        return None
    con.execute("INSERT OR IGNORE INTO featured VALUES (?, ?)",
                (row[0], datetime.now(timezone.utc).date().isoformat()))
    con.commit()
    return dict(zip(("uid", "source", "title", "url", "published", "summary"), row))


def page_context(url: str) -> str:
    """Pull the text of an anthropic.com page so Claude sees the actual announcement."""
    try:
        return clip(strip_tags(fetch(url)), 6000)
    except Exception:
        return ""


def build_prompt(updates: list[dict], spotlight: dict | None, brief: str) -> str:
    today = datetime.now(timezone.utc).strftime("%A, %B %d, %Y")
    parts = [f"Today is {today}.\n\n<creator_brief>\n{brief}\n</creator_brief>\n"]
    if updates:
        parts.append(f"<updates count=\"{len(updates)}\">")
        for n, u in enumerate(updates[:30], 1):
            parts.append(
                f"<update n=\"{n}\" source=\"{u['source']}\" priority=\"{'high' if 'hot' in u.get('tags', []) else 'normal'}\">\n"
                f"title: {u['title']}\nurl: {u['url']}\ndate: {u.get('published', '')}\n"
                f"details: {u.get('summary', '')}\n</update>")
        parts.append("</updates>")
        # Full text for the top few new pages on anthropic.com (launch posts etc.).
        for u in [u for u in updates if u["source"] == "anthropic"][:3]:
            text = page_context(u["url"])
            if text:
                parts.append(f"<page url=\"{u['url']}\">\n{text}\n</page>")
        parts.append(
            "\nWrite today's posts. Pick the 1-3 updates that most help an everyday user and "
            "skip the rest. Read the linked help pages before writing so the steps are right. "
            "Skip community items unless they confirm or explain an official update.")
        if spotlight:
            parts.append(
                "If none of these updates helps an everyday user, write one post about this "
                "existing feature instead, and say so in Today's pick:\n"
                f"<backup_feature>\ntitle: {spotlight['title']}\nurl: {spotlight['url']}\n"
                f"date: {spotlight['published']}\ndetails: {spotlight['summary']}\n</backup_feature>")
    else:
        parts.append(
            "There were no new updates in the last day, so write one post about this existing "
            "feature, which many people still don't know about. Read its help page first so "
            "the steps are right.\n"
            f"<feature source=\"{spotlight['source']}\">\ntitle: {spotlight['title']}\n"
            f"url: {spotlight['url']}\ndate: {spotlight['published']}\n"
            f"details: {spotlight['summary']}\n</feature>")
    return "\n".join(parts)


def write_pack(prompt: str) -> str:
    import anthropic

    client = anthropic.Anthropic()
    with client.beta.messages.stream(
        model=MODEL,
        max_tokens=32000,
        system=SYSTEM,
        output_config={"effort": "high"},
        tools=[{"type": "web_search_20260209", "name": "web_search", "max_uses": 6},
               {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 6}],
        # If a safety classifier declines, retry on a suitable fallback model automatically.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        msg = stream.get_final_message()

    if msg.stop_reason == "refusal":
        raise RuntimeError(f"Claude declined: {getattr(msg.stop_details, 'explanation', '')}")
    if msg.stop_reason == "max_tokens":
        print("  ! response hit max_tokens; the pack may be cut off", file=sys.stderr)
    # The final answer comes after any search steps; keep text from the last
    # text run so search narration doesn't leak into the pack.
    text_blocks = [b.text for b in msg.content if b.type == "text"]
    full = "".join(text_blocks).strip()
    start = full.find("## Today's pick")
    return full[start:] if start > 0 else full


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hours", type=int, default=24)
    ap.add_argument("--dry-run", action="store_true", help="print the prompt, don't call Claude")
    ap.add_argument("--no-notify", action="store_true")
    args = ap.parse_args()

    updates = recent_updates(args.hours)
    spotlight = pick_spotlight()
    if not updates and not spotlight:
        print("Nothing to write about yet. Run watch.py first.")
        return 0
    brief = (ROOT / "voice.md").read_text()
    prompt = build_prompt(updates, spotlight, brief)
    kind = f"{len(updates)} update(s)" if updates else f"spotlight: {spotlight['title']}"
    print(f"Building today's pack from {kind}")

    if args.dry_run:
        print(prompt)
        return 0

    pack = write_pack(prompt)
    day = datetime.now(timezone.utc).date().isoformat()
    CONTENT.mkdir(exist_ok=True)
    out = CONTENT / f"{day}.md"
    header = f"# Claude posts for {day}\n\n_Built from {kind}._\n\n"
    out.write_text(header + pack + "\n")
    print(f"Wrote {out.relative_to(ROOT)}")

    if not args.no_notify:
        repo = os.environ.get("GITHUB_REPOSITORY")
        link = f"https://github.com/{repo}/blob/main/content/{day}.md" if repo else str(out)
        note = f"Today's Claude posts are ready ({kind}).\n{link}\n\n{clip(pack, 1500)}"
        for env, body in (("DISCORD_WEBHOOK_URL", {"content": note[:1990]}),
                          ("SLACK_WEBHOOK_URL", {"text": note})):
            if os.environ.get(env):
                try:
                    post_json(os.environ[env], body)
                except Exception as e:
                    print(f"  ! notify {env}: {e}", file=sys.stderr)
        if os.environ.get("NTFY_TOPIC"):
            import urllib.request
            try:
                urllib.request.urlopen(urllib.request.Request(
                    f"https://ntfy.sh/{os.environ['NTFY_TOPIC']}", data=note[:3900].encode(),
                    headers={"Title": "Daily Claude posts", "Click": link}), timeout=20).read()
            except Exception as e:
                print(f"  ! notify ntfy: {e}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
