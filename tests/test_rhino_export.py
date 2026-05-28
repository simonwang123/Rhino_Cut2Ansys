import pytest

from dam_blocking.geometry import Point2D
from dam_blocking.params import default_parameters
from dam_blocking.quad_mesh import Block2D, generate_section_blocks
from dam_blocking.rhino_export import _extruded_prism_topology


def test_default_right_wedge_block_is_triangular_profile():
    blocks = generate_section_blocks(default_parameters())
    block = blocks[30]
    assert block.block_id == 31
    assert block.material == "main_rockfill"
    assert block.profile_shape() == "triangle"
    assert block.profile_points() == (
        Point2D(50.0, 160.0),
        Point2D(70.0, 150.0),
        Point2D(62.5, 150.0),
    )


def test_adjacent_duplicate_points_form_triangle_profile():
    block = Block2D(
        1,
        "main_rockfill",
        (
            Point2D(0.0, 10.0),
            Point2D(0.0, 10.0),
            Point2D(10.0, 0.0),
            Point2D(0.0, 0.0),
        ),
    )
    assert block.profile_shape() == "triangle"
    assert len(block.profile_points()) == 3


def test_quadrilateral_topology_has_eight_vertices_and_six_faces():
    block = Block2D(
        1,
        "main_rockfill",
        (
            Point2D(0.0, 10.0),
            Point2D(10.0, 10.0),
            Point2D(10.0, 0.0),
            Point2D(0.0, 0.0),
        ),
    )
    vertices, faces = _extruded_prism_topology(block, 300.0)
    assert len(vertices) == 8
    assert len(faces) == 6
    assert all(len(face) == 4 for face in faces)
    assert_oriented_edges_are_paired(faces)


def test_triangle_topology_has_six_vertices_and_five_faces():
    block = Block2D(
        1,
        "main_rockfill",
        (
            Point2D(0.0, 10.0),
            Point2D(0.0, 10.0),
            Point2D(10.0, 0.0),
            Point2D(0.0, 0.0),
        ),
    )
    vertices, faces = _extruded_prism_topology(block, 300.0)
    assert len(vertices) == 6
    assert len(faces) == 5
    assert [len(face) for face in faces] == [3, 3, 4, 4, 4]
    assert_oriented_edges_are_paired(faces)


def test_default_first_block_topology_has_oriented_edge_pairs():
    block = generate_section_blocks(default_parameters())[0]
    vertices, faces = _extruded_prism_topology(block, 300.0)
    assert len(vertices) == 8
    assert block.profile_shape() == "quadrilateral"
    assert_oriented_edges_are_paired(faces)


def test_invalid_profile_topology_errors():
    block = Block2D(
        1,
        "main_rockfill",
        (
            Point2D(0.0, 0.0),
            Point2D(0.0, 0.0),
            Point2D(10.0, 0.0),
            Point2D(10.0, 0.0),
        ),
    )
    with pytest.raises(ValueError, match="non-degenerate"):
        _extruded_prism_topology(block, 300.0)


def assert_oriented_edges_are_paired(faces):
    directed_edges = []
    for face in faces:
        for index, start in enumerate(face):
            end = face[(index + 1) % len(face)]
            directed_edges.append((start, end))

    for start, end in directed_edges:
        assert directed_edges.count((start, end)) == 1
        assert directed_edges.count((end, start)) == 1
