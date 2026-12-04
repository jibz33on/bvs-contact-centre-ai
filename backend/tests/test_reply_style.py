"""Style cleanup changes typography, never facts."""

from app.chat.reply_check import is_grounded
from app.chat.reply_style import tidy_style


def test_slots_are_not_bold_and_british_spelling_is_used() -> None:
    reply = "Visit the service center on **Thu 10 Dec, 11:30** for **BVS-10198**, **In review**."
    cleaned = tidy_style(reply, {"ref": "BVS-10198", "status": "In review"})
    assert (
        cleaned
        == "Visit the service centre on Thu 10 Dec, 11:30 for **BVS-10198**, **In review**."
    )
    assert is_grounded(cleaned, reply, {"ref": "BVS-10198", "status": "In review"})


def test_style_cleanup_does_not_hide_changed_facts() -> None:
    cleaned = tidy_style(
        "**BVS-99999** is **Approved**.", {"ref": "BVS-10198", "status": "In review"}
    )
    assert not is_grounded(
        cleaned,
        "**BVS-10198** is **In review**.",
        {"ref": "BVS-10198", "status": "In review"},
    )
