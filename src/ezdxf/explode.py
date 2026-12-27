# Copyright (c) 2020-2026, Manfred Moitzi
# License: MIT License
"""Tools to explode DXF entities into DXF primitives.

The functions :func:`virtual_block_reference_entities` and
:func:`virtual_boundary_path_entities` return virtual entities, which are not
stored in the entity database and not assigned to any layout. The functions
:func:`explode_block_reference` and :func:`explode_entity` add the primitives to
a target layout and delete the source entity.

The functions :func:`explode_block_reference` and
:func:`virtual_block_reference_entities` do not apply the clipping path of the
XCLIP command, therefore clipped parts of block references stay visible.

"""
from __future__ import annotations
import logging
from typing import TYPE_CHECKING, Iterable, Callable, cast
from ezdxf.lldxf import const
from ezdxf.entities import factory
from ezdxf.entities.boundary_paths import (
    PolylinePath,
    EdgePath,
    LineEdge,
    ArcEdge,
    EllipseEdge,
    SplineEdge,
)
from ezdxf.math import OCS, Vec3, ABS_TOL
from ezdxf.math.transformtools import (
    NonUniformScalingError,
    InsertTransformationError,
)
from ezdxf.query import EntityQuery
from ezdxf.entities.copy import default_copy, CopyNotSupported

if TYPE_CHECKING:
    from ezdxf.entities import DXFGraphic, Insert, Attrib, Text, Dimension
    from ezdxf.entities.polygon import DXFPolygon
    from ezdxf.layouts import BaseLayout

logger = logging.getLogger("ezdxf")

__all__ = [
    "virtual_block_reference_entities",
    "virtual_boundary_path_entities",
    "explode_block_reference",
    "explode_entity",
    "attrib_to_text",
]


def default_logging_callback(entity, reason):
    """Default callback for skipped entities, logs the reason at DEBUG level.

    Args:
        entity: original and untransformed DXF entity
        reason: explains why the entity was skipped

    """
    logger.debug(
        f'(Virtual Block Reference Entities) Ignoring {str(entity)}: "{reason}"'
    )


def explode_block_reference(
    block_ref: Insert,
    target_layout: BaseLayout,
    *,
    redraw_order=False,
    copy_strategy=default_copy,
) -> EntityQuery:
    """Explode the block reference (INSERT) `block_ref` into DXF primitives.

    The function transforms the block content to the location of `block_ref` in
    the :ref:`WCS`. The transformation applies the DXF attributes `insert`,
    `extrusion` and `rotation`, and the scale factors `xscale`, `yscale` and
    `zscale`. The function adds the primitives to `target_layout` and deletes
    `block_ref` from its layout or from the entity database.

    The function converts attached ATTRIB entities into TEXT entities, like the
    BURST command of the AutoCAD Express Tools. It also expands a MINSERT
    entity into its grid of block references.

    The function does not apply the clipping path of the XCLIP command, and it
    returns all entities without clipping.

    Args:
        block_ref: block reference (INSERT) entity
        target_layout: explicit target layout for the exploded DXF entities
        redraw_order: create entities in ascending redraw order if ``True``
        copy_strategy: customizable copy strategy

    Returns:
        :class:`~ezdxf.query.EntityQuery` container of all exploded DXF entities

    Raises:
        DXFStructureError: `target_layout` is ``None``, `block_ref` is not
            assigned to a DXF document, or the block definition does not exist

    .. warning::

        **Non-uniform scaling** can create incorrect results for text entities
        (TEXT, MTEXT, ATTRIB) and some other entities.

    (internal API)

    """
    if target_layout is None:
        raise const.DXFStructureError("Target layout is None.")

    if block_ref.doc is None:
        raise const.DXFStructureError(
            "Block reference has to be assigned to a DXF document."
        )

    def _explode_single_block_ref(block_ref: Insert) -> None:
        for entity in virtual_block_reference_entities(
            block_ref, redraw_order=redraw_order, copy_strategy=copy_strategy
        ):
            # A virtual DIMENSION entity carries its own geometry in the WCS.
            # Binding it to the document creates the geometry block in the OCS
            # of the DIMENSION entity, see Dimension.post_bind_hook().
            # Rendering such an entity again discards the OCS and creates wrong
            # geometry for mirrored and 3D block references. Therefore only
            # DIMENSION entities without any geometry need rendering:
            dimension_to_render: Dimension | None = None
            if entity.dxftype() == "DIMENSION":
                dimension = cast("Dimension", entity)
                if not dimension.virtual_block_content:
                    dimension_to_render = dimension
            target_layout.add_entity(entity)
            if dimension_to_render is not None:
                dimension_to_render.render()
            entities.append(entity)

        # Convert attached ATTRIB entities to TEXT entities:
        # This is the behavior of the BURST command of the AutoCAD Express Tools
        for attrib in block_ref.attribs:
            # Attached ATTRIB entities are already located in the WCS
            text = attrib_to_text(attrib)
            target_layout.add_entity(text)
            entities.append(text)

    entitydb = block_ref.doc.entitydb
    assert (
        entitydb is not None
    ), "Exploding a block reference requires an entity database."

    entities: list[DXFGraphic] = []
    if block_ref.mcount > 1:
        for virtual_insert in block_ref.multi_insert():
            _explode_single_block_ref(virtual_insert)
    else:
        _explode_single_block_ref(block_ref)

    source_layout = block_ref.get_layout()
    if source_layout is not None:
        # Remove and destroy exploded INSERT if assigned to a layout
        source_layout.delete_entity(block_ref)
    else:
        entitydb.delete_entity(block_ref)
    return EntityQuery(entities)


IGNORE_FROM_ATTRIB = {
    "version",
    "prompt",
    "tag",
    "flags",
    "field_length",
    "lock_position",
    "attribute_type",
}


def attrib_to_text(attrib: Attrib) -> Text:
    """Convert the ATTRIB entity `attrib` into a TEXT entity.

    The function drops the DXF attributes which TEXT entities do not support.
    The new TEXT entity has the same DXF handle as `attrib` and replaces it in
    the entity database, if `attrib` is bound to a document. The block reference
    owns `attrib` and stores it outside of any layout, therefore the function
    does not delete the ATTRIB entity from a layout.

    Args:
        attrib: ATTRIB entity to convert

    Returns:
        TEXT entity with the content of the ATTRIB entity

    (internal API)

    """
    dxfattribs = attrib.dxfattribs(drop=IGNORE_FROM_ATTRIB)
    # ATTRIB has same owner as INSERT but does not reside in any EntitySpace()
    # and must not deleted from any layout.
    # New TEXT entity has same handle as the replaced ATTRIB entity and replaces
    # the ATTRIB entity in the database.
    text = factory.new("TEXT", dxfattribs=dxfattribs)
    if attrib.doc:
        factory.bind(text, attrib.doc)
    return cast("Text", text)


def virtual_block_reference_entities(
    block_ref: Insert,
    *,
    skipped_entity_callback: Callable[[DXFGraphic, str], None] | None = None,
    redraw_order=False,
    copy_strategy=default_copy,
) -> Iterable[DXFGraphic]:
    """Yields the virtual parts of the block reference (INSERT) `block_ref`.

    Use this function to examine the block content without exploding the block
    reference. The yielded entities are located at the exploded positions, but
    they are not stored in the entity database, have no handle and are not
    assigned to any layout.

    The function calls `skipped_entity_callback` for every entity which it
    cannot process. The callback signature is
    :code:`skipped_entity_callback(entity: DXFGraphic, reason: str)`. The
    `entity` argument is the original and untransformed entity of the block
    definition, and `reason` is a string which explains why the entity was
    skipped.

    The function does not apply the clipping path of the XCLIP command, and it
    yields all entities without clipping.

    Args:
        block_ref: block reference (INSERT) entity
        skipped_entity_callback: called when the function cannot transform an
            entity and skips it, the default callback logs the reason at
            DEBUG level
        redraw_order: yield entities in ascending redraw order if ``True``
        copy_strategy: customizable copy strategy

    Yields:
        virtual DXF entities at the location of `block_ref` in the :ref:`WCS`

    Raises:
        DXFStructureError: the block definition of `block_ref` does not exist

    .. warning::

        **Non-uniform scaling** can create incorrect results for text entities
        (TEXT, MTEXT, ATTRIB) and some other entities.

    (internal API)

    """
    assert block_ref.dxftype() == "INSERT"
    from ezdxf.entities import Dimension, Ellipse, MultiLeader

    skipped_entity_callback = skipped_entity_callback or default_logging_callback

    def disassemble(layout: BaseLayout) -> Iterable[DXFGraphic]:
        for entity in layout.entities_in_redraw_order() if redraw_order else layout:
            # Do not explode ATTDEF entities. Already available in Insert.attribs
            if entity.dxftype() == "ATTDEF":
                continue
            try:
                copy = entity.copy(copy_strategy=copy_strategy)
            except CopyNotSupported:
                if hasattr(entity, "virtual_entities"):
                    yield from entity.virtual_entities()
                else:
                    skipped_entity_callback(entity, "non copyable")
            else:
                if hasattr(copy, "remove_association"):
                    copy.remove_association()
                yield copy

    def transform(entities):
        for entity in entities:
            try:
                entity.transform(m)
            except NotImplementedError:
                skipped_entity_callback(entity, "non transformable")
            except NonUniformScalingError:
                dxftype = entity.dxftype()
                if dxftype in {"ARC", "CIRCLE"}:
                    if abs(entity.dxf.radius) > ABS_TOL:
                        yield Ellipse.from_arc(entity).transform(m)
                    else:
                        skipped_entity_callback(
                            entity, f"Invalid radius in entity {str(entity)}."
                        )
                elif dxftype in {"LWPOLYLINE", "POLYLINE"}:  # has arcs
                    yield from transform(entity.virtual_entities())
                elif isinstance(entity, (Dimension, MultiLeader)):
                    # The entity can not represent the scaling, yield the graphical
                    # representation instead.
                    yield from transform(entity.virtual_entities())
                else:
                    skipped_entity_callback(entity, "unsupported non-uniform scaling")
            except InsertTransformationError:
                # INSERT entity can not be represented in the target coordinate
                # system defined by transformation matrix `m`.
                # A MINSERT whose row/column spacing is no longer orthogonal
                # (for example a non-uniform scaling of a rotated grid) is
                # expanded into single INSERT entities first. Each of them can
                # still represent its own placement. Otherwise yield the
                # transformed sub-entities of the INSERT entity.
                if entity.dxftype() == "INSERT" and entity.mcount > 1:
                    # Each virtual INSERT has mcount == 1, so this call does
                    # not expand the grid again.
                    yield from transform(entity.multi_insert())
                else:
                    yield from transform(
                        virtual_block_reference_entities(
                            entity, skipped_entity_callback=skipped_entity_callback
                        )
                    )
            else:
                yield entity

    m = block_ref.matrix44()
    block_layout = block_ref.block()
    if block_layout is None:
        raise const.DXFStructureError(
            f'Required block definition for "{block_ref.dxf.name}" does not exist.'
        )

    yield from transform(disassemble(block_layout))


EXCLUDE_FROM_EXPLODE = {"POINT"}


def explode_entity(
    entity: DXFGraphic, target_layout: BaseLayout | None = None
) -> EntityQuery:
    """Explode the entity `entity` into DXF primitives.

    The function adds the DXF parts to `target_layout` and deletes `entity`
    from its layout. If `target_layout` is ``None``, the function uses the
    layout of `entity` as target layout.

    Args:
        entity: DXF entity to explode, requires a :meth:`virtual_entities()`
            method
        target_layout: target layout for the DXF parts, ``None`` uses the
            layout of `entity`

    Returns:
        :class:`~ezdxf.query.EntityQuery` container of all DXF parts

    Raises:
        DXFTypeError: `entity` cannot be exploded, like POINT entities
        DXFStructureError: `entity` is not assigned to a DXF document, the
            document has no entity database, or `target_layout` is unknown

    (internal API)

    """
    dxftype = entity.dxftype()
    virtual_entities = getattr(entity, "virtual_entities")
    if virtual_entities is None or dxftype in EXCLUDE_FROM_EXPLODE:
        raise const.DXFTypeError(f"Can not explode entity {dxftype}.")

    if entity.doc is None:
        raise const.DXFStructureError(
            f"{dxftype} has to be assigned to a DXF document."
        )

    entitydb = entity.doc.entitydb
    if entitydb is None:
        raise const.DXFStructureError(
            f"Exploding {dxftype} requires an entity database."
        )

    if target_layout is None:
        target_layout = entity.get_layout()
        if target_layout is None:
            raise const.DXFStructureError(
                f"{dxftype} without layout assignment, specify target layout."
            )

    entities = []
    for e in virtual_entities():
        target_layout.add_entity(e)
        entities.append(e)

    source_layout = entity.get_layout()
    if source_layout is not None:
        source_layout.delete_entity(entity)
    else:
        entitydb.delete_entity(entity)
    return EntityQuery(entities)


def virtual_boundary_path_entities(
    polygon: DXFPolygon,
) -> list[list[DXFGraphic]]:
    """Returns the virtual boundary paths of the polygon entity `polygon`.

    The result is a list of boundary paths. Each boundary path is a list of DXF
    entities at the location of `polygon`:

    - a polyline path becomes one LWPOLYLINE entity
    - an edge path becomes LINE, ARC, ELLIPSE and SPLINE entities

    The entities are not stored in the entity database, have no handle and are
    not assigned to any layout.

    Args:
        polygon: boundary path based entity, like HATCH or MPOLYGON

    Returns:
        list of boundary path entity lists

    (internal API)

    """
    from ezdxf.entities import LWPolyline

    def polyline():
        p = LWPolyline.new(dxfattribs=dict(graphic_attribs))
        p.append_formatted_vertices(path.vertices, format="xyb")
        p.dxf.extrusion = ocs.uz
        p.dxf.elevation = elevation
        p.closed = path.is_closed
        return p

    graphic_attribs = polygon.graphic_properties()
    elevation = float(polygon.dxf.elevation.z)
    ocs = polygon.ocs()
    entities = []
    for path in polygon.paths:
        if isinstance(path, PolylinePath):
            entities.append([polyline()])
        elif isinstance(path, EdgePath):
            entities.append(
                _virtual_edge_path(path, dict(graphic_attribs), ocs, elevation)
            )
    return entities


def _virtual_edge_path(
    path: EdgePath, dxfattribs, ocs: OCS, elevation: float
) -> list[DXFGraphic]:
    from ezdxf.entities import Line, Arc, Ellipse, Spline

    def pnt_to_wcs(v):
        return ocs.to_wcs(Vec3(v).replace(z=elevation))

    def dir_to_wcs(v):
        return ocs.to_wcs(v)

    edges: list[DXFGraphic] = []
    for edge in path.edges:
        attribs = dict(dxfattribs)
        if isinstance(edge, LineEdge):
            attribs["start"] = pnt_to_wcs(edge.start)
            attribs["end"] = pnt_to_wcs(edge.end)
            edges.append(Line.new(dxfattribs=attribs))
        elif isinstance(edge, ArcEdge):
            # ARC stores its OCS elevation in the z-axis of the center point.
            # The legacy elevation attribute is ignored and not exported.
            attribs["center"] = Vec3(edge.center).replace(z=elevation)
            attribs["radius"] = edge.radius
            # Arcs angles are always stored in counter-clockwise orientation
            # around the extrusion vector!
            attribs["start_angle"] = edge.start_angle
            attribs["end_angle"] = edge.end_angle
            attribs["extrusion"] = ocs.uz
            edges.append(Arc.new(dxfattribs=attribs))
        elif isinstance(edge, EllipseEdge):
            attribs["center"] = pnt_to_wcs(edge.center)
            attribs["major_axis"] = dir_to_wcs(edge.major_axis)
            attribs["ratio"] = edge.ratio
            # Ellipse angles are always stored in counter-clockwise orientation
            # around the extrusion vector!
            attribs["start_param"] = edge.start_param
            attribs["end_param"] = edge.end_param
            attribs["extrusion"] = ocs.uz
            edges.append(Ellipse.new(dxfattribs=attribs))
        elif isinstance(edge, SplineEdge):
            spline = Spline.new(dxfattribs=attribs)
            spline.dxf.degree = edge.degree
            spline.knots = edge.knot_values
            spline.control_points = [pnt_to_wcs(v) for v in edge.control_points]
            if edge.weights:
                spline.weights = edge.weights
            if edge.fit_points:
                spline.fit_points = [pnt_to_wcs(v) for v in edge.fit_points]
            if edge.start_tangent is not None:
                spline.dxf.start_tangent = dir_to_wcs(edge.start_tangent)
            if edge.end_tangent is not None:
                spline.dxf.end_tangent = dir_to_wcs(edge.end_tangent)
            edges.append(spline)
    return edges
