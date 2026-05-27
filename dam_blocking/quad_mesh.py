from __future__ import annotations

from dataclasses import dataclass

from .geometry import Point2D, polygon_area, unique_sorted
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

    def edge_keys(self, digits: int = 9) -> list[tuple[tuple[float, float], tuple[float, float]]]:
        keys = []
        for index, point in enumerate(self.vertices):
            nxt = self.vertices[(index + 1) % 4]
            a = point.rounded(digits)
            b = nxt.rounded(digits)
            keys.append(tuple(sorted((a, b))))
        return keys


@dataclass(frozen=True)
class _Row:
    z: float
    right_variant: str
    left: float
    right: float
    control_xs: tuple[float, ...]

    def x_at_fraction(self, fraction: float) -> float:
        return self.left + (self.right - self.left) * fraction


@dataclass(frozen=True)
class _Row:
    z: float
    right_variant: str
    left: float
    right: float
    control_xs: tuple[float, ...]

    def x_at_fraction(self, fraction: float) -> float:
        return self.left + (self.right - self.left) * fraction


@dataclass(frozen=True)
class _Row:
    z: float
    right_variant: str
    left: float
    right: float
    control_xs: tuple[float, ...]

    def x_at_fraction(self, fraction: float) -> float:
        return self.left + (self.right - self.left) * fraction


def generate_section_blocks(params: DamParameters) -> list[Block2D]:
    model = build_section_model(params)
    return generate_blocks_from_model(model)


def generate_blocks_from_model(model: SectionModel) -> list[Block2D]:
    elevations = model.control_elevations()
    blocks: list[Block2D] = []
    block_id = 1
    regular_fractions = {0.0, 0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1.0}

    for top_z, bottom_z in zip(elevations, elevations[1:]):
        top_variant = "lower" if _is_bench_elevation(model, top_z) else "outer"
        bottom_variant = "upper" if _is_bench_elevation(model, bottom_z) else "outer"
        top_row = _build_row(model, top_z, top_variant)
        bottom_row = _build_row(model, bottom_z, bottom_variant)

        fractions = set(regular_fractions)
        fractions.update(_fractions_from_controls(top_row))
        fractions.update(_fractions_from_controls(bottom_row))
        fractions = {
            max(0.0, min(1.0, fraction))
            for fraction in fractions
            if -model.params.tolerance <= fraction <= 1.0 + model.params.tolerance
        }
        sorted_fractions = unique_sorted(fractions, model.params.tolerance)

        for left_fraction, right_fraction in zip(sorted_fractions, sorted_fractions[1:]):
            if right_fraction - left_fraction <= model.params.tolerance:
                continue
            vertices = (
                Point2D(top_row.x_at_fraction(left_fraction), top_row.z),
                Point2D(top_row.x_at_fraction(right_fraction), top_row.z),
                Point2D(bottom_row.x_at_fraction(right_fraction), bottom_row.z),
                Point2D(bottom_row.x_at_fraction(left_fraction), bottom_row.z),
            )
            area = abs(polygon_area(vertices))
            if area <= model.params.tolerance:
                continue
            centroid = Point2D(
                sum(point.x for point in vertices) / 4.0,
                sum(point.z for point in vertices) / 4.0,
            )
            if not model.contains_point(centroid):
                continue
            blocks.append(Block2D(block_id, model.material_at(centroid), vertices))
            block_id += 1
    return blocks


def _is_bench_elevation(model: SectionModel, z: float) -> bool:
    return any(abs(bench.elevation - z) <= model.params.tolerance for bench in model.benches)


def _build_row(model: SectionModel, z: float, right_variant: str) -> _Row:
    left = model.upstream_x(z)
    right = model.downstream_x(z, right_variant)
    return _Row(z, right_variant, left, right, tuple(model.row_control_xs(z, right_variant)))


def _fractions_from_controls(row: _Row) -> list[float]:
    width = row.right - row.left
    if width <= 0:
        return [0.0, 1.0]
    return [(x - row.left) / width for x in row.control_xs]


def _build_row(model: SectionModel, z: float, right_variant: str) -> _Row:
    left = model.upstream_x(z)
    right = model.downstream_x(z, right_variant)
    return _Row(z, right_variant, left, right, tuple(model.row_control_xs(z, right_variant)))


def _fractions_from_controls(row: _Row) -> list[float]:
    width = row.right - row.left
    if width <= 0:
        return [0.0, 1.0]
    return [(x - row.left) / width for x in row.control_xs]


def _build_row(model: SectionModel, z: float, right_variant: str) -> _Row:
    left = model.upstream_x(z)
    right = model.downstream_x(z, right_variant)
    return _Row(z, right_variant, left, right, tuple(model.row_control_xs(z, right_variant)))


def _fractions_from_controls(row: _Row) -> list[float]:
    width = row.right - row.left
    if width <= 0:
        return [0.0, 1.0]
    return [(x - row.left) / width for x in row.control_xs]
