from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook

from draft_displacement.excel_export import build_lookup_workbook
from draft_displacement.interpretation_export import build_interpreted_workbook
from draft_displacement.table import load_hydrostatic_table

def test_workbook_contains_lookup_form_and_source_data(tmp_path):
    root = Path(__file__).parents[1]
    points = load_hydrostatic_table(root / "data" / "hydrostatic_table.csv")
    output = tmp_path / "hydrostatic-lookup.xlsx"

    build_lookup_workbook(points, output, default_draft=Decimal("6.500"))

    workbook = load_workbook(output, data_only=False)
    assert workbook.sheetnames == ["Lookup", "Hydrostatic Data", "Source Notes"]
    lookup = workbook["Lookup"]
    data = workbook["Hydrostatic Data"]
    assert lookup["B3"].value == 6.5
    assert lookup["B5"].data_type == "f"
    assert "ROUND" in lookup["B5"].value
    assert data.max_row == 62
    assert data[37][0].value == 6.5
    assert data[37][1].value == 10583.5
    assert len(lookup.data_validations.dataValidation) == 1
    assert workbook.calculation.fullCalcOnLoad is True


def test_interpreted_workbook_explains_each_source_row_for_beginners(tmp_path):
    root = Path(__file__).parents[1]
    points = load_hydrostatic_table(root / "data" / "hydrostatic_table.csv")
    output = tmp_path / "interpreted.xlsx"

    build_interpreted_workbook(points, output)

    workbook = load_workbook(output, data_only=False)
    assert workbook.sheetnames == [
        "Beginner Guide",
        "Lookup",
        "Hydrostatic Data",
        "Draft Interpretations",
        "Vessel Particulars",
        "Source Notes",
    ]
    guide = workbook["Beginner Guide"]
    guide_text = "\n".join(
        str(cell.value)
        for row in guide.iter_rows()
        for cell in row
        if cell.value is not None
    )
    assert "화물 적재량" in guide_text
    assert "남은 적재능력" in guide_text
    assert "선형 보간" in guide_text
    particulars = workbook["Vessel Particulars"]
    density_row = next(
        row
        for row in particulars.iter_rows(min_row=2)
        if row[0].value == "Seawater density"
    )
    assert density_row[1].value == "1.025 t/m³"
    assert "물의 밀도" in density_row[2].value
    interpretations = workbook["Draft Interpretations"]
    assert interpretations.max_row == 65
    row = next(
        row
        for row in interpretations.iter_rows(min_row=5)
        if row[0].value == 6.5
    )
    assert row[1].value == 10583.5
    assert row[2].value == 184.4
    assert row[3].value == 10
    assert row[4].value == 18.44
    assert "이전 행(" in row[5].value
