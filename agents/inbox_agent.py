"""
agents/inbox_agent.py

Agent 1 — Inbox Agent
─────────────────────
The ONLY agent that touches the Gmail API directly.
All other agents work purely on EmailMessage dicts.

Responsibilities:
  - Authenticate with Gmail
  - Fetch unread emails and wrap them into EmailMessage objects
  - Send replies
  - Apply labels (read, important, custom Gmail labels)

Status → Action mapping (updated):
  "sent"              → send final_reply, mark as read
  "summarized"        → mark as important
  "labeled_spam"      → apply "Auto/Spam" label, mark as read
  "labeled_promotional" → apply "Auto/Promotional" label, mark as read
  "skipped"           → mark as read (if MARK_AS_READ is True)

Why no more delete / move_to_spam?
  Nothing is permanently removed. Spam and promotional emails are
  moved to dedicated Gmail labels instead:
    Auto/Spam        — confirmed spam (crowdfunding, phishing, manipulation)
    Auto/Promotional — marketing, digests, job spam

  This means:
    - No false-positive deletions — everything is recoverable
    - User can review Auto/Spam periodically and delete manually
    - Full audit trail of what the pipeline processed

All other agents call methods here via the Orchestrator —
they never import gmail_client directly.
"""

from gmail_client import (
    authenticate,
    get_unread_emails,
    send_reply,
    mark_as_read,
    mark_as_important,
    apply_label,
)
from core.message_bus import EmailMessage, make_message, is_valid
from config import MARK_AS_READ


# Gmail label names for routed emails
LABEL_SPAM        = "Auto/Spam"
LABEL_PROMOTIONAL = "Auto/Promotional"


class InboxAgent:
    """
    Owns the Gmail service object and all API calls.

    Usage:
        agent = InboxAgent()
        agent.connect()
        messages = agent.fetch()
        agent.apply_label(msg)   # after LabelerAgent sets msg["label"]
        agent.act(msg)           # after orchestrator fills msg["status"]
    """

    def __init__(self):
        self.service = None
        self.name = "InboxAgent"

    # ── Lifecycle ──────────────────────────────────────────────────────────────

    def connect(self) -> None:
        """
        Authenticates with Gmail.
        Must be called once before fetch() or act().
        """
        print(f"  [{self.name}] Connecting to Gmail...")
        self.service = authenticate()
        print(f"  ✓ Authenticated with Gmail")
        print(f"  [{self.name}] Ready.")

    # ── Fetch ──────────────────────────────────────────────────────────────────

    def fetch(self) -> list[EmailMessage]:
        """
        Fetches all unread emails and wraps each into an EmailMessage.

        Returns:
            List of EmailMessage dicts with status="pending"
        """
        if not self.service:
            raise RuntimeError(f"[{self.name}] Not connected. Call connect() first.")

        print(f"  [{self.name}] Fetching unread emails...")
        raw_emails = get_unread_emails(self.service)

        if not raw_emails:
            print(f"  [{self.name}] No unread emails found.")
            return []

        messages = []
        for raw in raw_emails:
            msg = make_message(raw)
            if is_valid(msg):
                messages.append(msg)
            else:
                print(f"  [{self.name}] Skipping malformed email: {raw.get('id', '?')}")

        print(f"  ✓ Fetched {len(messages)} unread email(s)")
        return messages

    # ── Label ──────────────────────────────────────────────────────────────────

    def apply_label(self, msg: EmailMessage) -> None:
        """
        Applies msg["label"] as a Gmail label if one was assigned.
        Called by the Orchestrator after LabelerAgent.run().
        Does nothing if label is empty.

        Args:
            msg: EmailMessage with label set by LabelerAgent
        """
        label = msg.get("label", "")
        if not label:
            return

        if not self.service:
            raise RuntimeError(f"[{self.name}] Not connected. Call connect() first.")

        apply_label(self.service, msg["id"], label)

    # ── Act ────────────────────────────────────────────────────────────────────

    def act(self, msg: EmailMessage) -> None:
        """
        Performs the final Gmail action based on msg["status"].

        Called by the Orchestrator after all other agents have processed
        the message and set its status.

        Status → Action mapping:
            "sent"                → send final_reply, mark as read
            "summarized"          → mark as important
            "labeled_spam"        → apply Auto/Spam label, mark as read
            "labeled_promotional" → apply Auto/Promotional label, mark as read
            "skipped"             → mark as read (if MARK_AS_READ is True)
        """
        if not self.service:
            raise RuntimeError(f"[{self.name}] Not connected. Call connect() first.")

        status   = msg.get("status", "pending")
        email_id = msg["id"]

        if status == "sent":
            self._send(msg)

        elif status == "summarized":
            mark_as_important(self.service, email_id)
            print(f"  [{self.name}] Marked as Important.")

        elif status == "labeled_spam":
            apply_label(self.service, email_id, LABEL_SPAM)
            mark_as_read(self.service, email_id)
            print(f"  [{self.name}] → Labeled: {LABEL_SPAM}")

        elif status == "labeled_promotional":
            apply_label(self.service, email_id, LABEL_PROMOTIONAL)
            mark_as_read(self.service, email_id)
            print(f"  [{self.name}] → Labeled: {LABEL_PROMOTIONAL}")

        elif status == "skipped":
            if MARK_AS_READ:
                mark_as_read(self.service, email_id)
            print(f"  [{self.name}] Skipped.")

        else:
            print(f"  [{self.name}] Unknown status '{status}' — no action taken.")

    # ── Internal helpers ───────────────────────────────────────────────────────

    def _send(self, msg: EmailMessage) -> None:
        """
        Sends msg["final_reply"] as a reply to the original email,
        then marks it as read.
        """
        reply_text = msg.get("final_reply", "").strip()
        if not reply_text:
            print(f"  [{self.name}] No final_reply found — skipping send.")
            return

        success = send_reply(self.service, msg, reply_text)

        if success and MARK_AS_READ:
            mark_as_read(self.service, msg["id"])