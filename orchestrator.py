"""
orchestrator.py

The brain of the multi-agent system.
Owns the pipeline and routes each EmailMessage through the right agents.

Pipeline for each email:
  1. InboxAgent       → fetch emails, wrap into EmailMessage objects
  2. ClassifierAgent  → classify into category
  3. LabelerAgent     → assign platform_label + topic_label
  4. Route by category:
       personal_work        → ComposerAgent → InboxAgent.act()
       academic_info        → DigestAgent   → InboxAgent.act()
       account_notification → DigestAgent   → InboxAgent.act()
       promotional          → InboxAgent.act() (move to spam)
       spam                 → InboxAgent.act() (delete/trash)
  5. InboxAgent.apply_label() × 2 — platform label + topic label

The Orchestrator is the ONLY place that imports all agents.
Agents never import each other — they only read/write EmailMessage dicts.
"""

import time
from agents.inbox_agent import InboxAgent
from agents.classifier_agent import ClassifierAgent
from agents.labeler_agent import LabelerAgent
from agents.composer_agent import ComposerAgent
from agents.digest_agent import DigestAgent
from core.message_bus import EmailMessage


CATEGORY_ICONS = {
    "personal_work":        "👤 Personal/Work",
    "academic_info":        "📚 Academic/Info",
    "account_notification": "🔔 Account Notification",
    "promotional":          "📢 Promotional",
    "spam":                 "🚫 Spam",
}


class Orchestrator:
    """
    Coordinates all agents in the correct order for each email.

    Instantiates all agents once at startup — they're reused across
    all emails in a run. This avoids re-creating Groq clients repeatedly.

    Usage:
        orch = Orchestrator()
        orch.run()
    """

    def __init__(self):
        # Instantiate all agents once — reused across all emails
        self.inbox      = InboxAgent()
        self.classifier = ClassifierAgent()
        self.labeler    = LabelerAgent()
        self.composer   = ComposerAgent()
        self.digest     = DigestAgent()

    def run(self) -> None:
        """
        Main entry point — runs the full pipeline for all unread emails.
        Connects to Gmail, fetches emails, processes each one in sequence,
        and prints a summary at the end.
        """
        self._print_banner()

        # ── Step 1: Connect and fetch ─────────────────────────────────────────
        self.inbox.connect()
        messages = self.inbox.fetch()

        if not messages:
            print("\n  ✓ No unread emails in this window. All done!\n")
            return

        total = len(messages)
        print(f"\n  Found {total} email(s). Starting pipeline...\n")
        time.sleep(0.5)

        counts = {k: 0 for k in CATEGORY_ICONS}

        # ── Step 2: Process each email ────────────────────────────────────────
        for index, msg in enumerate(messages, start=1):
            print(f"\n{'═' * 60}")
            print(f"  Email {index} of {total}")
            print(f"  From   : {msg['sender']}")
            print(f"  Subject: {msg['subject']}")
            print(f"{'═' * 60}")

            # ── 2a. Classify ──────────────────────────────────────────────────
            msg = self.classifier.run(msg)
            category = msg["category"]
            counts[category] = counts.get(category, 0) + 1
            print(f"  Category: {CATEGORY_ICONS.get(category, category)}")

            # ── 2b. Label — runs on ALL emails regardless of category ─────────
            msg = self.labeler.run(msg)

            # ── 2c. Route to the right agent ──────────────────────────────────
            if category == "personal_work":
                msg = self.composer.run(msg, index, total)
                # If user chose to quit, stop processing remaining emails
                if msg["status"] == "quit":
                    self._apply_both_labels(msg)
                    self._print_summary(counts, index, total)
                    return

            elif category in ("academic_info", "account_notification"):
                msg = self.digest.run(msg)

            elif category == "promotional":
                msg["status"] = "spammed"
                print(f"  → Promotional — moving to spam")

            elif category == "spam":
                msg["status"] = "deleted"
                print(f"  → Spam — deleting")

            # ── 2d. Apply both Gmail labels ───────────────────────────────────
            self._apply_both_labels(msg)

            # ── 2e. Perform final Gmail action ────────────────────────────────
            self.inbox.act(msg)

            time.sleep(0.3)

        # ── Step 3: Summary ───────────────────────────────────────────────────
        self._print_summary(counts, total, total)

    def _apply_both_labels(self, msg: EmailMessage) -> None:
        """
        Applies platform label and topic label to the email independently.
        Called for every email regardless of category — even spam gets
        labeled so you can find e.g. all Swiggy emails in one place.

        Reuses msg["label"] as the field InboxAgent.apply_label() reads,
        so we call it twice with different values.
        """
        # Platform label e.g. "Swiggy", "Reddit", "GitHub"
        if msg.get("platform_label"):
            msg["label"] = msg["platform_label"]
            self.inbox.apply_label(msg)

        # Topic label e.g. "Finance", "Coding", "PhD Stuff"
        if msg.get("topic_label"):
            msg["label"] = msg["topic_label"]
            self.inbox.apply_label(msg)

    def _print_banner(self) -> None:
        """Prints the startup banner listing all active agents."""
        print("\n" + "═" * 60)
        print("   Gmail Multi-Agent System  ·  Powered by Groq AI")
        print("═" * 60)
        print("\n  Agents:")
        print("   🔍 ClassifierAgent  — categorizes each email")
        print("   🏷  LabelerAgent     — platform + topic labels")
        print("   ✍  ComposerAgent    — drafts replies for personal mail")
        print("   📋 DigestAgent      — summarizes academic/info mail")
        print("   📬 InboxAgent       — owns all Gmail API actions")
        print()

    def _print_summary(self, counts: dict, processed: int, total: int) -> None:
        """Prints the final pipeline summary with per-category counts."""
        print(f"\n{'═' * 60}")
        print(f"   Pipeline complete!  ({processed}/{total} emails processed)")
        print(f"{'─' * 60}")
        for category, icon in CATEGORY_ICONS.items():
            n = counts.get(category, 0)
            if n > 0:
                print(f"   {icon:<30} {n}")
        print(f"{'═' * 60}\n")