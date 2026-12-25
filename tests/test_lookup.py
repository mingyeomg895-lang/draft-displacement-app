from decimal import Decimal

import pytest

from draft_displacement.lookup import HydrostaticPoint, lookup_displacement


TABLE = (
    HydrostaticPoint(Decimal("3.000"), Decimal("100.0")),
    HydrostaticPoint(Decimal("3.100"), Decimal("110.1")),
)


def test_exact_draft_returns_original_table_value():
    result = lookup_displacement(Decimal("3.000"), TABLE)

    assert result.displacement == Decimal("100.0")
    assert result.method == "table"
    assert result.lower == result.upper == TABLE[0]


def test_intermediate_draft_uses_linear_interpolation_and_table_precision():
    result = lookup_displacement(Decimal("3.050"), TABLE)

    assert result.displacement == Decimal("105.1")
    assert result.method == "linear_interpolation"
    assert result.lower == TABLE[0]
    assert result.upper == TABLE[1]


@pytest.mark.parametrize("draft", [Decimal("2.999"), Decimal("3.101")])
def test_draft_outside_table_range_is_rejected(draft):
    with pytest.raises(ValueError, match="3.000.*3.100"):
        lookup_displacement(draft, TABLE)
