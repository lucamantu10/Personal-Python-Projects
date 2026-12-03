import pandas as pd

from build_report import clean, parse_dates, to_number


def test_parse_dates_accepts_both_formats():
    s = pd.Series(["2026-04-03", "03.04.2026", "not a date"])
    out = parse_dates(s)
    assert out.iloc[0] == out.iloc[1] == pd.Timestamp("2026-04-03")
    assert pd.isna(out.iloc[2])


def test_to_number_accepts_comma_decimals():
    assert to_number(pd.Series(["19,90", "19.90"])).tolist() == [19.9, 19.9]


def test_clean_removes_duplicates_empty_and_invalid_rows():
    df = pd.DataFrame({
        "invoice_id": ["inv-1", "INV-1", None, "INV-2", "INV-3"],
        "client_id": ["c001", "C001", None, "C002", "C003"],
        "date": ["2026-03-01", "2026-03-01", None, "01.04.2026", "bad"],
        "quantity": ["2", "2", None, "3", "1"],
        "unit_price": ["10,00", "10.00", None, "5", "1"],
    })
    out, stats = clean(df)
    assert stats["empty_rows_removed"] == 1
    assert stats["invalid_rows_removed"] == 1
    assert stats["duplicates_removed"] == 1
    assert out["total"].tolist() == [20.0, 15.0]
    assert out["client_id"].tolist() == ["C001", "C002"]
