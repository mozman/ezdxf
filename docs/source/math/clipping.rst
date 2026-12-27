
.. module:: ezdxf.math.clipping

.. _math_clipping:

Clipping
========

The :mod:`ezdxf.math.clipping` module provides 2D clipping objects for
lines, polylines, and polygons.

All tolerances are absolute distances in drawing units. The clipping
objects validate input points and raise :class:`ValueError` for non-finite
coordinates. Point tests and clipping operations count the clipping boundary
as inside. The `abs_tol` argument expands the clipping boundary outward.
Convex and rectangle clippers expand their half-planes. Concave and inverted
clippers expand each edge outward with miter joins.

.. autofunction:: greiner_hormann_union

.. autofunction:: greiner_hormann_difference

.. autofunction:: greiner_hormann_intersection

.. autoclass:: ConvexClippingPolygon2d

    .. automethod:: clip_polygon

    .. automethod:: clip_polyline

    .. automethod:: clip_line

    .. automethod:: is_inside

.. autoclass:: ClippingRect2d

    .. automethod:: clip_polygon

    .. automethod:: clip_polyline

    .. automethod:: clip_line

    .. automethod:: is_inside

.. autoclass:: ConcaveClippingPolygon2d

    .. automethod:: clip_polygon

    .. automethod:: clip_polyline

    .. automethod:: clip_line

    .. automethod:: is_inside

.. autoclass:: InvertedClippingPolygon2d

    .. automethod:: clip_polygon

    .. automethod:: clip_polyline

    .. automethod:: clip_line

    .. automethod:: is_inside

.. autoclass:: CohenSutherlandLineClipping2d

    .. automethod:: clip_line

    .. automethod:: encode
