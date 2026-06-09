import os
from dotenv import load_dotenv

load_dotenv()

# Ollama settings — runs locally, no API key needed
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")

# Keep these for backward compatibility with other files
GROQ_API_KEY = None
GROQ_MODEL = OLLAMA_MODEL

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

# Autonomous mode
AUTONOMOUS_MODE = os.getenv("AUTONOMOUS_MODE", "false").lower() == "true"

# Time window filter
MONITOR_START = os.getenv("MONITOR_START", "")
MONITOR_END   = os.getenv("MONITOR_END",   "")
MONITOR_TZ    = os.getenv("MONITOR_TZ", "Asia/Kolkata")