from app.metrics import active_users

EVENTS = [
    {"user": "ana", "day": "2026-03-04"},
    {"user": "ana", "day": "2026-03-04"},
    {"user": "ben", "day": "2026-03-04"},
    {"user": "cy", "day": "2026-03-03"},
]


def test_counts_distinct_users_on_the_day():
    assert active_users(EVENTS, "2026-03-04") == 2


def test_other_days_are_excluded():
    assert active_users(EVENTS, "2026-03-03") == 1
