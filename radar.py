#!/usr/bin/env python3
"""
📡 Job Radar — watches top tech/AI companies for NEW job titles and openings,
and posts playful bilingual cards to a Telegram channel.

Each card: English title + description + demands + salary (when listed)
           + a tiny Persian summary of what the role is and what it needs.

Runs free on GitHub Actions. Reads public Greenhouse / Ashby / Lever APIs,
diffs against yesterday's snapshot (state.json), no LLM key needed.
"""
import gzip
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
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
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", t, flags=re.S | re.I)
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


USD_TOMAN = int(os.environ.get("USD_TOMAN", "287000"))  # free-market approx, 2026-12-27
FA_DIGITS = str.maketrans("0123456789.", "۰۱۲۳۴۵۶۷۸۹٫")
CITY_FA = {"San Francisco": "سان‌فرانسیسکو", "New York": "نیویورک", "Toronto": "تورنتو",
           "London": "لندن", "Seattle": "سیاتل", "Remote": "ریموت", "Austin": "آستین",
           "Boston": "بوستون", "Chicago": "شیکاگو", "Los Angeles": "لس‌آنجلس",
           "Dublin": "دوبلین", "Singapore": "سنگاپور", "Bangalore": "بنگلور"}


def fa_num(x):
    return f"{x:.1f}".rstrip("0").rstrip(".").translate(FA_DIGITS)


def salary_fa(job):
    """Yearly salary -> approx monthly Toman, short and readable."""
    raw = job["salary"]
    if job.get("iran"):
        return f"حقوق: <b>{esc(raw)}</b>" if raw else "حقوق: اعلام نشده / توافقی"
    if not raw:
        return "حقوق: اعلام نشده"
    nums = [float(n.replace(",", "")) * (1000 if k else 1)
            for n, k in re.findall(r"\$([\d,]+(?:\.\d+)?)(K)?", raw)]
    if not nums:
        return f"حقوق: {esc(raw)}"
    rate = USD_TOMAN * (0.72 if raw.startswith("CA$") else 1)
    lo, hi = min(nums) * rate / 12 / 1e9, max(nums) * rate / 12 / 1e9
    equity = " + سهام" if "equity" in raw.lower() else ""
    usd = raw.split("•")[0].strip()
    return (f"حقوق: ماهانه حدود <b>{fa_num(lo)} تا {fa_num(hi)} میلیارد تومان</b>{equity}\n"
            f"     <i>({esc(usd)} در سال)</i>")


# Signals found in the real posting -> Persian fragments, so no two cards read alike.
SIGNALS = [
    (r"infrastructure", "روی زیرساخت"),
    (r"post-training|fine-tun", "با آموزش و فاین‌تیون مدل‌ها"),
    (r"\bml\b|machine learning", "با مدل‌های ML"),
    (r"security|safety", "با تمرکز روی امنیت"),
    (r"health|medical", "در حوزه‌ی سلامت"),
    (r"financ|banking", "در حوزه‌ی مالی"),
    (r"platform", "روی پلتفرم اصلی"),
    (r"research", "نزدیک تیم پژوهش"),
    (r"production", "برای سیستم‌های واقعی و production"),
    (r"agent", "با ایجنت‌های هوشمند"),
    (r"data", "با داده‌های بزرگ"),
]
ACTIONS = [
    (r"forward deployed", "هوش مصنوعی را داخل محصول مشتری زنده می‌کنی"),
    (r"applied ai|ai architect|solutions architect", "راه‌حل هوش مصنوعی برای مسئله‌های واقعی می‌سازی"),
    (r"agent", "ایجنت‌هایی می‌سازی که خودشان کار انجام می‌دهند"),
    (r"eval", "کیفیت مدل‌ها را با تست‌های دقیق می‌سنجی"),
    (r"ai product|product engineer", "محصول هوش مصنوعی از ایده تا دست کاربر می‌سازی"),
    (r"devrel|developer advocate|developer experience", "به برنامه‌نویس‌ها کمک می‌کنی از ابزار استفاده کنند"),
    (r"inference", "اجرای مدل‌ها را سریع‌تر و ارزان‌تر می‌کنی"),
    (r"post-training|reinforcement", "مدل را بعد از آموزش اصلی باهوش‌تر می‌کنی"),
    (r"machine learning|ml engineer", "مدل یادگیری ماشین را به محصول واقعی می‌رسانی"),
    (r"ai engineer", "قابلیت هوش مصنوعی داخل محصول می‌سازی"),
]


DAY_TO_DAY = [
    (r"design|architect", "طراحی سیستم"),
    (r"build|develop|ship", "ساختن و رساندن محصول به دست کاربر"),
    (r"deploy|production", "بردن سیستم به production"),
    (r"research|experiment", "آزمایش و پژوهش"),
    (r"collaborat|partner|cross-functional", "کار نزدیک با تیم‌های دیگر"),
    (r"customer|client", "صحبت مستقیم با مشتری"),
    (r"mentor|lead", "راهنمایی بقیه‌ی تیم"),
    (r"optimi[sz]e|performance|latency", "بهینه‌سازی سرعت و هزینه"),
    (r"evaluat|benchmark|quality", "سنجیدن کیفیت خروجی مدل"),
    (r"prototype|0.to.1|zero.to.one", "ساختن از صفر"),
]
DOMAINS = [
    (r"financ|banking|buyout|investment", "دنیای مالی و سرمایه‌گذاری"),
    (r"health|medical|clinical", "سلامت و پزشکی"),
    (r"legal|law", "حقوقی و وکالت"),
    (r"security|safety|trust", "امنیت و اعتماد"),
    (r"infrastructure|cloud|gpu|compute", "زیرساخت و پردازش ابری"),
    (r"enterprise", "مشتری‌های سازمانی بزرگ"),
    (r"startup", "استارتاپ‌ها"),
    (r"developer|api|sdk", "ابزار برای برنامه‌نویس‌ها"),
    (r"voice|audio|speech", "صدا و گفتار"),
    (r"video|image|creative", "تصویر و خلاقیت"),
    (r"search|retrieval", "جستجو و بازیابی اطلاعات"),
    (r"code|coding|software engineer", "کدنویسی و مهندسی نرم‌افزار"),
]


def fa_about(job):
    """3 short Persian lines, built from this posting's real signals."""
    text = (job["title"] + " " + job["desc"][:10000]).lower()
    action = next((a for pat, a in ACTIONS if re.search(pat, job["title"], re.I)),
                  "روی محصول‌های بزرگ فناوری کار می‌کنی")
    signals = [fa for pat, fa in SIGNALS if re.search(pat, text)][:2]
    city = next((fa for en, fa in CITY_FA.items() if en.lower() in job["location"].lower()), "")
    where = f"در {job['company']}" + (f"، {city}" if city else "")
    line1 = f"{where}؛ {action}" + (f"، {"، ".join(signals)}" if signals else "") + "."
    head = (job["title"] + " " + job["desc"][:3000]).lower()
    domain = next((d for pat, d in DOMAINS if re.search(pat, head)), "")
    counted = sorted(
        ((len(re.findall(pat, text)) * (0.4 if i < 2 else 1), d)
         for i, (pat, d) in enumerate(DAY_TO_DAY)),
        reverse=True)
    daily = [d for c, d in counted if c > 0][:3]
    line2 = ""
    if domain and daily:
        line2 = f"فضای کاری: {domain}. روزمره‌ات بیشتر {'، '.join(daily)} است."
    elif daily:
        line2 = f"روزمره‌ات بیشتر {'، '.join(daily)} است."
    skills = demands(job).split(", ")[:3]
    line3 = f"اگه {' و '.join(skills)} بلدی و از ساختن چیزهای تازه لذت می‌بری، این نقش برای توئه."
    return "\n".join(x for x in [line1, line2, line3] if x)


def demands_list(job):
    text = job["title"] + " " + job["desc"][:15000]
    found = []
    for sk in SKILLS:
        if re.search(r"(?<![A-Za-z])" + re.escape(sk) + r"(?![A-Za-z])", text, re.I):
            found.append(sk)
    if len(found) < 3:
        for pat, extra in [(r"forward deployed", ["Python/TypeScript", "LLM apps", "ارتباط با مشتری"]),
                           (r"agent", ["Python/TypeScript", "tool calling", "LLM"]),
                           (r"eval", ["Python", "آمار", "LLM"]),
                           (r"applied ai|ai engineer", ["Python", "LLM", "APIs"])]:
            if re.search(pat, job["title"], re.I):
                found += [e for e in extra if e not in found]
                break
    lines = [f"• {sk}" for sk in found[:6]]
    years = re.search(r"(\d+)\+?\s*(?:years|yrs)(?:\s+of)?\s+(?:experience|exp)", text, re.I)
    if years:
        lines.append(f"• تجربه: {years.group(1).translate(FA_DIGITS)}+ سال")
    if re.search(r"ph\.?d", text, re.I):
        lines.append("• مدرک: دکتری امتیاز محسوب می‌شود")
    elif re.search(r"bachelor|master", text, re.I):
        lines.append("• مدرک: کارشناسی یا بالاتر")
    if "remote" in job["location"].lower():
        lines.append("• نوع کار: ریموت")
    elif re.search(r"hybrid", text, re.I):
        lines.append("• نوع کار: هیبریدی")
    elif job["location"]:
        lines.append(f"• محل کار: {job['location']}")
    return "\n".join(lines)


def fa_long(job):
    """Persian description for the collapsed quote. Iran: original Persian text.
    Global: built in Persian from this posting's real signals, no English desc."""
    if job.get("iran"):
        t = re.sub(r"\s+", " ", job["desc"]).strip()
        return t[:900] + ("…" if len(t) > 900 else "")
    lines = [fa_about(job)]
    skills = demands(job).split(", ")[:6]
    if skills:
        lines.append("مهارت‌های اصلی این نقش: " + "، ".join(skills) + ".")
    text = job["title"] + " " + job["desc"][:15000]
    years = re.search(r"(\d+)\+?\s*(?:years|yrs)(?:\s+of)?\s+(?:experience|exp)", text, re.I)
    if years:
        lines.append(f"سابقه‌ی کاری مورد انتظار: {years.group(1).translate(FA_DIGITS)}+ سال.")
    if job["location"]:
        lines.append(f"محل کار: {job['location']}.")
    lines.append("برای جزئیات کامل و ارسال درخواست، از لینک پایین همین پست استفاده کن.")
    return "\n".join(lines)


def salary_short(job):
    raw = job["salary"]
    if job.get("iran"):
        return raw or "حقوق توافقی"
    if not raw:
        return "حقوق اعلام نشده"
    nums = [float(n.replace(",", "")) * (1000 if k else 1)
            for n, k in re.findall(r"\$([\d,]+(?:\.\d+)?)(K)?", raw)]
    if not nums:
        return raw
    rate = USD_TOMAN * (0.72 if raw.startswith("CA$") else 1)
    lo, hi = min(nums) * rate / 12 / 1e9, max(nums) * rate / 12 / 1e9
    return f"ماهانه {fa_num(lo)} تا {fa_num(hi)} میلیارد تومان"


def list_item(job):
    url = esc(urllib.parse.quote(job["url"], safe=":/?&=%"))
    return (f'• <a href="{url}"><b>{esc(job["title"])}</b></a>'
            f' · {esc(job["company"])} · {esc(salary_short(job))}')


def card(job, badge):
    return "\n".join([
        badge,
        "",
        f"<b>{esc(job['title'])}</b>",
        f"شرکت: {esc(job['company'])}" + (f" · محل: {esc(job['location'])}" if job["location"] else ""),
        "",
        salary_fa(job),
        "",
        "<b>چی باید بلد باشی؟</b>",
        esc(demands_list(job)),
        "",
        f"<blockquote expandable>شرح شغل\n{esc(fa_long(job))}</blockquote>",
        "",
        f'<a href="{esc(urllib.parse.quote(job["url"], safe=":/?&=%"))}">مشاهده و اپلای</a>',
    ])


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


def telegram_api(method, payload):
    token = os.environ["TELEGRAM_TOKEN"]
    body = json.dumps(payload).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{method}",
                                 data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            result = json.load(r)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "ignore")[:300]
        raise RuntimeError(f"Telegram {method} failed: HTTP {e.code} {detail}") from None
    if not result.get("ok"):
        raise RuntimeError(f"Telegram {method} failed: {result.get('description', result)}")
    return result["result"]


def verify_destination():
    """Fail loudly instead of silently posting to the wrong chat.

    Dec 30-31 runs were green and committed snapshots, yet no list reached
    the public channel: the old code never checked where it was posting.
    """
    chat = telegram_api("getChat", {"chat_id": os.environ["TELEGRAM_CHAT_ID"]})
    print(f"Telegram destination: type={chat.get('type')} "
          f"title={chat.get('title')!r} username=@{chat.get('username')}")
    if chat.get("type") != "channel":
        raise SystemExit(
            "TELEGRAM_CHAT_ID does not point to a channel "
            f"(type={chat.get('type')}); fix the secret to the channel "
            "username (@futurejobradar) or its numeric -100... id.")
    if not chat.get("username"):
        print("WARNING: channel has no public username; posts will not be "
              "visible at t.me/futurejobradar. Make the channel public "
              "with that username in Telegram channel settings.")
    return chat


def send_telegram(text):
    result = telegram_api("sendMessage", {
        "chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text,
        "parse_mode": "HTML", "disable_web_page_preview": True})
    chat = result.get("chat", {})
    print(f"Posted message_id={result.get('message_id')} to "
          f"{chat.get('type')} @{chat.get('username')}")
    return result


def family(job):
    for pat, _ in ACTIONS:
        if re.search(pat, job["title"], re.I):
            return pat
    return "other"


def pick_diverse(jobs, n=5):
    picked, seen_companies, seen_families = [], set(), set()
    ranked = sorted(jobs, key=score, reverse=True)
    for strict in (True, False):  # first pass: new company AND new role family
        for j in ranked:
            if j in picked or j["company"] in seen_companies:
                continue
            if strict and family(j) in seen_families:
                continue
            picked.append(j); seen_companies.add(j["company"]); seen_families.add(family(j))
            if len(picked) == n:
                return picked
    return picked


IRAN_TITLE = re.compile(
    r"مهندس-هوش-مصنوعی|ai-engineer|ai-platform|machine-learning|ml-engineer|"
    r"data-scientist|llm|agent-engineer|عامل‌محور|هوش-مصنوعی", re.I)
IRAN_BIG = ["دیجی‌کالا", "دیجیکالا", "اسنپ", "تپسی", "دیوار", "کافه‌بازار", "آپارات",
            "بلوبانک", "باسلام", "Digikala", "Snapp", "Tapsi", "Divar", "Cafe Bazaar"]


def fetch_bytes(url):
    url = urllib.parse.quote(url, safe=":/?&=%")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def jobvision_jobs(limit=25):
    """Newest AI roles from JobVision's public sitemap + ad pages."""
    idx = fetch_bytes("https://jobvision.ir/sitemap.xml").decode("utf-8", "ignore")
    candidates = []
    for m in re.findall(r"<loc>([^<]*jobposts[^<]*)</loc>", idx):
        data = gzip.decompress(fetch_bytes(m)).decode("utf-8", "ignore")
        for url in re.findall(r"<loc>(https://jobvision\.ir/jobs/(\d+)/[^<]+)</loc>", data):
            if IRAN_TITLE.search(url[0]):
                candidates.append((int(url[1]), url[0]))
    candidates = sorted(set(candidates), reverse=True)[:limit]
    out = []
    for jid, url in candidates:
        try:
            h = fetch_bytes(url).decode("utf-8", "ignore")
        except Exception:
            continue
        title_m = re.search(r"<title>استخدام (.+?) در (.+?)</title>", h, re.S)
        text = clean_text(h)
        desc = ""
        for marker in ("شرح شغل و وظایف", "شرح موقعیت شغلی", "شرح شغل"):
            i = text.find(marker)
            if i >= 0:
                desc = text[i + len(marker):i + len(marker) + 4000]
                break
        if not desc:
            m = re.search(r'"description":"((?:[^"\\]|\\.){100,})"', h)
            desc = clean_text(json.loads('"' + m.group(1) + '"')) if m else text[:2000]
        sal = re.search(r"(\d[\d,،]*)\s*(?:تا\s*(\d[\d,،]*)\s*)?میلیون تومان", text)
        salary = ""
        if sal:
            salary = "ماهانه " + sal.group(0)
        out.append({"id": f"jobvision:{jid}",
                    "title": html.unescape(title_m.group(1)).strip() if title_m else "AI Engineer",
                    "company": html.unescape(title_m.group(2)).strip() if title_m else "JobVision",
                    "location": "ایران", "url": url, "desc": desc, "salary": salary,
                    "iran": True})
    return out


def jobinja_jobs():
    """Jobinja blocks many non-Iranian networks; try, skip gracefully."""
    try:
        h = fetch_bytes("https://jobinja.ir/jobs?filters%5Bkeywords%5D%5B%5D=AI+Engineer").decode("utf-8", "ignore")
    except Exception:
        return []
    out = []
    for href, title in re.findall(r'href="(/companies/[^"]+/jobs/([^"/]+)[^"]*)"[^>]*>(.*?)</a>', h, re.S):
        t = clean_text(title)
        if t and re.search(r"ai|هوش مصنوعی|llm", t, re.I):
            out.append({"id": f"jobinja:{href}", "title": t, "company": "Jobinja",
                        "location": "ایران", "url": "https://jobinja.ir" + href,
                        "desc": t, "salary": "", "iran": True})
    return out[:15]


def irantalent_jobs(limit=8):
    """IranTalent search page is server-rendered; filter AI slugs, read details."""
    h = fetch_bytes("https://www.irantalent.com/en/jobs?keyword=AI%20Engineer").decode("utf-8", "ignore")
    links = []
    for href in re.findall(r'href="(/en/job/[^"]+)"', h):
        if re.search(r"ai|machine-learning|llm|data-scient", href, re.I) and href not in links:
            links.append(href)
    out = []
    for href in links[:limit]:
        url = "https://www.irantalent.com" + href
        try:
            page = fetch_bytes(url).decode("utf-8", "ignore")
        except Exception:
            continue
        title_m = re.search(r"<title>Apply for (.+?) in ([^<]+?)\s*(?:</title>|\|)", page)
        text = clean_text(page)
        i = text.lower().find("job description")
        desc = text[i + 15:i + 4000] if i >= 0 else text[:2000]
        out.append({"id": "irantalent:" + href.rsplit("/", 1)[-1],
                    "title": html.unescape(title_m.group(1)).strip() if title_m else href.split("/")[3].replace("-", " ").title(),
                    "company": html.unescape(title_m.group(2)).strip() if title_m else "IranTalent",
                    "location": "ایران", "url": url, "desc": desc, "salary": "",
                    "iran": True})
    return out


def snapp_jobs():
    """Snapp's own board (Recruitee public API). Often empty, checked daily."""
    data = json.loads(fetch_bytes("https://snapp.recruitee.com/api/offers/"))
    out = []
    for o in data.get("offers", []):
        if re.search(r"ai|machine learning|llm|data scien", o.get("title", ""), re.I):
            out.append({"id": f"snapp:{o.get('id')}", "title": o["title"],
                        "company": "اسنپ", "location": o.get("location") or "تهران",
                        "url": o.get("careers_url") or "https://snapp.recruitee.com/",
                        "desc": clean_text(o.get("description", "")),
                        "salary": "", "iran": True})
    return out


def jobgasht_jobs(limit=8):
    """JobGasht aggregator search, server-rendered. Carries Snapp/Digikala/Tapsi ads."""
    import urllib.parse as up
    h = fetch_bytes("https://jobgasht.ir/search?q=AI+Engineer").decode("utf-8", "ignore")
    links = []
    for href in re.findall(r'href="(https://jobgasht\.ir/jobs/[^"]+)"', h):
        slug = up.unquote(href)
        if re.search(r"ai|هوش-مصنوعی|llm|machine-learning", slug, re.I) and href not in links:
            links.append(href)
    out = []
    for url in links[:limit]:
        try:
            page = fetch_bytes(url).decode("utf-8", "ignore")
        except Exception:
            continue
        title_m = re.search(r"<title>([^<|]+)", page)
        raw_title = html.unescape(title_m.group(1)).strip() if title_m else "AI Engineer"
        raw_title = re.sub(r"^استخدام\s+", "", raw_title)
        company = "JobGasht"
        slug = up.unquote(url)
        for big in IRAN_BIG:
            if big in slug or big in raw_title:
                company = big
                break
        m = re.search(r"\s(?:در|برای)\s(.+?)(?:\sدر\s|\s[-|]|$)", raw_title)
        if m and company == "JobGasht" and len(m.group(1)) < 40:
            company = m.group(1).strip()
        if m:
            raw_title = raw_title[:m.start()].strip()
        if company in ("تهران", "مشهد", "اصفهان", "شیراز", "کرج", "قم", "خراسان رضوی"):
            company = "JobGasht"
        text = clean_text(page)
        i = text.find("شرح شغل")
        desc = text[i:i + 4000] if i >= 0 else text[:2000]
        jid = re.search(r"-(\d+)$", up.unquote(url))
        out.append({"id": "jobgasht:" + (jid.group(1) if jid else url),
                    "title": raw_title, "company": company, "location": "ایران",
                    "url": url, "desc": desc, "salary": "", "iran": True})
    return out


def iran_jobs():
    jobs = []
    for fn in (jobvision_jobs, irantalent_jobs, jobgasht_jobs, snapp_jobs, jobinja_jobs):
        try:
            jobs += fn()
        except Exception as e:
            print(f"iran source {fn.__name__} skipped: {e}")
    seen, unique = set(), []
    for j in jobs:
        key = (j["title"].lower(), j["company"].lower())
        if key not in seen:
            seen.add(key)
            unique.append(j)
    unique.sort(key=lambda j: 0 if any(b in j["company"] for b in IRAN_BIG) else 1)
    return unique


def main():
    today = datetime.now(ZoneInfo("Asia/Tehran")).date()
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
    iran = iran_jobs()
    print(f"{len(iran)} Iran AI openings (JobVision/Jobinja)")
    all_jobs += iran

    new_jobs = [j for j in all_jobs if j["id"] not in seen_ids]
    new_title_jobs = {}
    for j in all_jobs:
        key = norm_title(j["title"])
        if key not in seen_titles and ENG.search(j["title"]):
            new_title_jobs.setdefault(key, j)

    messages = []
    hot = [j for j in all_jobs if HOT.search(j["title"]) and ENG.search(j["title"])]
    if featured or not seen_ids:
        global_picks = pick_diverse(hot, 8)
        iran_picks = iran[:5]
        heading = "پوزیشن‌های داغ امروز"
    else:
        fresh = [j for j in new_jobs if HOT.search(j["title"])]
        title_jobs = list(new_title_jobs.values())
        global_picks = pick_diverse(title_jobs + [j for j in fresh if j not in title_jobs], 8)
        iran_picks = [j for j in new_jobs if j.get("iran")][:5]
        heading = "پوزیشن‌های تازه‌ی امروز"
    if global_picks or iran_picks:
        lines = [f"<b>Job Radar · {today.isoformat()}</b>", "", f"<b>{heading}:</b>"]
        lines += [list_item(j) for j in global_picks]
        if iran_picks:
            lines += ["", "<b>ایران:</b>"]
            lines += [list_item(j) for j in iran_picks]
        lines += ["", "روی هر عنوان بزن تا آگهی کامل باز شود."]
        messages.append("\n".join(lines))
    else:
        messages.append(
            f"<b>Job Radar · {today.isoformat()}</b>\n\n"
            "امروز پوزیشن تازه‌ای پیدا نشد.")

    if not dry:
        verify_destination()
    for m in messages:
        m = m.replace("—", "·").replace("–", "-")
        if dry:
            print(m + "\n" + "-" * 40)
        else:
            send_telegram(m)
    if not dry:
        # Only mark jobs as seen after Telegram accepted the post, so a
        # failed send does not silently swallow a day of new positions.
        STATE.write_text(json.dumps({
            "seen_ids": sorted({j["id"] for j in all_jobs}),
            "seen_titles": sorted({norm_title(j["title"]) for j in all_jobs}),
            "updated": today.isoformat()}, indent=1))


if __name__ == "__main__":
    main()
