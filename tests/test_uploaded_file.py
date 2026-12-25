from io import BytesIO
from pathlib import Path

from openpyxl import Workbook
import pytest

from draft_displacement.uploaded_file import (
    list_excel_sheets,
    read_uploaded_table,
)


def test_csv_upload_preserves_numeric_text_and_parses_hydrostatic_points():
    raw = b"DRAFT (m),DISP (t)\n3.000,4306.4\n3.100,4474.0\n"

    uploaded = read_uploaded_table("sample.csv", raw)
    points = uploaded.hydrostatic_points()

    assert uploaded.headers == ("DRAFT (m)", "DISP (t)")
    assert uploaded.rows == (("3.000", "4306.4"), ("3.100", "4474.0"))
    assert str(points[0].draft) == "3.000"
    assert str(points[1].displacement) == "4474.0"


def test_excel_upload_uses_hydrostatic_sheet_and_visible_number_precision():
    workbook = Workbook()
    workbook.active.title = "Cover"
    sheet = workbook.create_sheet("Hydrostatic Data")
    sheet.append(["DRAFT (m)", "DISP (t)"])
    sheet.append([3.0, 4306.4])
    sheet.append([3.1, 4474.0])
    sheet["A2"].number_format = "0.000"
    sheet["B2"].number_format = "#,##0.0"
    buffer = BytesIO()
    workbook.save(buffer)

    sheets = list_excel_sheets(buffer.getvalue())
    uploaded = read_uploaded_table("table.xlsx", buffer.getvalue())

    assert sheets == ("Cover", "Hydrostatic Data")
    assert uploaded.sheet_name == "Hydrostatic Data"
    assert uploaded.rows[0] == ("3.000", "4,306.4")
    assert str(uploaded.hydrostatic_points()[0].draft) == "3.000"


def test_korean_xls_upload_preserves_display_precision_and_detects_columns():
    path = Path(__file__).parent / "fixtures" / "korean_hydrostatic.xls"
    content = path.read_bytes()

    assert list_excel_sheets(content, path.name) == ("정수력표",)
    uploaded = read_uploaded_table(path.name, content)

    assert uploaded.headers == ("흘수 (m)", "배수량 (t)")
    assert uploaded.rows == (("3.000", "4,306.4"), ("3.100", "4,474.0"))
    assert str(uploaded.hydrostatic_points()[0].draft) == "3.000"


def test_korean_xlsx_headers_are_detected_for_lookup():
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["흘수 (m)", "배수량 (t)"])
    sheet.append([3.0, 4306.4])
    sheet.append([3.1, 4474.0])
    sheet["A2"].number_format = "0.000"
    sheet["A3"].number_format = "0.000"
    sheet["B2"].number_format = "#,##0.0"
    sheet["B3"].number_format = "#,##0.0"
    buffer = BytesIO()
    workbook.save(buffer)

    uploaded = read_uploaded_table("korean-table.xlsx", buffer.getvalue())

    assert uploaded.rows == (("3.000", "4,306.4"), ("3.100", "4,474.0"))
    assert len(uploaded.hydrostatic_points()) == 2
    macro_workbook = read_uploaded_table("korean-table.xlsm", buffer.getvalue())
    assert len(macro_workbook.hydrostatic_points()) == 2


def test_invalid_xls_is_reported_as_a_readable_upload_error():
    with pytest.raises(ValueError, match="유효한 XLS"):
        read_uploaded_table("broken.xls", b"not an Excel workbook")


def test_invalid_xlsx_is_reported_as_a_readable_upload_error():
    with pytest.raises(ValueError, match="유효한 XLSX"):
        read_uploaded_table("broken.xlsx", b"not an Excel workbook")
