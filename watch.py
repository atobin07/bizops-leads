#!/usr/bin/env python3
"""claude-watch: poll official Claude / Anthropic sources and surface anything new.

Standard library only. Run once per poll (cron / GitHub Actions):

    python3 watch.py              # check every source, report and notify new items
    python3 watch.py --list       # show the most recent items already stored
    python3 watch.py --only code  # check a single source

The first run on an empty database records a baseline and sends no alerts,
so you are not flooded with years of history. Pass --backfill to alert anyway.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sqlite3
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DB_PATH = DATA / "seen.db"
UA = "claude-watch/1.0 (+update monitor)"


@dataclass
class Item:
    source: str          # source key, e.g. "platform"
    title: str
    url: str
    published: str = ""  # free-form date string from the source
    summary: str = ""
    tags: list[str] = field(default_factory=list)

    @property
    def uid(self) -> str:
        # Identity = source + url + title. Edits to the body don't re-alert;
        # a new dated section or version does.
        return hashlib.sha1(f"{self.source}|{self.url}|{self.title}".encode()).hexdigest()


# --------------------------------------------------------------------------- http

def fetch(url: str, timeout: int = 25) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def strip_tags(s: str) -> str:
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def clip(s: str, n: int = 600) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0] + "…"


# ------------------------------------------------------------------------ sources

def src_anthropic_site() -> list[Item]:
    """New pages on anthropic.com: news posts, model launch pages, research, etc."""
    xml = fetch("https://www.anthropic.com/sitemap.xml")
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    items = []
    for u in ET.fromstring(xml).findall("s:url", ns):
        loc = (u.findtext("s:loc", default="", namespaces=ns) or "").strip()
        lastmod = (u.findtext("s:lastmod", default="", namespaces=ns) or "").strip()
        path = loc.replace("https://www.anthropic.com", "").strip("/")
        if not path or path.startswith(("careers/jobs", "legal")):
            continue
        slug = path.split("/")[-1]
        title = slug.replace("-", " ").strip().capitalize()
        section = path.split("/")[0] if "/" in path else "page"
        items.append(Item("anthropic", title, loc, lastmod, "", [section]))
    return items


def _dated_markdown_sections(md: str, heading: str) -> list[tuple[str, str]]:
    """Split markdown on headings like '### November 30, 2026'."""
    parts = re.split(rf"^{heading}\s+(.+?)\s*$", md, flags=re.M)
    return [(parts[i].strip(), parts[i + 1]) for i in range(1, len(parts) - 1, 2)]


def src_platform() -> list[Item]:
    """Claude Platform (API, SDKs, Console) release notes."""
    base = "https://platform.claude.com/docs/en/release-notes/overview"
    md = fetch(base + ".md")
    items = []
    for date, body in _dated_markdown_sections(md, "###"):
        bullets = [b.strip() for b in re.findall(r"^\*\s+(.+)$", body, flags=re.M)]
        for b in bullets:
            text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", b)  # drop link targets
            items.append(Item("platform", clip(text, 140), base, date, clip(text), ["api"]))
    return items


def src_apps() -> list[Item]:
    """Claude apps (claude.ai, desktop, mobile) release notes from the Help Center."""
    url = "https://support.claude.com/en/articles/12138966-release-notes"
    page = fetch(url)
    # Dated sections are h3 headings; month headings are h2.
    parts = re.split(r"<h3[^>]*>(.*?)</h3>", page, flags=re.S)
    items = []
    for i in range(1, len(parts) - 1, 2):
        date = strip_tags(parts[i])
        if not re.search(r"\d{4}", date):
            continue
        body = re.split(r"<h[23][^>]*>", parts[i + 1])[0]
        # A feature title is a paragraph that is entirely bold (no link);
        # the paragraphs after it, up to the next title, are its description.
        title_re = r"<p[^>]*>\s*<(?:b|strong)[^>]*>((?:(?!<a\b).)*?)</(?:b|strong)>\s*</p>"
        chunks = re.split(title_re, body, flags=re.S)
        for j in range(1, len(chunks) - 1, 2):
            title = strip_tags(chunks[j]).rstrip(":")
            desc_html = chunks[j + 1]
            links = re.findall(r'href="(https://support\.claude\.com[^"]+)"', desc_html)
            items.append(Item("apps", title, links[0] if links else url, date,
                              clip(strip_tags(desc_html), 1200), ["claude.ai"]))
    return items


def src_code() -> list[Item]:
    """Claude Code CHANGELOG.md, one item per change, so nothing is summarized away."""
    md = fetch("https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md")
    items = []
    for ver, body in _dated_markdown_sections(md, "##")[:15]:
        for b in re.findall(r"^-\s+(.+)$", body, flags=re.M):
            items.append(Item(
                "code", f"Claude Code {ver}: {clip(b, 140)}",
                "https://code.claude.com/docs/en/changelog", ver, clip(b, 1200), ["claude-code"],
            ))
    return items


def _rss(url: str, source: str, tags: list[str], limit: int = 30) -> list[Item]:
    root = ET.fromstring(fetch(url))
    items = []
    for it in root.iter("item"):
        items.append(Item(
            source, (it.findtext("title") or "").strip(), (it.findtext("link") or "").strip(),
            (it.findtext("pubDate") or "").strip(), clip(strip_tags(it.findtext("description") or "")), tags,
        ))
    atom = "{http://www.w3.org/2005/Atom}"
    for e in root.iter(f"{atom}entry"):
        link = e.find(f"{atom}link")
        items.append(Item(
            source, (e.findtext(f"{atom}title") or "").strip(),
            link.get("href", "") if link is not None else "",
            (e.findtext(f"{atom}updated") or "").strip(),
            clip(strip_tags(e.findtext(f"{atom}content") or e.findtext(f"{atom}summary") or "")), tags,
        ))
    return items[:limit]


def src_sdks() -> list[Item]:
    """New SDK / CLI package versions on PyPI and npm."""
    items = []
    for pkg in ("anthropic", "claude-agent-sdk"):
        try:
            for it in _rss(f"https://pypi.org/rss/project/{pkg}/releases.xml", "sdks", ["pypi"], 5):
                it.title = f"{pkg} {it.title} (PyPI)"
                items.append(it)
        except Exception as e:  # one missing package shouldn't sink the source
            print(f"  ! pypi {pkg}: {e}", file=sys.stderr)
    for pkg in ("@anthropic-ai/claude-code", "@anthropic-ai/sdk", "@anthropic-ai/claude-agent-sdk"):
        try:
            meta = json.loads(fetch(f"https://registry.npmjs.org/{pkg}/latest"))
            v = meta.get("version", "?")
            items.append(Item("sdks", f"{pkg} {v} (npm)", f"https://www.npmjs.com/package/{pkg}/v/{v}",
                              "", meta.get("description", ""), ["npm"]))
        except Exception as e:
            print(f"  ! npm {pkg}: {e}", file=sys.stderr)
    return items


def src_status() -> list[Item]:
    """Incidents on status.claude.com (outages make timely content too)."""
    return _rss("https://status.claude.com/history.rss", "status", ["incident"], 10)


def src_community() -> list[Item]:
    """Early chatter: Hacker News + r/ClaudeAI. Noisier, but often first."""
    items = []
    for url, tag in (
        ("https://hnrss.org/newest?q=Claude+OR+Anthropic&points=20", "hn"),
        ("https://www.reddit.com/r/ClaudeAI/top/.rss?t=day", "reddit"),
    ):
        try:
            items += _rss(url, "community", [tag], 15)
        except Exception as e:
            print(f"  ! {tag}: {e}", file=sys.stderr)
    return items


SOURCES = {
    "anthropic": ("anthropic.com new pages", src_anthropic_site),
    "platform": ("Claude Platform release notes", src_platform),
    "apps": ("Claude apps release notes", src_apps),
    "code": ("Claude Code changelog", src_code),
    "sdks": ("SDK & CLI package releases", src_sdks),
    "status": ("Claude status incidents", src_status),
    "community": ("Hacker News / Reddit", src_community),
}
# Breaking-news priority: these get a louder alert.
HOT_WORDS = re.compile(r"\b(launch|introduc|new model|opus|sonnet|haiku|fable|mythos|available|"
                       r"skill|connector|MCP|plugin|agent|memory|cowork|"
                       r"deprecat|retir|pricing|price|beta|general availability|GA)\b", re.I)


# -------------------------------------------------------------------------- store

def db() -> sqlite3.Connection:
    DATA.mkdir(exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.execute("""CREATE TABLE IF NOT EXISTS items (
        uid TEXT PRIMARY KEY, source TEXT, title TEXT, url TEXT, published TEXT,
        summary TEXT, tags TEXT, hot INTEGER, first_seen TEXT)""")
    return con


def save_new(con: sqlite3.Connection, items: list[Item], now: str) -> list[Item]:
    new = []
    for it in items:
        hot = int(bool(HOT_WORDS.search(it.title + " " + it.summary))) if it.source != "community" else 0
        cur = con.execute(
            "INSERT OR IGNORE INTO items VALUES (?,?,?,?,?,?,?,?,?)",
            (it.uid, it.source, it.title, it.url, it.published, it.summary, json.dumps(it.tags), hot, now),
        )
        if cur.rowcount:
            it.tags = it.tags + (["hot"] if hot else [])
            new.append(it)
    con.commit()
    return new


def export(con: sqlite3.Connection, limit: int = 200) -> None:
    """Write data/feed.json and data/feed.xml (RSS) for dashboards or readers."""
    rows = con.execute(
        "SELECT source,title,url,published,summary,tags,hot,first_seen FROM items "
        "ORDER BY first_seen DESC, rowid DESC LIMIT ?", (limit,)).fetchall()
    feed = [dict(source=r[0], title=r[1], url=r[2], published=r[3], summary=r[4],
                 tags=json.loads(r[5]), hot=bool(r[6]), first_seen=r[7]) for r in rows]
    (DATA / "feed.json").write_text(json.dumps(feed, indent=1, ensure_ascii=False))

    def esc(s: str) -> str:
        return html.escape(s or "", quote=True)
    entries = "".join(
        f"<item><title>{esc('[' + f['source'] + '] ' + f['title'])}</title><link>{esc(f['url'])}</link>"
        f"<guid isPermaLink=\"false\">{hashlib.sha1((f['source'] + f['url'] + f['title']).encode()).hexdigest()}</guid>"
        f"<pubDate>{esc(f['first_seen'])}</pubDate><description>{esc(f['summary'])}</description></item>"
        for f in feed)
    (DATA / "feed.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
        "<title>claude-watch</title><link>https://www.anthropic.com/news</link>"
        f"<description>New Claude updates</description>{entries}</channel></rss>")


# ------------------------------------------------------------------------- notify

def post_json(url: str, payload: dict) -> None:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": UA})
    urllib.request.urlopen(req, timeout=20).read()


def notify(new: list[Item], plain: dict[str, dict] | None = None) -> None:
    """Send alerts to any channel configured through environment variables.

    When plain-English cards exist (see simplify.py), alerts use them instead of the raw text.
    """
    if not new:
        return
    plain = plain or {}
    # Major updates first, then the order they were found.
    order = {"major": 0, "useful": 1, "minor": 2}
    new = sorted(new, key=lambda it: order.get(plain.get(it.uid, {}).get("importance"), 1))
    lines = []
    for it in new[:25]:
        c = plain.get(it.uid)
        hot = "🔥 " if "hot" in it.tags or (c and c["importance"] == "major") else ""
        if c:
            lines.append(f"{hot}{c['plain_title']}\n{c['what_it_means']}\n{it.url}")
        else:
            lines.append(f"{hot}[{it.source}] {it.title}\n{it.url}")
    if len(new) > 25:
        lines.append(f"…and {len(new) - 25} more")
    text = f"claude-watch: {len(new)} new update(s)\n\n" + "\n\n".join(lines)

    targets = {
        "DISCORD_WEBHOOK_URL": lambda u: post_json(u, {"content": text[:1990]}),
        "SLACK_WEBHOOK_URL": lambda u: post_json(u, {"text": text}),
        "GENERIC_WEBHOOK_URL": lambda u: post_json(u, {"items": [it.__dict__ for it in new]}),
    }
    for env, send in targets.items():
        if os.environ.get(env):
            try:
                send(os.environ[env])
            except Exception as e:
                print(f"  ! notify {env}: {e}", file=sys.stderr)
    if os.environ.get("NTFY_TOPIC"):  # free push notifications to your phone via ntfy.sh
        try:
            hot = any("hot" in it.tags for it in new)
            req = urllib.request.Request(
                f"https://ntfy.sh/{os.environ['NTFY_TOPIC']}", data=text[:3900].encode(),
                headers={"Title": f"{len(new)} new Claude update(s)", "Priority": "high" if hot else "default"})
            urllib.request.urlopen(req, timeout=20).read()
        except Exception as e:
            print(f"  ! notify ntfy: {e}", file=sys.stderr)


# --------------------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", choices=SOURCES, action="append", help="check only these sources")
    ap.add_argument("--backfill", action="store_true", help="alert on items even on the first run")
    ap.add_argument("--list", type=int, nargs="?", const=20, help="print the N most recent stored items")
    ap.add_argument("--no-notify", action="store_true")
    ap.add_argument("--no-simplify", action="store_true", help="don't send new updates to Claude")
    args = ap.parse_args()

    con = db()
    if args.list:
        for r in con.execute("SELECT first_seen,source,hot,title,url FROM items "
                             "ORDER BY first_seen DESC, rowid DESC LIMIT ?", (args.list,)):
            print(f"{r[0][:16]}  {'🔥' if r[2] else '  '} [{r[1]}] {r[3]}\n                    {r[4]}")
        return 0

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    all_new: list[Item] = []
    failures = 0
    for key in args.only or SOURCES:
        label, fn = SOURCES[key]
        first_run = con.execute("SELECT 1 FROM items WHERE source=? LIMIT 1", (key,)).fetchone() is None
        t0 = time.time()
        try:
            items = fn()
        except Exception as e:
            failures += 1
            print(f"✗ {label}: {type(e).__name__}: {e}", file=sys.stderr)
            continue
        new = save_new(con, items, now)
        quiet = first_run and not args.backfill
        print(f"✓ {label}: {len(items)} seen, {len(new)} new"
              f"{' (baseline, not alerted)' if quiet and new else ''} [{time.time() - t0:.1f}s]")
        if not quiet:
            all_new += new

    for it in all_new:
        print(f"  {'🔥' if 'hot' in it.tags else '•'} [{it.source}] {it.title}  {it.url}")
    if all_new:
        with open(DATA / "new.jsonl", "a") as f:
            for it in all_new:
                f.write(json.dumps({**it.__dict__, "uid": it.uid, "first_seen": now},
                                   ensure_ascii=False) + "\n")
    export(con)
    plain: dict[str, dict] = {}
    if all_new and os.environ.get("ANTHROPIC_API_KEY") and not args.no_simplify:
        # Strip every new update down to plain English before alerting.
        try:
            import simplify
            simplify.simplify_pending()
            plain = simplify.cards_for([it.uid for it in all_new])
        except Exception as e:
            print(f"  ! simplify: {type(e).__name__}: {e}", file=sys.stderr)
    if not args.no_notify:
        notify(all_new, plain)
    return 1 if failures == len(args.only or SOURCES) else 0


if __name__ == "__main__":
    sys.exit(main())
