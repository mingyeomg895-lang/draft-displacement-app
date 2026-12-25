import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path

from draft_displacement.lookup import HydrostaticPoint


_REQUIRED_COLUMNS = ("draft_m", "displacement_t")


def load_hydrostatic_table(source: str | Path) -> tuple[HydrostaticPoint, ...]:
    """Load and validate the source DRAFT/DISP series from a UTF-8 CSV."""
    path = Path(source)
    points: list[HydrostaticPoint] = []
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None or not set(_REQUIRED_COLUMNS).issubset(reader.fieldnames):
            raise ValueError("CSV에는 draft_m 및 displacement_t 열이 필요합니다.")

        for row_number, row in enumerate(reader, start=2):
            try:
                draft = Decimal(row["draft_m"].strip())
                displacement = Decimal(row["displacement_t"].strip())
            except (AttributeError, InvalidOperation) as error:
                raise ValueError(f"CSV {row_number}행의 수치값이 올바르지 않습니다.") from error
            if not draft.is_finite() or not displacement.is_finite():
                raise ValueError(f"CSV {row_number}행에 유한하지 않은 값이 있습니다.")
            points.append(HydrostaticPoint(draft, displacement))

    if len(points) < 2:
        raise ValueError("정수력표에는 최소 두 개의 데이터 행이 필요합니다.")
    if any(left.draft >= right.draft for left, right in zip(points, points[1:])):
        raise ValueError("흘수는 중복 없이 오름차순이어야 합니다.")
    if any(
        left.displacement >= right.displacement
        for left, right in zip(points, points[1:])
    ):
        raise ValueError("배수량 데이터는 흘수 증가에 따라 오름차순이어야 합니다.")
    return tuple(points)
