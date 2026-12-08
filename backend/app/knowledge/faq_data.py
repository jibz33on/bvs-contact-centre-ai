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
        "Sample renewal checklist: common documents include a passport, residence details, the "
        "current Emirates ID and a recent photo. The team can check whether biometrics or "
        "attendance are needed. Sample processing is about 5 working days, subject to "
        "verification.",
    ),
    FaqEntry(
        "degree-attestation",
        "Degree attestation",
        ("degree", "attest", "university", "diploma", "transcript"),
        "Sample degree attestation checklist: common documents include the original certificate, "
        "a passport copy and a transcript. Staff can use the issuing and destination countries to "
        "check translation and certification steps. Sample processing is 3 to 5 working days "
        "after originals arrive.",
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
        "Sample centre hours are Monday to Saturday, 08:00 to 20:00. Appointment requirements for "
        "submission or collection can vary by branch. Holiday hours may differ, and chat "
        "enquiries can be left outside opening hours.",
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
        "Sample visit visa checklist: common documents include a passport copy, a recent photo "
        "and your travel plans. The full list depends on the passport you travel on and how long "
        "you plan to stay. Staff can confirm the exact requirements for your trip.",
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
        "working days for Emirates ID renewal. Extra checks and holidays can add time. Staff can "
        "check your case using your full name and BVS reference.",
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
        "used abroad. Staff can check the route based on the document type, issuing country, "
        "destination and any instructions from the receiving organisation.",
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
        "ministry step. Staff can use the issuing country, destination and existing stamps to "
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
        "certificates. Based on the issuing country, destination and purpose, staff can check "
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
        "resolutions and invoices. Staff can use the issuing country and receiving organisation’s "
        "instructions to check signatory authority and notary, chamber or embassy steps.",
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
        "Sample translation support includes English and Arabic legal documents. A clear copy of "
        "every page helps staff check the spelling of names against identity documents. "
        "Certification depends on the target language and receiving authority.",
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
        "Sample travel support covers Schengen, UK, USA, Canada, Australia and e-visas. The "
        "document checklist depends on your nationality, destination, purpose and travel dates. "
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
        "Staff can check possible next steps based on the destination and any deadline. A new "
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
        "work and study. Based on the route and the evidence you have, staff can check current "
        "eligibility criteria and any nomination or verification steps.",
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
        "Sample family visa checklist: common documents include sponsor residence details, income "
        "evidence, tenancy papers and relationship certificates. Each dependant’s age and "
        "location can affect the checklist. Staff can check whether marriage or birth "
        "certificates need translation or attestation.",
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
        "Sample residence renewal checklist: common documents include a passport, Emirates ID and "
        "a photo. Medical and insurance documents may also be required. Staff can review timing "
        "based on your expiry date, location and any sponsor changes, especially if expiry or "
        "travel is close.",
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
        "Sample company setup support covers mainland and free zone paperwork. Staff can outline "
        "licensing steps and charges based on the business activity, owners, premises and staff "
        "visa needs. Licensing and banking approvals depend on separate checks.",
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
        "licence paperwork. Staff can check which authorisations and employee documents may be "
        "needed based on the task, company location and deadline.",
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
        "Sample background checks cover education, employment, identity and other records. With "
        "the person’s required consent, staff can explain the documents and secure submission "
        "route for the relevant countries and checks. Timing depends on the record checks.",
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
        "Sample guidance: there's no paid fast-track for applications. For urgent travel, staff "
        "can review the timing based on your travel date.",
    ),
    FaqEntry(
        "refund-policy",
        "Refund policy",
        ("refund policy", "refundable", "get a refund", "money back"),
        "Sample refund guidance: eligibility depends on the agreed terms, work already started "
        "and third-party charges incurred. Staff can review your request based on the service and "
        "the reason for the refund. Refund amounts and approval require a case review.",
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
        "service availability. Staff can confirm the centre address, hours and appointment "
        "arrangements for your city and service before you travel.",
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
        "Sample contact options include this chat and staff email follow-up. Staff can follow up "
        "on your enquiry through your preferred contact option. Ask for a person for complaints, "
        "urgent travel or Arabic assistance, with response timing subject to staff availability.",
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
        "Sample international support depends on the country and service. For attestation, staff "
        "can check availability and next steps based on the issuing and destination countries. "
        "For travel support, they can check based on your nationality and destination.",
    ),
    FaqEntry(
        "services-overview",
        "Our services",
        ("what services", "what do you do", "what can you help with", "services u got"),
        "Sample services include visas, document attestation, Emirates ID, legal translation, PRO "
        "paperwork, company setup and background checks. Staff can explain the checklist and next "
        "steps for the relevant service and country.",
    ),
    FaqEntry(
        "work-visa",
        "Work visa documents",
        ("need for a work visa", "work visa documents", "job visa", "visa for a job"),
        "Sample work visa checklist: common documents include a passport copy, a recent photo and "
        "an employer offer or contract. Staff can check sponsor papers, qualification attestation "
        "and medical or ID steps based on whether your employer has started the process and "
        "whether you are in the UAE.",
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
        "Sample new residence checklist: common documents include a passport, a photo and sponsor "
        "or eligibility documents. Staff can check the sequence for medical screening, insurance "
        "and Emirates ID based on your route and whether you are in the UAE, including any "
        "attendance needed.",
    ),
    FaqEntry(
        "student-visa",
        "Student visa",
        ("student visa", "study visa", "visa to study", "university admission"),
        "Sample student visa checklist: common documents include a passport, a photo and an "
        "admission or enrolment letter. Staff can check sponsorship, funding, insurance and any "
        "guardian documents with your institution based on the course start date and location.",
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
        "Sample first Emirates ID checklist: common documents include a passport, a photo and "
        "residence or entry documents. Staff can check biometric steps, attendance and which "
        "originals to bring based on whether a request has already been submitted.",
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
        "Sample ID replacement guidance depends on whether the card is lost, stolen or damaged. "
        "Staff can check reporting, identity documents, fees and attendance requirements and "
        "factor in any upcoming travel. Keep the damaged card if available.",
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
        "original certificates and identity checks may need an original passport. Staff can "
        "confirm what to bring for your service and document type before you send valuable "
        "originals.",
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
        "ID and applicant consent. Staff can confirm what applies to submission, collection or a "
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
        "Sample companion guidance covers relatives, interpreters and carers. The centre can "
        "confirm entry rules, assistance arrangements and whether your companion needs ID. Some "
        "checks require the applicant to attend personally.",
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
        "may differ. Staff can confirm availability for your branch, date and service before you "
        "travel.",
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
        "reference if available. Add a short note if the attachment needs context.",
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
        "reference like BVS-12345. A payment number may be different. If none is available, staff "
        "can use the centre, service and submission date to help with your enquiry.",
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
        "destination. Staff can use existing stamps and instructions from the receiving "
        "organisation to check translation and certification steps before you send originals.",
    ),
)
