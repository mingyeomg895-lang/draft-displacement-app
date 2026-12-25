from decimal import Decimal
from pathlib import Path
from typing import Iterable

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo

from draft_displacement.lookup import HydrostaticPoint


NAVY = "17365D"
BLUE = "D9EAF7"
INPUT_YELLOW = "FFF2CC"
RESULT_GREEN = "E2F0D9"
THIN_GREY = Side(style="thin", color="B7C9D6")


def build_lookup_workbook(
    table: Iterable[HydrostaticPoint],
    destination: str | Path,
    default_draft: Decimal = Decimal("6.500"),
) -> Path:
    points = tuple(table)
    if len(points) < 2:
        raise ValueError("Excel 양식 작성에는 최소 두 개의 정수력표 행이 필요합니다.")
    if not points[0].draft <= default_draft <= points[-1].draft:
        raise ValueError("기본 흘수는 정수력표 범위 안이어야 합니다.")

    workbook = Workbook()
    lookup = workbook.active
    lookup.title = "Lookup"
    data = workbook.create_sheet("Hydrostatic Data")
    notes = workbook.create_sheet("Source Notes")
    workbook.properties.title = "Draft–Displacement Lookup"
    workbook.properties.subject = "Zero-trim hydrostatic table lookup with interpolation"
    workbook.calculation.fullCalcOnLoad = True
    workbook.calculation.forceFullCalc = True
    workbook.calculation.calcMode = "auto"

    _populate_lookup_sheet(lookup, points, default_draft)
    _populate_data_sheet(data, points)
    _populate_notes_sheet(notes)

    output = Path(destination)
    output.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(output)
    return output


def _populate_lookup_sheet(
    sheet,
    points: tuple[HydrostaticPoint, ...],
    default_draft: Decimal,
) -> None:
    last_data_row = len(points) + 1
    draft_range = f"'Hydrostatic Data'!$A$2:$A${last_data_row}"
    displacement_range = f"'Hydrostatic Data'!$B$2:$B${last_data_row}"

    sheet.merge_cells("A1:D1")
    sheet["A1"] = "흘수별 배수량 조회"
    sheet["A1"].font = Font(name="맑은 고딕", size=18, bold=True, color="FFFFFF")
    sheet["A1"].fill = PatternFill("solid", fgColor=NAVY)
    sheet["A1"].alignment = Alignment(horizontal="center", vertical="center")
    sheet.row_dimensions[1].height = 34
    sheet["A2"] = "정수력표 기준 · Trim = 0"
    sheet["A2"].font = Font(italic=True, color="526477")

    sheet["A3"] = "흘수 (DRAFT)"
    sheet["B3"] = float(default_draft)
    sheet["C3"] = "m"
    sheet["A5"] = "배수량 (DISP)"
    sheet["B5"] = (
        f'=IF(B3="","",IF(OR(B3<MIN({draft_range}),B3>MAX({draft_range})),'
        f'"범위 오류",IF(B3=MAX({draft_range}),MAX({displacement_range}),'
        'IF(B3=K3,L3,ROUND(L3+(B3-K3)*(N3-L3)/(M3-K3),1)))))'
    )
    sheet["C5"] = "t"
    sheet["A6"] = "조회 방식"
    sheet["B6"] = (
        f'=IF(B3="","",IF(OR(B3<MIN({draft_range}),B3>MAX({draft_range})),'
        f'"범위 초과",IF(COUNTIF({draft_range},B3)>0,"표 값","선형 보간")))'
    )
    sheet["A8"] = "조건"
    sheet["B8"] = "Trim = 0 (과제 설명 기준)"
    sheet["A9"] = "유효 범위"
    sheet["B9"] = f"{points[0].draft:.3f}–{points[-1].draft:.3f} m · 외삽하지 않음"
    sheet["A11"] = "보간 안내"
    sheet["B11"] = "표에 없는 중간 흘수는 인접 행 사이에서 선형 보간하며 0.1 t 단위로 표시합니다."
    sheet.merge_cells("B11:D11")
    sheet["B11"].alignment = Alignment(wrap_text=True, vertical="top")
    sheet.row_dimensions[11].height = 32

    validation = DataValidation(
        type="decimal",
        operator="between",
        formula1=str(points[0].draft),
        formula2=str(points[-1].draft),
        allow_blank=True,
    )
    validation.errorTitle = "흘수 범위 확인"
    validation.error = f"{points[0].draft:.3f}~{points[-1].draft:.3f} m 안에서 입력하세요."
    validation.promptTitle = "흘수 입력"
    validation.prompt = "단위는 m입니다. 표 범위 밖 값은 외삽하지 않습니다."
    validation.showErrorMessage = True
    validation.showInputMessage = True
    sheet.add_data_validation(validation)
    validation.add(sheet["B3"])

    # Helper cells support Excel versions without LET/XLOOKUP.
    sheet["J3"] = f"=IFERROR(MATCH(B3,{draft_range},1),0)"
    sheet["K3"] = f'=IF(J3=0,"",INDEX({draft_range},J3))'
    sheet["L3"] = f'=IF(J3=0,"",INDEX({displacement_range},J3))'
    sheet["M3"] = f'=IF(OR(J3=0,B3>=MAX({draft_range})),K3,INDEX({draft_range},J3+1))'
    sheet["N3"] = f'=IF(OR(J3=0,B3>=MAX({draft_range})),L3,INDEX({displacement_range},J3+1))'
    for column in "JKLMN":
        sheet.column_dimensions[column].hidden = True

    for cell in ("A3", "A5", "A6", "A8", "A9", "A11"):
        sheet[cell].font = Font(bold=True, color=NAVY)
        sheet[cell].fill = PatternFill("solid", fgColor=BLUE)
        sheet[cell].border = Border(bottom=THIN_GREY)
    sheet["B3"].fill = PatternFill("solid", fgColor=INPUT_YELLOW)
    sheet["B3"].font = Font(bold=True, color="7F6000")
    sheet["B3"].number_format = "0.000"
    sheet["B5"].fill = PatternFill("solid", fgColor=RESULT_GREEN)
    sheet["B5"].font = Font(size=16, bold=True, color="375623")
    sheet["B5"].number_format = "#,##0.0"
    sheet.column_dimensions["A"].width = 27
    sheet.column_dimensions["B"].width = 44
    sheet.column_dimensions["C"].width = 10
    sheet.column_dimensions["D"].width = 12
    sheet.freeze_panes = "A3"
    sheet.sheet_view.showGridLines = False
    sheet.sheet_view.zoomScale = 110


def _populate_data_sheet(sheet, points: tuple[HydrostaticPoint, ...]) -> None:
    sheet.append(["DRAFT (m)", "DISP (t)"])
    for point in points:
        sheet.append([float(point.draft), float(point.displacement)])

    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=NAVY)
        cell.alignment = Alignment(horizontal="center")
    for row in range(2, sheet.max_row + 1):
        sheet.cell(row, 1).number_format = "0.000"
        sheet.cell(row, 2).number_format = "#,##0.0"
    table = Table(displayName="HydrostaticData", ref=f"A1:B{sheet.max_row}")
    table.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )
    sheet.add_table(table)
    sheet.column_dimensions["A"].width = 18
    sheet.column_dimensions["B"].width = 18
    sheet.freeze_panes = "A2"
    sheet.sheet_view.showGridLines = False


def _populate_notes_sheet(sheet) -> None:
    rows = [
        ("항목", "내용"),
        ("원본", "hydrostatic-table-sample.pdf"),
        ("원본 위치", "정수력표 표 데이터 · PDF 2페이지 (인쇄 페이지 9)"),
        ("추출 열", "DRAFT (m), DISP (t)"),
        ("조건", "Trim = 0 (과제 설명 기준)"),
        ("표 범위", "DRAFT 3.000~9.000 m, 0.100 m 간격"),
        ("중간 값", "인접한 두 표 행을 사용한 선형 보간"),
        ("표시 정밀도", "배수량은 표의 표시 정밀도에 맞춰 0.1 t로 반올림"),
        ("범위 밖 입력", "외삽하지 않으며 입력 범위 오류로 처리"),
        ("템플릿 안내", "Excel에서 Lookup 시트의 노란색 흘수 입력 셀을 수정하세요. 수식은 Excel에서 재계산됩니다."),
    ]
    for row in rows:
        sheet.append(row)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=NAVY)
    for row in sheet.iter_rows(min_row=2):
        row[0].font = Font(bold=True, color=NAVY)
        row[1].alignment = Alignment(wrap_text=True, vertical="top")
    sheet.column_dimensions["A"].width = 22
    sheet.column_dimensions["B"].width = 80
    sheet.freeze_panes = "A2"
    sheet.sheet_view.showGridLines = False
