
.. module:: ezdxf.math.triangulation

.. _math_triangulation:

Triangulation
=============

Triangulation module: :mod:`ezdxf.math.triangulation`

The module provides the Mapbox Earcut triangulation for 2D polygons and flat
3D polygons. Both functions support holes and Steiner points that consist of
a single point. A hole with two points is invalid.

.. autofunction:: mapbox_earcut_2d

.. autofunction:: mapbox_earcut_3d
