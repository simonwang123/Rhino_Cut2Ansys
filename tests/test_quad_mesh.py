from collections import Counter

from dam_blocking.params import default_parameters
from dam_blocking.quad_mesh import generate_section_blocks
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


def test_bench_control_points_are_mesh_vertices():
    params = default_parameters()
    model = build_section_model(params)
    blocks = generate_section_blocks(params)
    mesh_points = {point.rounded() for block in blocks for point in block.vertices}
    for bench in model.benches:
        assert bench.inner_point.rounded() in mesh_points
        assert bench.outer_point.rounded() in mesh_points


def test_no_edge_is_owned_by_more_than_two_blocks():
    blocks = generate_section_blocks(default_parameters())
    counts = Counter(edge for block in blocks for edge in block.edge_keys())
    assert max(counts.values()) <= 2


def test_block_ids_are_stable_and_sequential():
    blocks = generate_section_blocks(default_parameters())
    assert [block.block_id for block in blocks] == list(range(1, len(blocks) + 1))
