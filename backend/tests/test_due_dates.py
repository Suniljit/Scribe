from datetime import date

import pytest

from app.due_dates import due_date

FRIDAY = date(2027, 1, 1)
WEDNESDAY = date(2027, 3, 17)


@pytest.mark.parametrize(
    "said, day",
    [
        ("today", date(2027, 3, 17)),
        ("By end of day.", date(2027, 3, 17)),
        ("this afternoon", date(2027, 3, 17)),
        ("tomorrow morning", date(2027, 3, 18)),
        ("the day after tomorrow", date(2027, 3, 19)),
        ("by Friday", date(2027, 3, 19)),
        ("Wednesday", date(2027, 3, 24)),
        ("this Wednesday", date(2027, 3, 17)),
        ("next Friday", date(2027, 3, 26)),
        ("next Monday", date(2027, 3, 22)),
        ("end of the week", date(2027, 3, 19)),
        ("next week", date(2027, 3, 26)),
        ("end of the month", date(2027, 3, 31)),
        ("end of next month", date(2027, 4, 30)),
        ("in two weeks", date(2027, 3, 31)),
        ("within 3 days", date(2027, 3, 20)),
        ("in a month", date(2027, 4, 17)),
        ("31 March", date(2027, 3, 31)),
        ("March 31st", date(2027, 3, 31)),
        ("the 25th", date(2027, 3, 25)),
        ("the 5th", date(2027, 4, 5)),
        ("5 January", date(2028, 1, 5)),
        ("1 March", date(2027, 3, 1)),
        ("2027-05-04", date(2027, 5, 4)),
    ],
)
def test_words_become_a_day(said, day):
    assert due_date(said, WEDNESDAY) == day


@pytest.mark.parametrize(
    "said",
    [
        None,
        "",
        "soon",
        "before the launch",
        "Friday or Monday",
        "after next week",
        "31 February",
        "in a few days",
    ],
)
def test_anything_unsure_gives_no_day(said):
    assert due_date(said, WEDNESDAY) is None


def test_this_week_at_a_weekend_is_the_coming_one():
    assert due_date("this week", date(2027, 1, 2)) == date(2027, 1, 8)
    assert due_date("this week", FRIDAY) == FRIDAY
