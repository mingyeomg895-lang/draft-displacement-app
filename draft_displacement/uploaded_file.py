import csv
import io
import re
import struct
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
from typing import Sequence
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from draft_displacement.lookup import HydrostaticPoint


_THOUSANDS_NUMBER = re.compile(r"^[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?$")


@dataclass(frozen=True, slots=True)
class UploadedTable:
    filename: str
    headers: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    sheet_name: str | None = None

    def as_records(self) -> list[dict[str, str]]:
        headers = _unique_headers(self.headers)
        return [
            {
                headers[index]: row[index] if index < len(row) else ""
                for index in range(len(headers))
            }
            for row in self.rows
        ]

    def hydrostatic_points(self) -> tuple[HydrostaticPoint, ...] | None:
        draft_column = _find_column(self.headers, "draft")
        displacement_column = _find_column(self.headers, "displacement")
        if draft_column is None or displacement_column is None:
            return None

        points: list[HydrostaticPoint] = []
        for line_number, row in enumerate(self.rows, start=2):
            draft_text = row[draft_column].strip() if draft_column < len(row) else ""
            displacement_text = (
                row[displacement_column].strip()
                if displacement_column < len(row)
                else ""
            )
            if not draft_text and not displacement_text:
                continue
            try:
                points.append(
                    HydrostaticPoint(
                        _parse_decimal(draft_text),
                        _parse_decimal(displacement_text),
                    )
                )
            except (InvalidOperation, ValueError) as error:
                raise ValueError(
                    f"파일 {line_number}행의 DRAFT/DISP 값이 숫자가 아닙니다."
                ) from error

        if len(points) < 2:
            raise ValueError("조회에 사용할 DRAFT/DISP 행이 두 개 이상 필요합니다.")
        if any(left.draft >= right.draft for left, right in zip(points, points[1:])):
            raise ValueError("업로드된 DRAFT 값은 중복 없이 오름차순이어야 합니다.")
        if any(
            left.displacement >= right.displacement
            for left, right in zip(points, points[1:])
        ):
            raise ValueError("업로드된 DISP 값은 DRAFT 증가에 따라 오름차순이어야 합니다.")
        return tuple(points)


def list_excel_sheets(
    content: bytes,
    filename: str = "table.xlsx",
) -> tuple[str, ...]:
    if Path(filename).suffix.lower() == ".xls":
        workbook = _open_xls(content)
        try:
            return tuple(workbook.sheet_names())
        finally:
            workbook.release_resources()
    workbook = _open_xlsx(content)
    try:
        return tuple(workbook.sheetnames)
    finally:
        workbook.close()


def read_uploaded_table(
    filename: str,
    content: bytes,
    sheet_name: str | None = None,
) -> UploadedTable:
    extension = Path(filename).suffix.lower()
    if extension == ".csv":
        return _read_csv(filename, content)
    if extension in {".xlsx", ".xlsm"}:
        return _read_xlsx(filename, content, sheet_name)
    if extension == ".xls":
        return _read_xls(filename, content, sheet_name)
    raise ValueError("지원 형식은 PDF, XLS, XLSX/XLSM, CSV입니다.")


def _read_csv(filename: str, content: bytes) -> UploadedTable:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp949")
    rows = [tuple(row) for row in csv.reader(io.StringIO(text))]
    rows = [row for row in rows if any(cell.strip() for cell in row)]
    if not rows:
        raise ValueError("CSV 파일에 표시할 값이 없습니다.")
    headers = _unique_headers(rows[0])
    width = len(headers)
    data_rows = tuple(
        tuple((row[index] if index < len(row) else "") for index in range(width))
        for row in rows[1:]
    )
    return UploadedTable(filename, headers, data_rows)


def _read_xlsx(
    filename: str,
    content: bytes,
    sheet_name: str | None,
) -> UploadedTable:
    workbook = _open_xlsx(content)
    try:
        if not workbook.sheetnames:
            raise ValueError("Excel 파일에 시트가 없습니다.")
        if sheet_name is None:
            sheet_name = (
                "Hydrostatic Data"
                if "Hydrostatic Data" in workbook.sheetnames
                else workbook.active.title
            )
        if sheet_name not in workbook.sheetnames:
            raise ValueError(f"Excel 시트를 찾을 수 없습니다: {sheet_name}")

        sheet = workbook[sheet_name]
        raw_rows: list[tuple[str, ...]] = []
        for row in sheet.iter_rows():
            values = tuple(_cell_display_value(cell) for cell in row)
            while values and not values[-1]:
                values = values[:-1]
            if any(values):
                raw_rows.append(values)
    finally:
        workbook.close()

    if not raw_rows:
        raise ValueError("선택한 Excel 시트에 표시할 값이 없습니다.")
    headers = _unique_headers(raw_rows[0])
    width = len(headers)
    data_rows = tuple(
        tuple(row[index] if index < len(row) else "" for index in range(width))
        for row in raw_rows[1:]
    )
    return UploadedTable(filename, headers, data_rows, sheet_name)


def _read_xls(
    filename: str,
    content: bytes,
    sheet_name: str | None,
) -> UploadedTable:
    workbook = _open_xls(content)
    try:
        sheet_names = workbook.sheet_names()
        if not sheet_names:
            raise ValueError("Excel 파일에 시트가 없습니다.")
        if sheet_name is None:
            sheet_name = (
                "Hydrostatic Data" if "Hydrostatic Data" in sheet_names else sheet_names[0]
            )
        if sheet_name not in sheet_names:
            raise ValueError(f"Excel 시트를 찾을 수 없습니다: {sheet_name}")

        sheet = workbook.sheet_by_name(sheet_name)
        raw_rows: list[tuple[str, ...]] = []
        for row_index in range(sheet.nrows):
            values = tuple(
                _xls_cell_display_value(cell, workbook) for cell in sheet.row(row_index)
            )
            while values and not values[-1]:
                values = values[:-1]
            if any(values):
                raw_rows.append(values)
    finally:
        workbook.release_resources()

    if not raw_rows:
        raise ValueError("선택한 Excel 시트에 표시할 값이 없습니다.")
    headers = _unique_headers(raw_rows[0])
    width = len(headers)
    data_rows = tuple(
        tuple(row[index] if index < len(row) else "" for index in range(width))
        for row in raw_rows[1:]
    )
    return UploadedTable(filename, headers, data_rows, sheet_name)


def _xls_cell_display_value(cell, workbook) -> str:
    import xlrd

    if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
        return ""
    if cell.ctype == xlrd.XL_CELL_NUMBER:
        try:
            format_key = workbook.xf_list[cell.xf_index].format_key
            number_format = workbook.format_map[format_key].format_str
        except (IndexError, KeyError):
            number_format = "General"
        return _format_number(cell.value, number_format)
    if cell.ctype == xlrd.XL_CELL_DATE:
        return xlrd.xldate_as_datetime(cell.value, workbook.datemode).isoformat(sep=" ")
    if cell.ctype == xlrd.XL_CELL_BOOLEAN:
        return "TRUE" if cell.value else "FALSE"
    return str(cell.value)


def _open_xls(content: bytes):
    import xlrd

    try:
        return xlrd.open_workbook(file_contents=content, formatting_info=True, on_demand=True)
    except (xlrd.XLRDError, ValueError, struct.error, IndexError) as error:
        raise ValueError("유효한 XLS 파일이 아닙니다.") from error


def _open_xlsx(content: bytes):
    try:
        return load_workbook(BytesIO(content), read_only=True, data_only=False)
    except (BadZipFile, InvalidFileException, EOFError) as error:
        raise ValueError("유효한 XLSX 파일이 아닙니다.") from error


def _cell_display_value(cell) -> str:
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return _format_number(value, cell.number_format)
    return str(value)


def _format_number(value: int | float | Decimal, number_format: str) -> str:
    section = number_format.split(";", maxsplit=1)[0]
    section = re.sub(r'"[^"]*"|\\.|\[[^]]*\]', "", section)
    if section.lower() == "general" or not section:
        return str(value)
    decimal_match = re.search(r"\.([0#?]+)", section)
    decimals = len(decimal_match.group(1)) if decimal_match else 0
    integer_format = section.split(".", maxsplit=1)[0]
    use_grouping = "," in integer_format
    pattern = f",.{decimals}f" if use_grouping else f".{decimals}f"
    return format(value, pattern)


def _find_column(headers: Sequence[str], kind: str) -> int | None:
    for index, header in enumerate(headers):
        normalized = re.sub(r"[^a-z가-힣]", "", header.lower())
        if kind == "draft" and (
            normalized.startswith("draft")
            or normalized.startswith("draught")
            or normalized.startswith("흘수")
        ):
            return index
        if kind == "displacement" and (
            normalized.startswith("disp")
            or normalized.startswith("displacement")
            or normalized.startswith("배수량")
        ):
            return index
    return None


def _parse_decimal(value: str) -> Decimal:
    text = value.strip()
    try:
        number = Decimal(text)
    except InvalidOperation:
        if _THOUSANDS_NUMBER.fullmatch(text):
            number = Decimal(text.replace(",", ""))
        else:
            raise
    if not number.is_finite():
        raise ValueError("수치는 유한해야 합니다.")
    return number


def _unique_headers(headers: Sequence[str]) -> tuple[str, ...]:
    used: dict[str, int] = {}
    result: list[str] = []
    for index, raw_header in enumerate(headers):
        base = raw_header if raw_header else f"열 {index + 1}"
        used[base] = used.get(base, 0) + 1
        result.append(base if used[base] == 1 else f"{base} ({used[base]})")
    return tuple(result)
