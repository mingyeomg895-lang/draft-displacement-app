from pathlib import Path

from draft_displacement.excel_export import build_lookup_workbook
from draft_displacement.interpretation_export import build_interpreted_workbook
from draft_displacement.table import load_hydrostatic_table


ROOT = Path(__file__).resolve().parent


def main() -> None:
    table = load_hydrostatic_table(ROOT / "data" / "hydrostatic_table.csv")
    output = build_lookup_workbook(
        table,
        ROOT / "outputs" / "hydrostatic_lookup.xlsx",
    )
    print(f"Created {output}")
    interpreted = build_interpreted_workbook(
        table,
        ROOT / "outputs" / "hydrostatic_lookup_interpreted.xlsx",
    )
    print(f"Created {interpreted}")


if __name__ == "__main__":
    main()
