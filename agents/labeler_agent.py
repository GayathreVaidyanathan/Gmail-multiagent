"""
agents/labeler_agent.py

Agent 5 — Labeler Agent
────────────────────────
Applies TWO Gmail labels to every email:

  1. Platform label  — WHERE it came from (rule-based domain matching)
  2. Topic label     — WHAT it's about (AI with rigid keyword rules)

Topic detection is skipped for spam and promotional emails —
those are never read by the user so labels add no value and
would waste AI calls (10-20s each on local LLaMA).

Topic AI only runs for:
  - personal_work        (emails you'll read and reply to)
  - academic_info        (emails worth filing by topic)
  - account_notification (occasionally useful e.g. Finance label)
"""

import re
from openai import OpenAI
from config import OLLAMA_BASE_URL, OLLAMA_MODEL
from core.message_bus import EmailMessage


# ══════════════════════════════════════════════════════════════════════════════
# PLATFORM MAP
# keyword (in sender domain) → Gmail label name
# ══════════════════════════════════════════════════════════════════════════════

PLATFORM_MAP = {
    # Food delivery
    "swiggy":            "Swiggy",
    "zomato":            "Zomato",
    "blinkit":           "Blinkit",
    "dunzo":             "Dunzo",
    "zepto":             "Zepto",

    # Social / content
    "reddit":            "Reddit",
    "linkedin":          "LinkedIn",
    "twitter":           "Twitter",
    "instagram":         "Instagram",
    "youtube":           "YouTube",
    "substack":          "Substack",
    "medium":            "Medium",

    # Dev / tech
    "github":            "GitHub",
    "gitlab":            "GitLab",
    "stackoverflow":     "StackOverflow",
    "leetcode":          "LeetCode",
    "hackerrank":        "HackerRank",
    "kaggle":            "Kaggle",

    # Learning
    "nptel":             "NPTEL",
    "coursera":          "Coursera",
    "udemy":             "Udemy",
    "springboard":       "Infosys Springboard",
    "infosys":           "Infosys Springboard",
    "interactadvocates": "interACT",

    # Google
    "googleone":         "Google One",
    "google":            "Google",

    # E-commerce
    "amazon":            "Amazon",
    "flipkart":          "Flipkart",
    "myntra":            "Myntra",
    "meesho":            "Meesho",
    "ajio":              "AJIO",
    "nykaa":             "Nykaa",

    # Finance / banking
    "paytm":             "Paytm",
    "phonepe":           "PhonePe",
    "razorpay":          "Razorpay",
    "hdfc":              "HDFC Bank",
    "icici":             "ICICI Bank",
    "sbi":               "SBI",
    "axis":              "Axis Bank",
    "kotak":             "Kotak Bank",
    "payu":              "PayU",
    "upi":               "UPI",

    # Travel
    "makemytrip":        "MakeMyTrip",
    "irctc":             "IRCTC",
    "ola":               "Ola",
    "uber":              "Uber",
    "rapido":            "Rapido",
    "ezeeinfosolutions": "A1 Travels",
    "redbus":            "RedBus",
    "abhibus":           "AbhiBus",

    # Jobs
    "naukri":            "Naukri",
    "internshala":       "Internshala",
    "unstop":            "Unstop",
    "wellfound":         "Wellfound",
    "dare2compete":      "Dare2Compete",

    # Crowdfunding (spam but still labeled for tracking)
    "impactguru":        "Crowdfunding",
    "milaap":            "Crowdfunding",
    "ketto":             "Crowdfunding",
}


# ══════════════════════════════════════════════════════════════════════════════
# TOPIC LABELS + AI PROMPT
# Only used for personal_work, academic_info, account_notification
# ══════════════════════════════════════════════════════════════════════════════

TOPIC_LABELS = ["PhD Stuff", "Internships", "Coding", "Finance"]

# Categories where topic detection is worth running
TOPIC_ELIGIBLE_CATEGORIES = {
    "personal_work",
    "academic_info",
    "account_notification",
}

TOPIC_SYSTEM_PROMPT = """You are an email topic labeler. Output EXACTLY one label or 'none'.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
LABEL: PhD Stuff
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Use when subject/body contains ANY of:
  "PhD", "MS", "masters", "grad school", "graduate school",
  "GRE", "TOEFL", "IELTS", "statement of purpose", "SOP",
  "letter of recommendation", "LOR", "research internship",
  "professor", "research paper", "publication", "conference",
  "journal", "thesis", "dissertation", "research assistant",
  "scholarship", "fellowship", "admit", "admission"

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
LABEL: Internships
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Use when subject/body contains ANY of:
  "internship", "intern", "stipend", "placement", "recruitment",
  "hiring", "interview", "job offer", "offer letter",
  "campus recruitment", "off campus", "application deadline",
  "Internshala", "LinkedIn job", "job opening", "we are hiring",
  "apply for", "shortlisted", "selection process"

NEVER use for mass job spam like "jobs with no degree requirement"
— those are promotional.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
LABEL: Coding
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Use when subject/body contains ANY of:
  "LeetCode", "HackerRank", "Codeforces", "competitive programming",
  "hackathon", "open source", "GitHub", "pull request", "repository",
  "coding contest", "algorithm", "data structure", "bootcamp",
  "course update", "Infosys Springboard", "Udemy", "NPTEL", "Coursera",
  "programming", "developer", "software engineer", "tech stack",
  "machine learning", "deep learning", "AI", "neural network"

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
LABEL: Finance
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Use when subject/body contains ANY of:
  "payment", "transaction", "receipt", "invoice", "bill",
  "amount debited", "amount credited", "bank", "UPI", "NEFT",
  "IMPS", "salary", "tax", "GST", "credit card", "debit card",
  "insurance", "refund", "order successful", "ticket booked",
  "bus ticket", "train ticket", "booking confirmed", "PayU",
  "Razorpay", "Paytm", "PhonePe", "Rs.", "INR", "rupees"

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
LABEL: none
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Use when:
  - The email is crowdfunding, charity, or donation request
  - The email is spam or emotional manipulation
  - The email does not clearly fit any above label
  - Personal casual emails between friends

IMPORTANT: Crowdfunding emails (impactguru, milaap, ketto, sick child
appeals, cancer appeals) must ALWAYS get label: none

Output only the label name exactly as shown above, or: none"""


# ══════════════════════════════════════════════════════════════════════════════
# LABELER AGENT
# ══════════════════════════════════════════════════════════════════════════════

class LabelerAgent:
    """
    Applies platform + topic labels to every email.

    Platform detection: always runs, rule-based, no AI.
    Topic detection:    only runs for personal_work, academic_info,
                        and account_notification. Skipped entirely for
                        spam and promotional — no value, wastes AI calls.

    Sets:
      msg["platform_label"] — e.g. "Swiggy", "Reddit", "GitHub"
      msg["topic_label"]    — e.g. "Finance", "Coding", or ""
    """

    VALID_TOPICS = set(TOPIC_LABELS) | {"none"}

    def __init__(self):
        self.client = OpenAI(base_url=OLLAMA_BASE_URL, api_key="ollama")
        self.model = OLLAMA_MODEL
        self.name = "LabelerAgent"

    def run(self, msg: EmailMessage) -> EmailMessage:
        category = msg.get("category", "")

        # ── 1. Platform label — always runs, rule-based ───────────────────
        platform = self._detect_platform(msg)
        msg["platform_label"] = platform
        if platform:
            print(f"  [{self.name}] Platform → 🏷  {platform}")
        else:
            print(f"  [{self.name}] Platform → (unknown)")

        # ── 2. Topic label — only for eligible categories ─────────────────
        if category not in TOPIC_ELIGIBLE_CATEGORIES:
            msg["topic_label"] = ""
            msg["label"] = ""
            print(f"  [{self.name}] Topic    → (skipped for {category})")
            return msg

        topic = self._detect_topic(msg)
        msg["topic_label"] = topic
        if topic:
            print(f"  [{self.name}] Topic    → 🏷  {topic}")
        else:
            print(f"  [{self.name}] Topic    → (none)")

        msg["label"] = topic
        return msg

    # ── Platform detection ─────────────────────────────────────────────────────

    def _detect_platform(self, msg: EmailMessage) -> str:
        """
        Rule-based platform detection from sender domain.
        No AI needed — domain matching is 100% reliable.
        """
        sender = msg.get("sender", "").lower()
        domain_match = re.search(r"@([\w.-]+)", sender)
        domain = domain_match.group(1).lower() if domain_match else ""
        combined = sender + " " + domain

        for keyword, label in PLATFORM_MAP.items():
            if keyword in combined:
                return label

        return ""

    # ── Topic detection ────────────────────────────────────────────────────────

    def _detect_topic(self, msg: EmailMessage) -> str:
        """
        AI-based topic detection with rigid keyword rules.
        Only called for eligible categories (personal_work, academic_info,
        account_notification).
        Uses subject + first 500 chars of body for matching.
        """
        user_prompt = f"""Label this email's topic:

From: {msg['sender']}
Subject: {msg['subject']}
Body (first 500 chars): {msg['body'][:500]}

Output only the label:"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": TOPIC_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.0,
                max_tokens=10,
            )
            result = response.choices[0].message.content.strip()
            result = result.split()[0].rstrip(".,!?")

            # Handle multi-word labels e.g. "PhD Stuff"
            for label in TOPIC_LABELS:
                if label.lower() in result.lower():
                    return label

            return "" if result.lower() == "none" else ""

        except Exception as e:
            print(f"  [{self.name}] Topic error: {e}")
            return ""