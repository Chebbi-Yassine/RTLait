import io

import pandas as pd
import pytest

from rtlait.data.generator import generate
from rtlait.data.loader import DataValidationError, load_dataset, read_tables, validate_tables


def test_three_formats_give_same_tables(tmp_path):
    from rtlait.data.loader import save_dataset
    ds = generate("petit")
    save_dataset(ds, tmp_path)
    a = load_dataset(tmp_path)
    b = load_dataset(tmp_path / "dataset.xlsx")
    c = load_dataset(tmp_path / "dataset.json")
    for name in ("suppliers", "demand", "products"):
        pd.testing.assert_frame_equal(a[name].reset_index(drop=True), b[name].reset_index(drop=True), check_dtype=False)
        pd.testing.assert_frame_equal(a[name].reset_index(drop=True), c[name].reset_index(drop=True), check_dtype=False)


def test_validation_reports_bad_values():
    ds = generate("petit")
    t = {k: v.copy() for k, v in ds.tables.items()}
    t["suppliers"].loc[0, "reliability"] = 1.5
    t["demand"].loc[0, "product_id"] = "INCONNU"
    t["clients"].loc[0, "tw_close_min"] = 0
    _, report = validate_tables(t)
    rules = {i.rule for i in report.errors}
    assert "borne" in rules
    t["suppliers"].loc[0, "reliability"] = 0.9
    _, report = validate_tables(t)
    rules = {i.rule for i in report.errors}
    assert {"reference", "coherence"} <= rules


def test_missing_table_raises():
    ds = generate("petit")
    t = {k: v for k, v in ds.tables.items() if k != "products"}
    buf = io.BytesIO()
    with pd.ExcelWriter(buf) as xw:
        for k, v in t.items():
            v.to_excel(xw, sheet_name=k, index=False)
    with pytest.raises(DataValidationError):
        load_dataset(io.BytesIO(buf.getvalue()), filename="x.xlsx")
    assert "suppliers" in read_tables(io.BytesIO(buf.getvalue()), filename="x.xlsx")
