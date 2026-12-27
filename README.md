<div align="center">

<img src="assets/logo.png" width="180" alt="Job Radar logo">

# 📡 Job Radar

### See the future job before it gets crowded.

*Attractive, simple, playful — a daily radar for the next hot tech title.*

📡 **Live channel:** [@futurejobradar](https://t.me/futurejobradar) on Telegram

</div>

---

"AI Engineer" was once a strange new title. Then everybody wanted it.

Job Radar catches the *next* one early. Every morning it checks the open roles at **27 top tech/AI companies** — OpenAI, Anthropic, Perplexity, Cohere, Vercel, Databricks, Palantir, Figma, Stripe and friends — and posts playful bilingual cards to Telegram:

> 🔭 🌟 **Featured signal**
> **Forward Deployed Software Engineer**
> 🏢 OpenAI · 📍 San Francisco
> 💰 ماهانه حدود **۴٫۴ تا ۷٫۸ میلیارد تومان** + سهام *($185K–$325K در سال)*
> 🛠 APIs · Python/TypeScript · LLM apps
> 🇮🇷 در OpenAI، سان‌فرانسیسکو؛ هوش مصنوعی را داخل محصول مشتری زنده می‌کنی.
> 🔗 جزئیات و اپلای

- 🆕 **Brand-new titles** — role names that did not exist yesterday (the early signal!)
- 🔥 **Fresh AI/agent openings** — Forward Deployed, Applied AI, Agent, Evals and friends
- 💰 Salary converted to **monthly Toman** (approx., free-market rate), honest "اعلام نشده" when not listed
- 🇮🇷 A tiny Persian summary on every card
- ☕ Quiet days get one honest quiet line

## How it works

1. Reads the public **Greenhouse / Ashby / Lever** job-board APIs — no keys, no scraping drama
2. Diffs today's openings against yesterday's snapshot (`state.json`)
3. Builds the cards (description, demands, salary, Persian summary) and sends them to Telegram
4. Commits the new snapshot back, ready for tomorrow

All of it runs **free on GitHub Actions** — no server, no LLM bill.

## Run your own

1. Create a bot with [@BotFather](https://t.me/BotFather) and a Telegram channel; add the bot as a channel admin
2. Fork/clone this repo
3. Add repository secrets: `TELEGRAM_TOKEN` (from BotFather) and `TELEGRAM_CHAT_ID` (e.g. `@yourchannel`)
4. Enable Actions — daily at 07:00 UTC, or trigger manually (tick **featured** for a Day-One style post)

Want different companies? Edit the `COMPANIES` list in `radar.py` — one line each. A dead board is skipped, never fatal.

```bash
python radar.py --dry-run --featured   # preview cards without posting
```

---

<div align="center">

Made with 📡 by [Bahar](https://github.com/FatemehKhosravi002) · *See the future job before it gets crowded.*

</div>
