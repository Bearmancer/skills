import os

from app.invoice import invoice_total
from app.rates import load_rates

HERE = os.path.dirname(__file__)


def test_gbp_and_jpy_totals(tmp_path):
    p = tmp_path / "rates.csv"
    p.write_text("GBP,1.27\nJPY,0.0067\n")
    assert invoice_total([(100, "GBP"), (10000, "JPY")], str(p)) == 194.0


def test_blank_and_comment_lines_ignored(tmp_path):
    p = tmp_path / "rates.csv"
    p.write_text("# header\n\nGBP,1.27\n")
    assert load_rates(str(p)) == {"GBP": 1.27}
