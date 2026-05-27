from __future__ import annotations

from dataclasses import dataclass
from math import ceil

from .geometry import (
    Point2D,
    Polyline2D,
    interpolate,
    point_in_polygon,
    same_point,
    segment_intersection_point,
    segments_intersect,
    unique_sorted,
)
from .params import DamParameters, as_points


@dataclass(frozen=True)
class BenchControl:
    elevation: float
    inner_point: Point2D
    outer_point: Point2D


@dataclass(frozen=True)
class SecondaryBoundary:
    original_points: tuple[Point2D, ...]
    polygon_points: tuple[Point2D, ...]
    right_edge: tuple[Point2D, Point2D]
    right_edge_uses_downstream_polyline: bool


@dataclass(frozen=True)
class SectionModel:
    params: DamParameters
    dam_polygon: tuple[Point2D, ...]
    downstream_polyline: Polyline2D
    benches: tuple[BenchControl, ...]
    secondary_boundary: SecondaryBoundary

    def upstream_x(self, z: float) -> float:
        return -self.params.upstream_slope * (self.params.crest_elevation - z)

    def downstream_x(self, z: float, variant: str = "outer") -> float:
        if z < self.params.foundation_elevation - self.params.tolerance:
            raise ValueError("z is below the foundation elevation.")
        if z > self.params.crest_elevation + self.params.tolerance:
            raise ValueError("z is above the crest elevation.")

        offset = 0.0
        for bench in sorted(self.benches, key=lambda item: item.elevation, reverse=True):
            if abs(z - bench.elevation) <= self.params.tolerance:
                return bench.inner_point.x if variant == "upper" else bench.outer_point.x
            if z < bench.elevation:
                offset += self.params.bench_width
        return self.params.crest_width + self.params.downstream_slope * (
            self.params.crest_elevation - z
        ) + offset

    def cushion_boundary_x(self, z: float) -> float:
        return self.upstream_x(z) + self._linear_thickness(
            z,
            self.params.cushion_layer_top_thickness,
            self.params.cushion_layer_bottom_thickness,
        )

    def transition_boundary_x(self, z: float) -> float:
        return self.cushion_boundary_x(z) + self._linear_thickness(
            z,
            self.params.transition_layer_top_thickness,
            self.params.transition_layer_bottom_thickness,
        )

    def contains_point(self, point: Point2D) -> bool:
        return point_in_polygon(point, self.dam_polygon, self.params.tolerance)

    def control_elevations(self) -> list[float]:
        p = self.params
        values = {p.crest_elevation, p.foundation_elevation}
        values.update(p.bench_elevations)
        if p.crest_regular_depth > 0:
            values.add(max(p.foundation_elevation, p.crest_elevation - p.crest_regular_depth))
        values.update(point.z for point in self.secondary_boundary.polygon_points)

        coarse = unique_sorted(values, p.tolerance)
        filled: set[float] = set(coarse)
        for top, bottom in zip(sorted(coarse, reverse=True), sorted(coarse, reverse=True)[1:]):
            height = top - bottom
            if height <= p.max_lift_height + p.tolerance:
                continue
            steps = ceil(height / p.max_lift_height)
            for index in range(1, steps):
                filled.add(top - height * index / steps)
        return sorted(unique_sorted(filled, p.tolerance), reverse=True)

    def row_control_xs(self, z: float, right_variant: str) -> list[float]:
        tol = self.params.tolerance
        left = self.upstream_x(z)
        right = self.downstream_x(z, right_variant)
        values = {left, right, self.cushion_boundary_x(z), self.transition_boundary_x(z)}

        for bench in self.benches:
            for point in (bench.inner_point, bench.outer_point):
                if left - tol <= point.x <= right + tol:
                    values.add(point.x)

        for point in self.secondary_boundary.polygon_points:
            if abs(point.z - z) <= tol and left - tol <= point.x <= right + tol:
                values.add(point.x)

        for x in horizontal_polygon_intersections(self.secondary_boundary.polygon_points, z, tol):
            if left - tol <= x <= right + tol:
                values.add(x)

        return [x for x in unique_sorted(values, tol) if left - tol <= x <= right + tol]

    def material_at(self, point: Point2D) -> str:
        if not self.contains_point(point):
            return "outside"
        if point_in_polygon(point, self.secondary_boundary.polygon_points, self.params.tolerance):
            return "secondary_rockfill"
        cushion_x = self.cushion_boundary_x(point.z)
        transition_x = self.transition_boundary_x(point.z)
        if point.x <= cushion_x + self.params.tolerance:
            return "cushion"
        if point.x <= transition_x + self.params.tolerance:
            return "transition"
        return "main_rockfill"

    def _linear_thickness(self, z: float, top: float, bottom: float) -> float:
        t = (self.params.crest_elevation - z) / self.params.dam_height
        return interpolate(top, bottom, t)


def build_section_model(params: DamParameters) -> SectionModel:
    params = params.validate()
    benches = build_benches(params)
    downstream_points = [Point2D(params.crest_width, params.crest_elevation)]
    for bench in benches:
        downstream_points.extend([bench.inner_point, bench.outer_point])
    downstream_toe = Point2D(
        params.crest_width + params.downstream_slope * params.dam_height + params.bench_width * len(benches),
        params.foundation_elevation,
    )
    downstream_points.append(downstream_toe)
    downstream_polyline = Polyline2D(downstream_points, params.tolerance)
    upstream_toe = Point2D(-params.upstream_slope * params.dam_height, params.foundation_elevation)
    dam_polygon = (
        Point2D(0.0, params.crest_elevation),
        Point2D(params.crest_width, params.crest_elevation),
        *tuple(downstream_points[1:]),
        upstream_toe,
    )
    secondary_boundary = build_secondary_boundary(params, downstream_polyline, dam_polygon)
    return SectionModel(
        params=params,
        dam_polygon=dam_polygon,
        downstream_polyline=downstream_polyline,
        benches=tuple(benches),
        secondary_boundary=secondary_boundary,
    )


def build_benches(params: DamParameters) -> list[BenchControl]:
    benches: list[BenchControl] = []
    offset = 0.0
    for elevation in sorted(params.bench_elevations, reverse=True):
        inner_x = params.crest_width + params.downstream_slope * (
            params.crest_elevation - elevation
        ) + offset
        outer_x = inner_x + params.bench_width
        benches.append(
            BenchControl(
                elevation=elevation,
                inner_point=Point2D(inner_x, elevation),
                outer_point=Point2D(outer_x, elevation),
            )
        )
        offset += params.bench_width
    return benches


def build_secondary_boundary(
    params: DamParameters, downstream_polyline: Polyline2D, dam_polygon: tuple[Point2D, ...]
) -> SecondaryBoundary:
    input_points = as_points(params.secondary_rockfill_points)
    points = normalize_horizontal_trapezoid_points(input_points, params.tolerance)
    right_edge_index = find_right_edge_index(points)
    right_start = points[right_edge_index]
    right_end = points[(right_edge_index + 1) % len(points)]
    start_on_downstream = downstream_polyline.point_on(right_start)
    end_on_downstream = downstream_polyline.point_on(right_end)

    if start_on_downstream and end_on_downstream:
        replacement = downstream_polyline.path_between(right_start, right_end)
        polygon_points = replace_polygon_edge(points, right_edge_index, replacement, params.tolerance)
        return SecondaryBoundary(input_points, tuple(polygon_points), (right_start, right_end), True)

    validate_secondary_straight_edge(
        right_start, right_end, downstream_polyline, dam_polygon, params.tolerance
    )
    return SecondaryBoundary(input_points, points, (right_start, right_end), False)


def normalize_horizontal_trapezoid_points(
    points: tuple[Point2D, ...], tolerance: float
) -> tuple[Point2D, ...]:
    z_values = unique_sorted((point.z for point in points), tolerance)
    if len(z_values) != 2:
        return points
    bottom_z, top_z = z_values
    top_points = sorted((point for point in points if abs(point.z - top_z) <= tolerance), key=lambda p: p.x)
    bottom_points = sorted(
        (point for point in points if abs(point.z - bottom_z) <= tolerance), key=lambda p: p.x
    )
    if len(top_points) != 2 or len(bottom_points) != 2:
        return points
    top_left, top_right = top_points
    bottom_left, bottom_right = bottom_points
    return (top_left, top_right, bottom_right, bottom_left)


def find_right_edge_index(points: tuple[Point2D, ...]) -> int:
    tol = 1e-9
    non_horizontal_scores: list[tuple[float, float, int]] = []
    all_scores: list[tuple[float, float, int]] = []
    for index, point in enumerate(points):
        nxt = points[(index + 1) % len(points)]
        score = ((point.x + nxt.x) * 0.5, min(point.x, nxt.x), index)
        all_scores.append(score)
        if abs(point.z - nxt.z) > tol:
            non_horizontal_scores.append(score)
    return max(non_horizontal_scores or all_scores)[2]


def replace_polygon_edge(
    points: tuple[Point2D, ...], edge_index: int, replacement: list[Point2D], tolerance: float
) -> list[Point2D]:
    result = [points[0]]
    for index in range(len(points)):
        end = points[(index + 1) % len(points)]
        if index == edge_index:
            for point in replacement[1:]:
                if not same_point(point, result[-1], tolerance):
                    result.append(point)
        elif not same_point(end, result[-1], tolerance):
            result.append(end)
    if len(result) > 1 and same_point(result[0], result[-1], tolerance):
        result.pop()
    return result


def validate_secondary_straight_edge(
    start: Point2D,
    end: Point2D,
    downstream_polyline: Polyline2D,
    dam_polygon: tuple[Point2D, ...],
    tolerance: float,
) -> None:
    for index in range(1, 20):
        t = index / 20.0
        candidate = Point2D(interpolate(start.x, end.x, t), interpolate(start.z, end.z, t))
        if not point_in_polygon(candidate, dam_polygon, tolerance):
            raise ValueError("The secondary rockfill right edge must remain inside the dam body.")

    for seg_start, seg_end in downstream_polyline.segments:
        if not segments_intersect(start, end, seg_start, seg_end, tolerance):
            continue
        intersection = segment_intersection_point(start, end, seg_start, seg_end, tolerance)
        if intersection is None:
            raise ValueError("The secondary rockfill right edge overlaps the downstream boundary.")
        legal_at_start = same_point(intersection, start, tolerance) and downstream_polyline.point_on(start)
        legal_at_end = same_point(intersection, end, tolerance) and downstream_polyline.point_on(end)
        if not (legal_at_start or legal_at_end):
            raise ValueError("The secondary rockfill right edge intersects the downstream boundary.")


def horizontal_polygon_intersections(points: tuple[Point2D, ...], z: float, tolerance: float) -> list[float]:
    xs: list[float] = []
    for index, start in enumerate(points):
        end = points[(index + 1) % len(points)]
        if abs(start.z - end.z) <= tolerance:
            if abs(start.z - z) <= tolerance:
                xs.extend([start.x, end.x])
            continue
        if min(start.z, end.z) - tolerance <= z <= max(start.z, end.z) + tolerance:
            t = (z - start.z) / (end.z - start.z)
            if -tolerance <= t <= 1.0 + tolerance:
                xs.append(interpolate(start.x, end.x, t))
    return unique_sorted(xs, tolerance)
