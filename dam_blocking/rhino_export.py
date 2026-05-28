from __future__ import annotations

from typing import Iterable

from .quad_mesh import Block2D


def create_rhino_breps(blocks: Iterable[Block2D], axis_length: float, doc=None) -> list[object]:
    """Create closed Rhino Breps by extruding each 2D quad along the Y axis.

    This function must be called inside Rhino 8 CPython, where RhinoCommon is
    available. The geometry core intentionally stays Rhino-free so it can be
    tested with ordinary pytest.
    """

    try:
        import Rhino.Geometry as rg
        import scriptcontext as sc
    except ImportError as exc:
        raise RuntimeError("create_rhino_breps must be run inside Rhino 8 CPython.") from exc

    active_doc = doc if doc is not None else sc.doc
    created: list[object] = []
    for block in blocks:
        try:
            brep = _block_to_brep(block, axis_length, rg)
        except ValueError as exc:
            raise RuntimeError(_block_error_message(block, str(exc))) from exc
        if brep is None or not brep.IsSolid:
            raise RuntimeError(_block_error_message(block, "Failed to create a closed Brep."))
        layer_index = _ensure_layer(active_doc, f"DamBlocks::{block.material}")
        attributes = active_doc.CreateDefaultAttributes()
        attributes.Name = f"{block.material}_block_{block.block_id:04d}"
        attributes.LayerIndex = layer_index
        object_id = active_doc.Objects.AddBrep(brep, attributes)
        created.append(object_id)
    active_doc.Views.Redraw()
    return created


def _block_to_brep(block: Block2D, axis_length: float, rg):
    vertices, faces = _extruded_prism_topology(block, axis_length)
    mesh = rg.Mesh()
    for x, y, z in vertices:
        mesh.Vertices.Add(rg.Point3d(x, y, z))
    for face in faces:
        _add_mesh_face(mesh, face)
    mesh.Normals.ComputeNormals()
    mesh.Compact()
    return rg.Brep.CreateFromMesh(mesh, True)


def _extruded_prism_topology(
    block: Block2D, axis_length: float, tolerance: float = 1e-6
) -> tuple[list[tuple[float, float, float]], list[tuple[int, ...]]]:
    profile = block.profile_points(tolerance)
    if block.profile_shape(tolerance) == "invalid":
        raise ValueError("Block profile must be a non-degenerate triangle or quadrilateral.")

    count = len(profile)
    vertices = [(point.x, 0.0, point.z) for point in profile]
    vertices.extend((point.x, axis_length, point.z) for point in profile)

    faces: list[tuple[int, ...]] = [
        tuple(range(count - 1, -1, -1)),
        tuple(range(count, 2 * count)),
    ]
    for index in range(count):
        nxt = (index + 1) % count
        faces.append((index, nxt, nxt + count, index + count))
    return vertices, faces


def _add_mesh_face(mesh, face: tuple[int, ...]) -> None:
    if len(face) == 3:
        mesh.Faces.AddFace(face[0], face[1], face[2])
        return
    if len(face) == 4:
        mesh.Faces.AddFace(face[0], face[1], face[2], face[3])
        return
    raise ValueError("Mesh faces must be triangles or quadrilaterals.")


def _block_error_message(block: Block2D, reason: str) -> str:
    vertices = ", ".join(f"({point.x:g}, {point.z:g})" for point in block.vertices)
    return (
        f"{reason} Block {block.block_id}, material={block.material}, "
        f"profile_shape={block.profile_shape()}, vertices=[{vertices}]"
    )


def _ensure_layer(doc, full_path: str) -> int:
    existing = doc.Layers.FindByFullPath(full_path, -1)
    if existing >= 0:
        return existing

    parent_index = -1
    parts = full_path.split("::")
    current_path = ""
    for part in parts:
        current_path = part if not current_path else f"{current_path}::{part}"
        existing = doc.Layers.FindByFullPath(current_path, -1)
        if existing >= 0:
            parent_index = existing
            continue
        import Rhino.DocObjects as rd

        layer = rd.Layer()
        layer.Name = part
        layer.ParentLayerId = doc.Layers[parent_index].Id if parent_index >= 0 else layer.ParentLayerId
        parent_index = doc.Layers.Add(layer)
    return parent_index
