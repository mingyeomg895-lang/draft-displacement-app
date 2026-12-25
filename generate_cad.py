from pathlib import Path

from draft_displacement.hull_model import (
    build_hydrostatic_equivalent_hull,
    export_hull_dxf,
)
from draft_displacement.table import load_hydrostatic_table


ROOT = Path(__file__).resolve().parent


def main() -> None:
    table = load_hydrostatic_table(ROOT / "data" / "hydrostatic_table.csv")
    hull = build_hydrostatic_equivalent_hull(table)
    output = export_hull_dxf(hull, ROOT / "outputs" / "hydrostatic_equivalent_hull.dxf")
    errors = [
        abs(hull.displacement_at_draft(float(point.draft)) - float(point.displacement))
        for point in table
    ]
    print(f"Created {output}")
    print(f"3DFACE triangles: {len(hull.faces)}")
    print(f"Maximum source-row displacement error: {max(errors):.9g} t")


if __name__ == "__main__":
    main()
