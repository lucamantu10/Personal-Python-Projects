"""Merge messy monthly sales exports into one clean Excel report.

Reads every CSV and XLSX export in a folder, maps their different column names
to one schema, fixes dates, numbers and IDs, removes exact duplicate lines and
empty rows, joins client names and writes an Excel report with four sheets:
Monthly summary, By client, Clean data and Issues (every row that was dropped
or flagged, with the reason).

Run:  python build_report.py [--raw data/raw] [--clients data/raw/clients.xlsx]
                             [--out reports/sales_report.xlsx]

Input contract
--------------
Sales exports (.csv or .xlsx), one row per invoice line, with these columns
(any spelling listed in COLUMN_MAP):
    invoice_id, client_id, date, quantity, unit_price
Optional: line (line number, product or SKU). When present it is part of the
duplicate check, so two different lines of the same invoice are both kept.

Client file (.csv or .xlsx), passed with --clients: client_id and client_name
are required, city is optional. Each client_id must appear once.

Numbers: "19.90", "19,90", "1,250.50", "1.250,50", "1 250,50" and "1250" are
accepted. When a value has both "." and ",", the last one is the decimal
separator. A single "," or "." is the decimal separator, except when exactly
three digits follow it and the number does not start with 0: "1.250" and "1,250"
are read as 1250, "0.125" and "19,90" as decimals. Anything else is reported in
the Issues sheet. If your files use "1.250" to mean 1.25, say so before running.

Dates: 2026-04-03, 03.04.2026 and 03/04/2026 (day first).
"""
from __future__ import annotations

import argparse
import csv
import re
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
    "line": "line", "line no": "line", "line_no": "line", "product": "line", "sku": "line",
    "client_name": "client_name", "client name": "client_name", "name": "client_name",
    "customer name": "client_name", "city": "city",
}
REQUIRED = ["invoice_id", "client_id", "date", "quantity", "unit_price"]
UNKNOWN = "(unknown client)"

_NUMBER = re.compile(r"^-?\d+([.,]\d+)?$")
_THOUSANDS_DOT = re.compile(r"^-?[1-9]\d{0,2}(\.\d{3})+(,\d+)?$")    # 1.250,50
_THOUSANDS_COMMA = re.compile(r"^-?[1-9]\d{0,2}(,\d{3})+(\.\d+)?$")  # 1,250.50


def _normalise_columns(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [COLUMN_MAP.get(str(c).strip().lower(), str(c).strip().lower()) for c in df.columns]
    return df


def read_table(path: Path) -> pd.DataFrame:
    """Read one CSV or Excel file as text, whatever its delimiter."""
    if path.suffix.lower() in {".xlsx", ".xls"}:
        df = pd.read_excel(path, dtype=str, keep_default_na=False, na_values=[""])
    else:
        with open(path, newline="", encoding="utf-8-sig") as f:
            sep = csv.Sniffer().sniff(f.read(2048), delimiters=",;\t").delimiter
        df = pd.read_csv(path, sep=sep, dtype=str, encoding="utf-8-sig", keep_default_na=False, na_values=[""])
    return _normalise_columns(df)


def read_export(path: Path) -> pd.DataFrame:
    df = read_table(path)
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"{path.name}: missing columns {missing}")
    keep = REQUIRED + (["line"] if "line" in df.columns else [])
    df = df[keep].copy()
    if "line" not in df.columns:
        df["line"] = pd.NA
    df["source_file"] = path.name
    # Row number as a person sees it in the file (header is row 1)
    df["source_row"] = range(2, len(df) + 2)
    return df


def parse_number(value) -> float | None:
    """One number in any of the accepted formats, or None."""
    if value is None or pd.isna(value):
        return None
    s = str(value).strip().replace(" ", "").replace(" ", "")
    if not s:
        return None
    if _THOUSANDS_DOT.match(s):
        s = s.replace(".", "").replace(",", ".")
    elif _THOUSANDS_COMMA.match(s):
        s = s.replace(",", "")
    elif _NUMBER.match(s):
        s = s.replace(",", ".")
    else:
        return None
    return float(s)


def to_number(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.map(parse_number), errors="coerce")


def parse_dates(s: pd.Series) -> pd.Series:
    """ISO dates and day-first dates (03.04.2026, 03/04/2026) in the same column."""
    s = s.astype("string").str.strip()
    out = pd.to_datetime(s, format="%Y-%m-%d", errors="coerce")
    for fmt in ("%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S"):
        out = out.fillna(pd.to_datetime(s, format=fmt, errors="coerce"))
    return out


def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Return clean rows, an issues table and counts."""
    stats = {"rows_read": len(df)}
    issues = []

    empty = df[REQUIRED].apply(lambda c: c.astype("string").str.strip().replace("", pd.NA)).isna().all(axis=1)
    stats["empty_rows_removed"] = int(empty.sum())
    df = df[~empty].copy()

    raw = df.copy()
    for col in ("invoice_id", "client_id", "line"):
        df[col] = df[col].astype("string").str.strip().str.upper()
    df["line"] = df["line"].str.replace(r"\.0$", "", regex=True)  # Excel turns 1 into 1.0
    df["date"] = parse_dates(df["date"])
    df["quantity"] = to_number(df["quantity"])
    df["unit_price"] = to_number(df["unit_price"])

    bad = df[REQUIRED].isna()
    for idx in df.index[bad.any(axis=1)]:
        cols = [c for c in REQUIRED if bad.at[idx, c]]
        issues.append({
            "source_file": df.at[idx, "source_file"], "source_row": df.at[idx, "source_row"],
            "invoice_id": raw.at[idx, "invoice_id"], "problem": "invalid or missing value",
            "detail": ", ".join(f"{c}={raw.at[idx, c]!r}" for c in cols),
        })
    stats["invalid_rows_removed"] = int(bad.any(axis=1).sum())
    df = df[~bad.any(axis=1)]

    # A duplicate is the same line exported twice: every business field equal.
    # Different lines of one invoice differ in line, quantity or price and are kept.
    key = REQUIRED + ["line"]
    dup = df.duplicated(subset=key, keep="first")
    for idx in df.index[dup]:
        issues.append({
            "source_file": df.at[idx, "source_file"], "source_row": df.at[idx, "source_row"],
            "invoice_id": df.at[idx, "invoice_id"], "problem": "duplicate line removed",
            "detail": "same invoice, client, date, line, quantity and price as an earlier row",
        })
    stats["duplicates_removed"] = int(dup.sum())
    df = df[~dup].copy()

    df["total"] = (df["quantity"] * df["unit_price"]).round(2)
    df["month"] = df["date"].dt.to_period("M").astype(str)
    stats["rows_clean"] = len(df)
    return df, pd.DataFrame(issues, columns=["source_file", "source_row", "invoice_id", "problem", "detail"]), stats


def load_clients(path: Path) -> pd.DataFrame:
    clients = read_table(path)
    missing = [c for c in ("client_id", "client_name") if c not in clients.columns]
    if missing:
        raise ValueError(f"{path.name}: missing columns {missing}")
    if "city" not in clients.columns:
        clients["city"] = ""
    clients = clients[["client_id", "client_name", "city"]].copy()
    clients["client_id"] = clients["client_id"].astype("string").str.strip().str.upper()
    clients = clients.dropna(subset=["client_id"]).drop_duplicates()
    repeated = clients["client_id"][clients["client_id"].duplicated()].unique().tolist()
    if repeated:
        # Joining on a repeated ID would count that client's sales more than once
        raise ValueError(f"{path.name}: client IDs listed more than once with different details: {repeated}")
    return clients


def load_clean(raw: Path, clients_path: Path | None = None) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Read, clean and join everything; return clean lines, issues and counts."""
    clients_path = clients_path or raw / "clients.xlsx"
    exports = sorted(p for p in raw.iterdir()
                     if p.suffix.lower() in {".csv", ".xlsx"} and p.resolve() != clients_path.resolve())
    if not exports:
        raise ValueError(f"No .csv or .xlsx exports found in {raw}")
    sales = pd.concat([read_export(p) for p in exports], ignore_index=True)
    sales, issues, stats = clean(sales)

    clients = load_clients(clients_path)
    sales = sales.merge(clients, on="client_id", how="left", validate="many_to_one")
    unknown = sales["client_name"].isna()
    stats["unknown_client_rows"] = int(unknown.sum())
    if unknown.any():
        for cid, grp in sales[unknown].groupby("client_id"):
            issues.loc[len(issues)] = [", ".join(sorted(grp["source_file"].unique())), pd.NA, pd.NA,
                                       "client not in client file",
                                       f"client_id={cid}: {len(grp)} lines, {grp['total'].sum():.2f} kept in the totals"]
    sales["client_name"] = sales["client_name"].fillna(UNKNOWN)
    sales["city"] = sales["city"].fillna("")
    stats["files"] = len(exports)
    return sales, issues, stats


def summarise(sales: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    monthly = (sales.groupby("month")
               .agg(invoices=("invoice_id", "nunique"), lines=("invoice_id", "size"),
                    units=("quantity", "sum"), revenue=("total", "sum"))
               .reset_index())
    by_client = (sales.groupby(["client_id", "client_name", "city"], dropna=False)
                 .agg(invoices=("invoice_id", "nunique"), revenue=("total", "sum"))
                 .sort_values("revenue", ascending=False).reset_index())
    return monthly, by_client


def write_report(sales: pd.DataFrame, issues: pd.DataFrame, out) -> None:
    """Write the four-sheet report to a path or a file-like object, after checking the totals."""
    monthly, by_client = summarise(sales)
    grand = round(sales["total"].sum(), 2)
    if not (round(monthly["revenue"].sum(), 2) == round(by_client["revenue"].sum(), 2) == grand):
        raise AssertionError("Totals do not reconcile between sheets")
    cols = ["invoice_id", "line", "date", "month", "client_id", "client_name", "city",
            "quantity", "unit_price", "total", "source_file", "source_row"]
    with pd.ExcelWriter(out, engine="openpyxl") as xl:
        monthly.to_excel(xl, sheet_name="Monthly summary", index=False)
        by_client.to_excel(xl, sheet_name="By client", index=False)
        sales[cols].sort_values(["date", "invoice_id", "line"]).to_excel(xl, sheet_name="Clean data", index=False)
        issues.astype({"source_row": "Int64"}).to_excel(xl, sheet_name="Issues", index=False)
        for ws in xl.book.worksheets:
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(60, max(12, max(len(str(c.value or "")) for c in col) + 2))


def build(raw: Path, out: Path, clients_path: Path | None = None) -> dict:
    sales, issues, stats = load_clean(raw, clients_path)
    stats["revenue_total"] = round(sales["total"].sum(), 2)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_report(sales, issues, out)
    stats["issues"] = len(issues)
    return stats


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", type=Path, default=HERE / "data" / "raw", help="folder with the sales exports")
    ap.add_argument("--clients", type=Path, default=None, help="client file (default: clients.xlsx in --raw)")
    ap.add_argument("--out", type=Path, default=HERE / "reports" / "sales_report.xlsx")
    args = ap.parse_args()
    stats = build(args.raw, args.out, args.clients)
    for k, v in stats.items():
        print(f"{k:>22}: {v}")
    print(f"Report written to {args.out}")


if __name__ == "__main__":
    main()
