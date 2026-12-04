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
    """n invoices; about one in four has a second line with a different product."""
    rows = []
    for i in range(n):
        client = random.choice(CLIENTS)[0]
        day = f"2026-{month:02d}-{random.randint(1, 28):02d}"
        for line in range(1, 3 if random.random() < 0.25 else 2):
            rows.append({"invoice_id": f"INV-{start_id + i}", "line": line, "client_id": client, "date": day,
                         "quantity": random.randint(1, 12),
                         "unit_price": random.choice([12.5, 19.9, 24.0, 39.5, 49.0])})
    return pd.DataFrame(rows)


# March export: clean-ish CSV with a line column, but with exact duplicate rows
march = orders(3, 60, 1000)
march = pd.concat([march, march.sample(5, random_state=1)])
march.to_csv(RAW / "sales_export_march.csv", index=False)

# April export: no line column, different column names, day-first dates,
# comma decimals with dot thousands (1.250,00), stray spaces and one unreadable quantity
april = orders(4, 70, 2000).drop_duplicates("invoice_id").drop(columns="line")
april.loc[april.index[5], "unit_price"] = 1250.0
april.loc[april.index[40], "unit_price"] = 1480.5
april["date"] = pd.to_datetime(april["date"]).dt.strftime("%d.%m.%Y")
april = april.rename(columns={"invoice_id": "Invoice No", "client_id": " Client ID ", "date": "Date",
                              "quantity": "Qty", "unit_price": "Unit Price"})
april["Unit Price"] = april["Unit Price"].map(lambda v: f"{v:,.2f}".replace(",", " ").replace(".", ",").replace(" ", "."))
april["Qty"] = april["Qty"].astype(str)
april.loc[april.index[12], "Qty"] = "n/a"
april.to_csv(RAW / "sales_export_april.csv", index=False, sep=";")

# May export: Excel workbook, lowercase client ids, a client missing from the
# client file and a few empty rows in the middle
may = orders(5, 55, 3000)
may["client_id"] = may["client_id"].str.lower()
may.loc[may["invoice_id"].isin(["INV-3010", "INV-3011"]), "client_id"] = "c006"
may = pd.concat([may.iloc[:20], pd.DataFrame([{c: None for c in may.columns}] * 3), may.iloc[20:]], ignore_index=True)
may.to_excel(RAW / "sales_export_may.xlsx", index=False)

# Client master data in an old Excel format
pd.DataFrame(CLIENTS, columns=["Client ID", "Client Name", "City"]).to_excel(RAW / "clients.xlsx", index=False)
print(f"Sample files written to {RAW}")
