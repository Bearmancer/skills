from app.exporter import export_all


def test_export_all_writes_each_report(tmp_path):
    reports = {
        "daily.txt": ["d1", "d2", "d3"],
        "weekly.txt": ["w1", "w2", "w3"],
    }
    export_all(str(tmp_path), reports, workers=2)
    for name, rows in reports.items():
        assert (tmp_path / name).read_text().splitlines() == rows


def test_single_report(tmp_path):
    export_all(str(tmp_path), {"a.txt": ["x", "y"]})
    assert (tmp_path / "a.txt").read_text() == "x\ny\n"
