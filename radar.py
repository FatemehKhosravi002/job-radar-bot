#!/usr/bin/env python3
"""
📡 Job Radar — watches top tech/AI companies for NEW job titles and openings,
and posts playful bilingual cards to a Telegram channel.

Each card: English title + description + demands + salary (when listed)
           + a tiny Persian summary of what the role is and what it needs.

Runs free on GitHub Actions. Reads public Greenhouse / Ashby / Lever APIs,
diffs against yesterday's snapshot (state.json), no LLM key needed.
"""
import html
import json
import os
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path

COMPANIES = [
    ("OpenAI", "ashby", "openai"), ("Anthropic", "greenhouse", "anthropic"),
    ("Perplexity", "ashby", "Perplexity"), ("Cohere", "ashby", "cohere"),
    ("Vercel", "greenhouse", "vercel"), ("Databricks", "greenhouse", "databricks"),
    ("Scale AI", "greenhouse", "scaleai"), ("Together AI", "greenhouse", "togetherai"),
    ("LangChain", "ashby", "langchain"), ("Modal", "ashby", "modal"),
    ("ElevenLabs", "ashby", "elevenlabs"), ("Sierra", "ashby", "sierra"),
    ("Decagon", "ashby", "decagon"), ("Harvey", "ashby", "harvey"),
    ("Replit", "ashby", "replit"), ("Lovable", "greenhouse", "lovable"),
    ("Palantir", "lever", "palantir"), ("Figma", "greenhouse", "figma"),
    ("Notion", "ashby", "notion"), ("Linear", "ashby", "linear"),
    ("Ramp", "ashby", "ramp"), ("Stripe", "greenhouse", "stripe"),
    ("Airbnb", "greenhouse", "airbnb"), ("Discord", "greenhouse", "discord"),
    ("Pinterest", "greenhouse", "pinterest"), ("GitLab", "greenhouse", "gitlab"),
    ("Supabase", "ashby", "supabase"),
]

HOT = re.compile(
    r"(forward deployed|applied ai|ai engineer|agent|evals?|llm|"
    r"machine learning|ml engineer|ai product|developer experience|devrel|"
    r"developer advocate|solutions architect|deployment|inference|"
    r"post-training|reinforcement learning|context engineer)", re.I)
ENG = re.compile(r"(engineer|developer|architect|scientist|advocate)", re.I)

SKILLS = ["Python", "TypeScript", "JavaScript", "React", "Go", "Rust", "Java",
          "LLM", "RAG", "MCP", "agents", "evals", "PyTorch", "Kubernetes",
          "AWS", "GCP", "Azure", "SQL", "APIs", "fine-tuning", "embeddings",
          "vector databases", "prompt engineering", "distributed systems"]

# Tiny Persian explainer per role family: (what it is, what it needs)
FA = [
    (r"forward deployed", "مهندسی که کنار مشتری می‌نشیند و هوش مصنوعی را داخل محصول واقعی او پیاده می‌کند",
     "کدنویسی قوی، کار با LLM و توانایی صحبت با مشتری"),
    (r"applied ai|ai architect|solutions architect", "طراحی و ساخت راه‌حل‌های هوش مصنوعی برای مسئله‌های واقعی کسب‌وکار",
     "معماری سیستم، LLM و تجربه‌ی ساخت محصول"),
    (r"agent", "ساخت ایجنت‌های هوش مصنوعی که خودشان کار انجام می‌دهند",
     "Python یا TypeScript، tool calling و طراحی workflow"),
    (r"eval", "سنجیدن کیفیت و امنیت مدل‌های هوش مصنوعی با تست‌های دقیق",
     "آمار، Python و وسواس روی جزئیات"),
    (r"ai product|product engineer", "ساخت محصول با هوش مصنوعی، از ایده تا تجربه‌ی کاربر",
     "فرانت‌اند و بک‌اند، سلیقه‌ی محصول و LLM"),
    (r"devrel|developer advocate|developer experience", "کمک به برنامه‌نویس‌ها برای استفاده از یک ابزار یا پلتفرم",
     "کدنویسی، آموزش دادن و ارتباط خوب"),
    (r"inference", "سریع و ارزان کردن اجرای مدل‌های هوش مصنوعی",
     "سیستم‌های توزیع‌شده و بهینه‌سازی"),
    (r"post-training|reinforcement learning", "آموزش دادن مدل بعد از آموزش اصلی تا باهوش‌تر و امن‌تر شود",
     "یادگیری ماشین عمیق و PyTorch"),
    (r"machine learning|ml engineer", "ساخت و نگه‌داری مدل‌های یادگیری ماشین در محصول واقعی",
     "Python، آمار و تجربه‌ی ML در production"),
    (r"ai engineer", "ساخت قابلیت‌های هوش مصنوعی داخل محصول",
     "LLM، API و مهندسی نرم‌افزار"),
]
FA_DEFAULT = ("یک نقش مهندسی در یک شرکت بزرگ فناوری", "تجربه‌ی مهندسی نرم‌افزار و حل مسئله")

STATE = Path(__file__).with_name("state.json")


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "job-radar-bot"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def clean_text(raw):
    t = raw or ""
    for _ in range(2):  # Greenhouse content is double-escaped HTML
        t = html.unescape(t)
        t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def salary_from_text(t):
    m = re.search(r"\$[\d,]{3,}(?:\.\d+)?\s*(?:-|–|to)\s*\$[\d,]{3,}", t)
    return m.group(0).replace(" ", "") if m else ""


def jobs_for(name, kind, token):
    out = []
    if kind == "greenhouse":
        data = fetch(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true")
        for j in data.get("jobs", []):
            desc = clean_text(j.get("content"))
            out.append({"id": f"gh:{token}:{j['id']}", "title": j["title"].strip(),
                        "location": (j.get("location") or {}).get("name", ""),
                        "url": j.get("absolute_url", ""), "desc": desc,
                        "salary": salary_from_text(desc)})
    elif kind == "ashby":
        data = fetch(f"https://api.ashbyhq.com/posting-api/job-board/{token}?includeCompensation=true")
        for j in data.get("jobs", []):
            comp = (j.get("compensation") or {}).get("compensationTierSummary", "")
            out.append({"id": f"ashby:{token}:{j['id']}", "title": j["title"].strip(),
                        "location": j.get("location", "") or "",
                        "url": j.get("jobUrl", "") or j.get("applyUrl", ""),
                        "desc": clean_text(j.get("descriptionPlain") or j.get("descriptionHtml")),
                        "salary": comp})
    elif kind == "lever":
        data = fetch(f"https://api.lever.co/v0/postings/{token}?mode=json")
        for j in data:
            desc = clean_text(j.get("descriptionPlain") or j.get("description"))
            out.append({"id": f"lever:{token}:{j['id']}", "title": j["text"].strip(),
                        "location": (j.get("categories") or {}).get("location", ""),
                        "url": j.get("hostedUrl", ""), "desc": desc,
                        "salary": salary_from_text(desc)})
    for j in out:
        j["company"] = name
    return out


def norm_title(t):
    t = re.sub(r"\(.*?\)", "", t)
    t = re.sub(r"\b(senior|staff|principal|lead|junior|sr\.?|ii|iii|iv|i)\b", "", t, flags=re.I)
    return re.sub(r"\s+", " ", t).strip(" ,-").lower()


def esc(s):
    return html.escape(s or "")


def demands(job):
    found = []
    text = job["title"] + " " + job["desc"][:15000]
    for s in SKILLS:
        if re.search(r"(?<![A-Za-z])" + re.escape(s) + r"(?![A-Za-z])", text, re.I):
            found.append(s)
    years = re.search(r"(\d+)\+?\s*(?:years|yrs)(?:\s+of)?\s+(?:experience|exp)", text, re.I)
    if len(found) < 3:  # posting was vague; add the family's usual toolkit
        for pat, extra in [(r"forward deployed", ["Python/TypeScript", "LLM apps", "customer-facing"]),
                           (r"agent", ["Python/TypeScript", "tool calling", "LLM"]),
                           (r"eval", ["Python", "statistics", "LLM"]),
                           (r"applied ai|ai engineer", ["Python", "LLM", "APIs"])]:
            if re.search(pat, job["title"], re.I):
                found += [e for e in extra if e not in found]
                break
    parts = found[:6]
    if years:
        parts.append(f"{years.group(1)}+ yrs experience")
    return ", ".join(parts) if parts else "see the full posting"


def short_desc(job):
    t = job["desc"]
    # Skip boilerplate openings, take the first meaty sentences.
    t = re.sub(r"^(about (us|the (role|team|company))[:\s]*)", "", t, flags=re.I)
    sentences = re.split(r"(?<=[.!?])\s+", t)
    good = [s.strip() for s in sentences
            if len(s) > 40 and not re.search(r"(equal opportunity|benefits|401\(k\)|apply now|founded in|headquartered)", s, re.I)]
    role = [s for s in good if re.search(r"\b(you will|you'll|this role|the role|your role|we are looking|responsible for)\b", s, re.I)]
    picked = (role or good)[:2]
    out = " ".join(picked)[:320].strip()
    return out + ("…" if len(out) >= 320 else "")


def fa_summary(job):
    for pat, what, needs in FA:
        if re.search(pat, job["title"], re.I):
            return what, needs
    return FA_DEFAULT


def score(job):
    t = job["title"].lower()
    s = 0
    for pat, pts in [("forward deployed", 100), ("applied ai", 90), ("agent", 85),
                     ("eval", 80), ("ai product", 75), ("ai engineer", 70),
                     ("developer advocate", 65), ("devrel", 65), ("inference", 60),
                     ("post-training", 60), ("machine learning", 50), ("llm", 55)]:
        if pat in t:
            s = max(s, pts)
    if job["salary"]:
        s += 20
    if "remote" in (job["location"] + job["desc"][:500]).lower():
        s += 10
    if re.search(r"\b(manager|director|head of|vp)\b", t):
        s -= 25
    return s


def card(job, badge):
    what, needs = fa_summary(job)
    salary = job["salary"] or "not listed"
    lines = [
        f"📡 {badge}",
        f"<b>{esc(job['title'])}</b>",
        f"🏢 {esc(job['company'])}" + (f" · 📍 {esc(job['location'])}" if job["location"] else ""),
        f"💰 <b>{esc(salary)}</b>",
        "",
        f"🧩 {esc(short_desc(job))}",
        f"🛠 <b>Demands:</b> {esc(demands(job))}",
        "",
        f"🇮🇷 {esc(what)}.",
        f"🎯 نیاز دارد: {esc(needs)}.",
        "",
        f'🔗 <a href="{esc(job["url"])}">Apply / جزئیات کامل</a>',
        "— 📡 <i>Job Radar · @futurejobradar</i>",
    ]
    return "\n".join(lines)


def send_telegram(text):
    token, chat = os.environ["TELEGRAM_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
    body = json.dumps({"chat_id": chat, "text": text, "parse_mode": "HTML",
                       "disable_web_page_preview": True}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage",
                                 data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def pick_diverse(jobs, n=5):
    picked, seen_companies = [], set()
    for j in sorted(jobs, key=score, reverse=True):
        if j["company"] in seen_companies:
            continue
        picked.append(j); seen_companies.add(j["company"])
        if len(picked) == n:
            break
    return picked


def main():
    dry = "--dry-run" in sys.argv
    featured = "--featured" in sys.argv or os.environ.get("FEATURED") == "1"
    state = {"seen_ids": [], "seen_titles": []}
    if STATE.exists():
        state = json.loads(STATE.read_text())
    seen_ids, seen_titles = set(state["seen_ids"]), set(state["seen_titles"])

    all_jobs, errors = [], []
    for name, kind, token in COMPANIES:
        try:
            all_jobs += jobs_for(name, kind, token)
        except Exception as e:
            errors.append(f"{name}: {e}")
    print(f"{len(all_jobs)} openings, errors: {errors}")

    new_jobs = [j for j in all_jobs if j["id"] not in seen_ids]
    new_title_jobs = {}
    for j in all_jobs:
        key = norm_title(j["title"])
        if key not in seen_titles and ENG.search(j["title"]):
            new_title_jobs.setdefault(key, j)

    STATE.write_text(json.dumps({
        "seen_ids": sorted({j["id"] for j in all_jobs}),
        "seen_titles": sorted({norm_title(j["title"]) for j in all_jobs}),
        "updated": date.today().isoformat()}, indent=1))

    messages = []
    if featured or not seen_ids:
        hot = [j for j in all_jobs if HOT.search(j["title"]) and ENG.search(j["title"])]
        messages.append(
            "📡✨ <b>Job Radar — Day One Signals</b>\n\n"
            f"Watching <b>{len(COMPANIES)} top tech/AI companies</b> · {len(all_jobs)} open roles.\n"
            "Here are today's most interesting signals — the titles everyone will want tomorrow. 👇\n\n"
            "🇮🇷 هر روز، شغل‌های تازه و عنوان‌های جدید دنیای فناوری، با خلاصه‌ی فارسی و حقوق.")
        messages += [card(j, "🌟 <b>Featured signal</b>") for j in pick_diverse(hot, 5)]
    else:
        fresh = [j for j in new_jobs if HOT.search(j["title"])]
        title_jobs = list(new_title_jobs.values())
        if title_jobs or fresh:
            messages.append(
                f"📡 <b>Job Radar — {date.today().isoformat()}</b>\n"
                f"🆕 {len(title_jobs)} brand-new titles · 🔥 {len(fresh)} fresh AI openings\n"
                "🇮🇷 سیگنال‌های امروز 👇")
            messages += [card(j, "🆕 <b>Brand-new title!</b>") for j in pick_diverse(title_jobs, 3)]
            rest = [j for j in fresh if j not in title_jobs]
            messages += [card(j, "🔥 <b>Fresh opening</b>") for j in pick_diverse(rest, 3)]
        else:
            messages.append(
                f"📡 <b>Job Radar — {date.today().isoformat()}</b>\n\n"
                f"Quiet sky today ☕ No new titles, no fresh AI openings across "
                f"{len(all_jobs)} watched roles. The radar keeps listening.\n"
                "🇮🇷 امروز آسمان ساکت است؛ رادار همچنان گوش می‌دهد.")

    for m in messages:
        print(m + "\n" + "-" * 40) if dry else print(send_telegram(m)["ok"])


if __name__ == "__main__":
    main()
