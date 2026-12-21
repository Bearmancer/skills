import json

from app.importer import run


def write_inbox(inbox, ids):
    inbox.mkdir()
    for i in ids:
        (inbox / f"{i:04d}.json").write_text(json.dumps({"id": i, "sku": f"SKU-{i}", "qty": 1}))


def test_imports_new_orders(tmp_path):
    write_inbox(tmp_path / "inbox", [1, 2])
    ledger = tmp_path / "ledger.csv"
    assert run(str(tmp_path / "inbox"), str(tmp_path / "seen.json"), str(ledger)) == (2, 0)
    assert ledger.read_text().splitlines() == ["1,SKU-1,1", "2,SKU-2,1"]


def test_rerun_skips_imported_orders(tmp_path):
    write_inbox(tmp_path / "inbox", [1, 2])
    args = (str(tmp_path / "inbox"), str(tmp_path / "seen.json"), str(tmp_path / "ledger.csv"))
    run(*args)
    assert run(*args) == (0, 2)
