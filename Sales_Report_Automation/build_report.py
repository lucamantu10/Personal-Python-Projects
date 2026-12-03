"""Merge messy monthly sales exports into one clean Excel report.

Reads every CSV and XLSX export in data/raw/, maps their different column names
to one schema, fixes dates, decimals and IDs, drops duplicates and empty rows,
joins client names and writes reports/sales_report.xlsx with three sheets.

Run:  python build_report.py [--raw data/raw] [--out reports/sales_report.xlsx]
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent

# Every known spelling of a column, mapped to the one name the report uses
COLUMN_MAP = {
    "invoice_id": "invoice_id", "invoice no": "invoice_id", "invoice": "invoice_id",
    "client_id": "client_id", "client id": "client_id", "customer id": "client_id",
    "date": "date", "order date": "date",
    "quantity": "quantity", "qty": "quantity",
    "unit_price": "unit_price", "unit price": "unit_price", "price": "unit_price",
}
REQUIRED = ["invoice_id", "client_id", "date", "quantity", "unit_price"]


def read_export(path: Path) -> pd.DataFrame:
    """Read one CSV or Excel export, whatever its delimiter."""
    if path.suffix.lower() in {".xlsx", ".xls"}:
        df = pd.read_excel(path, dtype=str)
    else:
        with open(path, newline="", encoding="utf-8-sig") as f:
            sep = csv.Sniffer().sniff(f.read(2048), delimiters=",;\t").delimiter
        df = pd.read_csv(path, sep=sep, dtype=str, encoding="utf-8-sig")
    df.columns = [COLUMN_MAP.get(c.strip().lower(), c.strip().lower()) for c in df.columns]
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"{path.name}: missing columns {missing}")
    df = df[REQUIRED].copy()
    df["source_file"] = path.name
    return df


def to_number(s: pd.Series) -> pd.Series:
    """Accept both 19.90 and 19,90."""
    return pd.to_numeric(s.str.strip().str.replace(",", ".", regex=False), errors="coerce")


def parse_dates(s: pd.Series) -> pd.Series:
    """ISO dates (2026-04-03) and day-first dates (03.04.2026) in the same column."""
    s = s.str.strip()
    iso = pd.to_datetime(s, format="%Y-%m-%d", errors="coerce")
    dayfirst = pd.to_datetime(s, format="%d.%m.%Y", errors="coerce")
    return iso.fillna(dayfirst)


def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    stats = {"rows_read": len(df)}
    df = df.dropna(how="all", subset=REQUIRED)
    stats["empty_rows_removed"] = stats["rows_read"] - len(df)

    df["invoice_id"] = df["invoice_id"].str.strip().str.upper()
    df["client_id"] = df["client_id"].str.strip().str.upper()
    df["date"] = parse_dates(df["date"])
    df["quantity"] = to_number(df["quantity"])
    df["unit_price"] = to_number(df["unit_price"])

    bad = df[REQUIRED].isna().any(axis=1)
    stats["invalid_rows_removed"] = int(bad.sum())
    df = df[~bad]

    before = len(df)
    df = df.drop_duplicates(subset="invoice_id")
    stats["duplicates_removed"] = before - len(df)

    df["total"] = (df["quantity"] * df["unit_price"]).round(2)
    df["month"] = df["date"].dt.to_period("M").astype(str)
    stats["rows_clean"] = len(df)
    return df, stats


def build(raw: Path, out: Path) -> dict:
    exports = sorted(p for p in raw.iterdir() if p.suffix.lower() in {".csv", ".xlsx"} and not p.stem.startswith("clients"))
    sales = pd.concat([read_export(p) for p in exports], ignore_index=True)
    sales, stats = clean(sales)

    clients = pd.read_excel(raw / "clients.xlsx", dtype=str)
    clients.columns = ["client_id", "client_name", "city"]
    clients["client_id"] = clients["client_id"].str.strip().str.upper()
    sales = sales.merge(clients, on="client_id", how="left")
    stats["unknown_clients"] = int(sales["client_name"].isna().sum())

    monthly = (sales.groupby("month")
               .agg(orders=("invoice_id", "count"), units=("quantity", "sum"), revenue=("total", "sum"))
               .reset_index())
    by_client = (sales.groupby(["client_name", "city"])
                 .agg(orders=("invoice_id", "count"), revenue=("total", "sum"))
                 .sort_values("revenue", ascending=False).reset_index())

    out.parent.mkdir(parents=True, exist_ok=True)
    cols = ["invoice_id", "date", "month", "client_id", "client_name", "city", "quantity", "unit_price", "total", "source_file"]
    with pd.ExcelWriter(out, engine="openpyxl") as xl:
        monthly.to_excel(xl, sheet_name="Monthly summary", index=False)
        by_client.to_excel(xl, sheet_name="By client", index=False)
        sales[cols].sort_values("date").to_excel(xl, sheet_name="Clean data", index=False)
        for ws in xl.book.worksheets:
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = max(12, max(len(str(c.value or "")) for c in col) + 2)
    stats["files"] = len(exports)
    return stats


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", type=Path, default=HERE / "data" / "raw")
    ap.add_argument("--out", type=Path, default=HERE / "reports" / "sales_report.xlsx")
    args = ap.parse_args()
    stats = build(args.raw, args.out)
    for k, v in stats.items():
        print(f"{k:>22}: {v}")
    print(f"Report written to {args.out}")


if __name__ == "__main__":
    main()
