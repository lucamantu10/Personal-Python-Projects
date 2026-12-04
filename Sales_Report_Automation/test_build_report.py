import pandas as pd
import pytest

from build_report import build, clean, parse_dates, parse_number


def test_parse_dates_accepts_iso_and_day_first():
    s = pd.Series(["2026-04-03", "03.04.2026", "03/04/2026", "not a date"])
    out = parse_dates(s)
    assert out.iloc[0] == out.iloc[1] == out.iloc[2] == pd.Timestamp("2026-04-03")
    assert pd.isna(out.iloc[3])


@pytest.mark.parametrize("text, expected", [
    ("19,90", 19.9), ("19.90", 19.9), ("1250", 1250.0),
    ("1.250,50", 1250.5), ("1,250.50", 1250.5), ("1 250,50", 1250.5), ("12.345.678,9", 12345678.9),
    ("1.250", 1250.0), ("1,250", 1250.0), ("0.125", 0.125), ("-3,5", -3.5),
])
def test_parse_number_accepted_formats(text, expected):
    assert parse_number(text) == pytest.approx(expected)


@pytest.mark.parametrize("text", ["n/a", "", "12,3,4", "1.2.3", "abc", None])
def test_parse_number_rejects_the_rest(text):
    assert parse_number(text) is None


def _frame(rows):
    df = pd.DataFrame(rows, columns=["invoice_id", "line", "client_id", "date", "quantity", "unit_price"])
    df["source_file"] = "test.csv"
    df["source_row"] = range(2, len(df) + 2)
    return df


def test_clean_keeps_lines_of_one_invoice_and_drops_exact_duplicates():
    df = _frame([
        ["inv-1", "1", "c001", "2026-03-01", "2", "10,00"],
        ["INV-1", "2", "C001", "2026-03-01", "1", "5"],      # second line of the same invoice: kept
        ["INV-1", "1", "C001", "01.03.2026", "2", "10.00"],  # the first line exported again: removed
        [None, None, None, None, None, None],                 # empty row
        ["INV-2", None, "C002", "bad", "1", "1"],             # invalid date
    ])
    out, issues, stats = clean(df)
    assert stats["empty_rows_removed"] == 1
    assert stats["invalid_rows_removed"] == 1
    assert stats["duplicates_removed"] == 1
    assert out["total"].tolist() == [20.0, 5.0]
    assert set(issues["problem"]) == {"invalid or missing value", "duplicate line removed"}


def _write_case(tmp_path, clients_rows):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "march.csv").write_text(
        "invoice_id,line,client_id,date,quantity,unit_price\n"
        "INV-1,1,C001,2026-03-01,2,10.00\n"
        "INV-1,2,C001,2026-03-01,1,5.00\n"
        "INV-1,1,C001,2026-03-01,2,10.00\n"   # duplicate line
        "INV-2,1,C009,2026-03-15,1,100\n",    # client not in the client file
        encoding="utf-8")
    (raw / "april.csv").write_text(
        "Invoice No; Client ID ;Date;Qty;Unit Price\n"
        "INV-3;c002;03.04.2026;2;1.250,50\n"
        "INV-4;C001;04.04.2026;n/a;3\n",      # unreadable quantity
        encoding="utf-8")
    clients = tmp_path / "customers.csv"
    clients.write_text("Customer ID,Customer Name,City\n" + "\n".join(clients_rows) + "\n", encoding="utf-8")
    return raw, clients


def test_build_writes_a_report_that_reconciles(tmp_path):
    raw, clients = _write_case(tmp_path, ["C001,Northwind,Bucharest", "C002,Blue Harbor,Cluj"])
    out = tmp_path / "report.xlsx"
    stats = build(raw, out, clients)

    sheets = pd.read_excel(out, sheet_name=None)
    assert set(sheets) == {"Monthly summary", "By client", "Clean data", "Issues"}

    clean_rows = sheets["Clean data"]
    expected = 20.0 + 5.0 + 100.0 + 2 * 1250.5
    assert len(clean_rows) == 4
    assert clean_rows["total"].sum() == pytest.approx(expected)
    assert sheets["Monthly summary"]["revenue"].sum() == pytest.approx(expected)
    assert sheets["By client"]["revenue"].sum() == pytest.approx(expected)  # unknown client is not lost
    assert stats["revenue_total"] == pytest.approx(expected)

    march = sheets["Monthly summary"].set_index("month").loc["2026-03"]
    assert (march["invoices"], march["lines"]) == (2, 3)

    problems = sheets["Issues"]["problem"].value_counts().to_dict()
    assert problems == {"duplicate line removed": 1, "invalid or missing value": 1, "client not in client file": 1}
    assert stats["unknown_client_rows"] == 1


def test_build_refuses_a_client_listed_twice(tmp_path):
    raw, clients = _write_case(tmp_path, ["C001,Northwind,Bucharest", "C001,Northwind Cafe,Iasi", "C002,Blue Harbor,Cluj"])
    with pytest.raises(ValueError, match="more than once"):
        build(raw, tmp_path / "report.xlsx", clients)
