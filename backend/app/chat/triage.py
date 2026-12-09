"""Apply the demo's triage rules and response times to staff handoffs."""

import re
from dataclasses import dataclass, replace
from types import MappingProxyType

from app.cases.applications import Application
from app.chat.schemas import EscalationReason, Priority, Team

REPLY_HOURS = MappingProxyType({"High": 2, "Medium": 4, "Low": 8})
LONG_DELAY_DAYS = 10
PAYMENT_WORDS = re.compile(r"refund|payment|paid|charge|money", re.IGNORECASE)


@dataclass(frozen=True)
class TriageResult:
    category: str
    priority: Priority
    team: Team
    rule: str
    why: str
    next_action: str


def reply_within(priority: Priority) -> str:
    return f"within {REPLY_HOURS[priority]} hours"


def _team_for_service(service: str) -> Team:
    """Visa services go to the Visa team; everything else (attestation, Emirates ID) to the Front desk."""
    return "Visa team" if "visa" in service.lower() else "Front desk"


def _complaint(text: str, application: Application | None) -> TriageResult:
    status = application.status if application else ""
    if PAYMENT_WORDS.search(text) or "refund" in status.lower():
        return TriageResult(
            "Complaints",
            "High",
            "Finance",
            "Complaint about payment → Finance, High",
            "Complaint about money owed; a person must respond.",
            "Confirm the refund date",
        )
    days = (application.days_open or 0) if application else 0
    blocker = application.blocker if application else None
    next_action = (
        f"Ask for the {blocker}, then reply" if blocker else "Reply to the customer"
    )
    team = _team_for_service(application.service if application else "")
    if days > LONG_DELAY_DAYS:
        hold = (
            f" and the application is blocked on a missing {blocker}" if blocker else ""
        )
        return TriageResult(
            "Complaints",
            "High",
            team,
            f"Complaint + delay over {LONG_DELAY_DAYS} days → High",
            f"Customer complains about a {days}-day delay{hold}.",
            next_action,
        )
    return TriageResult(
        "Complaints",
        "Medium",
        team,
        "Complaint → service team, Medium",
        "Customer is unhappy with the service; a person should reply.",
        next_action,
    )


GENERAL_TRIAGE = MappingProxyType(
    {
        "upload-failed": TriageResult(
            "Document upload",
            "Medium",
            "Front desk",
            "3 failed uploads → Front desk, Medium",
            "Customer couldn't upload a document after 3 tries.",
            "Help the customer send the document",
        ),
        "new-enquiry": TriageResult(
            "New enquiry",
            "Medium",
            "Front desk",
            "New customer accepted help → Front desk, Medium",
            "Customer wants help getting started.",
            "Reply in the chat",
        ),
        "case-lookup": TriageResult(
            "Application lookup",
            "Medium",
            "Front desk",
            "No usable reference → Front desk lookup, Medium",
            "Customer can't give a matching reference; find the file from the chat details.",
            "Find the application, then reply",
        ),
        "human": TriageResult(
            "General",
            "Medium",
            "Front desk",
            "Customer asked for a person → Front desk, Medium",
            "Customer asked to speak to a person.",
            "Reply in the chat",
        ),
        "unsupported-language": TriageResult(
            "General",
            "Medium",
            "Front desk",
            "Message in Arabic → Arabic-speaking agent",
            "The assistant does not support Arabic yet, so a person should take over.",
            "Reply in Arabic",
        ),
        "not-understood": TriageResult(
            "General",
            "Low",
            "Front desk",
            "Not understood after 3 tries → Front desk, Low",
            "The assistant could not understand the customer after 3 tries; read the chat to see what they need.",
            "Read the chat and reply",
        ),
    }
)


# A passport that read fine but needs a person: the problem decides team and priority.
# A lookup for someone travelling soon: still the Front desk (they find the file), but High.
URGENT_CASE_LOOKUP = TriageResult(
    "Application lookup",
    "High",
    "Front desk",
    "No usable reference and travelling soon → Front desk lookup, High",
    "Customer can't give a matching reference and is travelling soon; find the file "
    "from the chat details.",
    "Find the application today, then reply",
)

DOCUMENT_TRIAGE = MappingProxyType(
    {
        "name_mismatch": TriageResult(
            "Document check",
            "High",
            "Visa team",
            "Passport name differs from the case → Visa team, High",
            "The name on the uploaded passport doesn't match the application.",
            "Check the passport against the application",
        ),
        "mrz_mismatch": TriageResult(
            "Document check",
            "High",
            "Visa team",
            "Passport code differs from the printed page → Visa team, High",
            "The passport's machine-readable lines don't match its printed details.",
            "Check the passport by hand",
        ),
        "page_mismatch": TriageResult(
            "Document check",
            "High",
            "Visa team",
            "Passport pages show different details → Visa team, High",
            "Two uploaded passport pages show different details.",
            "Check that both pages are from the same passport",
        ),
        "missing_number": TriageResult(
            "Document check",
            "Medium",
            "Visa team",
            "Passport number missing → Visa team, Medium",
            "No passport number was found on the uploaded passport.",
            "Check the passport and ask the customer if needed",
        ),
        "expiring": TriageResult(
            "Document check",
            "Medium",
            "Front desk",
            "Passport expired or under 6 months → Front desk, Medium",
            "The passport has expired or expires within 6 months.",
            "Help the customer send a valid passport",
        ),
        "covered_fields": TriageResult(
            "Document check",
            "Medium",
            "Front desk",
            "Passport fields are covered → Front desk, Medium",
            "Part of the uploaded passport is covered and needs review.",
            "Review the upload and ask for an unobstructed photo",
        ),
        "unreadable": TriageResult(
            "Document check",
            "Medium",
            "Front desk",
            "Unreadable walk-in passport → Front desk, Medium",
            "Some details on the passport couldn't be read.",
            "Help the customer send a clearer photo",
        ),
        "check_failed": TriageResult(
            "Document check",
            "Medium",
            "Front desk",
            "Automatic passport check failed → Front desk, Medium",
            "The passport was saved, but the automatic check failed.",
            "Check the passport by hand",
        ),
    }
)


def triage(
    reason: EscalationReason, text: str, application: Application | None
) -> TriageResult:
    if reason == "complaint":
        return _complaint(text, application)
    if reason == "urgent-travel":
        status = application.status if application else "unknown"
        return TriageResult(
            "Visa status",
            "High",
            "Visa team",
            "Travel within 72 h → High",
            f'Customer travels soon while the application is "{status}".',
            "Call the customer with an update",
        )
    return GENERAL_TRIAGE[reason]


# "I want a person": the customer's own words about what it's about pick the team.
VISA_WORDS = re.compile(r"\bvisa\b|appointment|passport", re.IGNORECASE)
PERSON_PAYMENT = TriageResult(
    "Payments",
    "Medium",
    "Finance",
    "Person request about a payment → Finance, Medium",
    "Customer asked for a person about a payment.",
    "Reply to the customer",
)
NO_CONTACT_ACTION = "Reply in the chat: no email given, the customer is waiting there"


def triage_new_enquiry(service: str | None, *, has_contact: bool) -> TriageResult:
    """A new customer starting a service: the Front desk sets it up with them."""
    result = GENERAL_TRIAGE["new-enquiry"]
    if service:
        result = replace(result, why=f'New customer needs: "{service}"')
    if has_contact:
        return replace(result, next_action="Email the customer to get them started")
    return replace(
        result,
        priority="High",
        rule=f"{result.rule}; no contact details → High",
        next_action=NO_CONTACT_ACTION,
    )


def triage_person_request(
    reason: str | None,
    *,
    urgent: bool,
    complaint: bool,
    has_contact: bool,
    application: Application | None,
) -> TriageResult:
    """Route a person request with the existing rules, read on what it's about.

    Urgent travel and complaints keep their own triage; a payment goes to Finance;
    a known case goes to its service team. Without an email the ticket is High, so
    someone answers in the chat while the customer may still be there."""
    text = reason or ""
    general = GENERAL_TRIAGE["human"]
    if urgent:
        result = triage("urgent-travel", text, application)
    elif complaint:
        result = _complaint(text, application)
    elif PAYMENT_WORDS.search(text):
        result = PERSON_PAYMENT
    elif application is not None:
        team = _team_for_service(application.service)
        result = replace(general, team=team, rule=f"Person request → {team}, Medium")
    elif VISA_WORDS.search(text):
        result = replace(
            general, team="Visa team", rule="Person request about a visa → Visa team"
        )
    else:
        result = general
    if reason:
        result = replace(result, why=f'Customer asked for a person: "{reason}"')
    else:
        result = replace(result, why=general.why)
    if not has_contact:
        result = replace(
            result,
            priority="High",
            rule=f"{result.rule}; no contact details → High",
            next_action=NO_CONTACT_ACTION,
        )
    return result
