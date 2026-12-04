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
        "To renew an Emirates ID, upload your passport, visa and a photo, then book a "
        "biometrics slot. Processing usually takes about 5 working days.",
    ),
    FaqEntry(
        "degree-attestation",
        "Degree attestation",
        ("degree", "attest", "university", "diploma", "transcript"),
        "For degree attestation, bring the original degree certificate, a copy of your "
        "passport and the university transcript. It usually takes 3 to 5 working days "
        "after we receive the originals.",
    ),
    FaqEntry(
        "fees",
        "Fees",
        ("fee", "fees", "cost", "price", "how much", "charge"),
        "Sample fees: visit visa AED 350, residence visa AED 1,100, document attestation "
        "AED 150 per document. Your exact fee is shown before you pay.",
    ),
    FaqEntry(
        "opening-hours",
        "Opening hours",
        ("opening hours", "hours", "open", "close", "closing", "timing"),
        "Service centres are open Monday to Saturday, 8:00 to 20:00. This chat is available 24/7.",
    ),
    FaqEntry(
        "visit-visa-documents",
        "Visit visa documents",
        ("visit visa", "tourist", "documents for a visit", "sponsor"),
        "A visit visa needs a passport valid for at least 6 months, a recent photo and a "
        "return ticket. Some nationalities also need a sponsor letter.",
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
        "Sample processing times: document attestation usually takes 3 to 5 working days, "
        "a visit visa 3 to 5 working days and an Emirates ID renewal about 5 working days. "
        "Embassy and ministry queues can add time.",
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
        "We arrange apostille and embassy legalisation for documents you'll use abroad. "
        "Tell us the document, the country that issued it and where you'll use it, and "
        "we'll confirm the steps and fees before we start.",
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
        "MOFA attestation is usually the last step, after a document is attested in the "
        "country that issued it. We can handle the whole chain, including MEA attestation "
        "for documents issued in India.",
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
        "We attest personal documents such as marriage and birth certificates, police "
        "clearance certificates, single status letters and affidavits. Bring the original "
        "and a copy of your passport, and we'll confirm what else is needed.",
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
        "For company documents such as a certificate of incorporation, power of attorney, "
        "board resolution or commercial invoice, we coordinate the notary, chamber, embassy "
        "and MOFA steps. Requirements depend on where the document is from and going.",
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
        "We arrange certified legal translation, for example between English and Arabic, "
        "so your documents can be attested or submitted to the authorities. Send a clear "
        "copy and tell us which language you need.",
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
        ),
        "We help with visas for travel abroad, including Schengen, UK, USA, Canada and "
        "Australia visas and e-visas. We check your forms and documents and book your "
        "embassy appointment; the embassy makes the final decision.",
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
        "If a visa was refused, we can review the refusal letter and your documents and "
        "advise on a stronger new application or an appeal. We can't promise approval, "
        "because the embassy makes the decision.",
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
        "The UAE Golden Visa is a 5 or 10 year residence visa for groups such as property "
        "investors, entrepreneurs, specialist professionals and top students. The rules "
        "change, so we'll check your eligibility before you apply.",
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
        "To sponsor your spouse or children you usually need your own residence visa, "
        "proof of income, a tenancy contract and attested marriage or birth certificates. "
        "We'll confirm the full list for your family.",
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
        "Start your residence visa renewal about 30 days before it expires. You'll usually "
        "need your passport, Emirates ID, a photo, a medical test and health insurance; we "
        "handle the forms and government steps.",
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
        "We set up mainland and free zone companies, including the trade licence, visas "
        "and bank account. A free zone company usually takes 3 to 7 working days once "
        "documents are complete; mainland usually 2 to 4 weeks.",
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
        "Our PRO team handles government paperwork for companies, such as employment "
        "visas, work permits, labour cards and licence renewals, so your staff don't need "
        "to queue at government offices.",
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
        "We run background checks for employers, including education, employment, "
        "criminal record, address and ID checks, in many countries. Tell us which checks "
        "and countries you need and we'll send a quote.",
    ),
    FaqEntry(
        "refund-policy",
        "Refund policy",
        ("refund policy", "refundable", "get a refund", "money back"),
        "Most services can't be refunded once work has started, because government and "
        "embassy fees are paid on your behalf. Any exceptions are set out in the "
        "declaration form you sign for each service.",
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
        "Sample: you can pay by card online or at a service centre. You'll always see the "
        "full amount, including government fees, before you pay.",
    ),
    FaqEntry(
        "offices",
        "Offices",
        ("where are you located", "your office", "branch", "near me", "your location"),
        "We have offices in Dubai and Abu Dhabi, plus Riyadh, Doha, Kuwait, Manama, Cairo, "
        "Kochi and Mumbai. This chat can help with most requests without a visit.",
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
        "You can reach us through this chat, by phone or email, through a callback "
        "request on our website, or on social media. Complaints and suggestions have "
        "their own email address so they reach the right team.",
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
        "We work in more than 180 countries through our own offices and partners, so we "
        "can help with documents and visas for most destinations. Tell us the country and "
        "we'll confirm what's possible.",
    ),
)
