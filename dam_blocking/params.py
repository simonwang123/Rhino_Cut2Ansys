from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from typing import Sequence

from .geometry import Point2D, orientation, unique_sorted


@dataclass(frozen=True)
class DamParameters:
    dam_height: float
    crest_width: float
    upstream_slope: float
    downstream_slope: float
    axis_length: float
    foundation_elevation: float
    crest_elevation: float
    cushion_layer_top_thickness: float
    cushion_layer_bottom_thickness: float
    transition_layer_top_thickness: float
    transition_layer_bottom_thickness: float
    bench_count: int
    bench_elevations: tuple[float, ...]
    bench_width: float
    secondary_rockfill_points: tuple[tuple[float, float], ...]
    max_lift_height: float = 10.0
    target_block_length: float = 20.0
    crest_regular_depth: float = 10.0
    tolerance: float = 1e-6

    def validate(self) -> "DamParameters":
        tol = self.tolerance
        if self.dam_height <= 0:
            raise ValueError("dam_height must be positive.")
        actual_height = self.crest_elevation - self.foundation_elevation
        if abs(actual_height - self.dam_height) > tol:
            raise ValueError(
                "dam_height must equal crest_elevation - foundation_elevation "
                f"within tolerance; got {self.dam_height} and {actual_height}."
            )
        if self.crest_width <= 0:
            raise ValueError("crest_width must be positive.")
        if self.upstream_slope <= 0 or self.downstream_slope <= 0:
            raise ValueError("upstream_slope and downstream_slope must be positive.")
        if self.axis_length <= 0:
            raise ValueError("axis_length must be positive.")
        if self.max_lift_height <= 0:
            raise ValueError("max_lift_height must be positive.")
        if self.target_block_length <= 0:
            raise ValueError("target_block_length must be positive.")
        if self.crest_regular_depth < 0:
            raise ValueError("crest_regular_depth cannot be negative.")
        if self.bench_count != len(self.bench_elevations):
            raise ValueError("bench_count must match the number of bench_elevations.")
        if self.bench_width < 0:
            raise ValueError("bench_width cannot be negative.")
        unique_benches = unique_sorted(self.bench_elevations, tol)
        if len(unique_benches) != len(self.bench_elevations):
            raise ValueError("bench_elevations must be unique.")
        for elevation in self.bench_elevations:
            if not self.foundation_elevation < elevation < self.crest_elevation:
                raise ValueError("bench_elevations must lie between foundation and crest elevations.")

        for name, value in (
            ("cushion_layer_top_thickness", self.cushion_layer_top_thickness),
            ("cushion_layer_bottom_thickness", self.cushion_layer_bottom_thickness),
            ("transition_layer_top_thickness", self.transition_layer_top_thickness),
            ("transition_layer_bottom_thickness", self.transition_layer_bottom_thickness),
        ):
            if value < 0:
                raise ValueError(f"{name} cannot be negative.")
        if len(self.secondary_rockfill_points) != 4:
            raise ValueError("secondary_rockfill_points must contain exactly four points.")
        points = as_points(self.secondary_rockfill_points)
        if not has_non_collinear_triplet(points, tol):
            raise ValueError("secondary_rockfill_points must form a non-degenerate polygon.")
        return self


def as_points(points: Sequence[tuple[float, float]]) -> tuple[Point2D, ...]:
    return tuple(Point2D(float(x), float(z)) for x, z in points)


def has_non_collinear_triplet(points: Sequence[Point2D], tolerance: float) -> bool:
    unique_points = {point.rounded() for point in points}
    if len(unique_points) < 3:
        return False
    return any(abs(orientation(a, b, c)) > tolerance for a, b, c in combinations(points, 3))


def default_parameters() -> DamParameters:
    return DamParameters(
        dam_height=80.0,
        crest_width=10.0,
        upstream_slope=2.5,
        downstream_slope=2.0,
        axis_length=300.0,
        foundation_elevation=100.0,
        crest_elevation=180.0,
        cushion_layer_top_thickness=1.0,
        cushion_layer_bottom_thickness=3.0,
        transition_layer_top_thickness=3.0,
        transition_layer_bottom_thickness=6.0,
        bench_count=0,
        bench_elevations=(),
        bench_width=5.0,
        secondary_rockfill_points=(
            (25, 160),
            (50, 160),
            (80, 120),
            (100, 120),
        ),
    )
