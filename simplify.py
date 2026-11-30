#!/usr/bin/env python3
"""simplify.py: strip every new update down to plain English.

Every update watch.py logs to data/new.jsonl goes through Claude once and comes back
as a simple card: a plain title, what it means, why it matters, the jargon defined,
who it's for and how to use it. Cards are stored in data/seen.db (table "simple")
and exported to data/simplified.json.

    python3 simplify.py          # simplify anything not yet simplified
    python3 simplify.py --show   # print the latest cards

watch.py runs this automatically after each check when ANTHROPIC_API_KEY is set.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone

from watch import DATA, DB_PATH, ROOT

MODEL = "claude-opus-5-5"
BATCH = 25

SYSTEM = """You translate Claude and Anthropic release notes into plain English for smart people
who aren't technical. You will get a batch of updates. Return one card for EVERY update,
in the same order, with the same id. Never skip one, even a tiny bug fix.

Card rules:
- plain_title: what changed, in under 12 everyday words. No jargon, no version numbers.
- what_it_means: 1-2 short sentences a 12-year-old would follow.
- why_it_matters: 1 sentence on how it helps someone get better results from Claude.
  For changes only developers or admins notice, say who it helps and why, plainly.
- jargon: every technical term in the original that a non-technical reader might not
  know, each with a one-sentence plain meaning. Empty list if none.
- audience: "everyone" (any Claude user), "power_user" (people using skills, connectors,
  projects, Claude Code, Cowork), "developer" (people writing code against the API),
  or "admin" (people managing a company's Claude account).
- importance: "major" (new model, new capability, big launch), "useful" (a real
  improvement worth knowing), or "minor" (small fix or tweak).
- how_to_use: 1-2 concrete sentences on how to try it, only if the update says enough
  to know. Otherwise an empty string. Never invent buttons, menus or commands.
- Use only facts in the update. Don't add features, dates, plans or prices.

The creator's full style brief follows. Match its tone and its jargon translations.
"""

CARD = {
    "type": "object",
    "properties": {
        "id": {"type": "integer"},
        "plain_title": {"type": "string"},
        "what_it_means": {"type": "string"},
        "why_it_matters": {"type": "string"},
        "jargon": {"type": "array", "items": {
            "type": "object",
            "properties": {"term": {"type": "string"}, "meaning": {"type": "string"}},
            "required": ["term", "meaning"], "additionalProperties": False}},
        "audience": {"type": "string", "enum": ["everyone", "power_user", "developer", "admin"]},
        "importance": {"type": "string", "enum": ["major", "useful", "minor"]},
        "how_to_use": {"type": "string"},
    },
    "required": ["id", "plain_title", "what_it_means", "why_it_matters", "jargon",
                 "audience", "importance", "how_to_use"],
    "additionalProperties": False,
}
SCHEMA = {"type": "object", "properties": {"cards": {"type": "array", "items": CARD}},
          "required": ["cards"], "additionalProperties": False}


def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.execute("CREATE TABLE IF NOT EXISTS simple (uid TEXT PRIMARY KEY, card TEXT, made TEXT)")
    return con


def logged_updates() -> list[dict]:
    path = DATA / "new.jsonl"
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        try:
            it = json.loads(line)
        except ValueError:
            continue
        if it.get("uid"):
            out.append(it)
    return out


def cards_for(uids: list[str]) -> dict[str, dict]:
    con = db()
    rows = con.execute(f"SELECT uid, card FROM simple WHERE uid IN ({','.join('?' * len(uids))})",
                       uids).fetchall() if uids else []
    return {u: json.loads(c) for u, c in rows}


def _call(batch: list[dict], brief: str) -> list[dict]:
    import anthropic

    lines = []
    for n, u in enumerate(batch):
        lines.append(f"<update id=\"{n}\" source=\"{u['source']}\">\ntitle: {u['title']}\n"
                     f"details: {u.get('summary', '')}\nurl: {u['url']}\n</update>")
    client = anthropic.Anthropic()
    with client.beta.messages.stream(
        model=MODEL,
        max_tokens=64000,
        # The brief is the same on every call, so cache it.
        system=[{"type": "text", "text": SYSTEM + "\n<creator_brief>\n" + brief + "\n</creator_brief>",
                 "cache_control": {"type": "ephemeral"}}],
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": "Simplify every one of these updates:\n\n" + "\n".join(lines)}],
    ) as stream:
        msg = stream.get_final_message()
    if msg.stop_reason == "refusal":
        raise RuntimeError("Claude declined this batch")
    if msg.stop_reason == "max_tokens":
        raise RuntimeError("batch too large: hit max_tokens")
    text = next(b.text for b in msg.content if b.type == "text")
    return json.loads(text)["cards"]


def simplify_pending(verbose: bool = True) -> int:
    """Simplify every logged update that has no card yet. Returns how many were made."""
    updates = logged_updates()
    have = cards_for([u["uid"] for u in updates])
    todo = [u for u in updates if u["uid"] not in have]
    # De-duplicate (the same item can be logged twice across backfills).
    todo = list({u["uid"]: u for u in todo}.values())
    if not todo:
        return 0
    brief = (ROOT / "voice.md").read_text()
    con = db()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    made = 0
    for i in range(0, len(todo), BATCH):
        batch = todo[i:i + BATCH]
        try:
            cards = _call(batch, brief)
        except Exception as e:
            print(f"  ! simplify batch {i // BATCH + 1}: {type(e).__name__}: {e}", file=sys.stderr)
            continue
        by_id = {c["id"]: c for c in cards}
        for n, u in enumerate(batch):
            card = by_id.get(n)
            if not card:
                print(f"  ! no card returned for: {u['title'][:80]}", file=sys.stderr)
                continue
            card.pop("id", None)
            card.update(source=u["source"], url=u["url"], original_title=u["title"],
                        first_seen=u.get("first_seen", now))
            con.execute("INSERT OR REPLACE INTO simple VALUES (?, ?, ?)",
                        (u["uid"], json.dumps(card, ensure_ascii=False), now))
            made += 1
        con.commit()
    export(con)
    if verbose:
        print(f"✓ simplified {made} of {len(todo)} update(s)")
    return made


def export(con: sqlite3.Connection, limit: int = 300) -> None:
    rows = con.execute("SELECT card FROM simple ORDER BY made DESC, rowid DESC LIMIT ?", (limit,))
    (DATA / "simplified.json").write_text(
        json.dumps([json.loads(r[0]) for r in rows], indent=1, ensure_ascii=False))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--show", type=int, nargs="?", const=10, help="print the N latest cards")
    args = ap.parse_args()
    if args.show:
        for r in db().execute("SELECT card FROM simple ORDER BY made DESC, rowid DESC LIMIT ?", (args.show,)):
            c = json.loads(r[0])
            print(f"[{c['importance']}/{c['audience']}] {c['plain_title']}\n  {c['what_it_means']}\n"
                  f"  Why: {c['why_it_matters']}\n  {c['url']}\n")
        return 0
    simplify_pending()
    return 0


if __name__ == "__main__":
    sys.exit(main())
