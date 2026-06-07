"""
agents/classifier_agent.py

Agent 2 — Classifier Agent
───────────────────────────
Receives an EmailMessage, classifies it into one of five categories,
sets msg["category"], and returns the message.

Categories:
    personal_work        → ComposerAgent (draft + send reply)
    academic_info        → DigestAgent   (summarize + mark important)
    account_notification → DigestAgent   (summarize + mark important)
    promotional          → InboxAgent.move_to_spam()
    spam                 → InboxAgent.delete()

Key principle: same sender can produce different categories.
    Swiggy order confirmation  → account_notification
    Swiggy "50% off tonight!"  → promotional
    Reddit reply to your post  → account_notification
    Reddit weekly digest       → promotional
    Bank OTP                   → account_notification
    Bank credit card offer     → promotional
"""

from groq import Groq
from config import GROQ_API_KEY, GROQ_MODEL
from core.message_bus import EmailMessage


CLASSIFY_SYSTEM_PROMPT = """You are a strict email classifier. Output EXACTLY one label.

CATEGORIES:

  personal_work
    - A real human wrote this personally to you
    - Examples: colleague asking a question, mentor giving feedback,
      recruiter reaching out, professor replying, friend's message
    - NEVER: newsletters, automated emails, digests, bulk mail

  academic_info
    - Informational content worth reading: course updates (NPTEL, Coursera,
      Infosys Springboard, Kaggle), GitHub activity, research newsletters,
      tech learning digests (interACT advocacy updates, TLDR, Morning Brew),
      educational announcements
    - The content has genuine learning or informational value
    - NEVER: marketing offers, sales, fundraising asks

  account_notification
    - Triggered directly by YOUR action on a platform
    - Examples:
        Swiggy/Zomato: order placed, order delivered, payment receipt, refund
        Reddit: reply to YOUR comment, mention of YOUR post, mod action on YOUR post
        GitHub: PR review on YOUR code, issue assigned to YOU
        Google/Apple: security alert, storage full, password changed
        Bank: OTP, transaction alert for YOUR account, statement
        Any platform: password reset YOU requested, account verification
    - Ask: "Did I do something that caused this email?" → yes = account_notification
    - NEVER: weekly digests, trending content, recommendations, newsletters

  promotional
    - Sent to a mailing list, not personally triggered by you
    - Examples:
        Swiggy/Zomato: discount offers, "order again", flash sales
        Reddit: weekly digest, "top posts this week", trending
        Google One: tips, feature announcements, upgrade nudges
        Any platform: newsletters, product updates, event invites, surveys
        Brand emails: sales, offers, launches, "we miss you"
    - When unsure between account_notification and promotional → choose promotional

  spam
    - Phishing, scams, unknown senders
    - Emotional manipulation: crowdfunding guilt trips, fake emergencies
    - Completely irrelevant bulk mail with zero value

DECISION RULES (apply in order):
1. Real human writing personally to you? → personal_work
2. Did YOUR action trigger this? (order, comment, login) → account_notification
3. Is it a digest, newsletter, or mass marketing? → promotional or academic_info
4. Phishing, scam, manipulation? → spam
5. Learning/informational content from a known platform? → academic_info

Output ONLY the label. No explanation. No punctuation."""


class ClassifierAgent:
    """
    Classifies an EmailMessage into one of five routing categories.
    The category determines which agent handles the email next.

    Usage:
        agent = ClassifierAgent()
        msg = agent.run(msg)    # msg["category"] is now set
    """

    VALID_CATEGORIES = {
        "personal_work", "academic_info",
        "account_notification", "promotional", "spam"
    }

    def __init__(self):
        self.client = Groq(api_key=GROQ_API_KEY)
        self.name = "ClassifierAgent"

    def run(self, msg: EmailMessage) -> EmailMessage:
        """
        Classifies the email and sets msg["category"].

        Passes 800 chars of body (vs 500 before) for better context —
        critical for distinguishing bills vs promos from the same sender.

        Args:
            msg: EmailMessage with at least sender, subject, body set

        Returns:
            Same EmailMessage with category filled in.
            Defaults to "personal_work" on any error (safe fallback).
        """
        print(f"  [{self.name}] Classifying: '{msg['subject'][:50]}'...")

        user_prompt = f"""Classify this email:

From: {msg['sender']}
Subject: {msg['subject']}
Body (first 800 chars): {msg['body'][:800]}"""

        try:
            response = self.client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[
                    {"role": "system", "content": CLASSIFY_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.0,   # deterministic — we want consistent classification
                max_tokens=10,
            )
            label = response.choices[0].message.content.strip().lower()
            category = label if label in self.VALID_CATEGORIES else "personal_work"

        except Exception as e:
            print(f"  [{self.name}] Classification error: {e} — defaulting to personal_work")
            category = "personal_work"

        msg["category"] = category
        print(f"  [{self.name}] → {category}")
        return msg