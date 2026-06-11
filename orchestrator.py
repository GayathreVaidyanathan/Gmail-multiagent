"""
orchestrator.py
Brain of the multi-agent system. Routes each email through agents.

Pipeline per email:
  1. ClassifierAgent  → category
  2. LabelerAgent     → platform_label + topic_label
  3. Route by category
  4. InboxAgent.apply_label() × 2
  5. InboxAgent.act()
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

    Usage:
        orch = Orchestrator()
        orch.run()
    """

    def __init__(self):
        self.inbox      = InboxAgent()
        self.classifier = ClassifierAgent()
        self.labeler    = LabelerAgent()
        self.composer   = ComposerAgent()
        self.digest     = DigestAgent()

    def run(self) -> None:
        """Main entry point — runs the full pipeline."""
        self._print_banner()

        self.inbox.connect()
        messages = self.inbox.fetch()

        if not messages:
            print("\n  ✓ No unread emails. All done!\n")
            return

        total = len(messages)
        print(f"\n  Found {total} email(s). Starting pipeline...\n")
        time.sleep(0.5)

        counts = {k: 0 for k in CATEGORY_ICONS}

        for index, msg in enumerate(messages, start=1):
            print(f"\n{'═' * 60}")
            print(f"  Email {index} of {total}")
            print(f"  From   : {msg['sender']}")
            print(f"  Subject: {msg['subject']}")
            print(f"{'═' * 60}")

            msg = self.classifier.run(msg)
            category = msg["category"]
            counts[category] = counts.get(category, 0) + 1
            print(f"  Category: {CATEGORY_ICONS.get(category, category)}")

            msg = self.labeler.run(msg)

            if category == "personal_work":
                msg = self.composer.run(msg, index, total)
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

            self._apply_both_labels(msg)
            self.inbox.act(msg)
            time.sleep(0.3)

        self._print_summary(counts, total, total)

    def _apply_both_labels(self, msg: EmailMessage) -> None:
        """Applies platform label and topic label independently."""
        if msg.get("platform_label"):
            msg["label"] = msg["platform_label"]
            self.inbox.apply_label(msg)
        if msg.get("topic_label"):
            msg["label"] = msg["topic_label"]
            self.inbox.apply_label(msg)

    def _print_banner(self) -> None:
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
        print(f"\n{'═' * 60}")
        print(f"   Pipeline complete!  ({processed}/{total} emails processed)")
        print(f"{'─' * 60}")
        for category, icon in CATEGORY_ICONS.items():
            n = counts.get(category, 0)
            if n > 0:
                print(f"   {icon:<30} {n}")
        print(f"{'═' * 60}\n")