"""
core/time_filter.py

Filters emails by arrival time — only keeps emails received
within the configured MONITOR_START to MONITOR_END window.

Used by InboxAgent.fetch() when MONITOR_START and MONITOR_END
are set in config. Ignored when both are empty (processes all emails).

Why we need this:
  The scheduler runs the agent once per day at a fixed time.
  We only want to process emails that arrived during the target
  window — not old emails from yesterday or earlier.

Example:
  MONITOR_START = "09:00"
  MONITOR_END   = "09:30"
  Agent runs at 09:30 every day via GitHub Actions cron.
  Only emails received between 09:00–09:30 IST are processed.
"""

from datetime import datetime, time
from email.utils import parsedate_to_datetime
import pytz
from config import MONITOR_START, MONITOR_END, MONITOR_TZ


def is_in_window(email_date_str: str) -> bool:
    """
    Checks if an email's Date header falls within the configured window.

    Args:
        email_date_str: raw Date header string from Gmail API
                        e.g. "Mon, 27 Apr 2026 09:15:00 +0530"

    Returns:
        True  — email is within the window, should be processed
        False — email is outside the window, should be skipped

    If MONITOR_START or MONITOR_END are not set, always returns True
    (no filtering — process all emails).
    """
    # If no window configured, process everything
    if not MONITOR_START or not MONITOR_END:
        return True

    try:
        # Parse the email's date header into a timezone-aware datetime
        email_dt = parsedate_to_datetime(email_date_str)

        # Convert to the configured timezone (default: Asia/Kolkata / IST)
        tz = pytz.timezone(MONITOR_TZ)
        email_dt_local = email_dt.astimezone(tz)

        # Parse window boundaries
        start_h, start_m = map(int, MONITOR_START.split(":"))
        end_h,   end_m   = map(int, MONITOR_END.split(":"))

        window_start = time(start_h, start_m)
        window_end   = time(end_h,   end_m)

        email_time = email_dt_local.time()

        return window_start <= email_time <= window_end

    except Exception as e:
        # If date parsing fails, include the email (safe default)
        print(f"  [TimeFilter] Could not parse date '{email_date_str}': {e} — including email")
        return True


def describe_window() -> str:
    """Returns a human-readable description of the current window setting."""
    if not MONITOR_START or not MONITOR_END:
        return "no time filter (processing all unread emails)"
    return f"{MONITOR_START}–{MONITOR_END} {MONITOR_TZ}"