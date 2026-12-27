<div align="center">

# 🔭 Job Radar

### See the future job before it gets crowded.

*A tiny daily bot that watches top tech/AI companies for brand-new job titles.*

📡 **Live channel:** [@futurejobradar](https://t.me/futurejobradar) on Telegram

</div>

---

"AI Engineer" was once a strange new title. Then everybody wanted it.

Job Radar exists to catch the *next* one early. Every morning it checks the open roles at **27 top tech/AI companies** — OpenAI, Anthropic, Perplexity, Cohere, Vercel, Databricks, Palantir, Figma, Stripe and friends — and posts a digest to Telegram:

- 🆕 **Brand-new titles** — role names that did not exist yesterday (the early signal!)
- 🔥 **Fresh AI/agent openings** — Forward Deployed, Applied AI, Agent, Evals and friends
- ☕ Quiet days get one honest quiet line

## How it works

1. Reads the public **Greenhouse / Ashby / Lever** job-board APIs — no keys, no scraping drama
2. Diffs today's openings against yesterday's snapshot (`state.json`)
3. Sends the digest to a Telegram channel
4. Commits the new snapshot back, ready for tomorrow

All of it runs **free on GitHub Actions** — no server, no LLM bill.

## Run your own

1. Create a bot with [@BotFather](https://t.me/BotFather) and a Telegram channel; add the bot as a channel admin
2. Fork/clone this repo
3. Add repository secrets: `TELEGRAM_TOKEN` (from BotFather) and `TELEGRAM_CHAT_ID` (e.g. `@yourchannel`)
4. Enable Actions — the workflow in `.github/workflows/daily.yml` runs daily at 07:00 UTC, or trigger it manually

Want different companies? Edit the `COMPANIES` list in `radar.py` — one line each. A dead board is skipped, never fatal.

Test locally without posting:

```bash
python radar.py --dry-run
```

---

<div align="center">

Made with 🔭 by [Bahar](https://github.com/FatemehKhosravi002)

</div>
