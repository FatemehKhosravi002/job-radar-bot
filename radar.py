#!/usr/bin/env python3
"""
🔭 Job Radar — watches top tech/AI companies for NEW job titles and openings,
and posts a daily digest to a Telegram channel.

Runs free on GitHub Actions. No LLM key needed: it reads the public
Greenhouse / Ashby / Lever job-board APIs, diffs against yesterday's
snapshot (state.json, committed back by the workflow), and reports:
  - brand-new role titles (the early signal of the next hot job)
  - new openings matching AI / agent / software-engineer keywords
"""
import json
import os
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path

# ---------------------------------------------------------------- companies
# (display name, board type, board token) — verified live 2026-12-27.
# Add a company by adding one line; a dead board is skipped, never fatal.
COMPANIES = [
    ("OpenAI", "ashby", "openai"),
    ("Anthropic", "greenhouse", "anthropic"),
    ("Perplexity", "ashby", "Perplexity"),
    ("Cohere", "ashby", "cohere"),
    ("Vercel", "greenhouse", "vercel"),
    ("Databricks", "greenhouse", "databricks"),
    ("Scale AI", "greenhouse", "scaleai"),
    ("Together AI", "greenhouse", "togetherai"),
    ("LangChain", "ashby", "langchain"),
    ("Modal", "ashby", "modal"),
    ("ElevenLabs", "ashby", "elevenlabs"),
    ("Sierra", "ashby", "sierra"),
    ("Decagon", "ashby", "decagon"),
    ("Harvey", "ashby", "harvey"),
    ("Replit", "ashby", "replit"),
    ("Lovable", "greenhouse", "lovable"),
    ("Palantir", "lever", "palantir"),
    ("Figma", "greenhouse", "figma"),
    ("Notion", "ashby", "notion"),
    ("Linear", "ashby", "linear"),
    ("Ramp", "ashby", "ramp"),
    ("Stripe", "greenhouse", "stripe"),
    ("Airbnb", "greenhouse", "airbnb"),
    ("Discord", "greenhouse", "discord"),
    ("Pinterest", "greenhouse", "pinterest"),
    ("GitLab", "greenhouse", "gitlab"),
    ("Supabase", "ashby", "supabase"),
]

# Titles worth shouting about even when the title itself is not brand new.
HOT = re.compile(
    r"(forward deployed|applied ai|ai engineer|agent|evals?|llm|"
    r"machine learning|ml engineer|ai product|developer experience|devrel|"
    r"developer advocate|solutions architect|deployment|inference|"
    r"post-training|reinforcement learning|context engineer)",
    re.I,
)
# Engineering-ish titles, for the "new title" signal.
ENG = re.compile(r"(engineer|developer|architect|scientist|advocate)", re.I)

STATE = Path(__file__).with_name("state.json")


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "job-radar-bot"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def jobs_for(name, kind, token):
    """Return [{id, title, location, url}] for one company."""
    out = []
    if kind == "greenhouse":
        data = fetch(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs")
        for j in data.get("jobs", []):
            out.append({
                "id": f"gh:{token}:{j['id']}",
                "title": j["title"].strip(),
                "location": (j.get("location") or {}).get("name", ""),
                "url": j.get("absolute_url", ""),
            })
    elif kind == "ashby":
        data = fetch(f"https://api.ashbyhq.com/posting-api/job-board/{token}")
        for j in data.get("jobs", []):
            out.append({
                "id": f"ashby:{token}:{j['id']}",
                "title": j["title"].strip(),
                "location": j.get("location", "") or "",
                "url": j.get("jobUrl", "") or j.get("applyUrl", ""),
            })
    elif kind == "lever":
        data = fetch(f"https://api.lever.co/v0/postings/{token}?mode=json")
        for j in data:
            out.append({
                "id": f"lever:{token}:{j['id']}",
                "title": j["text"].strip(),
                "location": (j.get("categories") or {}).get("location", ""),
                "url": j.get("hostedUrl", ""),
            })
    for j in out:
        j["company"] = name
    return out


def norm_title(t):
    """Title without level/location noise, for new-title detection."""
    t = re.sub(r"\(.*?\)", "", t)
    t = re.sub(r"\b(senior|staff|principal|lead|junior|sr\.?|ii|iii|iv|i)\b", "", t, flags=re.I)
    return re.sub(r"\s+", " ", t).strip(" ,-").lower()


def send_telegram(text):
    token = os.environ["TELEGRAM_TOKEN"]
    chat = os.environ["TELEGRAM_CHAT_ID"]  # e.g. @yourchannel
    body = json.dumps({
        "chat_id": chat,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=body, headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def main():
    dry = "--dry-run" in sys.argv
    state = {"seen_ids": [], "seen_titles": []}
    if STATE.exists():
        state = json.loads(STATE.read_text())
    seen_ids, seen_titles = set(state["seen_ids"]), set(state["seen_titles"])
    first_run = not seen_ids

    all_jobs, errors = [], []
    for name, kind, token in COMPANIES:
        try:
            all_jobs += jobs_for(name, kind, token)
        except Exception as e:  # one dead board never kills the radar
            errors.append(f"{name}: {e}")
    print(f"{len(all_jobs)} openings from {len(COMPANIES) - len(errors)} companies; errors: {errors}")

    new_jobs = [j for j in all_jobs if j["id"] not in seen_ids]
    new_titles = {}
    for j in all_jobs:
        key = norm_title(j["title"])
        if key not in seen_titles and ENG.search(j["title"]):
            new_titles.setdefault(key, j)

    # Save tomorrow's baseline.
    STATE.write_text(json.dumps({
        "seen_ids": sorted({j["id"] for j in all_jobs}),
        "seen_titles": sorted({norm_title(j["title"]) for j in all_jobs}),
        "updated": date.today().isoformat(),
    }, indent=1))

    if first_run:
        msg = (
            "🔭 <b>Job Radar is awake!</b>\n\n"
            f"I'm watching <b>{len(COMPANIES)} top tech/AI companies</b> "
            f"({len(all_jobs)} open roles today).\n"
            "Every day I'll post brand-new job titles — the early signal of "
            "the next hot role — and fresh AI/agent openings worth knowing about.\n\n"
            "✨ <i>See the future job before it gets crowded.</i>"
        )
    else:
        hot_new = [j for j in new_jobs if HOT.search(j["title"])]
        # Cap the digest; new titles first, then hottest openings.
        lines = [f"🔭 <b>Job Radar — {date.today().isoformat()}</b>"]
        if new_titles:
            lines.append("\n🆕 <b>Brand-new titles</b> (early signal!):")
            for j in list(new_titles.values())[:10]:
                lines.append(
                    f"• <b>{esc(j['title'])}</b> — {esc(j['company'])}"
                    + (f" · {esc(j['location'])}" if j["location"] else "")
                    + (f'\n  <a href="{esc(j["url"])}">open role</a>' if j["url"] else "")
                )
        if hot_new:
            lines.append("\n🔥 <b>New AI/agent openings:</b>")
            for j in hot_new[:12]:
                lines.append(
                    f"• {esc(j['title'])} — {esc(j['company'])}"
                    + (f" · {esc(j['location'])}" if j["location"] else "")
                    + (f'\n  <a href="{esc(j["url"])}">open role</a>' if j["url"] else "")
                )
        if not new_titles and not hot_new:
            lines.append(
                "\nQuiet day on the radar — no new titles, no fresh AI openings. "
                f"Still watching {len(all_jobs)} roles across {len(COMPANIES)} companies. ☕"
            )
        lines.append("\n✨ <i>See the future job before it gets crowded.</i>")
        msg = "\n".join(lines)

    if dry:
        print(msg)
    else:
        print(send_telegram(msg))


if __name__ == "__main__":
    main()
