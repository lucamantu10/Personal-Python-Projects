"""Interactive sales dashboard on top of the report pipeline.

Run:  streamlit run dashboard.py

Upload your own CSV/Excel exports and a client file, or use the bundled sample
data. The same cleaning rules as build_report.py apply, and every dropped or
flagged row is shown in the Issues tab.
"""
from __future__ import annotations

import io
import tempfile
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from build_report import load_clean, write_report

HERE = Path(__file__).parent
SAMPLE = HERE / "data" / "raw"
ACCENT = "#2563eb"

st.set_page_config(page_title="Sales dashboard", page_icon="📊", layout="wide")
st.markdown("""
<style>
  .block-container {padding-top: 2rem; max-width: 1300px;}
  [data-testid="stMetricValue"] {font-size: 1.7rem;}
  [data-testid="stMetric"] {background: #f6f8fb; border: 1px solid #e5e9f0; border-radius: 10px; padding: 14px 16px;}
</style>
""", unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def load_from_folder(folder: str, clients: str) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    return load_clean(Path(folder), Path(clients))


def load_uploads(exports, clients_file) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        raw = tmp / "raw"
        raw.mkdir()
        for f in exports:
            (raw / Path(f.name).name).write_bytes(f.getvalue())
        clients_path = tmp / Path(clients_file.name).name
        clients_path.write_bytes(clients_file.getvalue())
        return load_clean(raw, clients_path)


# ---------- Sidebar: data import ----------
st.sidebar.header("Data")
source = st.sidebar.radio("Source", ["Sample data", "Upload my files"], label_visibility="collapsed")
try:
    if source == "Upload my files":
        exports = st.sidebar.file_uploader("Sales exports (CSV or Excel)", type=["csv", "xlsx"], accept_multiple_files=True)
        clients_file = st.sidebar.file_uploader("Client file (CSV or Excel)", type=["csv", "xlsx"])
        if not exports or not clients_file:
            st.info("Upload at least one sales export and a client file to start, or switch to the sample data.")
            st.stop()
        sales, issues, stats = load_uploads(exports, clients_file)
    else:
        sales, issues, stats = load_from_folder(str(SAMPLE), str(SAMPLE / "clients.xlsx"))
except ValueError as err:
    st.error(f"These files can't be processed: {err}")
    st.stop()

# ---------- Sidebar: filters ----------
st.sidebar.header("Filters")
months = sorted(sales["month"].unique())
start, end = st.sidebar.select_slider("Months", options=months, value=(months[0], months[-1]))
clients = sorted(sales["client_name"].unique())
picked_clients = st.sidebar.multiselect("Clients", clients, placeholder="All clients")
cities = sorted(c for c in sales["city"].unique() if c)
picked_cities = st.sidebar.multiselect("Cities", cities, placeholder="All cities")

view = sales[(sales["month"] >= start) & (sales["month"] <= end)]
if picked_clients:
    view = view[view["client_name"].isin(picked_clients)]
if picked_cities:
    view = view[view["city"].isin(picked_cities)]

# ---------- Header and metrics ----------
st.title("Sales dashboard")
st.caption(f"{stats['files']} files · {stats['rows_read']} rows read · {len(issues)} issues found · "
           f"showing {start} to {end}")

if view.empty:
    st.warning("No sales match these filters.")
    st.stop()

revenue = view["total"].sum()
invoices = view["invoice_id"].nunique()
c1, c2, c3, c4 = st.columns(4)
c1.metric("Revenue", f"{revenue:,.2f}")
c2.metric("Invoices", f"{invoices:,}")
c3.metric("Average invoice", f"{revenue / invoices:,.2f}")
c4.metric("Units sold", f"{int(view['quantity'].sum()):,}")

# ---------- Charts ----------
left, right = st.columns([3, 2])
monthly = view.groupby("month", as_index=False)["total"].sum()
monthly["label"] = pd.to_datetime(monthly["month"]).dt.strftime("%b %Y")
fig = px.bar(monthly, x="label", y="total", labels={"label": "", "total": "Revenue"},
             text_auto=",.0f", color_discrete_sequence=[ACCENT])
fig.update_layout(title="Revenue by month", height=360, margin=dict(t=50, l=10, r=10, b=10),
                  plot_bgcolor="white", yaxis=dict(gridcolor="#eef1f5"), xaxis=dict(type="category"))
fig.update_traces(marker_line_width=0, width=0.5)
left.plotly_chart(fig, width="stretch")

by_client = (view.groupby("client_name", as_index=False)["total"].sum()
             .sort_values("total", ascending=True))
fig2 = px.bar(by_client, x="total", y="client_name", orientation="h", text_auto=",.0f",
              labels={"client_name": "", "total": "Revenue"}, color_discrete_sequence=[ACCENT])
fig2.update_layout(title="Revenue by client", height=360, margin=dict(t=50, l=10, r=10, b=10),
                   plot_bgcolor="white", xaxis=dict(gridcolor="#eef1f5"))
fig2.update_traces(marker_line_width=0)
right.plotly_chart(fig2, width="stretch")

# ---------- Tables ----------
tab_data, tab_clients, tab_issues = st.tabs(["Clean data", "By client", f"Issues ({len(issues)})"])
cols = ["invoice_id", "line", "date", "client_name", "city", "quantity", "unit_price", "total", "source_file"]
tab_data.dataframe(view[cols].sort_values(["date", "invoice_id"]), width="stretch", hide_index=True,
                   column_config={"date": st.column_config.DateColumn(format="YYYY-MM-DD"),
                                  "total": st.column_config.NumberColumn(format="%.2f"),
                                  "unit_price": st.column_config.NumberColumn(format="%.2f")})
tab_clients.dataframe(view.groupby(["client_name", "city"], as_index=False)
                      .agg(invoices=("invoice_id", "nunique"), revenue=("total", "sum"))
                      .sort_values("revenue", ascending=False),
                      width="stretch", hide_index=True,
                      column_config={"revenue": st.column_config.NumberColumn(format="%.2f")})
if issues.empty:
    tab_issues.success("No rows were dropped or flagged.")
else:
    tab_issues.dataframe(issues.astype("string").fillna(""), width="stretch", hide_index=True)

# ---------- Export ----------
st.subheader("Export")
e1, e2 = st.columns(2)
excel = io.BytesIO()
write_report(view, issues, excel)
e1.download_button("Download Excel report (filtered)", excel.getvalue(), "sales_report.xlsx",
                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
e2.download_button("Download clean data as CSV (filtered)", view[cols].to_csv(index=False).encode("utf-8"),
                   "clean_data.csv", "text/csv", width="stretch")
