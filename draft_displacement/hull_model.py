from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import ezdxf

from draft_displacement.lookup import HydrostaticPoint


@dataclass(frozen=True, slots=True)
class HydrostaticEquivalentHull:
    length_m: float
    max_breadth_m: float
    density_t_m3: float
    z_levels: tuple[float, ...]
    waterplane_areas: tuple[float, ...]
    waterplane_breadths: tuple[float, ...]
    station_x: tuple[float, ...]
    planform_factors: tuple[float, ...]
    vertices: tuple[tuple[float, float, float], ...]
    faces: tuple[tuple[int, int, int], ...]
    volume_nodes_m3: tuple[float, ...]

    def volume_at_draft(self, draft_m: float) -> float:
        z = float(draft_m)
        if z < self.z_levels[0] or z > self.z_levels[-1]:
            raise ValueError(
                f"Concept hull range is {self.z_levels[0]:.3f}–"
                f"{self.z_levels[-1]:.3f} m; no extrapolation is supported."
            )
        if z == self.z_levels[-1]:
            return self.volume_nodes_m3[-1]
        index = bisect_right(self.z_levels, z) - 1
        z0, z1 = self.z_levels[index], self.z_levels[index + 1]
        fraction = (z - z0) / (z1 - z0)
        area0 = self.waterplane_areas[index]
        area1 = self.waterplane_areas[index + 1]
        area_at_z = area0 + fraction * (area1 - area0)
        return self.volume_nodes_m3[index] + 0.5 * (area0 + area_at_z) * (z - z0)

    def displacement_at_draft(self, draft_m: float) -> float:
        return self.volume_at_draft(draft_m) * self.density_t_m3


def build_hydrostatic_equivalent_hull(
    table: Iterable[HydrostaticPoint],
    *,
    length_m: float = 92.0,
    max_breadth_m: float = 21.8,
    density_t_m3: float = 1.025,
    stations: int = 60,
) -> HydrostaticEquivalentHull:
    """Build a simplified loft whose integrated displacement matches the source rows.

    The longitudinal planform is an assumed linear bow/stern taper. This is a
    hydrostatic-equivalent concept surface, not a recovered lines plan or a
    construction-ready hull.
    """
    points = tuple(table)
    if len(points) < 2:
        raise ValueError("At least two hydrostatic table rows are required.")
    if length_m <= 0 or max_breadth_m <= 0 or density_t_m3 <= 0:
        raise ValueError("Length, breadth, and water density must be positive.")
    if stations < 8:
        raise ValueError("At least eight longitudinal stations are required.")
    if any(a.draft >= b.draft for a, b in zip(points, points[1:])):
        raise ValueError("Drafts must be strictly increasing.")
    if any(a.displacement >= b.displacement for a, b in zip(points, points[1:])):
        raise ValueError("Displacements must be strictly increasing.")

    draft_step = float(points[1].draft - points[0].draft)
    if draft_step <= 0 or any(
        abs(float(b.draft - a.draft) - draft_step) > 1e-9
        for a, b in zip(points, points[1:])
    ):
        raise ValueError("The source draft rows must have a uniform interval.")

    first_draft = float(points[0].draft)
    if first_draft <= 0:
        raise ValueError("The first source draft must be above the keel reference.")
    volume_at_first = float(points[0].displacement) / density_t_m3
    source_volumes = [float(point.displacement) / density_t_m3 for point in points]
    interval_areas = [
        (right - left) / draft_step
        for left, right in zip(source_volumes, source_volumes[1:])
    ]
    if any(area <= 0 for area in interval_areas):
        raise ValueError("The displacement data must imply positive waterplane areas.")

    source_areas = [interval_areas[0]]
    for average_area in interval_areas:
        next_area = 2.0 * average_area - source_areas[-1]
        if next_area <= 0:
            raise ValueError("The displacement curve implies a non-positive hull area.")
        source_areas.append(next_area)

    area_at_keel = 2.0 * volume_at_first / first_draft - source_areas[0]
    if area_at_keel <= 0:
        raise ValueError("The lower-hull continuation would have non-positive area.")

    lower_steps = round(first_draft / draft_step)
    if abs(lower_steps * draft_step - first_draft) > 1e-8:
        raise ValueError("The first draft must align with the source interval grid.")
    z_levels = [index * draft_step for index in range(lower_steps + 1)]
    waterplane_areas = [
        area_at_keel
        + (source_areas[0] - area_at_keel) * z / first_draft
        for z in z_levels
    ]
    for index in range(1, len(points)):
        z_levels.append(float(points[index].draft))
        waterplane_areas.append(source_areas[index])

    volume_nodes = [0.0]
    for index in range(len(z_levels) - 1):
        dz = z_levels[index + 1] - z_levels[index]
        volume_nodes.append(
            volume_nodes[-1]
            + 0.5
            * (waterplane_areas[index] + waterplane_areas[index + 1])
            * dz
        )

    target_fullness = max(waterplane_areas) / (length_m * max_breadth_m)
    if not 0 < target_fullness < 1:
        raise ValueError(
            "The hydrostatic data cannot fit the stated length and breadth "
            "with a tapered planform."
        )

    station_x = tuple(length_m * index / stations for index in range(stations + 1))

    def factors_for_taper(taper: float) -> tuple[float, ...]:
        factors = []
        for x in station_x:
            ratio = x / length_m
            if ratio < taper:
                factor = ratio / taper
            elif ratio > 1.0 - taper:
                factor = (1.0 - ratio) / taper
            else:
                factor = 1.0
            factors.append(max(0.0, min(1.0, factor)))
        return tuple(factors)

    def integrated_fullness(factors: tuple[float, ...]) -> float:
        dx = length_m / stations
        return sum(
            0.5 * (left + right) * dx
            for left, right in zip(factors, factors[1:])
        ) / length_m

    low_taper, high_taper = 1e-5, 0.45
    for _ in range(64):
        mid_taper = 0.5 * (low_taper + high_taper)
        mid_fullness = integrated_fullness(factors_for_taper(mid_taper))
        if mid_fullness > target_fullness:
            low_taper = mid_taper
        else:
            high_taper = mid_taper
    planform_factors = factors_for_taper(0.5 * (low_taper + high_taper))
    planform_coefficient = integrated_fullness(planform_factors)
    waterplane_breadths = tuple(
        area / (length_m * planform_coefficient) for area in waterplane_areas
    )

    vertices: list[tuple[float, float, float]] = []
    grids: list[tuple[list[int], list[int]]] = []
    for z, breadth in zip(z_levels, waterplane_breadths):
        port: list[int] = []
        starboard: list[int] = []
        for index, (x, factor) in enumerate(zip(station_x, planform_factors)):
            half_breadth = 0.5 * breadth * factor
            if index == 0 or index == stations:
                vertex_index = len(vertices)
                vertices.append((x, 0.0, z))
                port.append(vertex_index)
                starboard.append(vertex_index)
            else:
                port_index = len(vertices)
                vertices.append((x, half_breadth, z))
                starboard_index = len(vertices)
                vertices.append((x, -half_breadth, z))
                port.append(port_index)
                starboard.append(starboard_index)
        grids.append((port, starboard))

    faces: list[tuple[int, int, int]] = []
    for level in range(len(z_levels) - 1):
        port_lower, starboard_lower = grids[level]
        port_upper, starboard_upper = grids[level + 1]
        for station in range(stations):
            p0, p1 = port_lower[station], port_lower[station + 1]
            p2, p3 = port_upper[station + 1], port_upper[station]
            faces.extend(((p0, p2, p1), (p0, p3, p2)))

            s0, s1 = starboard_lower[station], starboard_lower[station + 1]
            s2, s3 = starboard_upper[station + 1], starboard_upper[station]
            faces.extend(((s0, s1, s2), (s0, s2, s3)))

    for level, is_top in ((0, False), (len(z_levels) - 1, True)):
        port, starboard = grids[level]
        boundary = port + list(reversed(starboard[1:-1]))
        center_index = len(vertices)
        vertices.append((0.5 * length_m, 0.0, z_levels[level]))
        for index, current in enumerate(boundary):
            following = boundary[(index + 1) % len(boundary)]
            if is_top:
                faces.append((center_index, following, current))
            else:
                faces.append((center_index, current, following))

    return HydrostaticEquivalentHull(
        length_m=length_m,
        max_breadth_m=max_breadth_m,
        density_t_m3=density_t_m3,
        z_levels=tuple(z_levels),
        waterplane_areas=tuple(waterplane_areas),
        waterplane_breadths=waterplane_breadths,
        station_x=station_x,
        planform_factors=planform_factors,
        vertices=tuple(vertices),
        faces=tuple(faces),
        volume_nodes_m3=tuple(volume_nodes),
    )


def export_hull_dxf(
    hull: HydrostaticEquivalentHull,
    destination: str | Path,
) -> Path:
    document = ezdxf.new("R2013")
    document.header["$INSUNITS"] = 6  # meters
    document.header["$MEASUREMENT"] = 1  # metric
    document.header["$LUNITS"] = 2
    document.header["$LUPREC"] = 3
    document.layers.new("HULL", dxfattribs={"color": 8})
    document.layers.new("WATERLINES", dxfattribs={"color": 1})
    document.layers.new("ANNOTATION", dxfattribs={"color": 3})
    modelspace = document.modelspace()

    for face in hull.faces:
        points = [hull.vertices[index] for index in face]
        modelspace.add_3dface(
            [points[0], points[1], points[2], points[2]],
            dxfattribs={"layer": "HULL"},
        )

    for draft in (3.0, 6.5, 9.0):
        level = min(
            range(len(hull.z_levels)),
            key=lambda index: abs(hull.z_levels[index] - draft),
        )
        z = hull.z_levels[level]
        breadth = hull.waterplane_breadths[level]
        outline = [
            (x, 0.5 * breadth * factor, z)
            for x, factor in zip(hull.station_x, hull.planform_factors)
        ]
        outline += [
            (x, -0.5 * breadth * factor, z)
            for x, factor in zip(reversed(hull.station_x), reversed(hull.planform_factors))
        ]
        modelspace.add_polyline3d(
            outline,
            close=True,
            dxfattribs={"layer": "WATERLINES"},
        )
        modelspace.add_text(
            f"DRAFT {draft:.3f} m",
            dxfattribs={
                "insert": (hull.length_m * 0.55, hull.max_breadth_m * 0.55, z),
                "height": 0.35,
                "layer": "ANNOTATION",
            },
        )

    modelspace.add_text(
        "CONCEPT HULL - HYDROSTATIC EQUIVALENT - NOT FOR CONSTRUCTION",
        dxfattribs={
            "insert": (0.0, -hull.max_breadth_m, hull.z_levels[-1] + 0.5),
            "height": 0.5,
            "layer": "ANNOTATION",
        },
    )
    modelspace.add_text(
        "LPP 92 m | MOULDED BREADTH 21.8 m | TRIM 0 | UNITS m",
        dxfattribs={
            "insert": (0.0, -hull.max_breadth_m, hull.z_levels[-1]),
            "height": 0.35,
            "layer": "ANNOTATION",
        },
    )

    output = Path(destination)
    output.parent.mkdir(parents=True, exist_ok=True)
    document.saveas(output)
    return output
