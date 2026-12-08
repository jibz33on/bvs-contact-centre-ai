"""Find an application by name and email when the customer has no reference.

The customer can give the details in any order and in pieces ("Aysha", then "Khan",
then the email). Each reply thanks them for what they gave and asks only for what is
still missing; a message with none of it is answered, then asked a different way.
Contact details never go to Nova.
"""

import re
from collections.abc import Callable
from dataclasses import replace
from typing import get_args

from app.cases.applications import Application, ApplicationRepository
from app.chat import edge_cases, enquiry
from app.chat.identity import lookup_name, single_name_word
from app.chat.policy_result import PolicyResult, Turn
from app.chat.schemas import CaseIntent, Chip, Understood
from app.chat.session_store import ApplicationLookup, SessionMemory
from app.chat.understanding import INTENT_LABELS, Understanding

CASE_INTENTS = get_args(CaseIntent)
Finish = Callable[[Turn, Application], PolicyResult]
LOOKUP_EMAIL = "What's the email you applied with?"
CASE_QUESTION = re.compile(r"(?:why|when|where|how long|what)\b", re.IGNORECASE)
LOOKUP_NAME = "your full name as it appears on the application?"
LOOKUP_NOT_FOUND = (
    "I couldn't find an application with that name and email. It may be under a "
    "different email address. Would you like to try another one, or shall I pass "
    "this to our team to find it for you?"
)
LOOKUP_EMAIL_AGAIN = (
    "Sure, let's try again. What's the email you applied with? Please type it exactly "
    "as it appears in your confirmation email."
)
LOOKUP_EMAIL_TYPO = (
    "That email doesn't look quite right. Could you check it and send it again?"
)
# After a miss, these mean "let me try another email", never a person's name.
RETRY_WORDS = re.compile(
    r"^(?:yes|yeah|ok(?:ay)?|sure|please)?[\s,]*"
    r"(?:(?:check|try|search|look)(?: it)? again|(?:try )?(?:an)?other (?:one|email)"
    r"|(?:a )?different (?:one|email)|yes|yeah|ok(?:ay)?|sure|please)$",
    re.IGNORECASE,
)
TRY_ANOTHER_EMAIL = "Try another email"
PASS_TO_TEAM = "Pass it to the team"


def lookup_opening(name: str | None) -> str:
    if name is None:
        return (
            "No problem, I can find it another way. "
            "What's your full name and the email you applied with?"
        )
    first = name.split()[0].title()
    return f"No problem, {first}, I can find it with your email instead. {LOOKUP_EMAIL}"


def looks_like_broken_email(message: str, found: re.Match[str] | None) -> bool:
    """An "@" that isn't one clean email: two of them, or a start like "+name@"."""
    if "@" not in message:
        return False
    return found is None or message.count("@") > 1 or found[0][0] in "+.-"


def lookup_turn(memory: SessionMemory) -> Turn:
    return Turn(Understood(intent="details", label=INTENT_LABELS["details"]), memory)


def continue_application_lookup(
    message: str,
    reading: Understanding,
    memory: SessionMemory,
    repository: ApplicationRepository,
    finish: Finish,
) -> PolicyResult | None:
    """Complete email verification without passing contact details to Nova."""
    lookup = memory.application_lookup
    if lookup is None or reading.ref or edge_cases.has_malformed_reference(message):
        return None
    turn = lookup_turn(memory)
    if lookup.choices:
        if reading.intent in enquiry.OTHER_REQUESTS or reading.intent == "faq":
            return None
        answer = message.strip().rstrip(".")
        for number, application in enumerate(lookup.choices, start=1):
            if answer in (str(number), f"Option {number}"):
                return finish(turn, application)
        return lookup_choices(turn, lookup.choices)

    supplied_email = edge_cases.EMAIL.search(message)
    if looks_like_broken_email(message, supplied_email):
        # A typo is not a try: ask again without counting a miss.
        return turn.answer("application_lookup", LOOKUP_EMAIL_TYPO, {})
    if (
        lookup.email_retry
        and supplied_email is None
        and RETRY_WORDS.match(message.strip(" .!?"))
    ):
        return turn.answer("application_lookup", LOOKUP_EMAIL_AGAIN, {})
    name_text = (
        f"{message[: supplied_email.start()]} {message[supplied_email.end() :]}"
        if supplied_email
        else message
    )
    corrected_name = lookup_name(name_text.strip(" ,.;:"), memory.name)
    if lookup.email_retry and supplied_email is None:
        answer = message.strip(" .!?").casefold()
        if answer == PASS_TO_TEAM.casefold():
            return enquiry.resume(
                replace(memory, application_lookup=None, lookup_finished=True),
                lookup.enquiry,
            )
        if answer == TRY_ANOTHER_EMAIL.casefold():
            return turn.answer("application_lookup", LOOKUP_EMAIL, {})
    if answer_is_pass_to_team(message):
        return enquiry.resume(
            replace(memory, application_lookup=None, lookup_finished=True),
            lookup.enquiry,
        )

    if enquiry.declines_email(message, reading) or (
        supplied_email is None
        and message.strip(" .!").lower()
        in {"i have no email", "i don't have email", "i didn't apply with an email"}
    ):
        return enquiry.resume(
            replace(memory, application_lookup=None, lookup_finished=True),
            lookup.enquiry,
        )
    if (
        supplied_email is None
        and corrected_name is None
        and (reading.intent in enquiry.OTHER_REQUESTS or reading.intent == "faq")
    ):
        return None
    first_name = lookup_first = lookup.first_name
    if corrected_name is None and memory.name is None and supplied_email is None:
        word = single_name_word(message)
        if word and first_name and word.casefold() != first_name.casefold():
            corrected_name = f"{first_name} {word}"
        elif word:
            first_name = word
    if lookup.email_retry and supplied_email is None and corrected_name is None:
        return _ask_lookup_again(message, reading, memory, lookup)
    email = supplied_email[0] if supplied_email else lookup.email
    name = corrected_name or memory.name
    gave_details = bool(
        supplied_email or corrected_name or first_name != lookup.first_name
    )
    lookup = replace(lookup, email=email, first_name=first_name, misses=0)
    memory = replace(memory, name=name, application_lookup=lookup)
    if not gave_details:
        return _ask_lookup_again(message, reading, memory, lookup)
    if name is None or email is None:
        return lookup_turn(memory).answer(
            "application_lookup",
            _next_lookup_question(
                name, email, first_name, completed=lookup_first is not None
            ),
            {},
        )

    turn = lookup_turn(memory)
    matches = repository.find_by_name_and_email(name, email)
    if not matches:
        if lookup.email_retry:
            result = enquiry.resume(
                replace(turn.memory, application_lookup=None, lookup_finished=True),
                lookup.enquiry,
                opening="",
            )
            return replace(
                result,
                reply=(
                    "I still couldn't find it, so I'll pass this to our team. "
                    f"A few quick questions so they can track it down. {result.reply}"
                ),
            )
        retry = replace(lookup, email=email, email_retry=True)
        return lookup_turn(replace(turn.memory, application_lookup=retry)).answer(
            "application_lookup",
            LOOKUP_NOT_FOUND,
            {},
            (_chip(TRY_ANOTHER_EMAIL), _chip(PASS_TO_TEAM)),
        )
    if len(matches) == 1:
        return finish(turn, matches[0])
    return lookup_choices(turn, matches)


def _chip(text: str) -> Chip:
    return Chip(label=text, say=text)


def answer_is_pass_to_team(message: str) -> bool:
    return message.strip(" .!?").casefold() == PASS_TO_TEAM.casefold()


def _next_lookup_question(
    name: str | None, email: str | None, first_name: str | None, *, completed: bool
) -> str:
    """Thank the customer for what they just gave, then ask only for what's missing."""
    if name is None and first_name is not None:
        return f"Thanks, {first_name}. And your surname?"
    if name is None:
        return f"Thanks. And {LOOKUP_NAME}"
    if completed:  # the surname after a first name: no second "Thanks, Aysha"
        return "Got it. And the email you applied with?"
    first = name.split()[0].title()
    return f"Thanks, {first}. And the email you applied with?"


def _missing_question(name: str | None, email: str | None, first: str | None) -> str:
    if name is None and first is not None:
        return f"What's your surname, {first}?"
    if name is None and email is None:
        return "What's your full name and the email you applied with?"
    if name is None:
        return f"What's {LOOKUP_NAME}"
    return "What's the email you applied with?"


def _ask_lookup_again(
    message: str,
    reading: Understanding,
    memory: SessionMemory,
    lookup: ApplicationLookup,
) -> PolicyResult:
    """The message gave none of the details: answer it, then ask differently."""
    name, email, first = memory.name, lookup.email, lookup.first_name
    question = _missing_question(name, email, first)
    asks_about_case = (
        reading.intent in CASE_INTENTS
        or message.rstrip().endswith("?")
        or CASE_QUESTION.match(message.strip()) is not None
    )
    if asks_about_case:
        reply = f"I'll check that as soon as I've found your application. {question}"
        misses = lookup.misses
    elif lookup.misses == 0:
        example = (
            " (like name@example.com)" if email is None and name is not None else ""
        )
        reply = f"Sorry, I didn't catch that. {question[:-1]}{example}?"
        misses = 1
    else:
        reply = (
            f"I still need that to find your application. {question} "
            "Or, if you'd rather, I can pass this to our team."
        )
        misses = lookup.misses + 1
    memory = replace(memory, application_lookup=replace(lookup, misses=misses))
    chips = (_chip(PASS_TO_TEAM),) if misses > 1 else ()
    return lookup_turn(memory).answer("application_lookup", reply, {}, chips)


def lookup_choices(turn: Turn, choices: tuple[Application, ...]) -> PolicyResult:
    lookup = turn.memory.application_lookup
    assert lookup is not None
    memory = replace(
        turn.memory, application_lookup=replace(lookup, email=None, choices=choices)
    )
    options = tuple(
        Chip(label=f"{number}. {app.service} ({app.ref})", say=f"Option {number}")
        for number, app in enumerate(choices, start=1)
    )
    return lookup_turn(memory).answer(
        "application_lookup",
        "I found several applications. Which one did you mean?\n\n"
        + "\n".join(option.label for option in options),
        {},
        options,
    )
