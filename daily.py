#!/usr/bin/env python3
"""daily.py: turn the last day of Claude updates into short, plain-language posts.

    python3 daily.py              # write content/YYYY-MM-DD.md and send a notification
    python3 daily.py --hours 48   # look back further
    python3 daily.py --dry-run    # print the prompt instead of calling Claude

Uses the updates watch.py logged to data/new.jsonl. On a day with no updates it
explains the next concept from the list in voice.md instead, so there is a
post every day. Your voice, audience and formats live in voice.md.

Needs ANTHROPIC_API_KEY (pip install anthropic).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from watch import DB_PATH, DATA, ROOT, Item, clip, fetch, post_json, strip_tags

MODEL = "claude-opus-5-5"
CONTENT = ROOT / "content"

SYSTEM = """You write daily posts that explain Claude's most technical features (skills, connectors,
MCP, Claude Code, agents, memory, context) to smart non-technical people, so they can use
them to get far better results. You translate technical release notes into plain English.

Rules:
- Use only facts from the provided updates and from pages you read with web search or
  web fetch. Never invent features, buttons, menus, steps, plans, dates or prices.
  If a detail is unclear, leave it out or point to the help article.
- Decide which updates are worth teaching, following the creator's brief. Technical
  updates are welcome when you can explain what they let a regular person do.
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
    out = {}
    for line in path.read_text().splitlines():
        try:
            it = json.loads(line)
            seen = datetime.strptime(it["first_seen"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except (ValueError, KeyError):
            continue
        if seen >= cutoff:
            it.setdefault("uid", Item(it["source"], it["title"], it["url"]).uid)
            out[it["uid"]] = it
    out = list(out.values())
    # Hot items first, then official sources before community chatter.
    rank = {"platform": 0, "anthropic": 0, "apps": 1, "code": 1, "sdks": 2, "status": 2, "community": 3}
    out.sort(key=lambda i: ("hot" not in i.get("tags", []), rank.get(i["source"], 4)))
    return out


def _featured_db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.execute("CREATE TABLE IF NOT EXISTS featured (uid TEXT PRIMARY KEY, day TEXT)")
    return con


def pick_topic(brief: str) -> str | None:
    """Next concept from voice.md's "Concepts to teach on quiet days" not yet covered."""
    m = re.search(r"^## Concepts to teach on quiet days\s*$(.*?)(?=^## |\Z)", brief, flags=re.M | re.S)
    if not m:
        return None
    topics = [t.strip() for t in re.findall(r"^-\s+(.+)$", m.group(1), flags=re.M)]
    done = {r[0] for r in _featured_db().execute("SELECT uid FROM featured")}
    fresh = [t for t in topics if "topic:" + t not in done]
    return (fresh or topics or [None])[0]  # start over once every topic is covered


def mark_covered(topic: str) -> None:
    con = _featured_db()
    con.execute("INSERT OR REPLACE INTO featured VALUES (?, ?)",
                ("topic:" + topic, datetime.now(timezone.utc).date().isoformat()))
    con.commit()


AUDIENCE = {"everyone": "for everyone", "power_user": "for power users",
            "developer": "for developers", "admin": "for admins"}


def render_digest(updates: list[dict], cards: dict[str, dict]) -> str:
    """Every update, in plain English. Built from the stored cards, so nothing is dropped."""
    if not updates:
        return ""
    groups = {"major": [], "useful": [], "minor": []}
    raw, words = [], {}
    for u in updates:
        c = cards.get(u.get("uid", ""))
        if not c:
            raw.append(u)
            continue
        groups.get(c["importance"], groups["useful"]).append(c)
        for j in c["jargon"]:
            words.setdefault(j["term"].lower(), j)
    out = [f"## Every update, in plain English ({len(updates)})\n"]
    for key, label in (("major", "Big news"), ("useful", "Worth knowing"), ("minor", "Small tweaks")):
        if not groups[key]:
            continue
        out.append(f"### {label}\n")
        for c in groups[key]:
            line = f"- **{c['plain_title']}** ({AUDIENCE[c['audience']]}). {c['what_it_means']}"
            if key != "minor":
                line += f" *Why it matters:* {c['why_it_matters']}"
                if c["how_to_use"]:
                    line += f" *Try it:* {c['how_to_use']}"
            out.append(line + f" [Source]({c['url']})")
        out.append("")
    if raw:
        out.append("### Not simplified yet\n")
        out += [f"- {u['title']} [Source]({u['url']})" for u in raw]
        out.append("")
    if words:
        out.append("### Words to know\n")
        out += [f"- **{j['term']}**: {j['meaning']}" for j in sorted(words.values(), key=lambda j: j["term"].lower())]
        out.append("")
    return "\n".join(out)


def page_context(url: str) -> str:
    """Pull the text of an anthropic.com page so Claude sees the actual announcement."""
    try:
        return clip(strip_tags(fetch(url)), 6000)
    except Exception:
        return ""


def build_prompt(updates: list[dict], topic: str | None, brief: str,
                 cards: dict[str, dict] | None = None) -> str:
    cards = cards or {}
    today = datetime.now(timezone.utc).strftime("%A, %B %d, %Y")
    parts = [f"Today is {today}.\n\n<creator_brief>\n{brief}\n</creator_brief>\n"]
    if updates:
        parts.append(f"<updates count=\"{len(updates)}\">")
        for n, u in enumerate(updates[:150], 1):
            c = cards.get(u.get("uid", ""))
            plain = (f"plain_version: {c['plain_title']}. {c['what_it_means']} "
                     f"(importance: {c['importance']}, audience: {c['audience']})\n") if c else ""
            parts.append(
                f"<update n=\"{n}\" source=\"{u['source']}\" priority=\"{'high' if 'hot' in u.get('tags', []) else 'normal'}\">\n"
                f"title: {u['title']}\nurl: {u['url']}\ndate: {u.get('published', '')}\n"
                f"details: {u.get('summary', '')}\n{plain}</update>")
        parts.append("</updates>")
        # Full text for the top few new pages on anthropic.com (launch posts etc.).
        for u in [u for u in updates if u["source"] == "anthropic"][:3]:
            text = page_context(u["url"])
            if text:
                parts.append(f"<page url=\"{u['url']}\">\n{text}\n</page>")
        parts.append(
            "\nEvery update above is already listed in plain English in a separate digest, so "
            "you don't need to mention all of them. Write today's full posts: pick the 1-3 "
            "updates that teach the most useful idea, "
            "following the brief, and skip the rest. Read the linked docs or help pages before "
            "writing so terms and steps are right. Use community items only to confirm or "
            "explain an official update.")
        if topic:
            parts.append(
                "If none of these updates is worth a post under the brief, explain this concept "
                f"from scratch instead, and start Today's pick with \"Concept post:\":\n<concept>{topic}</concept>")
    else:
        parts.append(
            "There were no new updates in the last day, so write one post that explains this "
            "concept from scratch, following the brief. Read the official docs first so the "
            f"terms and steps are right.\n<concept>{topic}</concept>")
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
    brief = (ROOT / "voice.md").read_text()
    topic = pick_topic(brief)
    if not updates and not topic:
        print("Nothing to write about yet. Run watch.py first.")
        return 0
    cards: dict[str, dict] = {}
    if updates and not args.dry_run:
        import simplify
        simplify.simplify_pending()  # make sure every update has its plain-English card
        cards = simplify.cards_for([u.get("uid", "") for u in updates])
    prompt = build_prompt(updates, topic, brief, cards)
    kind = f"{len(updates)} update(s)" if updates else f"concept: {topic}"
    print(f"Building today's pack from {kind}")

    if args.dry_run:
        print(prompt)
        return 0

    pack = write_pack(prompt)
    day = datetime.now(timezone.utc).date().isoformat()
    CONTENT.mkdir(exist_ok=True)
    out = CONTENT / f"{day}.md"
    header = f"# Claude posts for {day}\n\n_Built from {kind}._\n\n"
    digest = render_digest(updates, cards)
    out.write_text(header + pack + "\n\n" + digest + "\n")
    if topic and (not updates or "concept post:" in pack.lower()):
        mark_covered(topic)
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
