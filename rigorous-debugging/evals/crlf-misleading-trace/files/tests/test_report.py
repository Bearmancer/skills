from app.parser import parse_line
from app.report import summarise


def test_parse_line():
    assert parse_line("AB-1,3").qty == 3


def test_summarise_unix_file(tmp_path):
    p = tmp_path / "o.csv"
    p.write_bytes(b"AB-1,3\nCD-2,5\n")
    assert summarise(str(p)) == {"lines": 2, "units": 8}
