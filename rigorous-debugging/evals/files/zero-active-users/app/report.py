import sys
from datetime import date

from app.metrics import active_users, load_events


def main(argv):
    day = date.fromisoformat(argv[1]) if len(argv) > 1 else date.today()
    events = load_events("data/events.jsonl")
    print(f"{day}: {active_users(events, day)} active users")


if __name__ == "__main__":
    main(sys.argv)
