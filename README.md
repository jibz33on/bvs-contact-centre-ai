# BVS Global – AI Contact Centre Automation (Prototype)

> **Prototype built for the BVS Global "AI Automation Lead" assessment. Not an official BVS Global service.**
> Use **synthetic test documents only** — never upload real identity documents.

An AI-powered customer-support automation platform for a contact centre:

- **AI agent** – answers BVS FAQs, captures customer details, classifies intent, looks up application status, reschedules appointments, requests documents and escalates — in English and Arabic.
- **Ticket automation** – browser-local ticket creation from Python priority and routing decisions. Email delivery and n8n SLA automation remain planned work.
- **Document processing** – passport / visa / Emirates ID upload; Tesseract OCR (MRZ) + Amazon Nova vision → deterministic validation (check digits, cross-checks, expiry) → accept / review / reject.
- **Operational dashboard** – request volume, categories, escalations, common issues, document rejection trends, response time, AI insights.

## Architecture (summary)

React + Vite frontend · FastAPI backend · Amazon Bedrock (Nova Pro / Nova Lite) · Amazon RDS PostgreSQL · Amazon S3 · n8n · Tesseract · CloudWatch · hosted on AWS Lightsail.

Full design, decisions and trade-offs: **[docs/DESIGN.md](docs/DESIGN.md)**

## Repository layout

```
frontend/      React + Vite (customer chat, staff console, dashboard)   — skeleton
backend/       FastAPI (agent, tickets, documents, metrics)             — skeleton
infra/aws/     IAM policy and CloudWatch dashboard definitions
docs/          Design document
```

## Status

- [x] Design agreed
- [x] AWS: RDS PostgreSQL, least-privilege app IAM user, CloudWatch log group + dashboard, S3 public-access block
- [x] Backend skeleton (FastAPI, `GET /api/health`)
- [x] Frontend skeleton (React page showing backend health)
- [ ] Agent, tickets, documents, dashboard
- [ ] Deployment

## Security

Secrets live only in local `.env` files (git-ignored) or server environment variables. See [`backend/.env.example`](backend/.env.example) for the expected settings; new ones are added there as each feature lands.

### Prototype storage and chat behaviour

This demo uses synthetic data. Chat sessions and appointment changes live in backend
memory and reset when the server restarts; sessions also expire after 30 minutes idle.
Tickets and staff activity are stored in this browser's localStorage, not shared
between browsers or devices. Creating a chat ticket does not send an email.

Calm greetings and identity prompts use approved, varied templates; upset or urgent
customers and substantive replies still use Nova wording with Python fact-checking.
Transient failed sends in an established session retry once with the same message ID.
First-message sends are not automatically retried because a lost response can also
lose the newly created session ID; repeating that request could duplicate a handoff.
