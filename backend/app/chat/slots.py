"""Book an offered slot from natural wording, and confirm before moving a booked one.

"Friday please" books the Friday slot when it was just offered. Asking for a different
free slot after booking gets one "Just to check" with Yes/No chips before anything moves.
"""

import re
from dataclasses import replace

from app.cases.applications import Application, ApplicationRepository
from app.cases.demo_calendar import parse_slot, slot_label, working_day
from app.chat import templates
from app.chat.edge_cases import HANDOFF_ACCEPTANCES, HANDOFF_DECLINES, short_reply
from app.chat.identity import verified_application
from app.chat.policy_result import PolicyResult, Turn
from app.chat.schemas import AppointmentBookedAction, Chip, Understood
from app.chat.session_store import SessionMemory
from app.chat.understanding import Understanding

# Which working day ahead each free slot falls on, and its time. From Sat 5 Dec these
# are Mon 7 Dec 14:00, Thu 10 Dec 11:30 and Fri 11 Dec 09:00.
SLOT_PLAN = ((1, "14:00"), (4, "11:30"), (5, "09:00"))
DAY_NAMES = {
    "mon": "monday",
    "tue": "tuesday",
    "wed": "wednesday",
    "thu": "thursday",
    "fri": "friday",
    "sat": "saturday",
    "sun": "sunday",
}
SLOT = re.compile(
    r"^(?P<day>\w{3}) (?P<date>\d{1,2}) \w{3}, (?P<hour>\d{2}):(?P<minute>\d{2})$"
)
YES = Chip(label="Yes", say="Yes")
NO = Chip(label="No", say="No")


ANY_DAY = re.compile(r"\b(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\b")
ANY_TIME = re.compile(r"\b\d{1,2}[:.]\d{2}\b|\b\d{1,2}\s*(?:am|pm)\b")
CONFIRM_QUESTION = re.compile(
    r"\b(?:confirm(?:ed)?|is (?:it|that) (?:booked|done|definite)|get an email)\b"
)


def free_slots() -> tuple[str, ...]:
    """The demo's free slots, counted from today so they are never in the past."""
    return tuple(slot_label(working_day(n), time) for n, time in SLOT_PLAN)


def earlier_slots(appointment: str | None) -> tuple[str, ...]:
    """Free slots before the current appointment (all of them if it can't be read)."""
    slots = free_slots()
    if appointment is None:
        return slots
    try:
        current = parse_slot(appointment)
    except ValueError:
        return tuple(slot for slot in slots if slot != appointment)
    return tuple(slot for slot in slots if parse_slot(slot) < current)


def names_a_slot(message: str) -> bool:
    text = message.lower()
    return bool(ANY_DAY.search(text) or ANY_TIME.search(text))


def _mentions(text: str, slot: str) -> bool:
    parts = SLOT.match(slot)
    if parts is None:
        return False
    day = parts["day"].lower()
    hour, minute = int(parts["hour"]), parts["minute"]
    full = DAY_NAMES.get(day, day)
    day_pattern = rf"\b(?:{full}|{day})\b"
    time_pattern = (
        rf"\b0?{hour}(?:[:.]{minute})?\s*(?:am|pm)\b|\b0?{hour}[:.]{minute}\b"
    )
    day_matches = re.search(day_pattern, text) is not None
    time_matches = re.search(time_pattern, text) is not None
    # A day or time the customer names must be this slot's: "Mon 09:00" isn't Fri 09:00.
    if ANY_DAY.search(text) and not day_matches:
        return False
    if ANY_TIME.search(text) and not time_matches:
        return False
    return day_matches or time_matches


def match_slot(message: str, slots: tuple[str, ...]) -> str | None:
    """The one slot the message names by day or time; None if none or several match."""
    text = message.lower()
    exact = [slot for slot in slots if slot.lower() == text.strip()]
    if exact:
        return exact[0]
    named = [slot for slot in slots if _mentions(text, slot)]
    return named[0] if len(named) == 1 else None


def _book(
    memory: SessionMemory,
    repository: ApplicationRepository,
    application: Application,
    slot: str,
) -> PolicyResult:
    updated = repository.update_appointment(application.ref, slot)
    turn = Turn(
        Understood(intent="slot-picked", label=f"Picked a slot · {slot}"),
        replace(
            memory,
            misunderstood=0,
            offered_slots=(),
            pending=None,
            nonsense_count=0,
            new_enquiry_offered=False,
            booked_slot=slot,
            slot_change=None,
        ),
    )
    return turn.answer(
        "slot_booked",
        templates.booked(updated.ref, slot),
        {"ref": updated.ref, "appointment": slot},
        (templates.FEES,),
        (AppointmentBookedAction(ref=updated.ref, slot=slot),),
    )


def _confirm_change(
    memory: SessionMemory, application: Application, booked: str, slot: str
) -> PolicyResult:
    turn = Turn(
        Understood(intent="reschedule", label="Change the booked slot"),
        replace(memory, slot_change=slot, misunderstood=0),
    )
    return turn.answer(
        "confirm_slot_change",
        f"Just to check: move your appointment for **{application.ref}** from "
        f"{booked} to {slot}?",
        {"ref": application.ref, "appointment": booked, "new_slot": slot},
        (YES, NO),
    )


def _keep_booking(
    memory: SessionMemory, application: Application, booked: str
) -> PolicyResult:
    turn = Turn(
        Understood(intent="handoff-declined", label="Kept the booked slot"),
        replace(memory, slot_change=None, misunderstood=0),
    )
    return turn.answer(
        "slot_change_declined",
        f"No problem. Your appointment for **{application.ref}** stays at {booked}.",
        {"ref": application.ref, "appointment": booked},
    )


def _confirm_booking(
    memory: SessionMemory, application: Application, booked: str
) -> PolicyResult:
    turn = Turn(Understood(intent="reschedule", label="Booking check"), memory)
    return turn.answer(
        "slot_booked",
        f"Yes, it's confirmed: your appointment for **{application.ref}** is "
        f"**{booked}**. We don't send a separate email for appointment changes, so "
        "it's worth keeping a screenshot of this message.",
        {"ref": application.ref, "appointment": booked},
    )


def _slot_not_free(memory: SessionMemory, slots: tuple[str, ...]) -> PolicyResult:
    turn = Turn(Understood(intent="reschedule", label="Slot not available"), memory)
    return turn.answer(
        "offer_slots",
        "Sorry, that time isn't free. These are the slots I can book for you:",
        {"available_slots": "\n".join(slots)},
        tuple(Chip(label=slot, say=slot) for slot in slots),
    )


def _nothing_booked_yet(memory: SessionMemory, slots: tuple[str, ...]) -> PolicyResult:
    turn = Turn(Understood(intent="reschedule", label="Booking check"), memory)
    return turn.answer(
        "offer_slots",
        "Not yet: nothing has been booked. Pick one of these slots and I'll book it:",
        {"available_slots": "\n".join(slots)},
        tuple(Chip(label=slot, say=slot) for slot in slots),
    )


def handle_slot_reply(
    message: str,
    understanding: Understanding,
    memory: SessionMemory,
    repository: ApplicationRepository,
) -> PolicyResult | SessionMemory:
    """A booking or a change check, or the memory for the rest of the policy to use."""
    if not (memory.booked_slot or memory.offered_slots):
        return memory
    application = verified_application(memory, repository)
    if application is None:
        return memory
    if memory.slot_change and memory.booked_slot:
        answer = short_reply(message, understanding)
        if answer in HANDOFF_ACCEPTANCES:
            return _book(memory, repository, application, memory.slot_change)
        if answer in HANDOFF_DECLINES:
            return _keep_booking(memory, application, memory.booked_slot)
        memory = replace(memory, slot_change=None)
    if memory.booked_slot and CONFIRM_QUESTION.search(message.lower()):
        return _confirm_booking(memory, application, memory.booked_slot)
    offered = match_slot(message, memory.offered_slots)
    if offered:
        return _book(memory, repository, application, offered)
    if memory.offered_slots and names_a_slot(message):
        return _slot_not_free(memory, memory.offered_slots)
    if memory.offered_slots and CONFIRM_QUESTION.search(message.lower()):
        return _nothing_booked_yet(memory, memory.offered_slots)
    if memory.booked_slot:
        others = tuple(slot for slot in free_slots() if slot != memory.booked_slot)
        other = match_slot(message, others)
        if other:
            return _confirm_change(memory, application, memory.booked_slot, other)
    return memory
