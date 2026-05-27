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
        brep = _block_to_brep(block, axis_length, rg)
        if brep is None or not brep.IsSolid:
            raise RuntimeError(f"Failed to create a closed Brep for block {block.block_id}.")
        layer_index = _ensure_layer(active_doc, f"DamBlocks::{block.material}")
        attributes = active_doc.CreateDefaultAttributes()
        attributes.Name = f"{block.material}_block_{block.block_id:04d}"
        attributes.LayerIndex = layer_index
        object_id = active_doc.Objects.AddBrep(brep, attributes)
        created.append(object_id)
    active_doc.Views.Redraw()
    return created


def _block_to_brep(block: Block2D, axis_length: float, rg):
    front = [rg.Point3d(point.x, 0.0, point.z) for point in block.vertices]
    back = [rg.Point3d(point.x, axis_length, point.z) for point in block.vertices]
    mesh = rg.Mesh()
    for point in front + back:
        mesh.Vertices.Add(point)
    mesh.Faces.AddFace(0, 1, 2, 3)
    mesh.Faces.AddFace(4, 7, 6, 5)
    mesh.Faces.AddFace(0, 4, 5, 1)
    mesh.Faces.AddFace(1, 5, 6, 2)
    mesh.Faces.AddFace(2, 6, 7, 3)
    mesh.Faces.AddFace(3, 7, 4, 0)
    mesh.Normals.ComputeNormals()
    mesh.Compact()
    return rg.Brep.CreateFromMesh(mesh, True)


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
