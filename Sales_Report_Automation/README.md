# Sales Report Automation

Turns messy monthly sales exports into one clean Excel report with a single command. A typical small-business chore: every month the exports arrive in a slightly different shape, and someone fixes them by hand in Excel.

![From messy exports to a clean report](docs_cover.jpg)

## What it handles

The sample exports in `data/raw/` are deliberately inconsistent, like real ones:

| Problem | Example | Fix |
| --- | --- | --- |
| Different column names | `Invoice No`, ` Client ID `, `Qty` | Mapped to one schema |
| Different separators | `,` in March, `;` in April | Detected automatically |
| Comma decimals | `19,90` | Converted to numbers |
| Mixed date formats | `2026-04-03` and `03.04.2026` | Parsed into real dates |
| Inconsistent IDs | `c001` vs `C001` | Trimmed and upper-cased |
| Duplicate rows | Same invoice exported twice | Removed by invoice ID |
| Empty or invalid rows | Blank lines, unparseable values | Dropped and counted |

## Output

`reports/sales_report.xlsx` with three sheets:

- **Monthly summary:** orders, units and revenue per month
- **By client:** orders and revenue per client, with name and city joined from `clients.xlsx`
- **Clean data:** every cleaned order, with the file it came from

The script also prints what it did:

```
             rows_read: 190
    empty_rows_removed: 0
  invalid_rows_removed: 0
    duplicates_removed: 5
            rows_clean: 185
       unknown_clients: 0
                 files: 3
```

## Run it

```bash
pip install pandas openpyxl pytest
python make_sample_data.py     # creates the messy sample exports (synthetic data)
python build_report.py         # builds reports/sales_report.xlsx
python -m pytest -q            # 3 tests for dates, decimals and cleaning rules
```

Point it at your own folder with `python build_report.py --raw path/to/exports --out report.xlsx`. New column spellings go in `COLUMN_MAP` at the top of `build_report.py`.

## Tech

Python, pandas, openpyxl, pytest
