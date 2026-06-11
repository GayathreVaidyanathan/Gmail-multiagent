"""
core/message_bus.py
Shared EmailMessage data contract between all agents.
"""

from typing import TypedDict


class EmailMessage(TypedDict, total=False):
    # Set by InboxAgent.fetch()
    id:             str
    thread_id:      str
    sender:         str
    to:             str
    subject:        str
    date:           str
    body:           str
    snippet:        str

    # Set by ClassifierAgent
    category:       str

    # Set by LabelerAgent
    platform_label: str
    topic_label:    str
    label:          str

    # Set by ComposerAgent
    draft:          str
    final_reply:    str

    # Set by DigestAgent
    summary:        str

    # Set by any agent
    status:         str


def make_message(raw: dict) -> EmailMessage:
    return EmailMessage(
        id=raw.get("id", ""),
        thread_id=raw.get("thread_id", ""),
        sender=raw.get("sender", ""),
        to=raw.get("to", ""),
        subject=raw.get("subject", "(No subject)"),
        date=raw.get("date", ""),
        body=raw.get("body", ""),
        snippet=raw.get("snippet", ""),
        category="",
        platform_label="",
        topic_label="",
        label="",
        draft="",
        final_reply="",
        summary="",
        status="pending",
    )


def is_valid(msg: EmailMessage) -> bool:
    return bool(msg.get("id")) and bool(msg.get("sender"))