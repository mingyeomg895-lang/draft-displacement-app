from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable, Literal


@dataclass(frozen=True, slots=True)
class HydrostaticPoint:
    draft: Decimal
    displacement: Decimal


@dataclass(frozen=True, slots=True)
class LookupResult:
    draft: Decimal
    displacement: Decimal
    method: Literal["table", "linear_interpolation"]
    lower: HydrostaticPoint
    upper: HydrostaticPoint


def lookup_displacement(
    draft: Decimal | float | str,
    table: Iterable[HydrostaticPoint],
) -> LookupResult:
    """Return an exact table value or linearly interpolate within its range."""
    target = Decimal(str(draft))
    if not target.is_finite():
        raise ValueError("흘수는 유한한 숫자여야 합니다.")

    points = tuple(table)
    if not points:
        raise ValueError("정수력표 데이터가 없습니다.")
    if any(left.draft >= right.draft for left, right in zip(points, points[1:])):
        raise ValueError("정수력표의 흘수는 오름차순으로 정렬되어야 합니다.")

    minimum, maximum = points[0].draft, points[-1].draft
    if target < minimum or target > maximum:
        raise ValueError(
            f"흘수 입력 범위는 {minimum:.3f}~{maximum:.3f} m입니다. "
            "표 범위 밖은 외삽하지 않습니다."
        )

    for point in points:
        if target == point.draft:
            return LookupResult(target, point.displacement, "table", point, point)

    for lower, upper in zip(points, points[1:]):
        if lower.draft < target < upper.draft:
            ratio = (target - lower.draft) / (upper.draft - lower.draft)
            value = lower.displacement + ratio * (
                upper.displacement - lower.displacement
            )
            rounded = value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
            return LookupResult(
                target,
                rounded,
                "linear_interpolation",
                lower,
                upper,
            )

    raise ValueError("입력 흘수에 해당하는 표 구간을 찾을 수 없습니다.")
