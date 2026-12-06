"""Sample FAQ answers, written for this prototype from the services listed on bvsglobal.com.

Figures are samples, not official BVS prices or times. Keywords must stay specific:
a two-word keyword match outranks a status or missing-document question, so generic
words such as "visa" or "passport" must never be keywords on their own.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class FaqEntry:
    id: str
    title: str
    keywords: tuple[str, ...]
    answer: str


FAQ = (
    FaqEntry(
        "emirates-id-renewal",
        "Emirates ID renewal",
        ("emirates id", "eid", "renew", "renewal", "biometric"),
        "Sample renewal checklist: passport, residence details, current Emirates ID and a recent "
        "photo. The team can check whether biometrics or attendance are needed. Sample processing "
        "is about 5 working days, subject to verification.",
    ),
    FaqEntry(
        "degree-attestation",
        "Degree attestation",
        ("degree", "attest", "university", "diploma", "transcript"),
        "Sample degree attestation checklist: original certificate, passport copy and transcript. "
        "Tell us the issuing and destination countries so staff can check translation and "
        "certification steps. Sample processing is 3 to 5 working days after originals arrive.",
    ),
    FaqEntry(
        "fees",
        "Fees",
        ("fee", "fees", "cost", "price", "how much", "charge"),
        "Sample fees: visit visa AED 350, residence visa AED 1,100 and attestation AED 150 per "
        "document. Ask for a breakdown of service and third-party charges. Check the exact total "
        "in the payment summary before paying.",
    ),
    FaqEntry(
        "opening-hours",
        "Opening hours",
        ("opening hours", "hours", "open", "close", "closing", "timing"),
        "Sample centre hours are Monday to Saturday, 08:00 to 20:00. Confirm your branch and "
        "whether submission or collection needs an appointment. Holiday hours may differ, and "
        "chat enquiries can be left outside opening hours.",
    ),
    FaqEntry(
        "visit-visa-documents",
        "Visit visa documents",
        (
            "visit visa",
            "tourist",
            "documents for a visit",
            "sponsor",
            "come to dubai",
            "visit dubai",
            "travel to the uae",
            "come to the uae",
        ),
        "Sample visit checklist: passport copy, recent photo and travel plans. Tell us your "
        "nationality, destination, purpose and intended stay. Staff can check passport validity, "
        "sponsor documents and the requirements for your trip.",
    ),
    FaqEntry(
        "processing-times",
        "Processing times",
        (
            "processing time",
            "turnaround",
            "how long does it take",
            "how many days",
            "how quickly",
        ),
        "Sample processing is 3 to 5 working days for attestation or a visit visa, and about 5 "
        "working days for Emirates ID renewal. Extra checks and holidays can add time. For your "
        "own case, provide your full name and BVS reference.",
    ),
    FaqEntry(
        "apostille-legalisation",
        "Apostille and legalisation",
        (
            "apostille",
            "legalisation",
            "legalization",
            "embassy attestation",
            "consular",
        ),
        "Sample legalisation support covers apostille and embassy certification for documents "
        "used abroad. Share the document type, issuing country and destination. Include any "
        "instructions from the receiving organisation so staff can check the route.",
    ),
    FaqEntry(
        "mofa-attestation",
        "MOFA attestation",
        (
            "mofa",
            "mofa attestation",
            "foreign affairs",
            "mea attestation",
            "ministry attestation",
        ),
        "Sample MOFA guidance: earlier authentication or translation may be needed before the "
        "ministry step. Share the issuing country, destination and existing stamps. Staff can "
        "check the certification sequence, including MEA steps for Indian documents.",
    ),
    FaqEntry(
        "personal-document-attestation",
        "Personal document attestation",
        (
            "marriage certificate",
            "birth certificate",
            "police clearance",
            "single status",
            "affidavit",
            "divorce certificate",
        ),
        "Sample personal attestation covers marriage, birth, police clearance and other personal "
        "certificates. Share the issuing country, destination and purpose. Staff can check "
        "originals, translation and any supporting evidence for name differences.",
    ),
    FaqEntry(
        "commercial-document-attestation",
        "Commercial document attestation",
        (
            "commercial document",
            "power of attorney",
            "board resolution",
            "incorporation",
            "commercial invoice",
            "memorandum",
        ),
        "Sample commercial attestation covers incorporation papers, powers of attorney, board "
        "resolutions and invoices. Share the issuing country and receiving organisation’s "
        "instructions. Staff can check signatory authority and notary, chamber or embassy steps.",
    ),
    FaqEntry(
        "legal-translation",
        "Legal translation",
        (
            "translation",
            "translate",
            "translator",
            "legal translation",
            "translate my",
            "into arabic",
            "into english",
        ),
        "Sample translation support includes English and Arabic legal documents. Send a clear "
        "copy of every page and state the target language and receiving authority. Staff can "
        "check the certification needed and spelling of names against identity documents.",
    ),
    FaqEntry(
        "travel-visas",
        "Visas for travel abroad",
        (
            "schengen",
            "uk visa",
            "usa visa",
            "us visa",
            "canada visa",
            "australia visa",
            "e-visa",
            "evisa",
            "travel visa",
            "visa for travel",
        ),
        "Sample travel support covers Schengen, UK, USA, Canada, Australia and e-visas. Tell us "
        "your nationality, destination, purpose and dates for a suitable document checklist. "
        "Appointments and approval depend on the relevant authority.",
    ),
    FaqEntry(
        "visa-refusal",
        "Refused visa",
        (
            "refusal",
            "refused",
            "was refused",
            "been refused",
            "visa rejected",
            "rejection letter",
        ),
        "Sample refusal support starts with reviewing the decision letter and its stated reasons. "
        "Tell staff the destination and any deadline so they can check possible next steps. A new "
        "application or appeal depends on the circumstances, with approval decided by the "
        "authority.",
    ),
    FaqEntry(
        "golden-visa",
        "UAE Golden Visa",
        (
            "golden visa",
            "long term visa",
            "long-term visa",
            "10 year visa",
            "investor visa",
        ),
        "Sample Golden Visa guidance covers routes such as investment, business, professional "
        "work and study. Tell staff which route you are considering and what evidence you have. "
        "They can check current eligibility criteria and any nomination or verification steps.",
    ),
    FaqEntry(
        "family-visa",
        "Family visa",
        (
            "family visa",
            "dependant visa",
            "dependent visa",
            "spouse visa",
            "sponsor my",
            "visa for my wife",
            "visa for my husband",
        ),
        "Sample family visa checklist: sponsor residence details, income evidence, tenancy papers "
        "and relationship certificates. Tell us each dependant’s age and location. Staff can "
        "check whether marriage or birth certificates need translation or attestation.",
    ),
    FaqEntry(
        "visa-renewal",
        "Residence visa renewal",
        (
            "visa renewal",
            "renew my visa",
            "renew my residence",
            "residence renewal",
            "visa expiring",
            "before it expires",
        ),
        "Sample residence renewal checklist: passport, Emirates ID, photo, medical and insurance "
        "documents where required. Tell staff your expiry date, location and any sponsor changes. "
        "If expiry or travel is close, ask a person to review the timing.",
    ),
    FaqEntry(
        "company-formation",
        "Company formation",
        (
            "company formation",
            "set up a company",
            "start a business",
            "free zone",
            "mainland company",
            "trade licence",
            "trade license",
            "business setup",
        ),
        "Sample company setup support covers mainland and free zone paperwork. Tell us the "
        "business activity, owners, premises and staff visa needs. Staff can outline licensing "
        "steps and charges, while licensing and banking approvals depend on separate checks.",
    ),
    FaqEntry(
        "pro-services",
        "PRO services",
        (
            "pro service",
            "pro services",
            "government relations",
            "work permit",
            "employment visa",
            "labour card",
            "iqama",
        ),
        "Sample PRO support covers work permits, employment visas, labour cards and company "
        "licence paperwork. Tell us the task, company location and deadline. Staff can check the "
        "authorisations and employee documents needed for your request.",
    ),
    FaqEntry(
        "background-verification",
        "Background checks",
        (
            "background check",
            "background verification",
            "employment verification",
            "education verification",
            "due diligence",
            "screening",
        ),
        "Sample background checks cover education, employment, identity and other records. "
        "Specify the countries and checks needed, with the person’s required consent. Staff can "
        "explain the documents and secure submission route, with timing dependent on record "
        "checks.",
    ),
    FaqEntry(
        "faster-processing",
        "Faster processing",
        (
            "speed it up",
            "speed up",
            "fast track",
            "fast-track",
            "pay extra",
            "expedite",
            "express service",
            "priority service",
        ),
        "Sample guidance: there's no paid fast-track for applications. If you have urgent "
        "travel, tell us your travel date and a person will review the timing.",
    ),
    FaqEntry(
        "refund-policy",
        "Refund policy",
        ("refund policy", "refundable", "get a refund", "money back"),
        "Sample refund guidance: eligibility depends on the agreed terms, work already started "
        "and third-party charges incurred. Tell staff the service and reason for your request so "
        "they can review it. Refund amounts and approval require a case review.",
    ),
    FaqEntry(
        "payment-methods",
        "Payment",
        (
            "payment method",
            "how can i pay",
            "how do i pay",
            "pay online",
            "pay by card",
        ),
        "Sample payment options include card payment online or at a centre. Review service and "
        "government charges in the payment summary before paying. For a failed or duplicate "
        "transaction, ask staff to check the payment reference before retrying.",
    ),
    FaqEntry(
        "offices",
        "Offices",
        ("where are you located", "your office", "branch", "near me", "your location"),
        "Sample office guidance includes Dubai and Abu Dhabi, with other locations subject to "
        "service availability. Tell us your city and the service needed. Confirm the centre "
        "address, hours and appointment arrangements before travelling.",
    ),
    FaqEntry(
        "contact-us",
        "Contacting us",
        (
            "get in touch",
            "contact you",
            "callback",
            "call back",
            "your phone number",
            "your email",
        ),
        "Sample contact options include this chat and staff email follow-up. Explain the service "
        "and how you would like staff to reply. Ask for a person for complaints, urgent travel or "
        "Arabic assistance, with response timing subject to staff availability.",
    ),
    FaqEntry(
        "countries-covered",
        "Countries we cover",
        (
            "which countries",
            "what countries",
            "countries do you",
            "which country",
            "worldwide",
        ),
        "Sample international support depends on the country and service. For attestation, share "
        "the issuing and destination countries. For travel support, share your nationality and "
        "destination so staff can check availability and the appropriate route.",
    ),
    FaqEntry(
        "services-overview",
        "Our services",
        ("what services", "what do you do", "what can you help with", "services u got"),
        "Sample services include visas, document attestation, Emirates ID, legal translation, PRO "
        "paperwork, company setup and background checks. Tell us the service you need and the "
        "relevant country. Staff can explain the checklist and next steps.",
    ),
    FaqEntry(
        "work-visa",
        "Work visa documents",
        ("need for a work visa", "work visa documents", "job visa", "visa for a job"),
        "Sample work visa checklist: passport copy, recent photo and employer offer or contract. "
        "Tell staff whether your employer has started the process and whether you are in the UAE. "
        "They can check sponsor papers, qualification attestation and medical or ID steps.",
    ),
    FaqEntry(
        "new-residence-visa",
        "New residence visa",
        (
            "new residence",
            "first residence",
            "residency for the first",
            "new residency",
        ),
        "Sample new residence checklist: passport, photo and sponsor or eligibility documents. "
        "Tell staff your route and whether you are in the UAE. They can check the sequence for "
        "medical screening, insurance and Emirates ID, including any attendance needed.",
    ),
    FaqEntry(
        "student-visa",
        "Student visa",
        ("student visa", "study visa", "visa to study", "university admission"),
        "Sample student visa checklist: passport, photo and admission or enrolment letter. Tell "
        "us your institution, course start date and location. Staff can check sponsorship, "
        "funding, insurance and any guardian documents with your institution.",
    ),
    FaqEntry(
        "new-emirates-id",
        "First Emirates ID",
        (
            "new emirates id",
            "first emirates id",
            "first emirates",
            "first eid",
            "new eid",
        ),
        "Sample first Emirates ID checklist: passport, photo and residence or entry documents. "
        "Tell staff whether a request has already been submitted. They can check biometric steps, "
        "attendance and which originals to bring.",
    ),
    FaqEntry(
        "replace-emirates-id",
        "Lost or damaged Emirates ID",
        (
            "lost emirates id",
            "damaged emirates id",
            "lost my eid",
            "broken eid",
            "lost my emirates id",
            "lost my emirates",
        ),
        "Sample ID replacement guidance: tell staff whether the card is lost, stolen or damaged. "
        "They can check reporting, identity documents, fees and attendance requirements. Mention "
        "upcoming travel and keep the damaged card if available.",
    ),
    FaqEntry(
        "send-documents",
        "Sending files",
        ("send a scan", "send a photo", "from my phone", "pdf", "phone photo"),
        "Sample uploads accept PDFs or clear phone photos through the chat upload control. "
        "Include every page, all corners and readable stamps without glare. Check the upload "
        "confirmation, and ask staff if originals are also required.",
    ),
    FaqEntry(
        "originals-and-copies",
        "Originals and copies",
        (
            "original passport",
            "original certificate",
            "originals or copies",
            "bring the original",
        ),
        "Sample guidance: clear copies may support an initial review, while attestation may need "
        "original certificates and identity checks may need an original passport. Tell staff your "
        "service and document type. Confirm what to bring before sending valuable originals.",
    ),
    FaqEntry(
        "authorised-representative",
        "Someone acting for you",
        (
            "on my behalf",
            "on behalf of",
            "collect for me",
            "authorisation letter",
            "someone else collecting",
        ),
        "Sample representative requirements may include an authorisation letter, representative "
        "ID and applicant consent. Tell staff whether this is submission, collection or a "
        "progress enquiry. Another person’s case details require the appropriate verification and "
        "permission.",
    ),
    FaqEntry(
        "appointment-companion",
        "Bringing a companion",
        (
            "bring my dad",
            "bring my mum",
            "bring a companion",
            "family member with me",
            "come with me",
        ),
        "Sample companion guidance: tell staff if a relative, interpreter or carer will accompany "
        "you. The centre can confirm entry rules, assistance arrangements and whether the "
        "companion needs ID. Some checks require the applicant to attend personally.",
    ),
    FaqEntry(
        "weekend-holiday-hours",
        "Weekend and holiday hours",
        (
            "open saturday",
            "saturday hours",
            "weekend hours",
            "public holiday",
            "on sunday",
            "weekend opening",
        ),
        "Sample weekend hours are Saturday 08:00 to 20:00, with Sunday closed. Public holidays "
        "may differ. Confirm the branch, date and availability of your service before travelling.",
    ),
    FaqEntry(
        "staff-enquiry-follow-up",
        "Staff replies and enquiry attachments",
        (
            "staff reply",
            "reply by email",
            "existing enquiry",
            "add a receipt",
            "add a document",
            "email or chat",
        ),
        "Sample enquiry follow-up is by staff email or this chat using your chosen contact "
        "details. To add a receipt or document, reply here or to the staff email with the enquiry "
        "reference if available. Explain what the attachment relates to.",
    ),
    FaqEntry(
        "typing-centre-reference",
        "Typing centre submissions",
        (
            "typing centre",
            "typing center",
            "confirmation email",
            "confirmation sms",
            "find my reference",
        ),
        "Sample typing centre guidance: check the receipt and confirmation email or SMS for a "
        "reference like BVS-12345. A payment number may be different. If none is available, share "
        "the centre, service and submission date for a staff enquiry.",
    ),
    FaqEntry(
        "payment-summary",
        "Checking amounts to pay",
        (
            "do i owe",
            "left to pay",
            "outstanding balance",
            "anything to pay",
            "payment status",
        ),
        "Sample payment guidance: check the summary shown before paying for charges and recorded "
        "payments. For an outstanding balance, unexplained charge or duplicate payment, ask staff "
        "to review your receipt after verification. This FAQ cannot confirm a personal balance.",
    ),
    FaqEntry(
        "photo-guidance",
        "Document photo quality",
        (
            "photo size",
            "photo background",
            "selfie accepted",
            "passport photo requirements",
        ),
        "Sample photo guidance: use a recent, clear colour photo with even lighting, visible "
        "facial features and no filters. Background, dimensions and file limits depend on the "
        "service. Ask staff for the relevant checklist before arranging new photos.",
    ),
    FaqEntry(
        "document-country-check",
        "Documents issued abroad",
        ("issued abroad", "issued in india", "country of issue", "use abroad"),
        "Sample attestation guidance depends on the document type, issuing country and "
        "destination. Share existing stamps and instructions from the receiving organisation. "
        "Staff can check translation and certification steps before you send originals.",
    ),
)
