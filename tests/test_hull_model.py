from pathlib import Path

import ezdxf

from draft_displacement.hull_model import (
    build_hydrostatic_equivalent_hull,
    export_hull_dxf,
)
from draft_displacement.table import load_hydrostatic_table


ROOT = Path(__file__).parents[1]


def test_concept_hull_matches_all_source_displacements():
    points = load_hydrostatic_table(ROOT / "data" / "hydrostatic_table.csv")
    hull = build_hydrostatic_equivalent_hull(points)

    assert len(hull.z_levels) == 91
    assert hull.length_m == 92.0
    assert abs(hull.max_breadth_m - 21.8) < 1e-8
    assert min(vertex[0] for vertex in hull.vertices) == 0.0
    assert max(vertex[0] for vertex in hull.vertices) == 92.0
    assert min(vertex[2] for vertex in hull.vertices) == 0.0
    assert max(vertex[2] for vertex in hull.vertices) == 9.0
    assert len(hull.faces) > 10000

    for point in points:
        actual = hull.displacement_at_draft(float(point.draft))
        assert abs(actual - float(point.displacement)) < 1e-7


def test_dxf_export_is_a_metric_3d_face_model_with_waterlines(tmp_path):
    points = load_hydrostatic_table(ROOT / "data" / "hydrostatic_table.csv")
    hull = build_hydrostatic_equivalent_hull(points)
    output = tmp_path / "hydrostatic-equivalent-hull.dxf"

    export_hull_dxf(hull, output)

    document = ezdxf.readfile(output)
    modelspace = document.modelspace()
    assert document.header["$INSUNITS"] == 6
    assert len(list(modelspace.query("3DFACE"))) == len(hull.faces)
    assert len(list(modelspace.query("POLYLINE"))) >= 3
    annotations = " ".join(entity.dxf.text for entity in modelspace.query("TEXT"))
    assert "CONCEPT" in annotations
    assert output.stat().st_size > 100_000
