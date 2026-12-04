# Sales Report Automation

Turns messy monthly sales exports into one clean Excel report with a single command. A typical small-business chore: every month the exports arrive in a slightly different shape, and someone fixes them by hand in Excel.

![From messy exports to a clean report](docs_cover.jpg)

## What it handles

The sample exports in `data/raw/` are deliberately inconsistent, like real ones (the data is synthetic):

| Problem | Example | Fix |
| --- | --- | --- |
| Different column names | `Invoice No`, ` Client ID `, `Qty` | Mapped to one schema |
| Different separators | `,` in March, `;` in April | Detected automatically |
| Number formats | `19,90`, `1.250,00`, `1,250.50` | Converted to numbers (rules below) |
| Mixed date formats | `2026-04-03`, `03.04.2026`, `03/04/2026` | Parsed into real dates |
| Inconsistent IDs | `c001` vs `C001` | Trimmed and upper-cased |
| Invoices with several lines | `INV-1002` line 1 and line 2 | Both lines kept |
| The same line exported twice | identical invoice, line, date, quantity and price | Removed and listed in Issues |
| Empty or unreadable rows | blank lines, `n/a` as a quantity | Dropped and listed in Issues, never silently |
| Client missing from the client file | `C006` | Kept in every total as "(unknown client)" and listed in Issues |
| Client listed twice in the client file | `C001` with two different names | The run stops with a clear error, because joining would double that client's sales |

## Output

`reports/sales_report.xlsx` with four sheets:

- **Monthly summary:** invoices, lines, units and revenue per month
- **By client:** invoices and revenue per client, with name and city from the client file
- **Clean data:** every cleaned line, with the file and row it came from
- **Issues:** every row that was removed or flagged, with the reason

Before writing, the script checks that the monthly sheet, the client sheet and the clean data add up to the same revenue, and stops if they don't.

```
             rows_read: 221
    empty_rows_removed: 3
  invalid_rows_removed: 1
    duplicates_removed: 5
            rows_clean: 212
   unknown_client_rows: 3
         revenue_total: 51043.8
                issues: 7
                 files: 3
```

## Interactive dashboard

`dashboard.py` puts the same pipeline behind a Streamlit app: upload your exports and client file (or use the sample data), filter by month, client and city, see revenue, invoices, average invoice and units, charts by month and by client, the clean data, the issues list, and download the filtered Excel report or a CSV.

![Sales dashboard](docs/dashboard.png)

```bash
pip install streamlit plotly
streamlit run dashboard.py
```

## Input rules

- **Sales exports** (`.csv` or `.xlsx`), one row per invoice line, with `invoice_id`, `client_id`, `date`, `quantity`, `unit_price` under any spelling listed in `COLUMN_MAP`. An optional `line` (or `product`, `sku`) column makes the duplicate check exact. Without it, two lines of one invoice with the same date, quantity and price look like a duplicate.
- **Client file** (`.csv` or `.xlsx`) with `client_id` and `client_name`, `city` optional. Pass it with `--clients`; by default `clients.xlsx` in the exports folder is used.
- **Numbers:** when a value has both `.` and `,`, the last one is the decimal separator. A single separator is the decimal separator, except when exactly three digits follow it and the number doesn't start with 0: `1.250` and `1,250` are read as 1250, `0.125` and `19,90` as decimals. If a client's files use `1.250` to mean 1.25, the rule has to be changed before running.

## Run it

```bash
pip install pandas openpyxl pytest streamlit plotly
python make_sample_data.py     # creates the messy sample exports (synthetic data)
python build_report.py         # builds reports/sales_report.xlsx
python -m pytest -q            # 22 tests, including a full run that checks the totals reconcile and a dashboard test
```

Point it at your own files with `python build_report.py --raw path/to/exports --clients path/to/customers.csv --out report.xlsx`.

## Tech

Python, pandas, openpyxl, Streamlit, Plotly, pytest
