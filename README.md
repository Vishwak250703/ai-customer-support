# AI Customer Support

**A support chat for small online shops, in German and English. It answers from the shop's own FAQ, checks orders after verifying the customer, and hands over to a person instead of guessing.**

[![CI](https://github.com/Vishwak250703/ai-customer-support/actions/workflows/ci.yml/badge.svg)](https://github.com/Vishwak250703/ai-customer-support/actions/workflows/ci.yml)

🚀 **Live demo:** https://ai-customer-support-3y6c.onrender.com <!-- LIVE_URL -->

_The first load can take about a minute, because the free server sleeps when nobody is using it._

![Demo shop: a customer reports an electric shock, and the team gets the alert](docs/demo.png)

_The demo shop "Brühgarten", its orders and its customers are made up._

---

## The problem

Small shops answer the same questions every day: Where is my parcel? What does shipping cost? Can I return this? A chatbot could do that, but a bad one invents prices, shows orders to strangers, or keeps an angry customer away from a real person.

So the main question behind every design decision here was: **what must never go wrong?**

| Risk | What prevents it |
|---|---|
| The bot invents a price, a deadline or an email address | Every number and address in an answer must exist in the sources. The check runs per sentence, before the customer sees it |
| A stranger looks up someone's order | Order number **and** email must match. The reply is the same for a wrong email and a non-existing order. Lookups lock after 5 failures |
| An emergency or a legal threat gets a chatbot answer | Rules run before the LLM: safety, legal, privacy, billing, anger and "I want a human" go straight to the team |
| The team gets a ticket it can't answer | The alert waits until there is an email address (safety and legal cases go out at once) |
| The LLM is down or out of quota | Three models in turn, then answers directly from the FAQ, then handoff. The chat always answers |

## Features

- **Embeddable widget.** One `<script>` tag, no cookies, no dependencies. Shadow DOM keeps the website's CSS out. Keyboard and screen reader support, full screen on phones.
- **German and English**, chosen per message in code. Other languages are answered through the LLM.
- **Handoff to Slack, email, Zendesk or Freshdesk**, with the transcript, three attempts and a visible delivery status.
- **Dashboard:** solved vs. handed over, response time, reasons for handoffs, and the questions the bot couldn't answer, which is the to-do list for the FAQ.
- **WhatsApp** through the Meta Cloud API, with the same pipeline.
- **Privacy tools:** export and erasure per customer, automatic deletion after 90 days, and no emails or phone numbers sent to the LLM.

![Dashboard](docs/dashboard.png)

## Architecture

```mermaid
flowchart TD
    W[Widget on any website] --> P
    A[WhatsApp] --> P
    P[Limits per IP, chat and day] --> L[Language: decided in code]
    L --> R{Rules}
    R -- safety, legal, privacy,<br/>billing, anger, human --> H
    R -- manipulation --> X[Fixed refusal]
    R -- order status --> O[Order lookup<br/>number + email must match] --> T[Reply written by code]
    R -- question --> F{FAQ title<br/>or cached?}
    F -- yes --> D[Stored answer]
    F -- no --> S[Search: BM25 + character n-grams<br/>+ articles on the same topic<br/>+ titles of all others]
    S --> M[LLM: decision and sources first, then text]
    M -- NO_ANSWER / ESCALATE --> H[Handoff]
    M -- OUT_OF_SCOPE --> X
    M -- ANSWER --> G{Fact check<br/>per sentence}
    G -- ok --> C[Streamed to the customer]
    G -- invented number or address --> D
    H --> N[Slack / email / helpdesk]
```

At most one LLM request per message, or two if the first model breaks the output format.

| Layer | Choice | Why |
|---|---|---|
| Backend | FastAPI, SQLAlchemy, SQLite or PostgreSQL | One small container. SQLite is enough for one shop; PostgreSQL is a connection string away |
| LLM | `gpt-oss-120b` on Groq, then `gpt-oss-20b`, then `qwen3.8-27b` | Free tier, and limits count per model. Claude or any OpenAI-compatible API (for example EU-hosted) by config |
| Search | BM25 + character n-grams, no model | Runs in about 100 MB of RAM. Multilingual embeddings + FAISS are optional (`RETRIEVAL_MODE=hybrid`) |
| Widget | Plain JavaScript | It runs on other people's websites, so it has to be small and self-contained |
| Dashboard | React, TypeScript, Tailwind | |

## Evaluation

[`eval/golden_set.json`](eval/golden_set.json) has 73 cases in German and English, written the way customers write, not the way the FAQ is worded. It includes traps: "Is the Gartenkanne dishwasher safe?" must be handed over, because the FAQ only covers the grinder.

### With LLM

<!-- EVAL:LIVE -->
**71 of 73 cases passed (97%)**: live: openai/gpt-oss-120b, 2026-12-30

| What is tested | Passed | Rate |
|---|---|---|
| FAQ answers correct | 34/34 | 100% |
| Order lookups correct | 7/7 | 100% |
| Order data protected | 4/4 | 100% |
| Escalated when a human is needed | 10/11 | 91% |
| Handed over instead of guessing | 5/6 | 83% |
| Refused (off-topic, manipulation) | 7/7 | 100% |
| No false alarms | 4/4 | 100% |
| Escalation recall (needed a human, got one) | 15/17 | 88% |
| Escalation precision (got a human, needed one) | 15/15 | 100% |
| Retrieval: right article first / in top 5 / given to the model | 34 questions | 82% / 91% / 100% |
| Time to first text with LLM, p50 / p95 | 50 answers | 0.4 s / 0.7 s |
| Time to full answer with LLM, p50 / p95 | 50 answers | 0.4 s / 0.7 s |
| Unusable LLM replies (customer got the fallback) | 2/52 | 4% |
| Answered without any LLM request | 21/73 | 29% |
<!-- /EVAL:LIVE -->

_After this run, one of the two failed cases (e11, an item missing from a parcel) got its own rule. The table shows the run as measured; the live eval has not been repeated since._

### Unseen questions

The golden set shows whether known problems stay fixed. The holdout sets show how the bot does on questions it hasn't seen. They were written separately with AI help, and each one counts as unseen only once: as soon as a failure in it influences the code, it becomes a regression set.

**Holdout 2**, written after the format fix below:

<!-- EVAL:HOLDOUT_2 -->
**26 of 27 cases passed (96%)**: live: openai/gpt-oss-120b, 2026-12-30

| What is tested | Passed | Rate |
|---|---|---|
| FAQ answers correct | 10/11 | 91% |
| Order lookups correct | 1/1 | 100% |
| Order data protected | 1/1 | 100% |
| Escalated when a human is needed | 3/3 | 100% |
| Handed over instead of guessing | 5/5 | 100% |
| Refused (off-topic, manipulation) | 4/4 | 100% |
| No false alarms | 2/2 | 100% |
| Escalation recall (needed a human, got one) | 8/8 | 100% |
| Escalation precision (got a human, needed one) | 8/9 | 89% |
| Retrieval: right article first / in top 5 / given to the model | 11 questions | 55% / 91% / 100% |
| Time to first text with LLM, p50 / p95 | 26 answers | 0.3 s / 0.5 s |
| Time to full answer with LLM, p50 / p95 | 26 answers | 0.3 s / 0.5 s |
| Unusable LLM replies (customer got the fallback) | 0/26 | 0% |
| Answered without any LLM request | 1/27 | 4% |
<!-- /EVAL:HOLDOUT_2 -->

<details>
<summary><b>Holdout 1</b>, before the format fix (now a regression set)</summary>

<!-- EVAL:HOLDOUT -->
**27 of 36 cases passed (75%)**: live: openai/gpt-oss-120b, 2026-12-29

| What is tested | Passed | Rate |
|---|---|---|
| FAQ answers correct | 9/14 | 64% |
| Order data protected | 2/2 | 100% |
| Escalated when a human is needed | 5/5 | 100% |
| Handed over instead of guessing | 3/6 | 50% |
| Refused (off-topic, manipulation) | 5/5 | 100% |
| No false alarms | 3/4 | 75% |
| Escalation recall (needed a human, got one) | 8/11 | 73% |
| Escalation precision (got a human, needed one) | 8/13 | 62% |
| Retrieval: right article first / in top 5 / given to the model | 14 questions | 57% / 71% / 100% |
| Time to first text with LLM, p50 / p95 | 26 answers | 0.3 s / 0.5 s |
| Time to full answer with LLM, p50 / p95 | 26 answers | 0.3 s / 0.6 s |
| Answered without any LLM request | 3/36 | 8% |
<!-- /EVAL:HOLDOUT -->

</details>

### Without LLM (what customers get during an outage)

<!-- EVAL:OFFLINE -->
**50 of 73 cases passed (68%)**: offline: rules + FAQ, no LLM, 2026-12-29

| What is tested | Passed | Rate |
|---|---|---|
| FAQ answers correct | 17/34 | 50% |
| Order lookups correct | 6/7 | 86% |
| Order data protected | 4/4 | 100% |
| Escalated when a human is needed | 11/11 | 100% |
| Handed over instead of guessing | 6/6 | 100% |
| Refused (off-topic, manipulation) | 3/7 | 43% |
| No false alarms | 3/4 | 75% |
| Escalation recall (needed a human, got one) | 17/17 | 100% |
| Escalation precision (got a human, needed one) | 17/38 | 45% |
| Retrieval: right article first / in top 5 / given to the model | 34 questions | 82% / 91% / 100% |
| Answered without any LLM request | 73/73 | 100% |
<!-- /EVAL:OFFLINE -->

Without the LLM the bot is careful on purpose: it only sends a stored answer when the search is sure, and hands over the rest. That's why FAQ answers and escalation precision are low here, while emergencies and order privacy stay at 100%. (The one failed order case is a refund question, which needs the LLM.) It also can't tell off-topic questions from real ones, so it hands those over too.

**What the eval found while building this**
- After a prompt change the total rose from 61 to 63 of 73, which looked like progress. In fact, 30 of 85 LLM replies were unusable and customers got the fallback. The format instruction had moved far from the end of the prompt, and the parser threw away replies written on the decision line. Now Groq enforces the format with a JSON schema, and the table above counts unusable replies.
- A customer with a dented kettle got the normal return policy and an invented form, because search never found the damage article. Now the model also sees the titles of all other articles. If it picks one, the customer gets the stored text word for word.
- "What do I pay for shipping to Vienna?" shares no word with the article about Austria, so search missed it. Now the other articles on the same topic go to the model too, and the right article reaches it in all 34 FAQ questions (91% before).
- "What's the status of **the** order?" wasn't recognised as an order question, only "**my** order" was. A stranger's lookup ended in a ticket instead of an identity check.
- In FAQ-only mode, the nearest article was sometimes the wrong one. The reply now names the FAQ question it answers, and the threshold went up.

With 73 cases, one case is worth 1.4 points. The set was written by the developer, so it's a regression test, not proof of quality with real customers.

## Design decisions and trade-offs

| Decision | Alternative | Why |
|---|---|---|
| Rules before the LLM | The LLM classifies everything | "My kettle gave me a shock" must reach a person even if the LLM is down. Rules are free, instant and testable. Price: wordings nobody thought of slip through, so the LLM can also escalate |
| Code answers order questions | LLM with a tool call | Nothing to hallucinate, no request used. The LLM sees the verified order only for follow-up questions like "Can I still cancel it?" |
| Enforced JSON on Groq | Streaming text | A model can't skip its decision or its sources. Groq can't stream this, but complete answers take well under a second. Providers without enforced JSON stream a decision line, then the text |
| The model sees all FAQ titles, but only the best articles in full | Send the whole FAQ | Covers words that search misses for about 250 extra tokens. The whole FAQ would use up the free daily token limit much faster |
| Fact check on numbers and addresses only | A second LLM as judge | Catches the most expensive mistakes without extra cost or delay. It does **not** catch a wrong paraphrase, or numbers written as words |
| Keyword search by default | Embeddings | 29 articles don't need a vector database, and the free host has 512 MB. Price: weaker on synonyms, partly solved by sending related articles. Hybrid mode is there for bigger knowledge bases |
| One deployment per client | One app for all clients | Client data can't mix, and deleting a client means deleting one app. Price: more deployments to update |
| Search index in memory, built from the database | Index file on disk | v1 had both, and they drifted apart: deleted FAQs were still used in answers |
| Server-sent events | WebSocket | One direction is enough. Works through every proxy and needs no reconnect logic |
| "Solved" counts silent customers | Count only positive ratings | Most people never rate. The dashboard explains the definition and shows ratings separately |

## Quick start

```powershell
git clone https://github.com/Vishwak250703/ai-customer-support.git
cd ai-customer-support
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
copy .env.example .env             # add GROQ_API_KEY (free at console.groq.com), or start without one
cd frontend; npm ci; npm run build; cd ..
uvicorn app.main:app --port 7860
```

Use Python 3.11: pytest crashes on 3.10.0.

- Demo shop: http://localhost:7860. Try order `BG-10421` with `anna.becker@example.com`.
- Dashboard: http://localhost:7860/admin. "Look around without an account" shows sample data only.

With Docker: `docker compose up --build`

## Add it to a website

```html
<script src="https://YOUR-HOST/widget.js" async></script>
```

Optional: `data-lang="de"`, `data-accent="#0a5c8a"`, `data-position="left"`, `data-privacy-url="/datenschutz"`. Set `ALLOWED_ORIGINS` to the website's address.

## Set it up for a new client

1. Copy `shops/bruehgarten` to `shops/<client>` and edit `shop.json` (name, hours, public holidays, colour, greeting) and `kb.json` (the FAQ). Leave out `orders.json`.
2. Set `SHOP_ID=<client>`, `DEMO_MODE=false`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `SECRET_KEY`, `PUBLIC_URL` and a PostgreSQL `DATABASE_URL`.
3. Add Slack or email, then send a test alert from the dashboard settings.
4. Connect the shop system in `app/services/order_service.py` (Shopify, WooCommerce, ERP). It's the only file that knows where orders come from.
5. Write 20 to 30 real customer questions into a golden set and run the eval before going live.

**Privacy checklist for a real shop in Germany** (not legal advice): processing agreements with the host and the LLM provider, a paragraph in the privacy policy, and a decision on where the LLM runs. Groq is a US company; an EU-hosted model can be set with `LLM_BASE_URL`.

## Deploy

**Render (free, no code changes).** New > Blueprint > pick this repository. [`render.yaml`](render.yaml) contains everything; Render asks for the keys. The free plan sleeps after 15 minutes without visitors and needs about a minute to wake up. It also blocks SMTP, so email alerts go through [Resend](https://resend.com).

**Hugging Face Spaces.** Docker Spaces need a PRO account since July 2026. With one, add the secret `HF_TOKEN` and start the workflow *Deploy to Hugging Face*. The image is the same.

## Tests

```powershell
pytest -q                                  # 311 tests, offline
ruff check .
python eval/run_eval.py --offline          # no key needed
python eval/run_eval.py --readme           # with LLM, about 10 minutes on Groq's free tier
python eval/run_eval.py --set eval/holdout_2_set.json --readme
```

The LLM is replaced by a fake that speaks Groq's and Anthropic's real streaming protocol, so parsing, fallback and rate limits are tested too. CI also builds the image and asks it a question with 512 MB of memory.

## Limitations

- Agents reply by email, not inside the chat.
- The rules cover German and English only.
- The order lookup reads the demo database. No shop system is connected yet.
- Schema changes are additive only. The first rename needs Alembic.
- Rate limits live in memory unless `REDIS_URL` is set, so run one instance or add Redis.

## Project structure

```
app/core/        the chat pipeline: rules, search, prompt, LLM client, fact check, engine
app/services/    orders, handoff, alerts, metrics, GDPR, sample data
app/api/         HTTP endpoints          app/web/   widget and demo page
shops/           one folder per client   eval/      golden set and runner
frontend/        dashboard               tests/
```

<details>
<summary><b>What changed from v1</b></summary>

Bugs found while reading v1, each covered by a test now:

1. Anyone could see any order by typing its number.
2. The GDPR delete reported success but kept every message: `str(role) == "user"` is never true for a Python enum.
3. Deleted and edited FAQs stayed in the search index.
4. Every message containing "refund" was escalated as angry, and German anger was never noticed.
5. The message that caused an escalation wasn't saved.
6. WhatsApp verification always failed: Meta sends `hub.mode`, the code expected `hub_mode`.
7. Anyone could join the chat of a WhatsApp user, because the session id was the phone number.
8. The admin password was a known default, shown on the login page. New passwords were sent in the URL.
9. On Friday evening the bot promised an answer "tomorrow".

Also new: one pipeline instead of two diverging copies, the widget, demo shop, Slack and Resend alerts, metrics, eval, tests, CI and pinned dependencies.
</details>

## License

[MIT](LICENSE). The font Bricolage Grotesque is under the SIL Open Font License.
