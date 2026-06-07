"""
agents/digest_agent.py

Agent 4 — Digest Agent
───────────────────────
Handles academic_info emails.
  1. Summarizes the email using Groq AI
  2. Stores the summary in msg["summary"]
  3. Sets msg["status"] = "summarized"
  4. Sets msg["mark_as_important"] = True

The Orchestrator reads msg["status"] and delegates
the actual Gmail label action to InboxAgent.act().
"""

from groq import Groq
from config import GROQ_API_KEY, GROQ_MODEL
from core.message_bus import EmailMessage


SUMMARIZE_SYSTEM_PROMPT = """You are an expert at summarizing informational and academic emails.
Your summaries should be clear, structured, and scannable.

Format your summary exactly like this (use these exact headers):

📌 Topic: <one-line description of what this email is about>

🔑 Key Points:
  • <point 1>
  • <point 2>
  • <point 3 if needed>

⚡ Action Required: <any deadlines, links to click, or things to do — or "None">

Keep it concise. Use plain language. No filler phrases."""


class DigestAgent:
    """
    Summarizes academic/informational emails and marks them as important.

    Usage:
        agent = DigestAgent()
        msg = agent.run(msg)
        # msg["summary"] is now set
        # msg["status"] == "summarized"
    """

    def __init__(self):
        self.client = Groq(api_key=GROQ_API_KEY)
        self.name = "DigestAgent"

    def run(self, msg: EmailMessage) -> EmailMessage:
        """
        Summarizes the email and sets status to "summarized".

        Args:
            msg: EmailMessage with category == "academic_info"

        Returns:
            Same EmailMessage with summary and status filled in
        """
        print(f"  [{self.name}] Summarizing: '{msg['subject'][:50]}'...")

        summary = self._summarize(msg)
        msg["summary"] = summary
        msg["status"] = "summarized"

        self._display_summary(msg)
        print(f"  [{self.name}] Done. Status → summarized.")
        return msg

    # ── Internal helpers ───────────────────────────────────────────────────────

    def _summarize(self, msg: EmailMessage) -> str:
        """Calls Groq to generate a structured summary."""
        user_prompt = f"""Summarize this email:

From: {msg['sender']}
Subject: {msg['subject']}
Date: {msg['date']}

Email body:
{msg['body'][:3000]}"""

        try:
            response = self.client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[
                    {"role": "system", "content": SUMMARIZE_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.3,
                max_tokens=400,
            )
            return response.choices[0].message.content.strip()

        except Exception as e:
            print(f"  [{self.name}] Summarization error: {e}")
            return f"[ERROR generating summary: {e}]"

    def _display_summary(self, msg: EmailMessage) -> None:
        """Prints the summary to the console in a formatted block."""
        width = 60
        print(f"\n{'═' * width}")
        print(f"  📚 Summary")
        print(f"{'═' * width}")
        print(f"  From   : {msg['sender']}")
        print(f"  Subject: {msg['subject']}")
        print(f"  Date   : {msg['date']}")
        print(f"{'─' * width}")
        for line in msg["summary"].splitlines():
            print(f"  {line}")
        print(f"{'═' * width}")