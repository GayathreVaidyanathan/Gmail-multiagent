# Gmail Agent with Groq AI

## Setup Steps
1. Get Gmail credentials from Google Cloud Console
2. Get Groq API key from https://console.groq.com
3. Fill in `.env` file
4. Run: `python main.py`

## How it works
1. Reads unread emails from your Gmail inbox
2. Groq AI (LLaMA 3) drafts a reply for each email
3. You review, edit, or reject each draft
4. Approved replies are sent via Gmail API
