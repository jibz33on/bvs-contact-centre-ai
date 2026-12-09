# Design

How the AI Contact Centre demo is built, and why. For how to try it and run it, see the
[README](../README.md). All customers, documents and numbers in the demo are made up.

## The idea in one line

**The AI reads and writes; written rules decide.** The AI understands what the customer wants
and words the reply. Plain code chooses the answer, the team, the priority and the deadline, so
every decision can be explained and tested.

## How a chat works

1. **Understand:** Amazon Nova Lite reads the message and works out what the customer wants
   (status, missing documents, appointment, complaint, upload, question). Simple messages are
   understood by rules without calling the AI.
2. **Find the case:** the customer gives their name and BVS reference (or name and email).
   Both must match before any case details are shared.
3. **Decide:** written rules pick the answer or open a ticket.
4. **Reply:** Amazon Nova Pro writes the reply from the facts the rules chose. If the AI is
   slow or fails, a ready-made reply is used, so the chat never stops.

Questions about services are answered from a sample FAQ kept in the prompt. Messages in other
languages are handed to a person; replies are in English only for now.

## Tickets

Anything the assistant should not handle alone becomes a ticket: complaints, a request for a
person, new enquiries, failed lookups and passports that need checking.

| Ticket | Team | Priority |
|---|---|---|
| Passport name, number or page mismatch | Visa team | High |
| Passport missing its number | Visa team | Medium |
| Expired or expiring passport, failed check, repeated failed uploads | Front desk | Medium |
| New enquiry, application lookup, general requests | Front desk | Medium |
| Payments | Finance | Medium |
| Complaints | Finance for payments, otherwise the team for that service | High for payments or long delays, otherwise Medium |

Each ticket arrives written up: who, what they asked, why it was routed there and the next
step. Staff reply and resolve it in the staff console, which also flags tickets past their
deadline. n8n sends the customer an email when a ticket is opened and when it is resolved.
For the demo, every customer email goes to one demo inbox so it can be checked.

## Documents

- **Anyone can upload a passport.** The chat asks for a full name, then shows the upload
  button. A customer who also gives their reference has it added to their case; anyone else
  is checked against the name they typed, and never gets a ticket.
- Up to 4 files, 4 pages in total, 10 MB each, PDF, PNG or JPEG. The file's contents are
  checked, not just its name.
- **Passports are checked automatically.** Nova Pro reads the printed fields and the two
  machine-readable lines. Code then checks:
  - the machine-readable lines' check digits, and that they match the printed page
  - the name against the application
  - the passport number is present
  - at least 6 months of validity left
- Results: **Good** (the case stops waiting), **Expired or expiring**, **Needs a person**,
  **Unreadable** (customer asked for a clearer photo) or **Not a passport**.
- Staff see the image next to every field read, each with two labels: whether it matches
  the machine-readable lines (checked by code; "unverified" when their check digits fail)
  and the AI's own estimate (high, medium, low).
- Visa copies and Emirates IDs are saved for staff but not checked automatically yet.
- The checks catch mistakes; they do not prove a document is genuine.

## Architecture

![Architecture diagram](architecture.svg)

| Part | What it uses |
|---|---|
| Website | React, served by Caddy with HTTPS |
| Backend | Python FastAPI: rules, tickets, documents, dashboard |
| AI | Amazon Bedrock: Nova Lite understands, Nova Pro replies and reads passports |
| Data | Amazon RDS PostgreSQL (private; password in Secrets Manager) |
| Files | Amazon S3 (encrypted, HTTPS only, deleted after 30 days) |
| Emails | n8n workflows, sent through Gmail |
| Monitoring | Amazon CloudWatch: logs, AI and document metrics, a dashboard and alarms |
| Hosting | Docker on one AWS Lightsail server. GitHub Actions tests every push; the server deploys only builds that passed |

## Why these choices

- **Amazon Nova, not Claude:** the AWS account is on the Free plan, and Marketplace models
  need a payment card. Nova models work and cost very little.
- **No Textract:** not available on the Free plan.
- **FAQ in the prompt, no search index (RAG):** the sample FAQ is small enough to fit, and a
  managed knowledge base has a high fixed cost. RAG is the upgrade once there are many documents.
- **One server:** simplest to run for a demo. Cases, tickets and documents live in RDS and S3.
  Open chat conversations are kept in the server's memory for 30 minutes; moving them to
  Postgres or Redis (behind the same interface) is the step before running several servers.

## Kept simple for the demo

- **No staff login.** Anyone can open the staff console, and it shows uploaded images and
  every field read in full, so the demo must only be used with sample or specimen passports.
- **Chat only.** No voice calls or live email yet; the dashboard counts chats.
- **No outside tools** such as Slack or a calendar.
- A reset command clears demo activity and restores the demo customers
  (`python -m app.cases.reset_demo`, preview first, `--yes` to reset).

## Next steps for production

- Staff sign-in with roles, so only staff can see documents
- Voice (for example Amazon Connect), email and WhatsApp into the same flow
- Automatic checks for visas and Emirates IDs
- A knowledge base search (RAG) for a large library of answers
- Slack alerts for staff and calendar booking for appointments
- Containers with auto-scaling, a queue for document checks, and Bedrock Guardrails
