"""Works out the date a to-do is due from the words used in the meeting, like
"by Friday" or "next week". Fixed rules rather than the model, so the same words
always give the same day. Anything else is left as it was said."""

import re
from calendar import monthrange
from datetime import date, timedelta

_WEEKDAYS = [
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
]
_FRIDAY = 4
_MONTHS = [
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
]
_NUMBERS = {
    "a": 1,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "a couple of": 2,
}

_MONTH = "|".join(f"{m}|{m[:3]}" for m in _MONTHS) + "|sept"
_DAY = r"(\d{1,2})(?:st|nd|rd|th)?"
_DAY_MONTH = re.compile(rf"(?:the )?{_DAY} (?:of )?({_MONTH})(?: (\d{{4}}))?")
_MONTH_DAY = re.compile(rf"({_MONTH}) (?:the )?{_DAY}(?: (\d{{4}}))?")
_DAY_ONLY = re.compile(r"(?:the )?(\d{1,2})(?:st|nd|rd|th)")
_WEEKDAY = re.compile(rf"(?:(this|coming|next) )?({'|'.join(_WEEKDAYS)})")
_IN = re.compile(
    rf"(?:in|within) (\d{{1,3}}|{'|'.join(_NUMBERS)}) (day|week|month)s?(?: time)?"
)

# Words around a date that don't change it.
_BEFORE = re.compile(r"^(?:(?:due|by|on|before|until|no later than|the) )+")
_AFTER = re.compile(
    r"(?: (?:at the latest|morning|afternoon|evening|lunchtime|cob|eod"
    r"|end of day|close of business))+$"
)

_TODAY = {
    "today",
    "tonight",
    "eod",
    "cob",
    "end of day",
    "end of the day",
    "end of today",
    "close of business",
    "this morning",
    "this afternoon",
    "this evening",
}
_THIS_WEEK = {"this week", "end of week", "end of the week", "end of this week", "eow"}
_NEXT_WEEK = {"next week", "end of next week"}
_THIS_MONTH = {
    "this month",
    "end of month",
    "end of the month",
    "end of this month",
    "eom",
}
_NEXT_MONTH = {"next month", "end of next month"}


def due_date(said: str | None, meeting: date) -> date | None:
    """The day `said` means in a meeting held on `meeting`, or None."""
    text = " ".join(re.sub(r"[,.!]", " ", (said or "").lower()).split())
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        pass
    text = _BEFORE.sub("", text)
    if text in _TODAY:
        return meeting
    text = _AFTER.sub("", text)
    try:
        return _relative(text, meeting) or _calendar(text, meeting)
    except (ValueError, OverflowError):  # Like "31 February".
        return None


def _relative(text: str, meeting: date) -> date | None:
    monday = meeting - timedelta(days=meeting.weekday())
    if text in _TODAY:
        return meeting
    if text == "tomorrow":
        return meeting + timedelta(days=1)
    if text == "day after tomorrow":
        return meeting + timedelta(days=2)
    if text in _THIS_WEEK:
        # At a weekend, the working week that is coming.
        friday = monday + timedelta(days=_FRIDAY)
        return friday if friday >= meeting else friday + timedelta(weeks=1)
    if text in _NEXT_WEEK:
        return monday + timedelta(weeks=1, days=_FRIDAY)
    if text in _THIS_MONTH:
        return _end_of_month(meeting, 0)
    if text in _NEXT_MONTH:
        return _end_of_month(meeting, 1)
    if found := _WEEKDAY.fullmatch(text):
        which, name = found.groups()
        day = _WEEKDAYS.index(name)
        if which == "next":
            return monday + timedelta(weeks=1, days=day)
        ahead = (day - meeting.weekday()) % 7
        # "Friday", said on a Friday, is the one a week away.
        return meeting + timedelta(days=ahead or (0 if which == "this" else 7))
    if found := _IN.fullmatch(text):
        number, unit = found.groups()
        count = _NUMBERS.get(number) or int(number)
        if unit == "month":
            end = _end_of_month(meeting, count)
            return end.replace(day=min(meeting.day, end.day))
        return meeting + timedelta(days=count * (7 if unit == "week" else 1))
    return None


def _end_of_month(day: date, months_on: int) -> date:
    years, month = divmod(day.month - 1 + months_on, 12)
    year = day.year + years
    return date(year, month + 1, monthrange(year, month + 1)[1])


def _calendar(text: str, meeting: date) -> date | None:
    if found := _DAY_MONTH.fullmatch(text):
        day, month, year = found.groups()
    elif found := _MONTH_DAY.fullmatch(text):
        month, day, year = found.groups()
    elif found := _DAY_ONLY.fullmatch(text):
        number = int(found[1])
        this = meeting.replace(day=1)
        if number < meeting.day:
            this = _end_of_month(meeting, 0) + timedelta(days=1)
        return this.replace(day=number)
    else:
        return None
    number = next(i for i, m in enumerate(_MONTHS, 1) if m.startswith(month[:3]))
    if year:
        return date(int(year), number, int(day))
    this_year = date(meeting.year, number, int(day))
    # A date well before the meeting means next year's.
    if this_year < meeting - timedelta(days=30):
        return this_year.replace(year=meeting.year + 1)
    return this_year
