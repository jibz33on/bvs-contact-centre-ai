# BVS Global – AI Contact Centre Automation Prototype
## Design Report v3 (for external review)

**Date:** 2026-12-03 · **Status:** design agreed; some infrastructure set up; application code not started
**Purpose of this document:** a complete, self-contained summary of the assignment, the decisions made so far, what was tested on the real AWS account, and the proposed design, so a reviewer can challenge it.

Labels: **[PDF]** from the assignment · **[LIVE]** tested on the real account · **[REC]** engineering recommendation · **[OPEN]** not yet decided

---

## 1. The assignment (summary of the PDF)

BVS Global (verification, attestation, visa, immigration and BPO services; offices in the UAE, GCC, Egypt and India) asks for a **working prototype of an AI-powered contact-centre automation system** that handles enquiries from chat or phone and reduces manual work. [PDF]

**Required capabilities:** conversational AI agent, workflow automation, intelligent document processing, AI-based decision making, system integrations, operational optimisation.

**Business scenario:** customers ask about visa application status, missing documents, appointment rescheduling, complaint escalation and general enquiries. Staff currently do this by hand: answering, verifying documents, creating tickets, updating the CRM, routing cases and sending status updates.

**Project requirements**
1. **AI chatbot/agent:** acknowledge queries, capture customer details, identify intent, classify queries, give automated responses, escalate unresolved queries, handle FAQs.
2. **Ticket automation:** auto-create a ticket, categorise priority using AI, assign a department/team, trigger an acknowledgement email/message, create an escalation workflow.
3. **Document processing:** allow upload of one document (passport, visa copy or Emirates ID); extract key fields; validate missing fields; flag invalid/missing documents; display extracted info (example passport fields: name, passport number, nationality, expiry).
4. **AI-based operational dashboard:** number of requests, query categories, escalated tickets, most common issues, document rejection trends, average response time (mock data allowed).
5. **Architecture & scalability:** explain the architecture, APIs/integrations, scalability, security and future AI enhancements.

**Deliverables:** working demo, demo video/presentation, source, architecture/workflow explanation.
**Weighting:** end-to-end solution 30%, AI & automation 25%, business understanding 15%, workflow design 10%, innovation & scalability 10%, presentation 10%.
**Notes in the PDF:** "practicality over perfection"; use AI APIs and automation platforms creatively.

**Constraints on our side:** 4 days to deliver; AWS account on the **AWS Free plan** (credits only, about $50 remaining); low cost; public demo URL wanted.

---

## 2. Design in one paragraph

One web app (customer chat plus staff console) on one **FastAPI** backend, hosted on **one AWS Lightsail server** with HTTPS, and a managed **Amazon RDS PostgreSQL** database. The chatbot is an **AI agent (Amazon Nova Pro on Bedrock) with tools**: it answers from a BVS FAQ built from bvsglobal.com, looks up mock application status, reschedules appointments, requests document uploads, and creates/escalates tickets. Replies are multilingual (English + Arabic, Hindi if it tests well). **Documents** are read by two independent readers: **Tesseract OCR** reads the MRZ, **Nova Pro vision** reads the printed fields. **Python code validates** them (check digits, cross-check, expiry, required fields) and decides accept / review / reject. Processing runs asynchronously. Files go in a private **S3** bucket. **n8n (self-hosted)** runs the visible automation: acknowledgement email via Gmail and SLA escalation. The dashboard is SQL over our own tables plus an AI "insights" summary.

---

## 3. Decision log

| # | Decision | Status | Reason |
|---|---|---|---|
| 1 | One integrated app (customer + staff), modular monolith | ✅ | Simplest; matches "one unified solution" |
| 2 | Public demo URL | ✅ | Evaluators can try it |
| 3 | Hosting: **one AWS Lightsail server** (2 GB), Docker Compose + Caddy (auto HTTPS) | ✅ | One box, one deploy; serverless rejected (n8n can't run there; more setup) |
| 4 | Database: **Amazon RDS PostgreSQL** (db.t4g.micro), private, reached from Lightsail via VPC peering; Postgres in Docker for local dev | ✅ **Created** | Managed AWS DB; same engine as production |
| 5 | File storage: **private S3 bucket** (encrypted, 7-day auto-delete, short-lived links) | ✅ (bucket not yet created) | Survives server rebuilds; data-protection story |
| 6 | **Stay on AWS Free plan** (can't be billed beyond credits) | ✅ | Cost safety |
| 7 | **No Textract** | ✅ | Blocked on Free plan [LIVE]; its ID feature is US-only anyway |
| 8 | **No Claude** on Bedrock | ✅ | Marketplace models need a payment card; Free plan has none [LIVE] |
| 9 | Main model: **Amazon Nova Pro**; fallback **Nova Lite** | ✅ | Work on this account [LIVE]; first-party; paid from credits |
| 10 | Documents: **Tesseract (MRZ) + Nova Pro vision (printed fields) → Python validation → decision** | ✅ | Tests showed AI models miscopy MRZ lines and can invent values; OCR copies characters exactly (§6) |
| 11 | Document processing is **asynchronous** (background task; SQS in production) | ✅ | Chat never blocks; retries; scales |
| 12 | Synthetic test documents only; synthetic images may go to Bedrock | ✅ | Privacy |
| 13 | Automation: **n8n self-hosted** (free), 2 workflows | ✅ | Visual workflows for the demo |
| 14 | Acknowledgement email: **Gmail SMTP via n8n** | ✅ Credential saved | Real email arrives |
| 15 | Ticketing inside our app (not Linear/Jira) | ✅ | No external accounts |
| 16 | Knowledge: **full FAQ in the prompt, no vector DB / no Bedrock Knowledge Base**; FAQ behind a `search_faq` tool so RAG can be swapped in later | ✅ | ~25 FAQs fit in context; KB on OpenSearch has a large fixed cost |
| 17 | FAQ source: **bvsglobal.com public content**, rewritten, marked "prototype" | ✅ | Business understanding (15%) |
| 18 | **Multi-language** (English + Arabic; Hindi if quality is good) | ✅ | BVS operates in GCC + India |
| 19 | **No multi-country** logic (no per-office routing) | ✅ | Out of demo scope |
| 20 | **Voice**: browser mic button (Web Speech API), day-3 stretch | ✅ | Covers "chat or phone" at zero cost |
| 21 | Light BVS branding (name + colours + "prototype, not official" footer), no logo | ✅ | Avoids looking like a real BVS upload portal |
| 22 | One GitHub monorepo under the user's account | ✅ | One link |
| 23 | Repo name / visibility | [OPEN] | Suggested `bvs-contact-centre-ai`, private until submission |

---

## 4. What was verified on the real AWS account [LIVE]

| Item | Result |
|---|---|
| Account plan | AWS **Free plan**, ~$50 credits (started at $30.63, +$20 onboarding credit after creating RDS) |
| Region | us-east-1 |
| Amazon Nova Lite / Nova Pro / Nova 2 Lite | ✅ invoke successfully (text and image) |
| Claude Haiku 4.5 | ❌ `INVALID_PAYMENT_INSTRUMENT` (Marketplace model needs a payment card), even after submitting the Anthropic use-case form |
| Claude Haiku 5.5 | ❌ not available for this account |
| Textract | ❌ `SubscriptionRequiredException` (Free plan) |
| Rekognition DetectText | Works but garbled the MRZ; not suitable |
| RDS PostgreSQL | ✅ **Created**: PostgreSQL 18.7, db.t4g.micro, 20 GB gp3 encrypted, not publicly accessible, single-AZ, 1-day backups, password managed by Secrets Manager, security group with no inbound rules yet |
| Lightsail | API reachable; 2 GB plan $12/month; launching on Free plan not yet tested |
| S3 | API reachable; bucket creation not yet tested |
| n8n | Running locally in Docker; Gmail SMTP credential saved |
| Old resources | Only 3 leftover IAM roles from an earlier project; untouched |

---

## 5. Models

| Model | Used for | Price (us-east-1, per 1M tokens in/out) |
|---|---|---|
| **Amazon Nova Pro** | Chat agent (intent, replies, tool calls, multilingual), document vision, dashboard insights, English ticket summaries | $0.80 / $3.20 |
| **Amazon Nova Lite** | Fallback (config switch) | $0.06 / $0.24 |
| Tesseract 5 (local, open source) | MRZ OCR | Free |

Model ID is a single config value. Expected AI cost for the whole demo: a few dollars.

---

## 6. Document processing design (the most debated part)

**Test that drove the decision** (synthetic specimen passport, ICAO sample data):

| Reader | Printed fields | MRZ line 2 exact? | Problem |
|---|---|---|---|
| Nova Lite | ✅ | ❌ | Dropped a check digit |
| Nova 2 Lite | ✅ | ❌ | Wrong `<` count |
| Nova Pro | ✅ | ❌ (off by one `<`) | **Invented a date of birth** (1990-04-15 vs real 1974-08-12) |
| Tesseract | ✅ | ✅ (after removing one stray space) | Noisy filler on line 1, fixable with a character whitelist |

**Conclusion:** AI models read *meaning* well but miscopy repeated characters and can hallucinate. OCR copies characters exactly but doesn't understand them. So we use both and let code arbitrate.

**Pipeline (asynchronous)**
1. **Intake:** customer picks the document type and uploads JPEG/PNG/PDF (≤ 5 MB, type checked by file content). The file goes to private S3. A `documents` row is created with status `processing`, and the API returns immediately.
2. **Normalise:** PDF page 1 → image (PyMuPDF); orientation/size normalised.
3. **Reader A, Tesseract:** crop the lower part of the image, OCR with whitelist `A–Z 0–9 <` → MRZ lines.
4. **Reader B, Nova Pro vision:** returns JSON: detected document type, printed fields (name, number, nationality, DOB, sex, expiry, issue date), "unreadable" markers.
5. **Validate (Python, deterministic):**
   - Parse MRZ (passport TD3 2×44; Emirates ID TD1 3×30; visa MRV where present); verify **ICAO 9303 check digits**.
   - **Cross-check** MRZ values against Nova's printed-field values. A mismatch means low confidence.
   - Required fields present; dates valid; **expiry in the future** (warning if under 6 months).
   - Detected type matches selected type.
6. **Decide:** **Accepted** / **Needs review** (auto-creates a ticket) / **Rejected** (reasons shown).
7. Frontend polls status and shows the result card; staff see the same in the console.

**Honest limits:** this is extraction plus consistency checking, **not authenticity verification**. Check digits can be forged. The production path is a specialist ID-verification vendor and/or Textract, liveness checks, and human review.

**Test set:** synthetic images only: valid passport, expired, bad check digit, MRZ/printed mismatch, missing field, blurry, wrong document type, Emirates ID sample, visa sample.

---

## 7. Architecture

```mermaid
flowchart LR
  subgraph Browser
    C[Customer chat<br/>text · upload · mic]
    S[Staff console<br/>tickets · documents · dashboard]
  end
  subgraph LS["AWS Lightsail server · Docker Compose · Caddy HTTPS"]
    FE[React + Vite static app]
    subgraph API["FastAPI backend (modular monolith)"]
      A[Agent service<br/>tools: search_faq, lookup_case,<br/>reschedule, request_upload, create_ticket]
      T[Ticket service<br/>priority · team routing · SLA]
      D[Document service<br/>async: OCR + vision → validate → decide]
      M[Metrics + AI insights]
    end
    OCR[Tesseract OCR]
    N8N[n8n<br/>ack email · SLA escalation]
  end
  RDS[(Amazon RDS<br/>PostgreSQL)]
  S3[(Amazon S3<br/>private, encrypted)]
  BR[Amazon Bedrock<br/>Nova Pro / Nova Lite]
  GM[Gmail SMTP]

  C --> FE --> API
  S --> FE
  A --> BR
  D --> OCR
  D --> BR
  D --> S3
  M --> BR
  A --> T
  D --> T
  T -- webhook --> N8N --> GM
  N8N -- poll overdue tickets --> API
  API --> RDS
```

**Request flows**
- **Question:** message → agent (Nova Pro + FAQ + history + tools) → reply in the customer's language + labels (intent, category, priority, sentiment, language, captured details) → rules double-check → saved with latency.
- **Escalation:** complaint / "human please" / unknown fee or timeline / repeated failure → ticket (AI priority + reason, team by category, SLA deadline) → n8n sends the acknowledgement email → if not picked up before the SLA, n8n escalates to a supervisor + email.
- **Document:** upload → S3 → async pipeline (§6) → result card → ticket if review/reject.
- **Dashboard:** SQL aggregates (volume, categories, escalations, top issues, document rejection reasons over time, average response time, requests by language) + labelled sample seed data + "Generate insights" (aggregates only, no personal data, sent to Nova Pro).

**Teams (routing by category):** Visa Operations · Attestation & Documents · Appointments · Customer Care.
**Mock CRM:** `cases` table with sample applications (status, missing documents, appointment), covering "update CRM systems" from the scenario.

---

## 8. Data model (minimum)

`customers` (name, email, phone, preferred_language) · `cases` (ref, service, status, missing_docs, appointment_at) · `conversations` · `messages` (role, text, language, intent, category, sentiment, latency_ms) · `tickets` (ref, category, priority, priority_reason, team, status, sla_due_at, escalated_at, summary_en) · `documents` (doc_type, s3_key, status, fields_json, mrz_json, issues_json, decided_at) · `events` (audit log).

---

## 9. Security

**In the prototype**
- HTTPS (Caddy); staff console behind a login.
- Upload limits (size, type sniffing, one page), rate limiting, banner "synthetic/test documents only".
- S3 private + encrypted + 7-day lifecycle deletion; staff views via 5-minute presigned links; document numbers masked in lists.
- RDS private (no public access), encrypted, reached only from the Lightsail network; password in Secrets Manager.
- Least-privilege IAM for the app (Bedrock invoke on the chosen models, S3 on one bucket, read one secret).
- No personal data in logs; audit table; Bedrock invocation logging disabled; insights use aggregates only.
- MRZ read locally (Tesseract), so the most sensitive line never leaves the server for OCR.
- Secrets only in server env / n8n credentials; never committed.

**Production additions:** SSO + roles (agent / supervisor / admin) + MFA; Bedrock Guardrails (prompt injection, PII masking); WAF; private subnets and VPC endpoints; KMS customer keys; Secrets Manager rotation; retention policy aligned with UAE PDPL / India DPDP; immutable audit; AI can never auto-approve without rules + human review for edge cases.

---

## 10. Scalability (prototype → production)

| Area | Prototype | Production |
|---|---|---|
| App | 1 Lightsail box | Same containers on ECS Fargate + load balancer + auto-scaling (backend is stateless) |
| Database | RDS db.t4g.micro | Aurora PostgreSQL / larger RDS, read replicas |
| Documents | FastAPI background task | SQS queue + worker containers; ID-verification vendor; human review queue |
| Workflows | n8n single instance | n8n queue mode (Redis + workers) or Step Functions + EventBridge |
| AI | Nova Pro on-demand | Cross-region inference, quota increases, prompt caching (the FAQ repeats every call), model routing (small model classifies, larger model replies) |
| Knowledge | FAQ in prompt | RAG via Bedrock Knowledge Bases when the SOP library is large |
| Channels | Web chat + browser voice | WhatsApp, email, Amazon Connect (real phone lines) into the same agent API |
| Ops | Dashboard | CloudWatch alarms, tracing, AI quality evaluations, cost per conversation |

---

## 11. Cost

| Item | Estimate |
|---|---|
| Lightsail 2 GB (1–2 weeks) | ~$3–6 |
| RDS db.t4g.micro + 20 GB gp3 + Secrets Manager | free-tier instance hours; storage + secret ≈ cents–$1 |
| Bedrock Nova Pro (~800 calls) | ~$1–3 |
| S3 | < $0.01 |
| n8n, Tesseract, Gmail | $0 |
| **Total** | **≈ $5–10 of ~$50 credits**; Free plan can't bill beyond credits |

---

## 12. Build plan (4 days)

| Day | Deliverable |
|---|---|
| 1 | Repo + skeleton (FastAPI health check, React shell) → Lightsail server + HTTPS + VPC peering to RDS → DB schema + seed data → agent v1 (FAQ, intent, details capture, multilingual) |
| 2 | Agent tools (case lookup, reschedule, request upload, ticket) → tickets (priority, team, SLA) → staff console → n8n ack email + SLA escalation |
| 3 | Document pipeline (synthetic test set, Tesseract + Nova Pro, validation, async status) → dashboard + AI insights → voice mic button |
| 4 | Tests for core rules, README + ARCHITECTURE.md, polish, rehearsal, demo video, final deploy |

**Demo story:** (1) visa status query with ref → mock CRM answer; (2) agent requests a missing passport → synthetic expired passport uploaded → rejected with reasons → review ticket + email; (3) angry complaint in Arabic → P1 ticket to Customer Care with English summary → SLA escalation fires; (4) staff dashboard + AI insights.

---

## 13. Questions for the reviewer to challenge

1. Is **Tesseract + Nova Pro vision + deterministic validation** a credible replacement for Textract in this demo? Any better free option for MRZ (e.g. a dedicated MRZ library)?
2. Is **Nova Pro** strong enough as the chat agent (tool use, Arabic) compared with Claude, or is it worth adding a card to unlock Claude?
3. Is **n8n with 2 workflows** enough "automation platform", or should more of the ticket logic live in n8n?
4. Is **full FAQ in the prompt** (no RAG) a defensible choice for an AI Automation Lead assessment, or will evaluators expect visible RAG?
5. Is one Lightsail box + RDS adequate for a public demo, or is anything missing for reliability?
6. Does the design under-serve anything in the PDF (e.g. "update CRM systems", "send status updates", "phone calls")?
7. Is the 4-day plan realistic, and what would you cut first if time runs short?
