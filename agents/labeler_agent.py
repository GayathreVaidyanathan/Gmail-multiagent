"""
agents/labeler_agent.py — v2.0
Applies platform + topic labels to every email.
"""

import re
from groq import Groq
from config import GROQ_API_KEY, GROQ_MODEL
from core.message_bus import EmailMessage


PLATFORM_MAP = {
    "swiggy": "Swiggy", "zomato": "Zomato", "blinkit": "Blinkit",
    "reddit": "Reddit", "linkedin": "LinkedIn", "twitter": "Twitter",
    "instagram": "Instagram", "youtube": "YouTube", "substack": "Substack",
    "github": "GitHub", "gitlab": "GitLab", "stackoverflow": "StackOverflow",
    "leetcode": "LeetCode", "hackerrank": "HackerRank", "kaggle": "Kaggle",
    "nptel": "NPTEL", "coursera": "Coursera", "udemy": "Udemy",
    "springboard": "Infosys Springboard", "infosys": "Infosys Springboard",
    "interactadvocates": "interACT",
    "googleone": "Google One", "google": "Google",
    "amazon": "Amazon", "flipkart": "Flipkart", "myntra": "Myntra",
    "nykaa": "Nykaa", "meesho": "Meesho",
    "paytm": "Paytm", "phonepe": "PhonePe", "razorpay": "Razorpay",
    "hdfc": "HDFC Bank", "icici": "ICICI Bank", "sbi": "SBI",
    "axis": "Axis Bank", "kotak": "Kotak Bank", "payu": "PayU",
    "makemytrip": "MakeMyTrip", "irctc": "IRCTC",
    "ola": "Ola", "uber": "Uber", "rapido": "Rapido",
    "ezeeinfosolutions": "A1 Travels",
    "naukri": "Naukri", "internshala": "Internshala",
    "unstop": "Unstop", "wellfound": "Wellfound",
    "impactguru": "Crowdfunding", "milaap": "Crowdfunding", "ketto": "Crowdfunding",
}

TOPIC_LABELS = ["PhD Stuff", "Internships", "Coding", "Finance"]

TOPIC_SYSTEM_PROMPT = """You are an email topic labeler. Output EXACTLY one of these or 'none':
  PhD Stuff   - PhD, research, GRE, SOP, LOR, grad school, professor, conference
  Internships - internship, placement, hiring, interview, stipend, recruitment
  Coding      - LeetCode, GitHub, hackathon, programming, course update, AI, ML
  Finance     - payment, transaction, receipt, bill, bank, UPI, ticket, booking
  none        - does not fit any above, or is crowdfunding/spam
Output only the label name exactly as shown, or: none"""


class LabelerAgent:

    VALID_TOPICS = set(TOPIC_LABELS) | {"none"}

    def __init__(self):
        self.client = Groq(api_key=GROQ_API_KEY)
        self.name = "LabelerAgent"

    def run(self, msg: EmailMessage) -> EmailMessage:
        platform = self._detect_platform(msg)
        msg["platform_label"] = platform
        print(f"  [{self.name}] Platform → {'🏷  ' + platform if platform else '(unknown)'}")

        topic = self._detect_topic(msg)
        msg["topic_label"] = topic
        msg["label"] = topic
        print(f"  [{self.name}] Topic    → {'🏷  ' + topic if topic else '(none)'}")
        return msg

    def _detect_platform(self, msg: EmailMessage) -> str:
        sender = msg.get("sender", "").lower()
        domain_match = re.search(r"@([\w.-]+)", sender)
        domain = domain_match.group(1).lower() if domain_match else ""
        combined = sender + " " + domain
        for keyword, label in PLATFORM_MAP.items():
            if keyword in combined:
                return label
        return ""

    def _detect_topic(self, msg: EmailMessage) -> str:
        try:
            response = self.client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[
                    {"role": "system", "content": TOPIC_SYSTEM_PROMPT},
                    {"role": "user", "content": f"From: {msg['sender']}\nSubject: {msg['subject']}\nBody: {msg['body'][:500]}"},
                ],
                temperature=0.0,
                max_tokens=10,
            )
            result = response.choices[0].message.content.strip()
            topic = result if result in self.VALID_TOPICS else "none"
            return "" if topic == "none" else topic
        except Exception as e:
            print(f"  [{self.name}] Topic error: {e}")
            return ""