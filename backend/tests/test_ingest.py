import io
from pathlib import Path

import pandas as pd
import pytest

from app.errors import AppError
from app.ingest import read_table

MB = 1024 * 1024
SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def read(name: str, data: bytes, max_rows: int = 50_000, max_bytes: int = 10 * MB):
    return read_table(name, data, max_bytes=max_bytes, max_rows=max_rows)


def code_of(name: str, data: bytes, **kw) -> AppError:
    with pytest.raises(AppError) as info:
        read(name, data, **kw)
    return info.value


def xlsx_bytes(sheets: dict[str, pd.DataFrame]) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for name, df in sheets.items():
            df.to_excel(writer, sheet_name=name, index=False)
    return buf.getvalue()


# --- happy paths ---------------------------------------------------------------------------

def test_reads_csv_as_text():
    t = read("a.csv", b"region,sales\nNorth,1200\nSouth,900\n")
    assert t.file_type == "csv"
    assert list(t.df.columns) == ["region", "sales"]
    assert t.df["sales"].tolist() == ["1200", "900"]  # detection decides types later


@pytest.mark.parametrize("sep", [";", "\t", "|"])
def test_sniffs_delimiter(sep):
    data = f"region{sep}sales\nNorth{sep}1200\nSouth{sep}900\n".encode()
    assert read("a.csv", data).df.shape == (2, 2)


def test_semicolon_csv_with_decimal_commas_keeps_values():
    t = read("eu.csv", "region;sales\nNorth;1.200,50\nSouth;900,25\n".encode())
    assert t.df["sales"].tolist() == ["1.200,50", "900,25"]


def test_reads_cp1252_text():
    t = read("a.csv", "city,sales\nMünchen,5\nZürich,7\n".encode("cp1252"))
    assert t.df["city"].tolist() == ["München", "Zürich"]
    assert any("cp1252" in n for n in t.notes)


def test_utf8_bom_is_stripped_from_first_header():
    t = read("a.csv", "﻿region,sales\nNorth,1\n".encode("utf-8"))
    assert t.df.columns[0] == "region"


def test_tidies_headers_blank_rows_and_columns():
    data = b"region,,sales,sales\nNorth,,1,2\n,,,\n  South  ,,3,4\n"
    t = read("a.csv", data)
    assert list(t.df.columns) == ["region", "sales", "sales (2)"]
    assert t.df["region"].tolist() == ["North", "South"]
    assert any("Renamed" in n for n in t.notes)


def test_reads_xlsx_keeping_excel_types():
    df = pd.DataFrame({"Month": pd.to_datetime(["2025-01-01", "2025-02-01"]), "Sales": [10.5, 12.0]})
    t = read("a.xlsx", xlsx_bytes({"Data": df}))
    assert t.file_type == "xlsx" and t.sheet == "Data"
    assert pd.api.types.is_datetime64_any_dtype(t.df["Month"])
    assert pd.api.types.is_float_dtype(t.df["Sales"])


def test_xlsx_uses_first_sheet_with_data():
    data = xlsx_bytes({"Cover": pd.DataFrame(), "Q1": pd.DataFrame({"a": [1]}), "Q2": pd.DataFrame({"b": [2]})})
    t = read("a.xlsx", data)
    assert t.sheet == "Q1"
    assert any("first sheet with data" in n for n in t.notes)


def test_samples_read_cleanly():
    for name in ("retail_sales.xlsx", "website_traffic.csv", "support_tickets.csv"):
        t = read(name, (SAMPLES / name).read_bytes())
        assert len(t.df) > 0


# --- rejections ----------------------------------------------------------------------------

@pytest.mark.parametrize("name,ext", [("report.pdf", ".pdf"), ("data.json", ".json"), ("notes.txt", ".txt")])
def test_wrong_type(name, ext):
    err = code_of(name, b"anything")
    assert err.code == "unsupported_type" and ext in err.message and err.status == 415


def test_old_xls_gets_specific_advice():
    err = code_of("old.xls", b"\xd0\xcf\x11\xe0")
    assert err.code == "unsupported_type" and "save it as .xlsx" in err.message


def test_no_extension():
    assert code_of("data", b"a,b\n1,2").code == "unsupported_type"


def test_xlsx_renamed_to_csv_is_caught():
    data = xlsx_bytes({"S": pd.DataFrame({"a": [1]})})
    err = code_of("fake.csv", data)
    assert err.code == "unsupported_type" and "contents are not" in err.message


def test_csv_renamed_to_xlsx_is_caught():
    assert code_of("fake.xlsx", b"a,b\n1,2\n").code == "unsupported_type"


def test_corrupt_xlsx():
    assert code_of("broken.xlsx", b"PK\x03\x04" + b"garbage" * 50).code == "unreadable_file"


@pytest.mark.parametrize("data", [b"", b"   \n\n  ", b"\n"])
def test_empty_file(data):
    assert code_of("a.csv", data).code == "empty_file"


def test_headers_only():
    err = code_of("a.csv", b"region,sales\n")
    assert err.code == "no_rows" and err.message == "The file has column headers but no rows."


def test_headers_only_xlsx():
    assert code_of("a.xlsx", xlsx_bytes({"S": pd.DataFrame(columns=["a", "b"])})).code == "no_rows"


def test_too_large():
    err = code_of("a.csv", b"a\n" + b"1\n" * 100, max_bytes=50)
    assert err.code == "too_large" and err.status == 413


def test_too_many_rows_names_the_count():
    data = b"n\n" + b"".join(f"{i}\n".encode() for i in range(1200))
    err = code_of("a.csv", data, max_rows=1000)
    assert err.code == "too_many_rows"
    assert "1,200 rows" in err.message and "1,000" in err.message


def test_ragged_csv_is_unreadable():
    data = b"a,b\n1,2\n3,4,5,6,7\n"
    assert code_of("a.csv", data).code == "unreadable_file"
