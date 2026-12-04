from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).parent / "dashboard.py")


def test_dashboard_loads_sample_data_and_filters():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Revenue"] == "51,043.80"
    assert metrics["Invoices"] == "184"

    at.multiselect[0].select("Northwind Cafe").run()
    assert not at.exception
    assert {m.label: m.value for m in at.metric}["Revenue"] == "9,547.50"
