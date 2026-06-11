"""
agents/composer_agent.py — v2.0
Drafts and gets human approval for personal/work emails.
"""

from groq import Groq
from config import GROQ_API_KEY, GROQ_MODEL
from core.message_bus import EmailMessage
from core.approval import display_email, get_approval


REPLY_SYSTEM_PROMPT = """You are a helpful email assistant. Draft professional, concise replies.
- Match the tone of the original email
- No subject line, just the body
- No filler or unnecessary text
- If info is missing, ask for it"""


class ComposerAgent:

    def __init__(self):
        self.client = Groq(api_key=GROQ_API_KEY)
        self.name = "ComposerAgent"

    def run(self, msg: EmailMessage, index: int, total: int) -> EmailMessage:
        print(f"  [{self.name}] Generating draft reply...")
        draft = self._generate_draft(msg)

        while True:
            display_email(msg, draft, index, total)
            action, final_reply = get_approval(msg, draft)

            if action == "send":
                msg["draft"] = draft
                msg["final_reply"] = final_reply
                msg["status"] = "sent"
                print(f"  [{self.name}] Reply approved.")
                return msg
            elif action == "regenerate":
                print(f"  [{self.name}] Regenerating...")
                draft = self._generate_draft(msg)
            elif action == "skip":
                msg["status"] = "skipped"
                return msg
            elif action == "quit":
                msg["status"] = "quit"
                return msg

    def _generate_draft(self, msg: EmailMessage) -> str:
        try:
            response = self.client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[
                    {"role": "system", "content": REPLY_SYSTEM_PROMPT},
                    {"role": "user", "content": f"Draft a reply:\nFrom: {msg['sender']}\nSubject: {msg['subject']}\nBody:\n{msg['body'][:3000]}"},
                ],
                temperature=0.7,
                max_tokens=500,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            return f"[ERROR: {e}]"