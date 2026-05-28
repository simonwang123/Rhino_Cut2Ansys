from __future__ import annotations

from dataclasses import dataclass
from math import ceil

from .geometry import Point2D, interpolate, polygon_area, same_point, unique_sorted
from .params import DamParameters
from .section import SectionModel, build_section_model


@dataclass(frozen=True)
class Block2D:
    block_id: int
    material: str
    vertices: tuple[Point2D, Point2D, Point2D, Point2D]
    stage_id: None = None

    @property
    def centroid(self) -> Point2D:
        return Point2D(
            sum(point.x for point in self.vertices) / 4.0,
            sum(point.z for point in self.vertices) / 4.0,
        )

    @property
    def area(self) -> float:
        return abs(polygon_area(self.vertices))

    def profile_points(self, tolerance: float = 1e-6) -> tuple[Point2D, ...]:
        points: list[Point2D] = []
        for point in self.vertices:
            if not points or not same_point(point, points[-1], tolerance):
                points.append(point)
        if len(points) > 1 and same_point(points[0], points[-1], tolerance):
            points.pop()
        return tuple(points)

    def profile_shape(self, tolerance: float = 1e-6) -> str:
        points = self.profile_points(tolerance)
        if abs(polygon_area(points)) <= tolerance:
            return "invalid"
        if len(points) == 3:
            return "triangle"
        if len(points) == 4:
            return "quadrilateral"
        return "invalid"

    def edge_keys(self, digits: int = 9) -> list[tuple[tuple[float, float], tuple[float, float]]]:
        keys = []
        for index, point in enumerate(self.vertices):
            nxt = self.vertices[(index + 1) % 4]
            a = point.rounded(digits)
            b = nxt.rounded(digits)
            keys.append(tuple(sorted((a, b))))
        return keys


@dataclass(frozen=True)
class SecondaryTrapezoid:
    top_left: Point2D
    top_right: Point2D
    bottom_left: Point2D
    bottom_right: Point2D

    @property
    def top_z(self) -> float:
        return self.top_left.z

    @property
    def bottom_z(self) -> float:
        return self.bottom_left.z

    @property
    def top_length(self) -> float:
        return self.top_right.x - self.top_left.x


@dataclass(frozen=True)
class ConstructionCutLayout:
    secondary: SecondaryTrapezoid
    elevations: tuple[float, ...]
    crest_xs: tuple[float, ...]
    secondary_top_xs: tuple[float, ...]
    secondary_bottom_xs: tuple[float, ...]
    n_left: int
    n_secondary: int
    n_total: int
    right_side_is_downstream: bool

    def cut_x(self, z: float, index: int) -> float:
        if z >= self.secondary.top_z:
            return interpolate_between_z(
                self.secondary.top_z,
                self.secondary_top_xs[index],
                self.crest_elevation,
                self.crest_xs[index],
                z,
            )
        return interpolate_between_z(
            self.secondary.top_z,
            self.secondary_top_xs[index],
            self.secondary.bottom_z,
            self.secondary_bottom_xs[index],
            z,
        )

    @property
    def crest_elevation(self) -> float:
        return max(self.elevations)


def generate_section_blocks(params: DamParameters) -> list[Block2D]:
    model = build_section_model(params)
    return generate_blocks_from_model(model)


def generate_blocks_from_model(model: SectionModel) -> list[Block2D]:
    layout = build_construction_cut_layout(model)
    blocks: list[Block2D] = []
    block_id = 1
    elevations = layout.elevations

    for top_z, bottom_z in zip(elevations, elevations[1:]):
        for material, vertices in iter_band_blocks(model, layout, top_z, bottom_z):
            if abs(polygon_area(vertices)) <= model.params.tolerance:
                continue
            blocks.append(Block2D(block_id, material, vertices))
            block_id += 1
    return blocks


def build_construction_cut_layout(model: SectionModel) -> ConstructionCutLayout:
    params = model.params
    tol = params.tolerance
    if params.bench_count != 0 or params.bench_elevations:
        raise ValueError("The construction-layer cutting algorithm does not support benches.")

    secondary = classify_secondary_trapezoid(model, tol)
    transition_top_x = model.transition_boundary_x(secondary.top_z)
    transition_bottom_x = model.transition_boundary_x(secondary.bottom_z)
    if secondary.top_left.x < transition_top_x - tol:
        raise ValueError("The secondary rockfill top-left point must be downstream of the transition boundary.")
    if secondary.bottom_left.x < transition_bottom_x - tol:
        raise ValueError("The secondary rockfill bottom-left point must be downstream of the transition boundary.")

    n_secondary = max(1, ceil(secondary.top_length / params.target_block_length))
    actual_segment_length = secondary.top_length / n_secondary
    transition_to_secondary_right = secondary.top_right.x - transition_top_x
    if transition_to_secondary_right <= tol:
        raise ValueError("The secondary rockfill top-right point must be downstream of the transition boundary.")
    n_total = max(n_secondary, ceil(transition_to_secondary_right / actual_segment_length))
    n_left = n_total - n_secondary

    crest_transition_x = model.transition_boundary_x(params.crest_elevation)
    crest_downstream_x = model.downstream_x(params.crest_elevation)
    crest_xs = divide_segment(crest_transition_x, crest_downstream_x, n_total)
    secondary_top_xs = split_transition_to_secondary(
        transition_top_x, secondary.top_left.x, secondary.top_right.x, n_left, n_secondary
    )
    secondary_bottom_xs = split_transition_to_secondary(
        transition_bottom_x,
        secondary.bottom_left.x,
        secondary.bottom_right.x,
        n_left,
        n_secondary,
    )

    right_side_is_downstream = model.downstream_polyline.point_on(
        secondary.top_right
    ) and model.downstream_polyline.point_on(secondary.bottom_right)
    elevations = tuple(build_layer_elevations(params, secondary))
    layout = ConstructionCutLayout(
        secondary=secondary,
        elevations=elevations,
        crest_xs=tuple(crest_xs),
        secondary_top_xs=tuple(secondary_top_xs),
        secondary_bottom_xs=tuple(secondary_bottom_xs),
        n_left=n_left,
        n_secondary=n_secondary,
        n_total=n_total,
        right_side_is_downstream=right_side_is_downstream,
    )
    validate_cut_layout(model, layout)
    return layout


def iter_band_blocks(
    model: SectionModel, layout: ConstructionCutLayout, top_z: float, bottom_z: float
) -> list[tuple[str, tuple[Point2D, Point2D, Point2D, Point2D]]]:
    blocks: list[tuple[str, tuple[Point2D, Point2D, Point2D, Point2D]]] = []

    blocks.append(
        (
            "cushion",
            quad_between(
                model.upstream_x(top_z),
                model.cushion_boundary_x(top_z),
                model.upstream_x(bottom_z),
                model.cushion_boundary_x(bottom_z),
                top_z,
                bottom_z,
            ),
        )
    )
    blocks.append(
        (
            "transition",
            quad_between(
                model.cushion_boundary_x(top_z),
                model.transition_boundary_x(top_z),
                model.cushion_boundary_x(bottom_z),
                model.transition_boundary_x(bottom_z),
                top_z,
                bottom_z,
            ),
        )
    )

    in_secondary_elevation_range = (
        top_z <= layout.secondary.top_z + model.params.tolerance
        and bottom_z >= layout.secondary.bottom_z - model.params.tolerance
    )
    for index in range(layout.n_total):
        material = "main_rockfill"
        if in_secondary_elevation_range and index >= layout.n_left:
            material = "secondary_rockfill"
        blocks.append(
            (
                material,
                quad_between(
                    layout.cut_x(top_z, index),
                    layout.cut_x(top_z, index + 1),
                    layout.cut_x(bottom_z, index),
                    layout.cut_x(bottom_z, index + 1),
                    top_z,
                    bottom_z,
                ),
            )
        )

    if not layout.right_side_is_downstream:
        blocks.append(
            (
                "main_rockfill",
                quad_between(
                    layout.cut_x(top_z, layout.n_total),
                    model.downstream_x(top_z),
                    layout.cut_x(bottom_z, layout.n_total),
                    model.downstream_x(bottom_z),
                    top_z,
                    bottom_z,
                ),
            )
        )
    return blocks


def classify_secondary_trapezoid(model: SectionModel, tolerance: float) -> SecondaryTrapezoid:
    points = model.secondary_boundary.original_points
    z_values = unique_sorted((point.z for point in points), tolerance)
    if len(z_values) != 2:
        raise ValueError("The secondary rockfill points must define horizontal top and bottom edges.")

    bottom_z, top_z = z_values[0], z_values[1]
    top_points = sorted((point for point in points if abs(point.z - top_z) <= tolerance), key=lambda p: p.x)
    bottom_points = sorted(
        (point for point in points if abs(point.z - bottom_z) <= tolerance), key=lambda p: p.x
    )
    if len(top_points) != 2 or len(bottom_points) != 2:
        raise ValueError("The secondary rockfill top and bottom edges must each contain exactly two points.")
    top_left, top_right = top_points
    bottom_left, bottom_right = bottom_points
    if top_right.x - top_left.x <= tolerance or bottom_right.x - bottom_left.x <= tolerance:
        raise ValueError("The secondary rockfill top and bottom lengths must be positive.")
    return SecondaryTrapezoid(top_left, top_right, bottom_left, bottom_right)


def build_layer_elevations(params: DamParameters, secondary: SecondaryTrapezoid) -> list[float]:
    tol = params.tolerance
    values = {params.foundation_elevation, params.crest_elevation, secondary.top_z, secondary.bottom_z}
    current = params.foundation_elevation + params.max_lift_height
    while current < params.crest_elevation - tol:
        if (
            abs(current - secondary.top_z) >= 2.0 - tol
            and abs(current - secondary.bottom_z) >= 2.0 - tol
        ):
            values.add(current)
        current += params.max_lift_height
    return sorted(unique_sorted(values, tol), reverse=True)


def split_transition_to_secondary(
    transition_x: float,
    secondary_left_x: float,
    secondary_right_x: float,
    n_left: int,
    n_secondary: int,
) -> list[float]:
    xs: list[float] = []
    if n_left == 0:
        xs.append(secondary_left_x)
    else:
        xs.extend(divide_segment(transition_x, secondary_left_x, n_left))
    secondary_xs = divide_segment(secondary_left_x, secondary_right_x, n_secondary)
    xs.extend(secondary_xs[1:])
    return xs


def divide_segment(start_x: float, end_x: float, divisions: int) -> list[float]:
    if divisions <= 0:
        return [start_x]
    return [interpolate(start_x, end_x, index / divisions) for index in range(divisions + 1)]


def quad_between(
    top_left_x: float,
    top_right_x: float,
    bottom_left_x: float,
    bottom_right_x: float,
    top_z: float,
    bottom_z: float,
) -> tuple[Point2D, Point2D, Point2D, Point2D]:
    return (
        Point2D(top_left_x, top_z),
        Point2D(top_right_x, top_z),
        Point2D(bottom_right_x, bottom_z),
        Point2D(bottom_left_x, bottom_z),
    )


def interpolate_between_z(z0: float, x0: float, z1: float, x1: float, z: float) -> float:
    if abs(z1 - z0) <= 1e-12:
        return x0
    t = (z - z0) / (z1 - z0)
    return interpolate(x0, x1, t)


def validate_cut_layout(model: SectionModel, layout: ConstructionCutLayout) -> None:
    tol = model.params.tolerance
    for z in layout.elevations:
        previous_x = model.transition_boundary_x(z)
        for index in range(layout.n_total + 1):
            x = layout.cut_x(z, index)
            if x < previous_x - tol:
                raise ValueError("Construction cut lines crossed each other.")
            if x > model.downstream_x(z) + tol:
                raise ValueError("A construction cut line extends outside the downstream dam boundary.")
            previous_x = x

        if not layout.right_side_is_downstream and layout.cut_x(z, layout.n_total) > model.downstream_x(z) + tol:
            raise ValueError("The right-side rockfill column is outside the dam body.")
