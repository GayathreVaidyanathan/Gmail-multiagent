"""
agents/labeler_agent.py

Agent 5 — Labeler Agent
────────────────────────
Applies TWO Gmail labels to every email:

  1. Platform label  — WHERE it came from (Swiggy, Reddit, GitHub, etc.)
                       Auto-detected from sender domain/name.
                       Created in Gmail automatically if it doesn't exist.

  2. Topic label     — WHAT it's about (Coding, Finance, PhD Stuff, Internships)
                       AI-assigned based on content.

Both labels are stored in msg["platform_label"] and msg["topic_label"].
InboxAgent.apply_label() is called twice by the Orchestrator.

Why two labels?
  - Platform label lets you find ALL Swiggy emails (bills + promos) in one place
  - Topic label lets you find ALL Finance emails across platforms
  - Together: "show me Swiggy Finance" = order receipts only
"""

import re
from groq import Groq
from config import GROQ_API_KEY, GROQ_MODEL
from core.message_bus import EmailMessage


# ── Platform detection ────────────────────────────────────────────────────────
# Maps domain keywords → Gmail label name
# Add more as needed — the agent will auto-create the label in Gmail

PLATFORM_MAP = {
    # Food delivery
    "swiggy":        "Swiggy",
    "zomato":        "Zomato",
    "blinkit":       "Blinkit",
    "dunzo":         "Dunzo",
    "zepto":         "Zepto",

    # Social / content
    "reddit":        "Reddit",
    "linkedin":      "LinkedIn",
    "twitter":       "Twitter",
    "instagram":     "Instagram",
    "youtube":       "YouTube",
    "substack":      "Substack",
    "medium":        "Medium",

    # Dev / tech
    "github":        "GitHub",
    "gitlab":        "GitLab",
    "stackoverflow": "StackOverflow",
    "leetcode":      "LeetCode",
    "hackerrank":    "HackerRank",
    "kaggle":        "Kaggle",

    # Learning
    "nptel":         "NPTEL",
    "coursera":      "Coursera",
    "udemy":         "Udemy",
    "springboard":   "Infosys Springboard",
    "infosys":       "Infosys Springboard",
    "interactadvocates": "interACT",
    "interact":      "interACT",

    # Google services
    "googleone":     "Google One",
    "google":        "Google",
    "gmail":         "Google",
    "youtube":       "YouTube",

    # E-commerce / shopping
    "amazon":        "Amazon",
    "flipkart":      "Flipkart",
    "myntra":        "Myntra",
    "meesho":        "Meesho",
    "ajio":          "AJIO",
    "nykaa":         "Nykaa",

    # Finance / banking
    "naukri":        "Naukri",
    "paytm":         "Paytm",
    "phonepe":       "PhonePe",
    "gpay":          "Google Pay",
    "razorpay":      "Razorpay",
    "hdfc":          "HDFC Bank",
    "icici":         "ICICI Bank",
    "sbi":           "SBI",
    "axis":          "Axis Bank",
    "kotak":         "Kotak Bank",

    # Travel
    "makemytrip":    "MakeMyTrip",
    "irctc":         "IRCTC",
    "ola":           "Ola",
    "uber":          "Uber",
    "rapido":        "Rapido",

    # Jobs
    "internshala":   "Internshala",
    "unstop":        "Unstop",
    "dare2compete":  "Dare2Compete",
    "wellfound":     "Wellfound",
    "naukri":        "Naukri",

    # Impactguru / crowdfunding (spam but still labelled)
    "impactguru":    "Crowdfunding",
    "milaap":        "Crowdfunding",
    "ketto":         "Crowdfunding",
}


# ── Topic labeling ─────────────────────────────────────────────────────────────

TOPIC_LABELS = ["PhD Stuff", "Internships", "Coding", "Finance"]

TOPIC_SYSTEM_PROMPT = """You are an email topic labeler. Output EXACTLY one of these or 'none':

  PhD Stuff   - PhD applications, research, GRE/TOEFL, SOP, LOR, grad school,
                professor outreach, academic conferences, scholarships, MS/PhD internships

  Internships - Internship offers, placement drives, interview calls, hiring alerts,
                application deadlines, stipend, recruitment portals

  Coding      - LeetCode, competitive programming, GitHub, hackathons, open source,
                dev tools, coding contests, bootcamps, tech newsletters, course updates

  Finance     - Bank alerts, UPI transactions, bills, receipts, invoices, salary,
                tax, credit card, insurance, refunds, payment confirmations, order bills

  none        - Does not clearly fit any of the above

Output only the label name exactly as shown, or: none"""


class LabelerAgent:
    """
    Applies platform + topic labels to every email.

    msg["platform_label"] — e.g. "Swiggy", "Reddit", "GitHub"
    msg["topic_label"]    — e.g. "Finance", "Coding", or ""
    """

    VALID_TOPICS = set(TOPIC_LABELS) | {"none"}

    def __init__(self):
        self.client = Groq(api_key=GROQ_API_KEY)
        self.name = "LabelerAgent"

    def run(self, msg: EmailMessage) -> EmailMessage:
        # ── 1. Platform label (rule-based, no AI needed) ──────────────────────
        platform = self._detect_platform(msg)
        msg["platform_label"] = platform
        if platform:
            print(f"  [{self.name}] Platform → 🏷  {platform}")
        else:
            print(f"  [{self.name}] Platform → (unknown)")

        # ── 2. Topic label (AI-based) ─────────────────────────────────────────
        topic = self._detect_topic(msg)
        msg["topic_label"] = topic
        if topic:
            print(f"  [{self.name}] Topic    → 🏷  {topic}")
        else:
            print(f"  [{self.name}] Topic    → (none)")

        # Keep backward compatibility — set msg["label"] to topic for now
        msg["label"] = topic

        return msg

    def _detect_platform(self, msg: EmailMessage) -> str:
        """
        Rule-based platform detection from sender email domain/name.
        No AI needed — domain matching is fast and reliable.
        """
        sender = msg.get("sender", "").lower()

        # Extract domain from email address e.g. "noreply@swiggy.in" → "swiggy"
        domain_match = re.search(r"@([\w.-]+)", sender)
        domain = domain_match.group(1).lower() if domain_match else ""

        # Check domain and sender name against platform map
        combined = sender + " " + domain
        for keyword, label in PLATFORM_MAP.items():
            if keyword in combined:
                return label

        return ""

    def _detect_topic(self, msg: EmailMessage) -> str:
        """AI-based topic detection."""
        user_prompt = f"""Label this email's topic:

From: {msg['sender']}
Subject: {msg['subject']}
Body (first 500 chars): {msg['body'][:500]}"""

        try:
            response = self.client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[
                    {"role": "system", "content": TOPIC_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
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