"""
gmail_client.py
Low-level Gmail API wrapper.
Only InboxAgent imports this — all other agents are isolated from Gmail.

Time filtering:
  When MONITOR_START and MONITOR_END are set in config, get_unread_emails()
  only returns emails received within that window. This is how the scheduled
  job knows to only process emails from e.g. 09:00–09:30.
"""

import os
import base64
import re
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from config import GMAIL_SCOPES, CREDENTIALS_FILE, TOKEN_FILE, MAX_EMAILS, EMAIL_LABEL
from core.time_filter import is_in_window, describe_window


def authenticate():
    """
    Handles OAuth 2.0 flow for Gmail.
    First run: opens browser for login.
    Subsequent runs: uses saved token.json silently.
    In GitHub Actions: token.json is stored as a secret and restored before running.
    """
    creds = None
    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, GMAIL_SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, GMAIL_SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_FILE, "w") as f:
            f.write(creds.to_json())
    service = build("gmail", "v1", credentials=creds)
    print("  ✓ Authenticated with Gmail")
    return service


def get_unread_emails(service) -> list[dict]:
    """
    Fetches unread emails and filters by time window if configured.

    When MONITOR_START/END are set:
      - Fetches up to MAX_EMAILS unread emails
      - Filters to only those received in the configured window
      - Prints how many passed the filter

    When no window is set:
      - Returns all unread emails up to MAX_EMAILS
    """
    try:
        print(f"  Time window: {describe_window()}")

        results = service.users().messages().list(
            userId="me",
            labelIds=[EMAIL_LABEL, "UNREAD"],
            maxResults=MAX_EMAILS,
        ).execute()

        messages = results.get("messages", [])
        if not messages:
            return []

        emails = []
        filtered_out = 0
        for msg in messages:
            full_msg = service.users().messages().get(
                userId="me", id=msg["id"], format="full"
            ).execute()
            parsed = _parse_email(full_msg)

            # Apply time window filter
            if is_in_window(parsed["date"]):
                emails.append(parsed)
            else:
                filtered_out += 1

        if filtered_out > 0:
            print(f"  ✓ {len(emails)} email(s) in window, {filtered_out} outside window (skipped)")
        else:
            print(f"  ✓ Fetched {len(emails)} unread email(s)")

        return emails

    except HttpError as e:
        print(f"  ✗ Error reading emails: {e}")
        return []


def _parse_email(raw_msg: dict) -> dict:
    """Extracts useful fields from a raw Gmail API message object."""
    headers = {h["name"]: h["value"] for h in raw_msg["payload"].get("headers", [])}
    body = _extract_body(raw_msg["payload"])
    return {
        "id": raw_msg["id"],
        "thread_id": raw_msg["threadId"],
        "subject": headers.get("Subject", "(No subject)"),
        "sender": headers.get("From", "Unknown"),
        "to": headers.get("To", ""),
        "date": headers.get("Date", ""),
        "body": body,
        "snippet": raw_msg.get("snippet", ""),
    }


def _extract_body(payload: dict) -> str:
    """
    Recursively extracts readable text from Gmail's MIME payload.

    Priority order:
      1. text/plain  — clean, no processing needed
      2. text/html   — strip tags to get readable plain text
      3. snippet     — last resort, short teaser only

    This handles emails that are HTML-only (Reddit, Swiggy, most
    marketing platforms) which previously returned empty bodies.
    """
    plain = _find_part(payload, "text/plain")
    if plain:
        return plain

    html = _find_part(payload, "text/html")
    if html:
        return _strip_html(html)

    # Last resort — snippet is short but better than nothing
    return payload.get("snippet", "")


def _find_part(payload: dict, target_mime: str) -> str:
    """
    Recursively walks the MIME tree looking for a specific mime type.
    Returns decoded text if found, empty string otherwise.
    """
    mime_type = payload.get("mimeType", "")

    if mime_type == target_mime:
        data = payload.get("body", {}).get("data", "")
        if data:
            return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")

    if mime_type.startswith("multipart/"):
        for part in payload.get("parts", []):
            result = _find_part(part, target_mime)
            if result:
                return result

    return ""


def _strip_html(html: str) -> str:
    """
    Converts HTML email body to readable plain text.

    Uses BeautifulSoup if available (clean output), otherwise
    falls back to a regex approach (no extra dependency needed).
    """
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "html.parser")
        # Remove script and style blocks entirely
        for tag in soup(["script", "style", "head"]):
            tag.decompose()
        text = soup.get_text(separator=" ")
    except ImportError:
        # Fallback: strip tags with regex
        text = re.sub(r"<[^>]+>", " ", html)

    # Collapse whitespace
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def send_reply(service, email: dict, reply_text: str) -> bool:
    """Sends a reply in the same Gmail thread."""
    try:
        message = MIMEMultipart()
        message["To"] = email["sender"]
        message["Subject"] = f"Re: {email['subject']}"
        message.attach(MIMEText(reply_text, "plain"))
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
        sent = service.users().messages().send(
            userId="me",
            body={"raw": raw, "threadId": email["thread_id"]},
        ).execute()
        print(f"  ✓ Reply sent (ID: {sent['id']})")
        return True
    except HttpError as e:
        print(f"  ✗ Failed to send: {e}")
        return False


def mark_as_read(service, email_id: str) -> None:
    try:
        service.users().messages().modify(
            userId="me", id=email_id,
            body={"removeLabelIds": ["UNREAD"]},
        ).execute()
    except HttpError as e:
        print(f"  ✗ Could not mark as read: {e}")


def mark_as_important(service, email_id: str) -> None:
    try:
        service.users().messages().modify(
            userId="me", id=email_id,
            body={"addLabelIds": ["IMPORTANT"]},
        ).execute()
        print("  ★ Marked as important")
    except HttpError as e:
        print(f"  ✗ Could not mark as important: {e}")


def move_to_spam(service, email_id: str) -> None:
    try:
        service.users().messages().modify(
            userId="me", id=email_id,
            body={"addLabelIds": ["SPAM"], "removeLabelIds": ["INBOX", "UNREAD"]},
        ).execute()
        print("  ✗ Moved to spam")
    except HttpError as e:
        print(f"  ✗ Could not move to spam: {e}")


def delete_email(service, email_id: str) -> None:
    """Moves email to Trash (recoverable for 30 days)."""
    try:
        service.users().messages().trash(
            userId="me", id=email_id
        ).execute()
        print("  🗑 Moved to trash")
    except HttpError as e:
        print(f"  ✗ Could not delete: {e}")


def apply_label(service, email_id: str, label_name: str) -> None:
    """
    Applies a custom Gmail label. Creates it automatically if it doesn't exist.
    Called twice per email — once for platform label, once for topic label.
    """
    if not label_name:
        return
    try:
        label_id = _get_or_create_label(service, label_name)
        if label_id:
            service.users().messages().modify(
                userId="me", id=email_id,
                body={"addLabelIds": [label_id]},
            ).execute()
            print(f"  🏷  Applied label: {label_name}")
    except HttpError as e:
        print(f"  ✗ Could not apply label '{label_name}': {e}")


def _get_or_create_label(service, label_name: str) -> str | None:
    """Returns Gmail label ID, creating the label if it doesn't exist."""
    try:
        result = service.users().labels().list(userId="me").execute()
        for label in result.get("labels", []):
            if label["name"].lower() == label_name.lower():
                return label["id"]
        created = service.users().labels().create(
            userId="me",
            body={
                "name": label_name,
                "labelListVisibility": "labelShow",
                "messageListVisibility": "show",
            },
        ).execute()
        print(f"  ✓ Created new Gmail label: {label_name}")
        return created["id"]
    except HttpError as e:
        print(f"  ✗ Could not get/create label '{label_name}': {e}")
        return None