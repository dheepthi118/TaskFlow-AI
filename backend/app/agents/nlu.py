"""Rule-based natural language understanding for mock mode.

Parses intent, dates, durations, priorities and titles from user messages
without an external LLM. Used as the deterministic path of the agent graph
and as the fallback when the LLM provider fails.
"""
import re
from datetime import date, datetime, timedelta, timezone

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}

INTENTS = {
    "plan_day": [r"\bplan my day\b", r"\bplan today\b", r"\bdaily plan\b", r"\bplan tomorrow\b", r"organize my day", r"organise my day", r"\bschedule my day\b"],
    "create_task": [r"\b(?:add|create|new) (?:a )?task\b", r"\bremind me to\b", r"\bi need to\b", r"\bi have (?:a|an|two|three|\d+|some) (?:assignment|homework|essay|report|presentation)s?\b", r"\bschedule .* (?:practice|session|study)\b", r"\bi need .* hours? (?:of |for )?practice\b", r"\bremind me about\b"],
    "update_task": [r"\b(?:move|change|reschedule|update|postpone) .* (?:deadline|task|to|by)\b", r"\bmark .* (?:done|complete)\b", r"\bset (?:a )?priority\b"],
    "delete_task": [r"\b(?:delete|remove|cancel) (?:my )?task\b"],
    "list_tasks": [r"\b(?:show|list|what are) (?:my |the )?(?:pending |all )?tasks\b", r"\bmy to-?do list\b", r"\bwhat.?s (?:on my|due) (?:plate|list|today)\b", r"\bshow.*overdue\b"],
    "next_task": [r"\bwhat should i (?:do|complete|start|finish) (?:first|next|now)\b", r"\bnext best task\b", r"\bmost important (?:thing|task)\b"],
    "calendar_create": [r"\bschedule (?:a )?(?:meeting|event|session|appointment)\b", r"\bbook (?:a )?slot\b", r"\badd .* (?:to my )?calendar\b", r"\bschedule .* hours? (?:for|of)\b", r"\bput .* on my calendar\b"],
    "calendar_query": [r"\b(?:show|what.?s|list) (?:my )?(?:calendar|events|meetings|schedule)\b", r"\bwhat do i have (?:today|tomorrow|this week)?\b", r"\bdo i have (?:anything|any )?\b"],
    "conflict_check": [r"\b(?:any )?conflicts?\b", r"\bclash(?:ing|es)?\b", r"\boverlap(?:ping|s)?\b"],
    "draft_email": [r"\b(?:draft|write|compose|generate) (?:an? )?email\b", r"\bemail (?:to|for|requesting)\b", r"\bfollow.?up email\b", r"\binternship (?:application|opportunity|email)\b"],
    "summarise_notes": [r"\bsummar(?:ise|ize)\b", r"\bkey points from\b", r"\btldr\b", r"\bsummary of (?:my )?notes?\b", r"\bnotes?\b.*\bsummar"],
    "extract_actions": [r"\baction items?\b", r"\bextract .* from (?:the )?notes?\b", r"\bwhat (?:do i need|should i) do (?:from|after) (?:the )?(?:meeting|notes)\b"],
    "create_reminder": [r"\bremind me (?:about|that|to)\b", r"\bset (?:a )?reminder\b", r"\bdon.?t let me forget\b"],
    "preferences": [r"\bmy (?:working|work) hours\b", r"\bmy preferences\b", r"\bi (?:prefer|like|usually|typically)\b", r"\bsave .*preference\b"],
}

DURATION_PATTERNS = [
    r"(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|h)\b",
    r"(\d+(?:\.\d+)?)\s*(?:minutes?|mins?|m)\b",
]
PRIORITY_WORDS = {"urgent": "high", "asap": "high", "important": "high", "high priority": "high",
                  "critical": "high", "sometime": "low", "low priority": "low", "when i can": "low"}


def detect_intent(text: str) -> str:
    lowered = text.lower()
    # Longest/most specific intents first.
    order = ["extract_actions", "summarise_notes", "draft_email", "calendar_create",
             "calendar_query", "conflict_check", "create_reminder", "preferences",
             "plan_day", "update_task", "delete_task", "next_task", "list_tasks", "create_task"]
    for intent in order:
        for pattern in INTENTS[intent]:
            if re.search(pattern, lowered):
                return intent
    return "smalltalk"


def extract_duration(text: str) -> int | None:
    lowered = text.lower()
    total = 0.0
    found = False
    for pattern in DURATION_PATTERNS:
        for match in re.finditer(pattern, lowered):
            total += float(match.group(1)) * (60 if "h" in pattern else 1)
            found = True
    if not found:
        m = re.search(r"(?:for|of)\s+(?:the\s+)?(?:whole|entire|full)\s+day", lowered)
        if m:
            return 480
    return int(total) if found else None


def extract_datetime(text: str, now: datetime | None = None) -> datetime | None:
    """Best-effort date/time extraction. Returns timezone-aware datetime or None."""
    lowered = text.lower()
    now = now or datetime.now(timezone.utc)

    # Time of day
    time_h, time_m = None, None
    tm = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", lowered)
    if tm:
        time_h = int(tm.group(1)) % 12 + (12 if tm.group(3) == "pm" else 0)
        time_m = int(tm.group(2) or 0)
    else:
        tm = re.search(r"\bat\s+(\d{1,2})(?::(\d{2}))?\b(?!\s*(am|pm))", lowered)
        if tm:
            time_h, time_m = int(tm.group(1)), int(tm.group(2) or 0)

    # Relative dates
    target: date | None = None
    if re.search(r"\btomorrow\b", lowered):
        target = (now + timedelta(days=1)).date()
    elif re.search(r"\bday after tomorrow\b", lowered):
        target = (now + timedelta(days=2)).date()
    elif re.search(r"\bnext week\b", lowered):
        target = (now + timedelta(days=7)).date()
    elif re.search(r"\btoday\b|\btonight\b|\bthis evening\b", lowered):
        target = now.date()
    else:
        for i, wd in enumerate(WEEKDAYS, start=1):
            if re.search(rf"\b{wd}\b", lowered):
                days_ahead = (i - now.isoweekday()) % 7
                if days_ahead == 0 and re.search(rf"\bnext {wd}\b", lowered):
                    days_ahead = 7
                target = (now + timedelta(days=days_ahead or (7 if re.search(rf"next {wd}", lowered) else 0))).date()
                break
        if target is None:
            dm = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(january|february|march|april|may|june|july|august|september|october|november|december)\b", lowered)
            if dm:
                day_n, month = int(dm.group(1)), MONTHS[dm.group(2)]
                year = now.year if month >= now.month else now.year + 1
                try:
                    target = date(year, month, day_n)
                except ValueError:
                    target = None
    if target is None:
        return None
    hour, minute = (time_h, time_m) if time_h is not None else (None, None)
    # If no time but "evening"/"morning" mentioned, default sensibly.
    if hour is None:
        if re.search(r"\bevening\b|\btonight\b", lowered):
            hour, minute = 19, 0
        elif re.search(r"\bmorning\b", lowered):
            hour, minute = 9, 0
        elif re.search(r"\bafternoon\b", lowered):
            hour, minute = 14, 0
    if hour is None:
        return datetime(target.year, target.month, target.day, tzinfo=timezone.utc)
    return datetime(target.year, target.month, target.day, hour, minute, tzinfo=timezone.utc)


def extract_priority(text: str) -> str:
    lowered = text.lower()
    for phrase, level in PRIORITY_WORDS.items():
        if phrase in lowered:
            return level
    return "medium"


def clean_title(text: str) -> str:
    """Strip command phrases to get a task title."""
    lowered = text.lower().strip().strip(".!?")
    title = re.sub(r"^(please\s+)?(can you\s+)?(add|create|new|schedule)\s+(a\s+)?(new\s+)?(task|reminder|event)?\s*(for|to|:)?\s*", "", lowered, count=1)
    title = re.sub(r"^(i\s+(have|need|want)\s+to\s+)", "", title, count=1)
    title = re.sub(r"^(remind me to|remind me about)\s+", "", title, count=1)
    title = re.sub(r"\s+remind me.*$", "", title)
    title = re.sub(r"\s+(by|on|at|tomorrow|today|next week|this week).*$", "", title, count=1)
    if not title or len(title) < 3:
        return text.strip().capitalize()[:80]
    return title.strip().capitalize()[:120]


def count_items(text: str) -> int:
    words = {
        "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
        "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "some": 3, "several": 4,
    }
    lowered = text.lower()
    m = re.search(r"\b(a|an|one|two|three|four|five|six|seven|eight|nine|ten|some|several|\d+)\s+(?:assignments?|tasks?|projects?|homework|essays?|reports?|presentations?|meetings?)\b", lowered)
    if m:
        token = m.group(1)
        if token.isdigit():
            return int(token)
        return words.get(token, 1)
    return 1
