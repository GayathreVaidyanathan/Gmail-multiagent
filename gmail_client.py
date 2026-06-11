"""
gmail_client.py
Low-level Gmail API wrapper.
Only InboxAgent imports this.
"""

import os
import base64
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from config import GMAIL_SCOPES, CREDENTIALS_FILE, TOKEN_FILE, MAX_EMAILS, EMAIL_LABEL


def authenticate():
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
    try:
        results = service.users().messages().list(
            userId="me",
            labelIds=[EMAIL_LABEL, "UNREAD"],
            maxResults=MAX_EMAILS,
        ).execute()
        messages = results.get("messages", [])
        if not messages:
            return []
        emails = []
        for msg in messages:
            full_msg = service.users().messages().get(
                userId="me", id=msg["id"], format="full"
            ).execute()
            emails.append(_parse_email(full_msg))
        print(f"  ✓ Fetched {len(emails)} unread email(s)")
        return emails
    except HttpError as e:
        print(f"  ✗ Error reading emails: {e}")
        return []


def _parse_email(raw_msg: dict) -> dict:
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
    mime_type = payload.get("mimeType", "")
    if mime_type == "text/plain":
        data = payload.get("body", {}).get("data", "")
        if data:
            return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
    if mime_type.startswith("multipart/"):
        for part in payload.get("parts", []):
            text = _extract_body(part)
            if text:
                return text
    return payload.get("snippet", "")


def send_reply(service, email: dict, reply_text: str) -> bool:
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
    try:
        service.users().messages().trash(
            userId="me", id=email_id
        ).execute()
        print("  🗑 Moved to trash")
    except HttpError as e:
        print(f"  ✗ Could not delete: {e}")


def apply_label(service, email_id: str, label_name: str) -> None:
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