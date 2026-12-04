"""Customer-facing wording for the deterministic chat policy."""

from app.cases.applications import Application
from app.chat.schemas import Chip, EscalationReason
from app.chat.session_store import Escalation
from app.chat.triage import TriageResult, reply_within
from app.knowledge.faq import FaqEntry

MENU = "I can check an application, tell you what is missing, move an appointment or answer a question."
GREETING_QUESTION = "How can I help you today?"
ASK_NAME = "What's your full name?"
RETRY_NAME = "I need your full name to look this up."
ASK_REFERENCE = "What's your application reference? It looks like BVS-12345."
INVALID_DETAILS = (
    "I couldn't verify these details. Please check your full name and application "
    "reference, or I can connect you with a person."
)
NO_REFERENCE_HANDOFF = (
    "A staff member can help verify your identity. "
    "Would you like me to connect you with a person?"
)
HANDOFF_DECLINED = (
    "No problem. If you find your reference, just send it here with your full name."
)
NONSENSE_FALLBACK = (
    "I'm not able to help with that. When you're ready, just tell me what you need."
)
NONSENSE_NAME_RETRY = f"{RETRY_NAME} For example, Aisha Khan."
NONSENSE_REQUEST_RETRY = "Could you tell me what you need? For example, I want to check my application status."
ABUSE_BOUNDARY = (
    "I can help with your request. Please keep the conversation respectful."
)
NEW_ENQUIRY_OFFER = (
    "Would you like me to connect you with our Front desk to get started?"
)
NEW_ENQUIRY_DECLINED = "No problem. Just ask if you have any other questions."
OFF_TOPIC = (
    "I can only help with BVS applications, appointments and questions about our services. "
    "What can I help you with?"
)
SENSITIVE_NUMBER_WARNING = (
    "For your security, please don't share card or ID numbers in this chat."
)
MALFORMED_REFERENCE = (
    "That reference doesn't look quite right. It should look like BVS-12345. "
    "Could you check and send it again?"
)
AISHA = Chip(
    label="Use Aisha's details",
    say="Aisha Khan, BVS-10234. My visa is 2 weeks late, this is unacceptable!",
)
STATUS = Chip(
    label="Check a status",
    say="Omar Haddad, BVS-10102. What is the status of my application?",
)
RESCHEDULE = Chip(
    label="Move an appointment",
    say="Rahul Menon, BVS-10198. Can I reschedule my appointment?",
)
FEES = Chip(label="Fees", say="How much does a visit visa cost?")
PERSON = Chip(label="Talk to a person", say="I want to talk to a person")
TOO_LONG = Chip(
    label="This is taking too long", say="This is taking too long, it has been 2 weeks!"
)
SAMPLE_CHIPS = (AISHA, STATUS, RESCHEDULE, FEES)


def greeting() -> str:
    return f"Hello! {MENU} {GREETING_QUESTION}"


def closing(name: str | None) -> str:
    first = _first_name(name)
    return f"You're welcome{', ' + first if first else ''}! If there's anything else, just ask."


def ask_for_details(has_name: bool, is_complaint: bool) -> str:
    sorry = "I'm sorry to hear that. " if is_complaint else ""
    question = ASK_REFERENCE if has_name else ASK_NAME
    return f"{sorry}I can look into it right away. {question}"


def _first_name(name: str | None) -> str:
    parts = name.split(maxsplit=1) if name else ()
    return parts[0].title() if parts else ""


def _thanks(name: str | None) -> str:
    first = _first_name(name)
    return f"Thanks, {first}. " if first else ""


def status(name: str | None, application: Application) -> str:
    head = (
        f"{_thanks(name)}Your {application.service.lower()} application "
        f"**{application.ref}** is **{application.status}**"
    )
    if application.blocker:
        return f"{head}, but it is waiting for your **{application.blocker}**."
    approved = (
        " The visa will be emailed within 24 hours."
        if application.status == "Approved"
        else ""
    )
    appointment = (
        f" Your appointment is {application.appointment}."
        if application.appointment
        else ""
    )
    return f"{head}.{approved}{appointment}"


def missing(application: Application) -> str:
    if application.blocker:
        return (
            f"For **{application.ref}** we still need your **{application.blocker}**."
            " Send it here and I'll check it straight away:"
        )
    return f"Good news: nothing is missing for **{application.ref}**."


def offer_slots(name: str | None, application: Application) -> str:
    current = (
        f"Your current appointment is {application.appointment}. "
        if application.appointment
        else ""
    )
    return f"{_thanks(name)}{current}These slots are free at the service centre:"


def booked(ref: str, slot: str) -> str:
    return f"Done. Your appointment for **{ref}** is now **{slot}**."


def faq(entry: FaqEntry | None) -> str:
    if entry is None:
        return f"Sorry, I don't have an answer for that yet. {MENU}"
    return f"{entry.answer}\n\nSource: FAQ · {entry.title} (sample content)"


def not_understood() -> str:
    return f"Sorry, I didn't quite get that. {MENU}"


def already_escalated(escalation: Escalation) -> str:
    return (
        f"Your case is already with our {escalation.team}. I've added your message, "
        f"and a person will reply {reply_within(escalation.priority)}."
    )


def _complaint(
    result: TriageResult, first: str, application: Application | None
) -> str:
    handed_to = f"our {result.team}"
    when = reply_within(result.priority)
    if application and application.blocker and application.days_open:
        return (
            f"I'm sorry for the delay{first}. Your {application.service.lower()} is "
            f"**{application.status}**, but it has been on hold for {application.days_open} "
            f"days because we're missing your **{application.blocker}**.\n\n"
            f"I've passed this to {handed_to} ({result.priority.lower()} priority). A person will "
            f"reply {when}. "
            f"You can send the {application.blocker} here now."
        )
    return (
        f"I'm sorry about this{first}. I've passed your complaint to {handed_to}. "
        f"A person will reply {when}."
    )


def escalation(
    reason: EscalationReason,
    result: TriageResult,
    name: str | None,
    application: Application | None,
) -> str:
    first_name = _first_name(name)
    first = f", {first_name}" if first_name else ""
    handed_to = f"our {result.team}"
    when = reply_within(result.priority)
    match reason:
        case "complaint":
            return _complaint(result, first, application)
        case "urgent-travel":
            status_line = (
                f" Your application **{application.ref}** is **{application.status}**."
                if application
                else ""
            )
            prompt = f" {ASK_NAME}" if application is None else ""
            return (
                f"I understand this is urgent{first}.{status_line} I've flagged it to {handed_to} "
                f"(high priority), and someone will call you {when}.{prompt}"
            )
        case "unsupported-language":
            return (
                "Sorry, I can only reply in English for now. I've asked an Arabic-speaking "
                f"colleague on {handed_to} to continue this chat {when}.\n"
                "عذراً، سيتابع معك أحد زملائنا باللغة العربية قريباً."
            )
        case "not-understood":
            return (
                f"Sorry, I'm still not sure what you need. I've passed this chat to {handed_to}, "
                f"so a person can help. They will reply here {when}."
            )
        case "new-enquiry":
            return f"Of course. I've passed your enquiry to {handed_to}. A person will reply here {when}."
        case "human":
            return (
                f"Of course. I've passed this chat to {handed_to} with everything you've told me, "
                f"so you won't need to repeat yourself. A person will reply here {when}."
            )
