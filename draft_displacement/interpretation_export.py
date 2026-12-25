from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Iterable

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo

from draft_displacement.excel_export import NAVY, build_lookup_workbook
from draft_displacement.lookup import HydrostaticPoint


def build_interpreted_workbook(
    table: Iterable[HydrostaticPoint],
    destination: str | Path,
    default_draft: Decimal = Decimal("6.500"),
) -> Path:
    """Save the lookup workbook with plain-language interpretations added."""
    points = tuple(table)
    output = Path(destination)
    build_lookup_workbook(points, output, default_draft)
    workbook = load_workbook(output)

    guide = workbook.create_sheet("Beginner Guide", 0)
    interpretations = workbook.create_sheet("Draft Interpretations", 3)
    particulars = workbook.create_sheet("Vessel Particulars", 4)
    _fill_beginner_guide(guide)
    _fill_draft_interpretations(interpretations, points)
    _fill_vessel_particulars(particulars)

    workbook.properties.title = "Draft–Displacement Lookup: Beginner Interpretation"
    workbook.properties.subject = "Zero-trim hydrostatic values explained in plain language"
    workbook.calculation.fullCalcOnLoad = True
    workbook.calculation.forceFullCalc = True
    workbook.calculation.calcMode = "auto"
    workbook.save(output)
    return output


def _fill_beginner_guide(sheet) -> None:
    sheet.merge_cells("A1:B1")
    sheet["A1"] = "흘수·배수량 정수력표 — 초보자 해설"
    sheet["A1"].font = Font(name="맑은 고딕", size=18, bold=True, color="FFFFFF")
    sheet["A1"].fill = PatternFill("solid", fgColor=NAVY)
    sheet["A1"].alignment = Alignment(horizontal="center", vertical="center")
    sheet.row_dimensions[1].height = 36
    sheet.merge_cells("A2:B2")
    sheet["A2"] = "용어와 모든 흘수별 수치를 읽는 방법을 쉬운 말로 정리했습니다."
    sheet["A2"].alignment = Alignment(wrap_text=True, vertical="top")

    rows = [
        ("개념", "전문적 의미와 쉬운 해석"),
        (
            "DRAFT (m) — 흘수",
            "원본 기호 설명상 선저(킬) 아래 기준에서 수면까지의 수직거리입니다. 예를 들어 6.500 m는 6 m 50 cm입니다.",
        ),
        (
            "DISP (t) — 배수량",
            "선체가 밀어낸 물의 질량입니다. 정지 평형에서는 선박 전체 무게와 같습니다. 화물 적재량이나 남은 적재능력이 아닙니다.",
        ),
        (
            "Trim = 0",
            "과제의 계산 조건입니다. 간단히 말해 선수·선미의 흘수 차이가 없는 상태를 가정합니다. 실제 선박에 트림이 있으면 이 표를 그대로 적용하지 마세요.",
        ),
        (
            "해수 밀도 1.025 t/m³",
            "원본 제원에 적힌 기준 해수 밀도입니다. 해수 1 m³의 질량을 약 1.025 t로 환산합니다. 다른 밀도에서는 같은 잠긴 부피라도 배수량 환산이 달라질 수 있습니다.",
        ),
        (
            "표에 있는 흘수",
            "입력값과 같은 DRAFT 행이 있으면 해당 행의 DISP를 그대로 사용합니다. 예: 6.500 m → 10,583.5 t.",
        ),
        (
            "표 사이의 흘수",
            "두 이웃 행 사이를 직선 비율로 나누는 선형 보간을 합니다. 예: 6.550 m는 6.500 m와 6.600 m의 중간이며 약 10,675.8 t입니다.",
        ),
        (
            "구간 ΔDISP / t·cm⁻¹",
            "행 간격은 0.100 m, 즉 10 cm입니다. ΔDISP÷10은 그 구간의 평균 t/cm 증가량입니다. 단일 흘수 위치의 정확한 TPC와는 다를 수 있습니다.",
        ),
        (
            "표 범위",
            "이 표는 3.000~9.000 m만 제공합니다. 범위를 벗어나면 외삽하지 않습니다.",
        ),
        (
            "안전 유의",
            "교육용 조회입니다. 실제 적재·복원성·허용 흘수 판단은 승인된 선박별 자료, 실제 해수 밀도, 트림·횡경사와 담당자 검토가 필요합니다.",
        ),
    ]
    for row in rows:
        sheet.append(row)
    _style_header(sheet, 3)
    for row in sheet.iter_rows(min_row=4, max_col=2):
        row[0].font = Font(bold=True, color=NAVY)
        row[1].alignment = Alignment(wrap_text=True, vertical="top")
        sheet.row_dimensions[row[0].row].height = 44
    sheet.column_dimensions["A"].width = 29
    sheet.column_dimensions["B"].width = 105
    sheet.freeze_panes = "A4"
    sheet.sheet_view.showGridLines = False


def _fill_draft_interpretations(sheet, points: tuple[HydrostaticPoint, ...]) -> None:
    sheet.merge_cells("A1:F1")
    sheet["A1"] = "흘수별 수치 해석"
    sheet["A1"].font = Font(name="맑은 고딕", size=18, bold=True, color="FFFFFF")
    sheet["A1"].fill = PatternFill("solid", fgColor=NAVY)
    sheet["A1"].alignment = Alignment(horizontal="center", vertical="center")
    sheet.row_dimensions[1].height = 36
    sheet.merge_cells("A2:F2")
    sheet["A2"] = (
        "각 DISP는 해당 흘수의 선박 전체 배수량입니다. 구간 평균 증가량은 이전 행과의 "
        "차이를 10 cm로 나눈 값이며, 정확한 단일 지점 TPC로 단정하지 않습니다."
    )
    sheet["A2"].alignment = Alignment(wrap_text=True, vertical="top")
    sheet.row_dimensions[2].height = 36
    headers = [
        "DRAFT (m)",
        "DISP (t)",
        "이전 행 대비 ΔDISP (t)",
        "흘수 간격 (cm)",
        "구간 평균 증가량 (t/cm)",
        "초보자 해석",
    ]
    for column, header in enumerate(headers, start=1):
        sheet.cell(4, column, header)

    for index, point in enumerate(points):
        row_number = index + 5
        if index == 0:
            values = [
                float(point.draft),
                float(point.displacement),
                None,
                None,
                None,
                (
                    f"기준 시작 행입니다. 흘수 {point.draft:.3f} m에서 표가 제시하는 "
                    f"선박 전체 배수량은 {point.displacement:,.1f} t입니다."
                ),
            ]
        else:
            previous = points[index - 1]
            delta = point.displacement - previous.displacement
            interval_cm = (point.draft - previous.draft) * Decimal("100")
            average = (delta / interval_cm).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            values = [
                float(point.draft),
                float(point.displacement),
                float(delta),
                float(interval_cm),
                float(average),
                (
                    f"이전 행({previous.draft:.3f} m)보다 흘수가 "
                    f"{interval_cm:.0f} cm 커졌고, 배수량은 {delta:,.1f} t 증가했습니다. "
                    f"이 구간의 평균 증가량은 약 {average:.2f} t/cm입니다."
                ),
            ]
        for column, value in enumerate(values, start=1):
            sheet.cell(row_number, column, value)

    _style_header(sheet, 4)
    for row_number in range(5, sheet.max_row + 1):
        sheet.cell(row_number, 1).number_format = "0.000"
        sheet.cell(row_number, 2).number_format = "#,##0.0"
        sheet.cell(row_number, 3).number_format = "#,##0.0"
        sheet.cell(row_number, 4).number_format = "0"
        sheet.cell(row_number, 5).number_format = "0.00"
        sheet.cell(row_number, 6).alignment = Alignment(wrap_text=True, vertical="top")
        sheet.row_dimensions[row_number].height = 35
    widths = {"A": 15, "B": 16, "C": 23, "D": 16, "E": 25, "F": 96}
    for column, width in widths.items():
        sheet.column_dimensions[column].width = width
    table = Table(displayName="DraftInterpretations", ref=f"A4:F{sheet.max_row}")
    table.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )
    sheet.add_table(table)
    sheet.freeze_panes = "A5"
    sheet.sheet_view.showGridLines = False


def _fill_vessel_particulars(sheet) -> None:
    rows = [
        (
            "Length between perpendiculars",
            "92.00 m",
            "선미 수직선(AP)과 선수 수직선(FP) 사이의 기준 길이입니다.",
            "선박의 전장(전체 길이)과 같은 뜻은 아닙니다.",
        ),
        (
            "Breadth (moulded)",
            "21.80 m",
            "선체 몰드선 기준의 형폭입니다. 선체 형상 계산에 쓰이는 기준 폭입니다.",
            "외판 바깥쪽 최대 폭과 구분되는 기준 치수입니다.",
        ),
        (
            "Design draught (moulded)",
            "6.50 m",
            "설계에서 기준으로 삼은 흘수입니다.",
            "최대 허용 흘수나 적재 한계라고 해석하면 안 됩니다.",
        ),
        (
            "X-coordinate of aft perpendicular",
            "0.00 m",
            "선박 길이 방향 좌표의 기준점(AP) 위치입니다.",
            "좌표 기준값이며 DRAFT 값이 아닙니다.",
        ),
        (
            "X-coordinate of reference point (XREF)",
            "46.00 m",
            "원본 계산에 사용된 기준점의 길이 방향 좌표입니다.",
            "좌표 원점과 축의 정의를 함께 확인해야 합니다.",
        ),
        (
            "X-coordinate of midship section (XMID)",
            "46.00 m",
            "중앙 횡단면의 길이 방향 좌표입니다. LPP 92.00 m의 절반 위치와 같습니다.",
            "형상 계산용 위치 정보이며 흘수·배수량 자체가 아닙니다.",
        ),
        (
            "Thickness of keelplate",
            "0.000 m",
            "원본 제원표에 기록된 모델 입력값을 그대로 옮겼습니다.",
            "실제 용골판 두께가 0이라는 뜻으로 단정하지 말고 원본 모델 설정을 확인하세요.",
        ),
        (
            "Mean thickness of shell plating",
            "0.012 m",
            "평균 외판 두께 입력값이며 0.012 m는 12 mm입니다.",
            "계산 모델의 형상·중량 조건에 관련된 값입니다.",
        ),
        (
            "Seawater density",
            "1.025 t/m³",
            "물의 밀도입니다. 해수 1 m³의 질량을 약 1.025 t로 환산하는 기준입니다.",
            "밀도가 달라지면 같은 잠긴 부피의 배수량도 달라질 수 있습니다.",
        ),
        (
            "Calculations based on STABHULL date",
            "2017-07-12",
            "계산 기록에 적힌 기준 자료/프로그램 날짜입니다.",
            "흘수 입력값이 아니라 계산 메타데이터입니다.",
        ),
        (
            "Calculation time (source notation)",
            "21.39",
            "원본 계산 기록의 시간 표기입니다.",
            "원본 표기 형식을 유지했으며 시간 형식은 임의 변환하지 않았습니다.",
        ),
        (
            "Shell thickness used in calculation",
            "12.0 mm",
            "계산 모델에 입력한 외판 두께입니다. Mean thickness 0.012 m와 같은 길이입니다.",
            "모델 조건이며 사용자가 흘수를 조회할 때 바꾸는 값이 아닙니다.",
        ),
        (
            "X-coordinate of aft end of DWL",
            "-2.50 m",
            "DWL(설계 수선)의 뒤쪽 끝에 대한 길이 방향 좌표입니다.",
            "음수의 물리적 방향은 모델의 좌표축 정의에 따라 확인해야 합니다.",
        ),
        (
            "X-coordinate of fore end of DWL",
            "92.00 m",
            "DWL의 앞쪽 끝에 대한 길이 방향 좌표입니다.",
            "계산 모델 좌표이며 DRAFT 입력값이 아닙니다.",
        ),
        (
            "Calc. sections",
            "324",
            "선체 형상을 계산할 때 사용한 횡단면/계산 구간의 개수로 기록되어 있습니다.",
            "324 m나 정수력표의 행 수를 뜻하지 않습니다.",
        ),
        (
            "Plate thickness",
            "12.0 mm",
            "원본 계산 조건에 적힌 판 두께 입력값입니다.",
            "계산 모델의 전제이며 흘수 입력값은 아닙니다.",
        ),
    ]
    headers = ["원본 항목", "원문 수치", "초보자용 기술 해석", "주의·적용 범위"]
    for row in [headers, *rows]:
        sheet.append(row)
    _style_header(sheet, 1)
    for row in sheet.iter_rows(min_row=2, max_col=4):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        row[0].font = Font(bold=True, color=NAVY)
        sheet.row_dimensions[row[0].row].height = 48
    widths = {"A": 42, "B": 20, "C": 80, "D": 78}
    for column, width in widths.items():
        sheet.column_dimensions[column].width = width
    table = Table(displayName="VesselParticulars", ref=f"A1:D{sheet.max_row}")
    table.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )
    sheet.add_table(table)
    sheet.freeze_panes = "A2"
    sheet.sheet_view.showGridLines = False


def _style_header(sheet, row_number: int) -> None:
    for cell in sheet[row_number]:
        if cell.value is not None:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor=NAVY)
            cell.alignment = Alignment(
                horizontal="center",
                vertical="center",
                wrap_text=True,
            )
