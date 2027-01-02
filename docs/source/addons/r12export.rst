.. _r12export_addon:

.. module:: ezdxf.addons.r12export

R12 Export
==========

.. versionadded:: 1.1

This add-on exports a DXF document as DXF R12 (AC1009) without modifying the source
document. The add-on converts complex entity types into DXF primitives that DXF R12
supports.

The add-on creates simple files as input for other software, such as laser cutters. The
results are not intended for editing in a CAD application. Use the ODA File Converter to
create DXF R12 files for editing.

Usage
-----

.. code-block:: Python

    import ezdxf
    from ezdxf.addons import r12export

    doc = ezdxf.readfile("any.dxf")
    r12export.saveas(doc, "r12.dxf")

The `max_sagitta` argument of the :func:`write`, :func:`saveas` and :func:`convert`
functions determines the accuracy of curve flattening for HELIX, SPLINE and ELLIPSE
entities. The default value is 0.01.

Set the `skip_invisible` argument to ``True`` to skip invisible entities. This
argument checks only the :attr:`~ezdxf.entities.DXFGraphic.dxf.invisible` attribute
of an entity. It has no effect on layers that are switched off or frozen. The add-on
exports the entities on these layers and keeps the layer state in the exported layer
table.

Converted Entity Types
----------------------

=============== ========================================
LWPOLYLINE      converted to 2D POLYLINE
MESH            converted to POLYLINE (polyface mesh)
SPLINE          flattened to 3D POLYLINE
HELIX           flattened to 3D POLYLINE
ELLIPSE         flattened to 3D POLYLINE
MTEXT           exploded into DXF primitives
LEADER          exploded into DXF primitives
MLEADER         exploded into DXF primitives
MULTILEADER     exploded into DXF primitives
MLINE           exploded into DXF primitives
HATCH           exploded into DXF primitives
MPOLYGON        exploded into DXF primitives
ACAD_TABLE      INSERT of the pre-rendered block content
=============== ========================================

If an entity type has no converter, the add-on exports the proxy graphic of the entity as
DXF primitives. If the entity has no proxy graphic, the add-on does not export the entity.

Limitations
-----------

- The explosion of MTEXT into DXF primitives is not perfect.
- Pattern rendering of complex HATCH entities has issues.
- Solid fill rendering of complex HATCH entities has issues.
- DXF R12 supports a single paperspace layout. The add-on exports the active paperspace
  layout only and skips additional paperspace layouts.
- ACAD_TABLE entities without pre-rendered block content are not exported.
- The add-on does not export XDATA in tables.
- DXF R12 does not support the :attr:`~ezdxf.entities.DXFGraphic.dxf.invisible`
  attribute. Invisible entities become visible. Set the `skip_invisible` argument
  to ``True`` to skip these entities.
- Invisible ATTRIB entities attached to a visible INSERT are exported. Use
  :attr:`~ezdxf.entities.Attrib.is_invisible` to keep them invisible in DXF R12.

ODA File Converter
------------------

The add-on does not require the ODA File Converter. The converter produces much better
results for files that you edit in a CAD application. The converter must be installed on
the system, see the :mod:`~ezdxf.addons.odafc` add-on.

.. code-block:: Python

    from ezdxf.addons import odafc

    odafc.convert("any.dxf", "r12.dxf", version="R12")


Functions
---------

.. autosummary::
    :nosignatures:

    write
    saveas
    convert

.. autofunction:: write

.. autofunction:: saveas

.. autofunction:: convert
