import os
from dotenv import load_dotenv

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = "llama-3.3-70b-versatile"

MAX_EMAILS = int(os.getenv("MAX_EMAILS", 10))
EMAIL_LABEL = os.getenv("EMAIL_LABEL", "INBOX")
MARK_AS_READ = os.getenv("MARK_AS_READ", "true").lower() == "true"

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.labels",
]

CREDENTIALS_FILE = "credentials.json"
TOKEN_FILE = "token.json"