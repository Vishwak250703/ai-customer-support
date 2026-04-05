---
title: AI Customer Support
emoji: 🤖
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

# AI Customer Support Automation

> A production-ready AI support chatbot that answers FAQs, detects intent, checks order status, and escalates to human agents — deployable on WhatsApp, your website, Hugging Face Spaces, and Docker.

## Features

| Feature | Details |
|---|---|
| Intent detection | FAQ · order status · complaint · refund · human request |
| RAG knowledge base | Upload PDFs & TXT, add FAQs — all vectorised with FAISS |
| Human handoff | Auto-escalate on low confidence or negative sentiment |
| Conversation memory | Full history per session stored in the database |
| Multilingual | Claude responds in the customer's language automatically |
| WhatsApp | Meta Cloud API webhook integration |
| Admin dashboard | Conversations, handoffs, analytics, KB editor |
| Business hours | Different handling outside working hours |
| Spam detection | Rate limiting + pattern matching |

## Quick Start (Docker)

```bash
# 1. Clone
git clone https://github.com/youruser/ai-customer-support
cd ai-customer-support

# 2. Configure
cp .env.example .env
# Edit .env — set ANTHROPIC_API_KEY at minimum

# 3. Run
docker compose up --build

# Open http://localhost:7860
# Admin panel: http://localhost:7860/admin/login
# Default credentials: admin@example.com / admin123
```

## Local Development (without Docker)

### Backend
```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env

uvicorn app.main:app --reload --port 7860
```

### Frontend
```bash
cd frontend
npm install
npm run dev    # http://localhost:3000 (proxied to :7860)
```

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | ✅ | Your Anthropic API key |
| `SECRET_KEY` | ✅ (prod) | Random secret for JWT signing |
| `ADMIN_EMAIL` | | Admin login email (default: admin@example.com) |
| `ADMIN_PASSWORD` | | Admin login password (default: admin123) |
| `BUSINESS_NAME` | | Your business name shown in the chat |
| `CONFIDENCE_THRESHOLD` | | 0.0–1.0, default 0.70 |
| `WHATSAPP_TOKEN` | | Meta Cloud API token |
| `WHATSAPP_PHONE_ID` | | WhatsApp phone number ID |
| `WHATSAPP_VERIFY_TOKEN` | | Webhook verification token |
| `WHATSAPP_APP_SECRET` | | Meta app secret for webhook signature verification |
| `REDIS_URL` | | Redis URL for rate limiting (e.g. Upstash free tier) |
| `SMTP_HOST` | | SMTP server for handoff email alerts |
| `SMTP_PORT` | | SMTP port (default: 587) |
| `SMTP_USER` | | SMTP username / sender address |
| `SMTP_PASS` | | SMTP password |
| `ALERT_EMAIL` | | Recipient email for handoff notifications |
| `DATABASE_URL` | | SQLite (default) or PostgreSQL |

## WhatsApp Setup

1. Create a Meta App → WhatsApp → Cloud API
2. Set webhook URL: `https://your-domain.com/api/v1/whatsapp/webhook`
3. Set `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_ID`, `WHATSAPP_VERIFY_TOKEN` in `.env`

## Deploy to Hugging Face Spaces

1. Create a new Space on [huggingface.co/spaces](https://huggingface.co/spaces) with **Docker** SDK
2. Add secrets in Space settings: `ANTHROPIC_API_KEY`, `SECRET_KEY`, `ADMIN_PASSWORD`
3. Push this repository to the Space:

```bash
git remote add hf https://huggingface.co/spaces/YOUR_USERNAME/YOUR_SPACE
git push hf main
```

Or use GitHub Actions (configure `HF_TOKEN` and `HF_SPACE` secrets in your GitHub repo).

## API Reference

```
POST   /api/v1/chat/message          Send a chat message (REST)
WS     /api/v1/chat/ws/{session_id}  Real-time WebSocket chat

POST   /api/v1/auth/token            Login → JWT token
GET    /api/v1/auth/me               Current user info

GET    /api/v1/admin/conversations   List conversations
GET    /api/v1/admin/analytics       Analytics summary
GET    /api/v1/admin/handoffs        Pending handoffs

GET    /api/v1/kb/faqs               List FAQs
POST   /api/v1/kb/faqs               Create FAQ
POST   /api/v1/kb/documents/upload   Upload PDF/TXT

GET    /api/v1/whatsapp/webhook      Webhook verification
POST   /api/v1/whatsapp/webhook      Receive WhatsApp messages

GET    /api/docs                     Swagger UI
GET    /health                       Health check
```

## Project Structure

```
ai-customer-support/
├── app/
│   ├── main.py              # FastAPI entry point
│   ├── config.py            # Settings (pydantic-settings)
│   ├── database.py          # SQLAlchemy setup
│   ├── api/                 # Route handlers
│   ├── services/
│   │   ├── ai_engine.py     # Core AI orchestration
│   │   ├── rag_service.py   # FAISS vector search
│   │   ├── intent_detector.py
│   │   ├── handoff_service.py
│   │   └── memory_service.py
│   └── models/              # DB + Pydantic schemas
├── frontend/                # React + Vite + TailwindCSS
│   └── src/
│       ├── components/ChatWidget/
│       └── components/AdminDashboard/
├── data/
│   └── sample_faqs.json     # Pre-loaded demo FAQs
├── Dockerfile               # HF Spaces + Docker compatible
└── docker-compose.yml
```

## Architecture

```
Customer (Web/WhatsApp)
        │
        ▼
   FastAPI Backend
        │
   ┌────┴────────────────────────────┐
   │          AI Engine              │
   │  Intent → RAG → Sentiment →     │
   │  Claude (Anthropic) → Confidence│
   └────┬────────────────────────────┘
        │
   ┌────┴──────────┐
   │  FAISS (RAG)  │ ← Knowledge Base (FAQs + Documents)
   └───────────────┘
        │
   ┌────┴──────────┐
   │   SQLite DB   │ ← Conversations, Messages, Handoffs
   └───────────────┘
```

## License

MIT
