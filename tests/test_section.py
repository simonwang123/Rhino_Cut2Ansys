from dataclasses import asdict

import pytest

from dam_blocking.geometry import Point2D
from dam_blocking.params import DamParameters, default_parameters
from dam_blocking.section import build_section_model


def test_downstream_polyline_contains_bench_platforms():
    params = DamParameters(
        **{
            **asdict(default_parameters()),
            "bench_count": 3,
            "bench_elevations": (160.0, 140.0, 120.0),
            "secondary_rockfill_points": (
                (45.0, 150.0),
                (70.0, 150.0),
                (160.0, 110.0),
                (120.0, 110.0),
            ),
        }
    )
    model = build_section_model(params)
    assert len(model.benches) == 3
    assert model.downstream_polyline.points[0] == Point2D(10.0, 180.0)
    first = model.benches[0]
    assert first.inner_point == Point2D(50.0, 160.0)
    assert first.outer_point == Point2D(55.0, 160.0)
    assert model.downstream_polyline.point_on(first.inner_point)
    assert model.downstream_polyline.point_on(first.outer_point)


def test_secondary_right_edge_uses_downstream_polyline_when_both_points_are_on_it():
    params = DamParameters(
        **{
            **asdict(default_parameters()),
            "secondary_rockfill_points": (
                (20.0, 160.0),
                (50.0, 160.0),
                (130.0, 120.0),
                (40.0, 120.0),
            ),
        }
    )
    model = build_section_model(params)
    secondary = model.secondary_boundary
    assert secondary.right_edge_uses_downstream_polyline is True
    assert Point2D(50.0, 160.0) in secondary.polygon_points
    assert Point2D(130.0, 120.0) in secondary.polygon_points


def test_secondary_right_edge_is_straight_when_one_point_is_interior():
    model = build_section_model(default_parameters())
    assert model.secondary_boundary.right_edge_uses_downstream_polyline is False
    assert model.secondary_boundary.right_edge == (Point2D(50.0, 160.0), Point2D(100.0, 120.0))


def test_secondary_straight_right_edge_crossing_downstream_boundary_errors():
    params = DamParameters(
        **{
            **asdict(default_parameters()),
            "secondary_rockfill_points": (
                (40.0, 150.0),
                (70.0, 150.0),
                (180.0, 110.0),
                (120.0, 110.0),
            ),
        }
    )
    with pytest.raises(ValueError, match="intersects|inside"):
        build_section_model(params)
