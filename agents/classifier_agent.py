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
    promotional          → InboxAgent    (move to Auto/Promotional label)
    spam                 → SpamFilterAgent handles this — never reaches here

Design principle: hybrid approach —
  1. Python rule engine first (fast, deterministic, 100% accurate for known patterns)
  2. AI model only for ambiguous emails the rules can't handle

Pipeline position:
  PreFilterAgent → SpamFilterAgent → ClassifierAgent
  By the time an email reaches here:
    - Duplicates have been removed        (PreFilterAgent)
    - Confirmed spam has been routed out  (SpamFilterAgent)
    - Body has been cleaned               (PreFilterAgent)
    - Forwards have been detected         (PreFilterAgent)
  So this agent focuses purely on legitimate email categorisation.

Tiers:
  Tier 1  — Pre-category hint from PreFilterAgent (forwarded personal email)
  Tier 2  — REMOVED — handled by SpamFilterAgent
  Tier 3  — Account notification (transactional keywords, .edu noreply)
  Tier 3.5— Social platform notifications (Reddit, Facebook, YouTube)
  Tier 4  — Promotional (known domains, marketing language, unsubscribe)
  Tier 5  — Academic / info (edu platforms, dev tools)
  Tier 5.5— Newsletter / advocacy (content-based detection)
  Tier 6  — Personal work (real person sender, no platform signals)
  Tier 7  — AI fallback (genuine ambiguity only, with context hint)
"""

import re
import time
from openai import OpenAI
from config import OLLAMA_BASE_URL, OLLAMA_MODEL
from core.message_bus import EmailMessage
from core.signals import (
    TRANSACTIONAL_SUBJECT_KEYWORDS,
    SOCIAL_NOTIFICATION_DOMAINS,
    SOCIAL_NOTIFICATION_KEYWORDS,
    PROMOTIONAL_SENDER_DOMAINS,
    PROMOTIONAL_SUBJECT_KEYWORDS,
    ACADEMIC_SENDER_DOMAINS,
    ACADEMIC_SUBJECT_KEYWORDS,
    NEWSLETTER_BODY_SIGNALS,
    UNSUBSCRIBE_PATTERNS,
    PERSONAL_SENDER_DOMAINS,
    AUTOMATED_SENDER_FRAGMENTS,
)


# ══════════════════════════════════════════════════════════════════════════════
# AI PROMPT — only for genuinely ambiguous emails
# ══════════════════════════════════════════════════════════════════════════════

CLASSIFY_SYSTEM_PROMPT = """You are a strict email classifier. Output EXACTLY one label.

CATEGORIES:

  personal_work
    - A real human wrote this personally to you
    - Friend, colleague, professor, mentor, recruiter
    - NEVER: companies, brands, automated emails, digests

  account_notification
    - Triggered by YOUR action on a platform
    - Order/delivery/payment confirmations, OTPs, security alerts
    - Ask: "Did I do something that caused this?" → yes = account_notification

  academic_info
    - Educational/informational content worth reading
    - Course platforms, research, professional learning newsletters

  promotional
    - Marketing, sales, offers, digests sent to many people
    - When unsure → choose promotional

  spam
    - Phishing, scams, crowdfunding guilt trips, manipulation

Output ONLY the label. No explanation. No punctuation."""


# ══════════════════════════════════════════════════════════════════════════════
# CLASSIFIER AGENT
# ══════════════════════════════════════════════════════════════════════════════

class ClassifierAgent:
    """
    Classifies emails using a tiered hybrid approach.
    All keyword/domain signal lists imported from core/signals.py.
    Spam detection delegated to SpamFilterAgent upstream.

    Usage:
        agent = ClassifierAgent()
        msg = agent.run(msg)
    """

    VALID_CATEGORIES = {
        "personal_work", "academic_info",
        "account_notification", "promotional", "spam"
    }

    def __init__(self):
        self.client = OpenAI(base_url=OLLAMA_BASE_URL, api_key="ollama")
        self.model = OLLAMA_MODEL
        self.name = "ClassifierAgent"

    # ── Public entry point ─────────────────────────────────────────────────────

    def run(self, msg: EmailMessage) -> EmailMessage:
        print(f"  [{self.name}] Classifying: '{msg['subject'][:50]}'...")

        t_start = time.perf_counter()

        category, reason = self._rule_based_classify(msg)

        if category:
            elapsed = (time.perf_counter() - t_start) * 1000
            print(f"  [{self.name}] ⚡ Rule match  : {elapsed:.1f} ms")
            print(f"  [{self.name}] → {category}")
            msg["category"] = category
            return msg

        print(f"  [{self.name}] No rule match — calling AI...")
        category = self._ai_classify(msg, reason)

        elapsed = (time.perf_counter() - t_start) * 1000
        print(f"  [{self.name}] ⏱  AI classify : {elapsed:.1f} ms")
        print(f"  [{self.name}] → {category}")
        msg["category"] = category
        return msg

    # ── Rule engine ────────────────────────────────────────────────────────────

    def _rule_based_classify(self, msg: EmailMessage) -> tuple[str | None, str]:
        """
        Tiered rule engine. Returns (category, reason) where:
          - category is the matched category string, or None (→ call AI)
          - reason explains why rules failed (passed to AI as context hint)
        """
        sender     = msg.get("sender", "").lower()
        subject    = msg.get("subject", "").lower()
        body_short = msg.get("body", "")[:1000].lower()
        combined   = subject + " " + body_short

        is_noreply = self._is_noreply(sender)
        has_unsub  = self._has_unsubscribe(body_short)

        # ── Tier 1: Pre-category hint from PreFilterAgent ──────────────────
        # If PreFilterAgent already identified a forwarded personal email,
        # trust that decision and skip all further checks.
        if msg.get("pre_category"):
            return msg["pre_category"], ""

        # ── Tier 2: Forwarded email (no pre_category set) ──────────────────
        # PreFilterAgent detected a forward but couldn't confirm the sender.
        # Check for promotional signals before passing to AI.
        if msg.get("forwarded"):
            if has_unsub or self._has_any(subject, PROMOTIONAL_SUBJECT_KEYWORDS):
                return "promotional", ""
            return None, (
                "Email is forwarded but original sender could not be "
                "confirmed as personal or platform."
            )

        # ── Tier 3: Account notification ──────────────────────────────────
        # .edu / institution noreply → always account_notification
        if is_noreply and re.search(
            r"\.(edu|ac\.\w{2,3})$",
            sender.split("@")[-1].split(">")[0]
        ):
            return "account_notification", ""

        # Transactional subject/body keywords
        if is_noreply or not self._is_personal_sender(sender):
            for keyword in TRANSACTIONAL_SUBJECT_KEYWORDS:
                if keyword in combined:
                    return "account_notification", ""

        # ── Tier 3.5: Social platforms ────────────────────────────────────
        # Check genuine notification signals first; fall to promotional
        # only if no notification match is found.
        for domain in SOCIAL_NOTIFICATION_DOMAINS:
            if domain in sender:
                if self._has_any(combined, SOCIAL_NOTIFICATION_KEYWORDS):
                    return "account_notification", ""
                if self._has_any(combined, TRANSACTIONAL_SUBJECT_KEYWORDS):
                    return "account_notification", ""
                return "promotional", ""

        # ── Tier 4: Promotional ───────────────────────────────────────────
        for domain in PROMOTIONAL_SENDER_DOMAINS:
            if domain in sender:
                return "promotional", ""

        # Unsubscribe present → mass email.
        # Check newsletter body signals first — if found, prefer academic_info
        # (handled in Tier 5.5). Otherwise → promotional.
        if has_unsub and not self._has_any(combined, TRANSACTIONAL_SUBJECT_KEYWORDS):
            if not self._has_any(body_short, NEWSLETTER_BODY_SIGNALS):
                return "promotional", ""
            # Has unsubscribe + newsletter signals → fall through to Tier 5.5

        # Marketing language in subject
        if self._has_any(subject, PROMOTIONAL_SUBJECT_KEYWORDS):
            return "promotional", ""

        # ── Tier 5: Academic / info ───────────────────────────────────────
        for domain in ACADEMIC_SENDER_DOMAINS:
            if domain in sender:
                return "academic_info", ""

        if self._has_any(subject, ACADEMIC_SUBJECT_KEYWORDS):
            return "academic_info", ""

        # ── Tier 5.5: Newsletter / advocacy (content-based) ───────────────
        # Primary: unsubscribe present + newsletter body signals
        if has_unsub and self._has_any(body_short, NEWSLETTER_BODY_SIGNALS):
            return "academic_info", ""

        # Fallback: non-noreply, non-personal sender + 2+ newsletter signals
        # Catches advocacy orgs (e.g. interactadvocates.org) that send from
        # info@ addresses without standard unsubscribe footers.
        if not is_noreply and not self._is_personal_sender(sender):
            newsletter_hits = sum(
                1 for sig in NEWSLETTER_BODY_SIGNALS if sig in body_short
            )
            if newsletter_hits >= 2:
                return "academic_info", ""

        # ── Tier 6: Personal work ─────────────────────────────────────────
        if self._is_personal_sender(sender) and not has_unsub:
            return "personal_work", ""

        # ── No rule matched — build reason hint for AI ────────────────────
        reasons = []
        if is_noreply:
            reasons.append("sender is a noreply/automated address")
        if self._is_personal_sender(sender):
            reasons.append("sender looks like a real person on a personal domain")
        if has_unsub:
            reasons.append("body contains an unsubscribe link")
        if not reasons:
            reasons.append("no strong signals found in sender, subject, or body")

        return None, "Rules could not determine category: " + "; ".join(reasons) + "."

    # ── Helper methods ─────────────────────────────────────────────────────────

    def _is_noreply(self, sender: str) -> bool:
        """True if the sender address looks automated / non-human."""
        return any(frag in sender for frag in AUTOMATED_SENDER_FRAGMENTS)

    def _is_personal_sender(self, sender: str) -> bool:
        """
        True if sender looks like a real person on a personal email domain.
        Checks:
          - Display name has at least two words (First Last)
          - Domain is in PERSONAL_SENDER_DOMAINS
          - Address is not automated/role
        """
        if any(frag in sender for frag in AUTOMATED_SENDER_FRAGMENTS):
            return False

        name_match = re.match(r'^"?([^"<]+)"?\s*<', sender)
        display_name = name_match.group(1).strip() if name_match else ""

        if len(display_name.split()) < 2:
            return False

        domain_match = re.search(r"@([\w.-]+)>?$", sender)
        if not domain_match:
            return False

        domain = domain_match.group(1)
        return any(pd in domain for pd in PERSONAL_SENDER_DOMAINS)

    def _has_unsubscribe(self, body: str) -> bool:
        """True if body contains any unsubscribe / mailing list signal."""
        return any(p in body for p in UNSUBSCRIBE_PATTERNS)

    def _has_any(self, text: str, keywords: list[str]) -> bool:
        """True if any keyword from the list appears in text."""
        return any(kw in text for kw in keywords)

    # ── AI fallback ────────────────────────────────────────────────────────────

    def _ai_classify(self, msg: EmailMessage, reason: str = "") -> str:
        """
        Calls Ollama LLaMA 3.2 for emails that didn't match any rule.
        Reaches here only for genuinely ambiguous cases.

        The `reason` string explains WHY rules failed, giving the model
        a useful hint rather than making it start from scratch.
        """
        hint = f"\nNote: {reason}" if reason else ""

        user_prompt = f"""Classify this email:{hint}

From: {msg['sender']}
Subject: {msg['subject']}
Body (first 800 chars): {msg['body'][:800]}

Output only the label:"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": CLASSIFY_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.0,
                max_tokens=10,
            )
            label = response.choices[0].message.content.strip().lower()
            label = label.split()[0].rstrip(".,!?")
            return label if label in self.VALID_CATEGORIES else "promotional"

        except Exception as e:
            print(f"  [{self.name}] AI error: {e} — defaulting to promotional")
            return "promotional"