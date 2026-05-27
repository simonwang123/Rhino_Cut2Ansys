from collections import Counter
from dataclasses import asdict

import pytest

from dam_blocking.params import DamParameters, default_parameters
from dam_blocking.quad_mesh import (
    build_construction_cut_layout,
    generate_section_blocks,
)
from dam_blocking.section import build_section_model


def test_generate_section_blocks_are_positive_area_quads():
    blocks = generate_section_blocks(default_parameters())
    assert blocks
    assert all(len(block.vertices) == 4 for block in blocks)
    assert all(block.area > 1e-6 for block in blocks)
    assert {block.material for block in blocks} >= {
        "cushion",
        "transition",
        "main_rockfill",
        "secondary_rockfill",
    }


def test_no_edge_is_owned_by_more_than_two_blocks():
    blocks = generate_section_blocks(default_parameters())
    counts = Counter(edge for block in blocks for edge in block.edge_keys())
    assert max(counts.values()) <= 2


def test_block_ids_are_stable_and_sequential():
    blocks = generate_section_blocks(default_parameters())
    assert [block.block_id for block in blocks] == list(range(1, len(blocks) + 1))


def test_construction_cut_rejects_benches():
    params = DamParameters(
        **{
            **asdict(default_parameters()),
            "bench_count": 1,
            "bench_elevations": (140.0,),
        }
    )
    with pytest.raises(ValueError, match="does not support benches"):
        generate_section_blocks(params)


def test_secondary_top_length_sets_secondary_segment_count():
    model = build_section_model(default_parameters())
    layout = build_construction_cut_layout(model)
    assert layout.n_secondary == 2


def test_layer_lines_near_secondary_elevations_are_removed():
    params = DamParameters(
        **{
            **asdict(default_parameters()),
            "secondary_rockfill_points": (
                (25.0, 161.0),
                (45.0, 161.0),
                (95.0, 121.0),
                (75.0, 121.0),
            ),
        }
    )
    layout = build_construction_cut_layout(build_section_model(params))
    assert 161.0 in layout.elevations
    assert 121.0 in layout.elevations
    assert 160.0 not in layout.elevations
    assert 120.0 not in layout.elevations


def test_non_horizontal_secondary_top_or_bottom_errors():
    params = DamParameters(
        **{
            **asdict(default_parameters()),
            "secondary_rockfill_points": (
                (25.0, 160.0),
                (50.0, 159.0),
                (80.0, 120.0),
                (100.0, 120.0),
            ),
        }
    )
    with pytest.raises(ValueError, match="horizontal top and bottom"):
        generate_section_blocks(params)


def test_downstream_secondary_right_edge_has_no_right_column():
    params = DamParameters(
        **{
            **asdict(default_parameters()),
            "secondary_rockfill_points": (
                (25.0, 160.0),
                (50.0, 160.0),
                (80.0, 120.0),
                (130.0, 120.0),
            ),
        }
    )
    layout = build_construction_cut_layout(build_section_model(params))
    assert layout.right_side_is_downstream is True


def test_internal_secondary_right_edge_creates_right_main_column():
    params = default_parameters()
    model = build_section_model(params)
    layout = build_construction_cut_layout(model)
    blocks = generate_section_blocks(params)
    assert layout.right_side_is_downstream is False

    top_z = 150.0
    bottom_z = 140.0
    right_column_blocks = [
        block
        for block in blocks
        if block.material == "main_rockfill"
        and abs(block.vertices[0].z - top_z) < params.tolerance
        and abs(block.vertices[2].z - bottom_z) < params.tolerance
        and abs(block.vertices[0].x - layout.cut_x(top_z, layout.n_total)) < params.tolerance
        and abs(block.vertices[1].x - model.downstream_x(top_z)) < params.tolerance
    ]
    assert len(right_column_blocks) == 1


def test_cushion_and_transition_blocks_follow_true_boundaries():
    params = default_parameters()
    model = build_section_model(params)
    blocks = generate_section_blocks(params)
    for block in blocks:
        top_left, top_right, bottom_right, bottom_left = block.vertices
        if block.material == "cushion":
            assert abs(top_left.x - model.upstream_x(top_left.z)) < params.tolerance
            assert abs(bottom_left.x - model.upstream_x(bottom_left.z)) < params.tolerance
            assert abs(top_right.x - model.cushion_boundary_x(top_right.z)) < params.tolerance
            assert abs(bottom_right.x - model.cushion_boundary_x(bottom_right.z)) < params.tolerance
        if block.material == "transition":
            assert abs(top_left.x - model.cushion_boundary_x(top_left.z)) < params.tolerance
            assert abs(bottom_left.x - model.cushion_boundary_x(bottom_left.z)) < params.tolerance
            assert abs(top_right.x - model.transition_boundary_x(top_right.z)) < params.tolerance
            assert abs(bottom_right.x - model.transition_boundary_x(bottom_right.z)) < params.tolerance
