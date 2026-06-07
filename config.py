import os
from dotenv import load_dotenv

load_dotenv()

# Groq settings
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = "llama-3.3-70b-versatile"

# Gmail settings
MAX_EMAILS = int(os.getenv("MAX_EMAILS", 10))
EMAIL_LABEL = os.getenv("EMAIL_LABEL", "INBOX")
MARK_AS_READ = os.getenv("MARK_AS_READ", "true").lower() == "true"

# OAuth scopes
GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.labels",
]

# Paths
CREDENTIALS_FILE = "credentials.json"
TOKEN_FILE = "token.json"

# ── Autonomous mode ────────────────────────────────────────────────────────────
# When True: agent sends replies automatically without human approval
# When False: interactive mode — shows draft and waits for approval
AUTONOMOUS_MODE = os.getenv("AUTONOMOUS_MODE", "false").lower() == "true"

# ── Time window filter ─────────────────────────────────────────────────────────
# Only process emails received during this window (24hr format, IST)
# Leave both empty to process all unread emails (interactive mode)
# Example: MONITOR_START=09:00  MONITOR_END=09:30
MONITOR_START = os.getenv("MONITOR_START", "")   # e.g. "09:00"
MONITOR_END   = os.getenv("MONITOR_END",   "")   # e.g. "09:30"
MONITOR_TZ    = os.getenv("MONITOR_TZ", "Asia/Kolkata")  # your timezone