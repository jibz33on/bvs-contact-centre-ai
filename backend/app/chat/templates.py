"""Customer-facing wording for the deterministic chat policy."""

from app.cases.applications import Application
from app.chat.document_request import DOCUMENT_LABELS, DocumentKind, blocker_document
from app.chat.schemas import Chip, EscalationReason, Priority, Team
from app.chat.session_store import Escalation
from app.chat.third_party import Voice
from app.chat.triage import TriageResult, reply_within
from app.knowledge.faq import FaqEntry

REFERENCE_DIGITS = 5
MENU = "I can check an application, tell you what is missing, move an appointment or answer a question."
GREETING_QUESTION = "How can I help you today?"
ASK_NAME = "What's your full name?"
RETRY_NAME = "I need your full name to look this up."
REFERENCE_HINT = "It's in your confirmation email and starts with BVS."
ASK_DETAILS = (
    "Could you share your full name and your application reference? "
    f"{REFERENCE_HINT} If you don't have it handy, that's fine too."
)
ASK_REFERENCE = (
    f"And your application reference? {REFERENCE_HINT} "
    "If you don't have it, no problem, just say so."
)
INVALID_DETAILS = (
    "I couldn't find an application with those details. Could you double-check the "
    "reference in your confirmation email? If it still doesn't match, no problem: "
    "I can open an enquiry so our team can find it for you."
)
NO_REFERENCE_CHIP = Chip(label="I don't have it", say="I don't have my reference")


def reference_not_found(name: str, ref: str) -> str:
    """Never says whether the reference exists for someone else."""
    return (
        f"I couldn't find **{ref}** under {name}. Could you check it once more? "
        "If you don't have it, I can find your application with your email instead."
    )


NONSENSE_FALLBACK = (
    "I'm not able to help with that. When you're ready, just tell me what you need."
)
# After repeated nonsense the chat stops offering options and closes politely; no ticket.
CHAT_CLOSED = "Thanks for your time. If you need help with an application, just send a message any time."
NONSENSE_NAME_RETRY = f"{RETRY_NAME} For example, Aisha Khan."
NONSENSE_REQUEST_RETRY = "Could you tell me what you need? For example, I want to check my application status."
ABUSE_BOUNDARY = (
    "I can help with your request. Please keep the conversation respectful."
)
NEW_ENQUIRY_OFFER = (
    "Would you like me to connect you with our Front desk to get started?"
)
HOW_IT_WORKS = (
    "I can check an existing application, tell you which documents are missing, move an "
    "appointment and answer questions about our services. If you're starting something "
    "new, our Front desk sets it up with you: I'll take your name, email and the service "
    "you need, and they'll get back to you."
)
NEW_ENQUIRY_DECLINED = "No problem. Just ask if you have any other questions."
OFF_TOPIC = (
    "I can only help with BVS applications, appointments and questions about our services. "
    "What can I help you with?"
)
SENSITIVE_NUMBER_WARNING = (
    "For your security, please don't share card or ID numbers in this chat."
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
DOCUMENT_CHIPS = (
    Chip(label="Passport", say="My passport"),
    Chip(label="Visa copy", say="My visa copy"),
    Chip(label="Emirates ID", say="My Emirates ID"),
)
ENQUIRY = Chip(label="Open an enquiry", say="I don't have my reference")
TOO_LONG = Chip(
    label="This is taking too long", say="This is taking too long, it has been 2 weeks!"
)
SAMPLE_CHIPS = (AISHA, STATUS, RESCHEDULE, FEES)
# The final, simplest try: plain topics the customer can tap instead of explaining.
TOPIC_CHIPS = (
    Chip(label="Visa status", say="I want to check my visa status"),
    Chip(label="Documents", say="Which documents are missing?"),
    Chip(label="Appointment", say="I need to change my appointment"),
    Chip(label="Complaint or refund", say="I want to make a complaint"),
    PERSON,
)


def greeting() -> str:
    return f"Hello! {MENU} {GREETING_QUESTION}"


def closing(name: str | None) -> str:
    first = _first_name(name)
    return f"You're welcome{', ' + first if first else ''}! If there's anything else, just ask."


def coming_back_later(name: str | None, document_label: str | None) -> str:
    first = _first_name(name)
    start = f"No problem{', ' + first if first else ''}."
    if document_label is None:
        return f"{start} Come back any time. Take care."
    return (
        f"{start} When you have your new {document_label}, just come back and "
        "upload it here. Take care."
    )


def ask_for_details(
    name: str | None, has_ref: bool, is_complaint: bool, is_upload: bool = False
) -> str:
    if name:
        return f"{_thanks(name)}{ASK_REFERENCE}"
    if is_complaint:
        opening = "I'm sorry to hear that. I can look into it right away."
    elif is_upload:
        opening = "Sure. So I attach it to the right application,"
    else:
        opening = "Sure, I can check that for you."
    question = "Could you share your full name?" if has_ref else ASK_DETAILS
    if is_upload:
        question = question[0].lower() + question[1:]
    return f"{opening} {question}"


def ask_for_other(speaker: str | None, relation: str, has_ref: bool) -> str:
    """Someone asking for a family member or friend: ask for that person's details."""
    hello = f"Of course, {speaker}. " if speaker else "Of course. "
    if has_ref:
        return (
            f"{hello}What's your {relation}'s full name, as it is on the application?"
        )
    return (
        f"{hello}What's your {relation}'s full name and application reference? The "
        f"reference is in the confirmation email and starts with BVS. {ASK_IF_LOST}"
    )


ASK_IF_LOST = "If you can't find it, that's fine too."


def ask_for_other_reference(speaker: str | None, applicant: str) -> str:
    first = applicant.split()[0].title()
    return (
        f"{_thanks(speaker)}And {first}'s application reference? It's in the "
        f"confirmation email and starts with BVS. {ASK_IF_LOST}"
    )


def ask_for_surname(first_name: str, has_ref: bool) -> str:
    question = f"Thanks, {first_name}. What's your surname?"
    if has_ref:
        return question
    return (
        f"{question} If you have your application reference too (it starts with "
        "BVS), send it along."
    )


def malformed_reference(name: str | None, digits: int) -> str:
    if digits < REFERENCE_DIGITS:
        problem = "looks a digit or two short"
    elif digits > REFERENCE_DIGITS:
        problem = "has a digit too many"
    else:
        problem = "doesn't look quite right"
    return (
        f"{_thanks(name)}That reference {problem}. References are BVS followed by "
        "five numbers, like BVS-12345. Could you check your confirmation email? "
        "If you can't find it, just tell me and we'll find it another way."
    )


def team_name(team: Team) -> str:
    """How a team reads in a sentence: "our Finance team", "our Visa team"."""
    return "Finance team" if team == "Finance" else team


def _first_name(name: str | None) -> str:
    parts = name.split(maxsplit=1) if name else ()
    return parts[0].title() if parts else ""


def _thanks(name: str | None) -> str:
    first = _first_name(name)
    return f"Thanks, {first}. " if first else ""


# Statuses read as a sentence: "is in review", never "is In review".
STATUS_PHRASES = {
    "Appointment booked": "booked in for an appointment",
    "Biometrics booked": "booked in for biometrics",
    "Documents required": "waiting for documents",
    "Awaiting embassy decision": "awaiting a decision from the embassy",
}


def status_phrase(status: str) -> str:
    return STATUS_PHRASES.get(status, status.lower())


def status(voice: Voice, application: Application, is_received: bool = False) -> str:
    head = (
        f"{_thanks(voice.thanks_name)}{voice.owner} {application.service.lower()} "
        f"application **{application.ref}** is **{status_phrase(application.status)}**"
    )
    if application.blocker and is_received:
        return (
            f"{head}. We've received {voice.possessive} **{application.blocker}** "
            "and our team is checking it."
        )
    if application.blocker:
        return (
            f"{head}, but it is waiting for {voice.possessive} "
            f"**{application.blocker}**."
        )
    approved = (
        " The visa will be emailed within 24 hours."
        if application.status == "Approved"
        else ""
    )
    appointment = (
        f" {voice.owner} appointment is {application.appointment}."
        if application.appointment
        else ""
    )
    return f"{head}.{approved}{appointment}"


def _owner_in_sentence(voice: Voice) -> str:
    return voice.owner if voice.behalf else voice.possessive


def missing(voice: Voice, application: Application, is_received: bool = False) -> str:
    owner = _owner_in_sentence(voice)
    if application.blocker and is_received:
        return (
            f"We've received {owner} **{application.blocker}** for "
            f"**{application.ref}**, and our team is checking it."
        )
    if application.blocker:
        return (
            f"For **{application.ref}** we still need {owner} "
            f"**{application.blocker}**. You can send it here{voice.behalf}. "
            f"{upload_rules(blocker_document(application.blocker))}"
        )
    return f"Good news: nothing is missing for **{application.ref}**."


# Two-sided documents: ask for both pages so nothing is missing when the team checks.
TWO_SIDED: frozenset[DocumentKind | None] = frozenset({"passport", "emirates-id"})


def upload_rules(document: DocumentKind | None) -> str:
    """What one upload may contain, said before the customer picks files."""
    pages = (
        "Please include the front page (with the photo) and the back page. "
        if document in TWO_SIDED
        else ""
    )
    return f"{pages}You can send up to 4 files: PDF, PNG or JPEG, each under 10 MB."


def upload_offer(voice: Voice, application: Application, document: DocumentKind) -> str:
    """Yes to sending a document. A different document than the one the application is
    waiting for is welcome too, with a reminder of the missing one."""
    owner = _owner_in_sentence(voice)
    rules = upload_rules(document)
    if document == blocker_document(application.blocker):
        return (
            f"Yes, you can upload {owner} **{application.blocker}** "
            f"here{voice.behalf}. {rules}"
        )
    offer = (
        f"Yes, you can upload {owner} {DOCUMENT_LABELS[document]} here{voice.behalf}. "
        f"{rules}"
    )
    if application.blocker:
        return (
            f"{offer} We also still need {owner} **{application.blocker}**, so please "
            "send that next."
        )
    return offer


UNSUPPORTED_DOCUMENT = (
    "Right now I can only take a passport, visa copy or Emirates ID here. For other "
    "documents, our team can help. Would you like to upload one of those three instead?"
)


def upload_declined(first_name: str | None) -> str:
    name = f", {first_name}" if first_name else ""
    return (
        f"No problem{name}. You can send it here any time. Is there anything else I can "
        "help with?"
    )


def ask_document(voice: Voice) -> str:
    return (
        f"Happy to take it{voice.behalf}. Which document would you like to upload: "
        "passport, visa copy or Emirates ID?"
    )


def delay_on_approved(voice: Voice, application: Application) -> str:
    """A delay complaint about a visa that is already approved: sorry, then the news."""
    first = f", {voice.thanks_name}" if voice.thanks_name else ""
    return (
        f"Sorry for the wait{first}. Good news: {voice.possessive} "
        f"{application.service.lower()} (**{application.ref}**) is **approved**, and the "
        "visa will be emailed within 24 hours."
    )


def offer_slots(name: str | None, application: Application) -> str:
    current = (
        f"Your current appointment is {application.appointment}. "
        if application.appointment
        else ""
    )
    return f"{_thanks(name)}{current}These slots are free at the service centre:"


def booked(ref: str, slot: str) -> str:
    return f"Done. Your appointment for **{ref}** is now **{slot}**."


def faqs(entries: tuple[FaqEntry, ...]) -> str:
    """One or two answers, with a single source line naming both."""
    answers = "\n\n".join(entry.answer for entry in entries)
    titles = " · ".join(entry.title for entry in entries)
    return f"{answers}\n\nSource: FAQ · {titles} (sample content)"


def no_need_to_speed_up(voice: Voice) -> str:
    return (
        f"There's no need to pay extra: {voice.possessive} visa is already approved and "
        "will be emailed within 24 hours."
    )


def faq(entry: FaqEntry | None) -> str:
    if entry is None:
        return f"Sorry, I don't have an answer for that yet. {MENU}"
    return f"{entry.answer}\n\nSource: FAQ · {entry.title} (sample content)"


def not_understood() -> str:
    """First try: say so and show what the assistant can do."""
    return f"Sorry, I didn't quite get that. {MENU}"


# Second try: help the customer say it another way.
NOT_UNDERSTOOD_REPHRASE = (
    "Sorry, I'm still not sure I understood. Could you say it in a few words? "
    'For example: "Where is my visa?", "I need to change my appointment" or "I want a refund".'
)
# Third and final try: as simple as possible, with topics to tap (TOPIC_CHIPS).
NOT_UNDERSTOOD_OPTIONS = (
    "I'm trying to understand, but I can't quite get it. Which of these is it about?"
)


REFERENCE_STILL_WORKS = (
    "If you find your reference (it starts with BVS), share it here and I'll check "
    "right away."
)


def already_escalated(escalation: Escalation, *, no_case_yet: bool = False) -> str:
    reply = (
        f"Your case is already with our {team_name(escalation.team)}. I've added "
        "your message, "
        f"and a person will reply {reply_within(escalation.priority)}."
    )
    return f"{reply} {REFERENCE_STILL_WORKS}" if no_case_yet else reply


def _complaint(
    result: TriageResult, first: str, application: Application | None
) -> str:
    handed_to = f"our {team_name(result.team)}"
    if application and application.blocker and application.days_open:
        return (
            f"I'm sorry for the delay{first}. Your {application.service.lower()} is "
            f"**{status_phrase(application.status)}**, but it has been on hold for {application.days_open} "
            f"days because we're missing your **{application.blocker}**.\n\n"
            f"I've passed this to {handed_to} ({result.priority.lower()} priority). "
            f"You can send the {application.blocker} here now."
        )
    return f"I'm sorry about this{first}. I've passed your complaint to {handed_to}."


def escalation(
    reason: EscalationReason,
    result: TriageResult,
    name: str | None,
    application: Application | None,
) -> str:
    first_name = _first_name(name)
    first = f", {first_name}" if first_name else ""
    handed_to = f"our {team_name(result.team)}"
    when = reply_within(result.priority)
    match reason:
        case "complaint":
            return _complaint(result, first, application)
        case "urgent-travel":
            status_line = ""
            if application and application.appointment:
                status_line = (
                    f" Your appointment for **{application.ref}** is "
                    f"{application.appointment}."
                )
            elif application:
                status_line = (
                    f" Your application **{application.ref}** is "
                    f"**{status_phrase(application.status)}**."
                )
            if application is None:
                return (
                    f"I understand this is urgent{first}. I've flagged it to {handed_to} "
                    f"(high priority), and someone will call you {when}. {ASK_NAME}"
                )
            return (
                f"I understand this is urgent{first}.{status_line} I've flagged it to "
                f"{handed_to} (high priority)."
            )
        case "unsupported-language":
            return (
                "Sorry, I can only reply in English for now. I've asked an Arabic-speaking "
                f"colleague on {handed_to} to continue this chat {when}.\n"
                "عذراً، سيتابع معك أحد زملائنا باللغة العربية قريباً."
            )
        case "not-understood":
            return (
                f"Sorry, I still couldn't understand. I've passed this chat to {handed_to}, "
                "so a person can help."
            )
        case "case-lookup":
            return f"I've opened an enquiry with {handed_to}. A person will reply here {when}."
        case "new-enquiry":
            return f"Of course. I've passed your enquiry to {handed_to}."
        case "upload-failed":
            return f"I've passed this to {handed_to}, so a person can help you send it."
        case "human":
            return (
                f"Of course. I've passed this chat to {handed_to} with everything you've told me, "
                "so you won't need to repeat yourself."
            )


# How the customer is contacted after a ticket. Staff reach out by email only, so nobody
# has to watch the chat around the clock; without an email, the ticket number is the way back.
ASK_CONTACT_EMAIL = "What's the best email to reach you on?"
NO_CONTACT_EMAIL = (
    "No problem. If you contact us again, just mention your ticket number, "
    "shown at the top of this chat."
)


def mask_email(email: str) -> str:
    """aisha@example.com -> a•••@example.com, so the full address is never repeated."""
    user, _, domain = email.rpartition("@")
    user = user.lstrip('"')
    return f"{user[0]}•••@{domain}" if user and domain else "•••"


def contact_line(priority: Priority, email: str | None) -> str:
    """The last sentence of a ticket reply: when and how a person will be in touch."""
    when = reply_within(priority)
    if email:
        return f"A person will contact you {when} at {mask_email(email)}."
    return f"A person will contact you {when}. {ASK_CONTACT_EMAIL}"


# --- "I want a person": details first, so staff get a useful ticket ---
ASK_PERSON_REASON = (
    "So our team can help you in the best possible way, could you tell me briefly "
    "what it's about?"
)
PERSON_EMAIL_NEEDED = (
    "I need an email so our team can get back to you. What's the best one to use?"
)


def person_ask_contact(first_name: str | None) -> str:
    if first_name:
        return (
            f"Of course, {first_name}. So our team can get back to you, what's the "
            "best email to reach you?"
        )
    return (
        "Of course, I can arrange that. So the right person can get back to you, "
        "what's your name and the best email to reach you?"
    )


def person_email_again(first_name: str | None) -> str:
    return (
        f"Thanks, {first_name}. {PERSON_EMAIL_NEEDED}"
        if first_name
        else PERSON_EMAIL_NEEDED
    )


ASK_NEW_ENQUIRY_SERVICE = (
    "Which service do you need, and for which country? For example, a visit visa "
    "for the UK, or document attestation."
)


def new_enquiry_ask_service(first_name: str | None, opening: str) -> str:
    who = f", {first_name}" if first_name else ""
    return f"{opening}{who}. {ASK_NEW_ENQUIRY_SERVICE}"


def person_ask_reason(first_name: str | None, opening: str) -> str:
    who = f", {first_name}" if first_name else ""
    return f"{opening}{who}. {ASK_PERSON_REASON}"


def person_no_contact(team: Team, priority: Priority) -> str:
    return (
        f"No problem. I've passed this to our {team_name(team)} with what you've "
        "told me. As we "
        f"don't have an email for you, they'll reply here in this chat "
        f"{reply_within(priority)}, so please keep this window open."
    )


def contact_thanks(priority: Priority, email: str) -> str:
    return f"Thanks. A person will contact you {reply_within(priority)} at {mask_email(email)}."


# --- After an upload (piece 1: the files are saved, not yet read) ---
UPLOAD_NOT_SAVED = (
    "Sorry, I couldn't save that just now. Please try again in a moment, here:"
)
UPLOAD_TRY_AGAIN = "You can try again here:"
_REJECTED: dict[str, str] = {
    "no_files": "I didn't receive a file.",
    "too_many_files": "That's more than 4 files. Please send up to 4 at once.",
    "empty": "{name} looks empty. Please try another file.",
    "too_large": "{name} is over 10 MB. Please send a smaller file.",
    "wrong_type": "{name} isn't a PDF, PNG or JPEG. Please send one of those.",
    "unreadable": (
        "I couldn't open {name}. It may be damaged or password-protected. "
        "Please try another file."
    ),
    "too_many_pages": (
        "That's more than 4 pages in total. Please send just the document's pages."
    ),
}
MAX_SHOWN_NAME = 60


def upload_rejected(reason: str, file_name: str | None) -> str:
    """Exactly what was wrong, naming the customer's own file when there is one."""
    name = (file_name or "That file").replace("*", "").replace("_", " ")
    return _REJECTED[reason].format(name=name[:MAX_SHOWN_NAME])


ADD_BACK_PAGE = "If you have the back page too, you can add it here:"


def _thanks_sentence(first_name: str | None) -> str:
    return f"Thanks, {first_name}." if first_name else "Thanks."


def _sorry_start(first_name: str | None) -> str:
    return f"Sorry, {first_name}," if first_name else "Sorry,"


def passport_good(
    first_name: str | None, whose: str, *, has_application: bool = True
) -> str:
    checked = (
        f"{_thanks_sentence(first_name)} I've checked {whose} passport and it's all "
        "in order ✓"
    )
    if not has_application:
        return checked
    application = "Your" if whose == "your" else "The"
    return f"{checked} {application} application can now move ahead."


def walk_in_upload_offer(first_name: str | None) -> str:
    """A name but no application reference: they can still have a passport checked."""
    return (
        f"{_thanks(first_name)}You can upload your passport here and I'll check it "
        "straight away. If you have a BVS application reference, type it instead and "
        f"I'll add the passport to your application. {upload_rules('passport')}"
    )


WALK_IN_FOLLOW_UP = "It's saved for our team to look at."


def passport_under_review(first_name: str | None, whose: str) -> str:
    return (
        f"{_thanks_sentence(first_name)} I've received {whose} passport. "
        "Our team will review it and get back to you."
    )


def passport_expiring(first_name: str | None) -> str:
    return (
        f"{_thanks_sentence(first_name)} It looks like this passport has expired or expires "
        "within 6 months. We need a passport that's valid for at least 6 more months. "
        "If you have a renewed one, you can upload it here:"
    )


def passport_needs_back_page(first_name: str | None) -> str:
    return (
        f"{_thanks_sentence(first_name)} I've saved this page, but some details aren't on it. "
        "They may be on the back. Could you add the back page?"
    )


def passport_unreadable(first_name: str | None, fields: tuple[str, ...] = ()) -> str:
    issue = (
        f"I couldn't read: {', '.join(fields)}."
        if fields
        else "I couldn't read that clearly."
    )
    return (
        f"{_sorry_start(first_name)} {issue} Could you upload a clearer "
        "photo of the passport's photo page, with the two lines of code at the bottom "
        "showing?"
    )


def passport_wrong_document(first_name: str | None, is_back_page: bool) -> str:
    page = "back page" if is_back_page else "photo page"
    return (
        f"{_sorry_start(first_name)} that doesn't look like a passport page. Could you upload "
        f"the passport's {page}?"
    )


def _saved(has_follow_up: bool) -> str:
    if has_follow_up:
        return "saved it securely. Our team will check it and get back to you."
    return f"saved it securely. {WALK_IN_FOLLOW_UP}"


def back_page_received(
    first_name: str | None,
    whose: str,
    document: DocumentKind,
    *,
    has_follow_up: bool = True,
) -> str:
    thanks = f"Thanks, {first_name}." if first_name else "Thanks."
    return (
        f"{thanks} I've received the back page of {whose} {DOCUMENT_LABELS[document]} "
        f"and {_saved(has_follow_up)}"
    )


def upload_received(
    first_name: str | None,
    whose: str,
    document: DocumentKind,
    files: int,
    *,
    has_follow_up: bool = True,
) -> str:
    thanks = f"Thanks, {first_name}." if first_name else "Thanks."
    count = f"{files} file{'s' if files != 1 else ''}"
    return (
        f"{thanks} I've received {whose} {DOCUMENT_LABELS[document]} ({count}) and "
        f"{_saved(has_follow_up)}"
    )
