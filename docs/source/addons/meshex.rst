.. module:: ezdxf.addons.meshex

.. _meshex:

MeshExchange
============

The :mod:`ezdxf.addons.meshex` module exchanges meshes with other tools in
these file formats:

    - `STL`_: import and export; supports only triangular faces
    - `OFF`_: import and export; supports ngons as faces and is more compact
      than STL
    - `OBJ`_: import and export; supports ngons as faces and can contain
      multiple meshes in one file
    - `PLY`_: export only; supports ngons as faces
    - `OpenSCAD`_: export as `polyhedron`_; supports ngons as faces
    - `IFC4`_: export only; supports ngons as faces

The source or target object is always a :class:`~ezdxf.render.MeshBuilder`
instance, and the supported features are limited by this class. The module
exchanges only vertices and faces. It discards colors, textures, and explicit
face and vertex normals.

.. note::

    This add-on does not replace a complete file format interface. It provides
    a basic interface for exchanging meshes with other tools such as
    `OpenSCAD`_ or `MeshLab`_.

.. warning::

    Meshes created by the :mod:`ezdxf.addons.pycsg` add-on can be unsuitable
    for export because they often violate the vertex-to-vertex rule:
    a vertex of a face cannot lie on the edge of another face. This limitation
    is one reason for this add-on, which provides an interface to `OpenSCAD`_.

Example for an STL to DXF converter:

.. code-block:: Python

    import sys
    import ezdxf
    from ezdxf.addons import meshex

    try:
        mesh = meshex.stl_readfile("your.stl")
    except (meshex.ParsingError, IOError) as e:
        print(str(e))
        sys.exit(1)

    doc = ezdxf.new()
    mesh.render_mesh(doc.modelspace())
    doc.saveas("your.dxf")

.. seealso::

    Example script `meshex_export.py`_ at github.

Import
------

.. autofunction:: stl_readfile

.. autofunction:: stl_loads

.. autofunction:: stl_loadb

.. autofunction:: off_readfile

.. autofunction:: off_loads

.. autofunction:: obj_readfile

.. autofunction:: obj_loads

Export
------

.. autofunction:: stl_dumps

.. autofunction:: stl_dumpb

.. autofunction:: off_dumps

.. autofunction:: obj_dumps

.. autofunction:: ply_dumpb

.. autofunction:: scad_dumps

.. autofunction:: ifc4_dumps

.. autofunction:: export_ifcZIP

.. autoclass:: IfcEntityType

    .. attribute::  POLYGON_FACE_SET

        "SurfaceModel" representation usable for open or closed surfaces.

    .. attribute::  CLOSED_SHELL

        "Brep" representation usable for closed surfaces.

    .. attribute::  OPEN_SHELL

        "SurfaceModel" representation usable for open surfaces.

.. _OpenSCAD: https://openscad.org/index.html
.. _MeshLab: https://www.meshlab.net
.. _STL: https://en.wikipedia.org/wiki/STL_(file_format)
.. _OFF: https://en.wikipedia.org/wiki/OFF_(file_format)
.. _OBJ: https://en.wikipedia.org/wiki/OBJ_(file_format)
.. _PLY: https://en.wikipedia.org/wiki/PLY_(file_format)
.. _polyhedron: https://en.wikibooks.org/wiki/OpenSCAD_User_Manual/Primitive_Solids#polyhedron
.. _IFC4: https://en.wikipedia.org/wiki/Industry_Foundation_Classes
.. _meshex_export.py: https://github.com/mozman/ezdxf/blob/master/examples/addons/meshex_export.py