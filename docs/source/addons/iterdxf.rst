.. _iterdxf:

.. module:: ezdxf.addons.iterdxf

iterdxf
=======

This add-on iterates over the entities of the modelspace of really big DXF files
which do not fit into memory. The iterator loads only one entity at a time.
Only ASCII DXF files are supported.

The entities are regular :class:`~ezdxf.entities.DXFGraphic` objects without an
assigned document. Add simple entities to another document with the
:meth:`~ezdxf.layouts.BaseLayout.add_foreign_entity` method. Entities with
dependencies on the BLOCKS or OBJECTS section like INSERT are not supported,
use the :mod:`~ezdxf.addons.importer` add-on for these entities. The layer
attribute is preserved, all other resources are removed.

The next example splits up a big DXF file into several separated DXF files,
each file contains only LINE, TEXT or POLYLINE entities:

.. code-block:: Python

    from ezdxf.addons import iterdxf

    doc = iterdxf.opendxf('big.dxf')
    line_exporter = doc.export('line.dxf')
    text_exporter = doc.export('text.dxf')
    polyline_exporter = doc.export('polyline.dxf')
    try:
        for entity in doc.modelspace():
            if entity.dxftype() == 'LINE':
                line_exporter.write(entity)
            elif entity.dxftype() == 'TEXT':
                text_exporter.write(entity)
            elif entity.dxftype() == 'POLYLINE':
                polyline_exporter.write(entity)
    finally:
        line_exporter.close()
        text_exporter.close()
        polyline_exporter.close()
        doc.close()

Supported DXF types:

3DFACE, ARC, ATTDEF, ATTRIB, CIRCLE, DIMENSION, ELLIPSE, HATCH, HELIX, IMAGE, INSERT,
LEADER, LINE, LWPOLYLINE, MESH, MLEADER, MLINE, MTEXT, POINT, POLYLINE, RAY, SEQEND,
SHAPE, SOLID, SPLINE, TEXT, TRACE, VERTEX, WIPEOUT, XLINE

The :meth:`~ezdxf.layouts.BaseLayout.add_foreign_entity` method adds simple
entities to a new document, see its documentation for all supported types:

.. code-block:: Python

    newdoc = ezdxf.new()
    msp = newdoc.modelspace()
    # line is an entity from a big source file
    msp.add_foreign_entity(line)
    # and so on ...
    msp.add_foreign_entity(lwpolyline)
    msp.add_foreign_entity(mesh)

The dxftype of POLYFACE and POLYMESH entities is POLYLINE. Transfer these
entities into a new document by the :class:`MeshTransformer` class:

.. code-block:: Python

    from ezdxf.render import MeshTransformer

    # mesh is a MESH entity from a big source file
    t = MeshTransformer.from_mesh(mesh)
    # create a new MESH entity from MeshTransformer
    t.render(msp)

    # polyface is a POLYLINE entity with polyface faces from a big source file
    t = MeshTransformer.from_polyface(polyface)
    # create a new POLYMESH entity from MeshTransformer
    t.render_polyface(msp)

Another way to import entities from a big source file into new DXF documents is
to split the big file into smaller parts and use the
:class:`~ezdxf.addons.importer.Importer` add-on for a safer entity import.

.. autofunction:: opendxf

.. autofunction:: modelspace

.. autofunction:: single_pass_modelspace

.. class:: IterDXF

    .. automethod:: export

    .. automethod:: modelspace

    .. automethod:: close


.. class:: IterDXFWriter

    .. automethod:: write

    .. automethod:: close