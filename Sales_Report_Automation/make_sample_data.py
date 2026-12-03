"""Create deliberately messy sample exports in data/raw/ so the pipeline can be tried end to end.

The data is synthetic: random orders for invented clients.
"""
from pathlib import Path
import random

import pandas as pd

RAW = Path(__file__).parent / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)
random.seed(7)

CLIENTS = [
    ("C001", "Northwind Cafe", "Bucharest"),
    ("C002", "Blue Harbor Books", "Cluj-Napoca"),
    ("C003", "Green Leaf Market", "Iasi"),
    ("C004", "Atlas Office Supply", "Timisoara"),
    ("C005", "Sunrise Bakery", "Brasov"),
]


def orders(month: int, n: int, start_id: int):
    rows = []
    for i in range(n):
        client = random.choice(CLIENTS)[0]
        qty = random.randint(1, 12)
        price = random.choice([12.5, 19.9, 24.0, 39.5, 49.0])
        rows.append({"invoice_id": f"INV-{start_id + i}", "client_id": client,
                     "date": f"2026-{month:02d}-{random.randint(1, 28):02d}",
                     "quantity": qty, "unit_price": price})
    return pd.DataFrame(rows)


# March export: clean-ish CSV, but with exact duplicate rows
march = orders(3, 60, 1000)
march = pd.concat([march, march.sample(5, random_state=1)])
march.to_csv(RAW / "sales_export_march.csv", index=False)

# April export: different column names, day-first dates, comma decimals, stray spaces
april = orders(4, 70, 2000)
april["date"] = pd.to_datetime(april["date"]).dt.strftime("%d.%m.%Y")
april = april.rename(columns={"invoice_id": "Invoice No", "client_id": " Client ID ", "date": "Date",
                              "quantity": "Qty", "unit_price": "Unit Price"})
april["Unit Price"] = april["Unit Price"].map(lambda v: f"{v:.2f}".replace(".", ","))
april.to_csv(RAW / "sales_export_april.csv", index=False, sep=";")

# May export: Excel workbook, lowercase client ids and a few empty rows
may = orders(5, 55, 3000)
may["client_id"] = may["client_id"].str.lower()
may = pd.concat([may, pd.DataFrame([{}] * 3)], ignore_index=True)
may.to_excel(RAW / "sales_export_may.xlsx", index=False)

# Client master data in an old Excel format
pd.DataFrame(CLIENTS, columns=["Client ID", "Client Name", "City"]).to_excel(RAW / "clients.xlsx", index=False)
print(f"Sample files written to {RAW}")
