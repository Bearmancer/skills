import json


def load_events(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def active_users(events, day):
    return len({e["user"] for e in events if e["day"] == day})
