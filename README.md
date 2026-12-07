# AI Contact Centre – Demo

An AI-assisted customer contact centre for a visa and document services company, built for the
BVS Global "AI Automation Lead" assessment. It is a demo, not an official BVS Global service.
**All customers, documents and numbers are made up.**

**Live demo:** https://3-216-245-216.sslip.io

## Try it

**As a customer** (Customer tab):

1. Open the chat and say who you are, for example *"Hi, I'm Maria Santos, BVS-10177"*.
2. Ask about your application, for example *"What's the status?"* or *"Which documents are missing?"*.
3. Send a passport when the assistant asks for it, or ask to *"speak to a person"*.

**As staff** (Staff console tab):

- **Tickets:** every hand-over arrives written up, with team, priority and deadline. Reply, or mark it resolved.
- **Documents:** every upload with its check result.
- **Dashboard:** request volumes, categories and escalations.
- **How it works:** the same overview as this page.

## What it does

- **Chat assistant:** understands the question, finds the customer's application and answers
  status, document and appointment questions straight away.
- **Tickets and routing:** anything the assistant should not answer alone becomes a ticket.
  Written rules choose the team, priority and deadline.
- **Passport checks:** the AI reads an uploaded passport, then rules check expiry, the name
  against the application, and the machine-readable lines. Anything doubtful goes to a person.
- **Emails:** the customer gets an email when a ticket is opened and when it is resolved.

## Architecture

![Architecture diagram](docs/architecture.svg)

| Part | What it uses |
|---|---|
| Website | React, served by Caddy with HTTPS |
| Backend | Python FastAPI: the rules that decide, and the calls to the AI |
| Chat AI | Amazon Bedrock: Nova Lite understands, Nova Pro writes the reply. Ready-made replies if the AI fails |
| Passport reading | Amazon Bedrock (Nova Pro). Files stored in Amazon S3 |
| Data | Amazon RDS PostgreSQL: cases, tickets, documents |
| Emails | n8n workflows, sent through Gmail |
| Monitoring | Amazon CloudWatch: logs, metrics, a dashboard and alarms |
| Hosting | Docker on AWS Lightsail. GitHub Actions tests every push; the server deploys only builds that passed |

The diagram can be edited at [excalidraw.com](https://excalidraw.com): open
[`docs/architecture.excalidraw`](docs/architecture.excalidraw).

## How a request flows

1. **Customer asks** in the chat.
2. **AI reads it:** works out what they want and finds their reference.
3. **Rules decide:** written rules choose the answer or the team. The AI never decides alone.
4. **Answer or ticket:** simple questions are answered straight away. Anything else becomes a
   ticket, and the customer gets an email.
5. **Staff finish it:** staff reply and resolve. The customer is emailed when it is resolved.

## Safeguards

- The AI reads and writes; written rules make every decision.
- Complaints, doubtful documents and failed checks always go to a person.
- Document checks catch mistakes; they do not prove a document is genuine.
- Synthetic data only. Secrets stay on the server, and the app has only the AWS permissions it needs.

## Run it locally

You need Python 3.12 with [uv](https://docs.astral.sh/uv/), and Node.js 22.

```bash
# Backend: http://localhost:8000
cd backend
cp .env.example .env   # then fill in your own settings
uv sync
uv run uvicorn app.main:app --reload

# Frontend: http://localhost:5173 (a second terminal)
cd frontend
npm ci
npm run dev
```

Tests: `cd backend && uv run pytest` and `cd frontend && npm test`.

## Repository layout

```
frontend/    React website: customer help page, chat and staff console
backend/     FastAPI: chat assistant, tickets, documents, metrics
workflows/   n8n email workflows
deploy/      Server setup, Caddy and auto-deploy scripts
infra/aws/   IAM policy, CloudWatch dashboard and alarms
docs/        Design report and the architecture diagram
```

More detail on decisions and trade-offs: [docs/DESIGN.md](docs/DESIGN.md).
