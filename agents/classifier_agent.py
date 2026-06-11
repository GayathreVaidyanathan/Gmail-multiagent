"""
agents/classifier_agent.py — v2.0
Classifies emails into 5 categories using Groq AI.
"""

from groq import Groq
from config import GROQ_API_KEY, GROQ_MODEL
from core.message_bus import EmailMessage


CLASSIFY_SYSTEM_PROMPT = """You are a strict email classifier. Output EXACTLY one label.

  personal_work        - Real human writing personally to you
  academic_info        - Educational/informational content worth reading
  account_notification - Triggered by YOUR action (order, payment, OTP)
  promotional          - Marketing, digests, newsletters sent to many people
  spam                 - Phishing, scams, crowdfunding manipulation

Key rules:
- Newsletter or digest → NEVER personal_work
- "Did I trigger this?" yes → account_notification
- Unsure → promotional

Output only the label. No explanation."""


class ClassifierAgent:

    VALID_CATEGORIES = {
        "personal_work", "academic_info",
        "account_notification", "promotional", "spam"
    }

    def __init__(self):
        self.client = Groq(api_key=GROQ_API_KEY)
        self.name = "ClassifierAgent"

    def run(self, msg: EmailMessage) -> EmailMessage:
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
                temperature=0.0,
                max_tokens=10,
            )
            label = response.choices[0].message.content.strip().lower()
            category = label if label in self.VALID_CATEGORIES else "personal_work"
        except Exception as e:
            print(f"  [{self.name}] Error: {e} — defaulting to personal_work")
            category = "personal_work"

        msg["category"] = category
        print(f"  [{self.name}] → {category}")
        return msg