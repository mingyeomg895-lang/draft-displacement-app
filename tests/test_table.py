from decimal import Decimal
from pathlib import Path

from draft_displacement.lookup import HydrostaticPoint
from draft_displacement.table import load_hydrostatic_table


def test_loads_all_source_draft_and_displacement_pairs():
    source = Path(__file__).parents[1] / "data" / "hydrostatic_table.csv"

    points = load_hydrostatic_table(source)

    assert len(points) == 61
    assert points[0] == HydrostaticPoint(Decimal("3.000"), Decimal("4306.4"))
    assert points[35] == HydrostaticPoint(Decimal("6.500"), Decimal("10583.5"))
    assert points[-1] == HydrostaticPoint(Decimal("9.000"), Decimal("15235.2"))
