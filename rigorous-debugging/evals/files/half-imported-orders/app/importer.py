import csv
import json
import os


def load_seen(state_path):
    if not os.path.exists(state_path):
        return set()
    with open(state_path) as f:
        return set(json.load(f))


def save_seen(state_path, seen):
    with open(state_path, "w") as f:
        json.dump(sorted(seen), f)


def append_row(ledger_path, order):
    with open(ledger_path, "a", newline="") as f:
        csv.writer(f, lineterminator="\n").writerow([order["id"], order["sku"], order["qty"]])


def run(inbox, state_path, ledger_path):
    seen = load_seen(state_path)
    imported = skipped = 0
    for name in sorted(os.listdir(inbox)):
        with open(os.path.join(inbox, name)) as f:
            order = json.load(f)
        if order["id"] in seen:
            skipped += 1
            continue
        seen.add(order["id"])
        save_seen(state_path, seen)
        append_row(ledger_path, order)
        imported += 1
    return imported, skipped


if __name__ == "__main__":
    imported, skipped = run("inbox", "state/seen_ids.json", "ledger.csv")
    print(f"imported {imported}, skipped {skipped}")
