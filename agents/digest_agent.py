"""
agents/digest_agent.py — v2.0
Summarizes academic/info emails and marks them important.
"""

from groq import Groq
from config import GROQ_API_KEY, GROQ_MODEL
from core.message_bus import EmailMessage


SUMMARIZE_SYSTEM_PROMPT = """Summarize this email clearly and concisely.

Format exactly like this:
📌 Topic: <one line>

🔑 Key Points:
  • <point 1>
  • <point 2>
  • <point 3 if needed>

⚡ Action Required: <what to do, or "None">"""


class DigestAgent:

    def __init__(self):
        self.client = Groq(api_key=GROQ_API_KEY)
        self.name = "DigestAgent"

    def run(self, msg: EmailMessage) -> EmailMessage:
        print(f"  [{self.name}] Summarizing: '{msg['subject'][:50]}'...")
        summary = self._summarize(msg)
        msg["summary"] = summary
        msg["status"] = "summarized"
        self._display_summary(msg)
        print(f"  [{self.name}] Done. Status → summarized.")
        return msg

    def _summarize(self, msg: EmailMessage) -> str:
        try:
            response = self.client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[
                    {"role": "system", "content": SUMMARIZE_SYSTEM_PROMPT},
                    {"role": "user", "content": f"From: {msg['sender']}\nSubject: {msg['subject']}\nBody:\n{msg['body'][:3000]}"},
                ],
                temperature=0.3,
                max_tokens=400,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            return f"[ERROR: {e}]"

    def _display_summary(self, msg: EmailMessage) -> None:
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