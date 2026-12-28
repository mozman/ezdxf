.. _math_core:

Core
####

.. module:: ezdxf.math

Math core module: :mod:`ezdxf.math`

These are the core math functions and classes which should be imported from
:mod:`ezdxf.math`.

.. seealso::

    :ref:`precision_policy`


Utility Functions
=================

.. autosummary::
    :nosignatures:

    arc_angle_span_deg
    arc_angle_span_rad
    arc_chord_length
    arc_segment_count
    area
    circle_radius_3p
    closest_point
    decdeg2dms
    ellipse_param_span
    enclosing_angles
    has_matrix_2d_stretching
    has_matrix_3d_stretching
    np_area
    open_uniform_knot_vector
    required_knot_values
    sign
    uniform_knot_vector
    xround
    gps_to_world_mercator
    world_mercator_to_gps

.. autofunction:: closest_point

.. autofunction:: uniform_knot_vector

.. autofunction:: open_uniform_knot_vector

.. autofunction:: required_knot_values

.. autofunction:: xround

.. autofunction:: area

.. autofunction:: np_area

.. autofunction:: circle_radius_3p

.. autofunction:: arc_angle_span_deg

.. autofunction:: arc_angle_span_rad

.. autofunction:: arc_segment_count

.. autofunction:: arc_chord_length

.. autofunction:: ellipse_param_span

.. autofunction:: enclosing_angles

.. autofunction:: decdeg2dms

.. autofunction:: sign

.. autofunction:: has_matrix_2d_stretching

.. autofunction:: has_matrix_3d_stretching

.. autofunction:: gps_to_world_mercator

.. autofunction:: world_mercator_to_gps

.. _bulge_related_functions:

Bulge Related Functions
=======================

.. autosummary::
    :nosignatures:

    arc_to_bulge
    bulge_3_points
    bulge_center
    bulge_radius
    bulge_to_arc
    bulge_from_radius_and_chord
    bulge_from_arc_angle

.. seealso::

    Description of the :ref:`bulge value`.

.. autofunction:: arc_to_bulge

.. autofunction:: bulge_3_points

.. autofunction:: bulge_center

.. autofunction:: bulge_radius

.. autofunction:: bulge_to_arc

.. autofunction:: bulge_from_radius_and_chord

.. autofunction:: bulge_from_arc_angle

2D Graphic Functions
====================

.. autosummary::
    :nosignatures:

    convex_hull_2d
    distance_point_line_2d
    intersect_polylines_2d
    intersection_line_line_2d
    is_axes_aligned_rectangle_2d
    is_convex_polygon_2d
    is_point_in_polygon_2d
    is_point_left_of_line
    is_point_on_line_2d
    offset_vertices_2d
    point_to_line_relation
    rytz_axis_construction


.. autofunction:: convex_hull_2d

.. autofunction:: distance_point_line_2d

.. autofunction:: intersect_polylines_2d

.. autofunction:: intersection_line_line_2d

.. autofunction:: is_axes_aligned_rectangle_2d

.. autofunction:: is_convex_polygon_2d

.. autofunction:: is_point_in_polygon_2d

.. autofunction:: is_point_left_of_line

.. autofunction:: is_point_on_line_2d

.. autofunction:: offset_vertices_2d

.. code-block:: Python

    source = [(0, 0), (3, 0), (3, 3), (0, 3)]
    result = list(offset_vertices_2d(source, offset=0.5, closed=True))

.. image:: gfx/offset_vertices_2d_1.png

The following example shows a closed collinear shape. The result contains two
additional vertices, and the first vertex has an unexpected location:

.. code-block:: Python

    source = [(0, 0), (0, 1), (0, 2), (0, 3)]
    result = list(offset_vertices_2d(source, offset=0.5, closed=True))

.. image:: gfx/offset_vertices_2d_2.png

.. autofunction:: point_to_line_relation

.. autofunction:: rytz_axis_construction

3D Graphic Functions
====================

.. autosummary::
    :nosignatures:

    BarycentricCoordinates
    basic_transformation
    bending_angle
    best_fit_normal
    bezier_to_bspline
    chord_length
    closed_uniform_bspline
    create_t_vector
    cubic_bezier_arc_parameters
    cubic_bezier_bbox
    cubic_bezier_from_3p
    cubic_bezier_from_arc
    cubic_bezier_from_ellipse
    cubic_bezier_interpolation
    distance_point_line_3d
    estimate_end_tangent_magnitude
    estimate_tangents
    fit_points_to_cad_cv
    fit_points_to_cubic_bezier
    global_bspline_interpolation
    have_bezier_curves_g1_continuity
    inscribe_circle_tangent_length
    intersect_polylines_3d
    intersection_line_line_3d
    intersection_line_polygon_3d
    intersection_ray_cubic_bezier_2d
    intersection_ray_polygon_3d
    intersection_ray_ray_3d
    is_face_normal_pointing_outwards
    is_planar_face
    is_vertex_order_ccw_3d
    linear_vertex_spacing
    local_cubic_bspline_interpolation
    normal_vector_3p
    open_uniform_bspline
    quadratic_bezier_bbox
    quadratic_bezier_from_3p
    quadratic_to_cubic_bezier
    rational_bspline_from_arc
    rational_bspline_from_ellipse
    reverse_bezier_curves
    safe_normal_vector
    spherical_envelope
    split_bezier
    split_polygon_by_plane
    subdivide_face
    subdivide_ngons
    tangents_cubic_bezier_interpolation

.. seealso::

    The free online book `3D Math Primer for Graphics and Game Development <https://gamemath.com/>`_
    is a very good resource for learning vector math and other graphic related topics,
    it is easy to read for beginners and especially targeted to programmers.

.. autoclass:: BarycentricCoordinates

.. autofunction:: basic_transformation

.. autofunction:: bending_angle

.. autofunction:: best_fit_normal

.. autofunction:: bezier_to_bspline

.. autofunction:: chord_length

.. autofunction:: closed_uniform_bspline

.. autofunction:: create_t_vector

.. autofunction:: cubic_bezier_arc_parameters

.. autofunction:: cubic_bezier_bbox

.. autofunction:: cubic_bezier_from_3p

.. autofunction:: cubic_bezier_from_arc

.. autofunction:: cubic_bezier_from_ellipse

.. autofunction:: cubic_bezier_interpolation

.. autofunction:: distance_point_line_3d

.. autofunction:: estimate_end_tangent_magnitude

.. autofunction:: estimate_tangents

.. autofunction:: fit_points_to_cad_cv

.. autofunction:: fit_points_to_cubic_bezier

.. autofunction:: global_bspline_interpolation

.. autofunction:: have_bezier_curves_g1_continuity

.. autofunction:: inscribe_circle_tangent_length

.. autofunction:: intersect_polylines_3d

.. autofunction:: intersection_line_line_3d

.. autofunction:: intersection_line_polygon_3d

.. autofunction:: intersection_ray_cubic_bezier_2d

.. autofunction:: intersection_ray_polygon_3d

.. autofunction:: intersection_ray_ray_3d

.. autofunction:: is_face_normal_pointing_outwards

.. autofunction:: is_planar_face

.. autofunction:: is_vertex_order_ccw_3d

.. autofunction:: linear_vertex_spacing

.. autofunction:: local_cubic_bspline_interpolation

.. autofunction:: normal_vector_3p

.. autofunction:: open_uniform_bspline

.. autofunction:: quadratic_bezier_bbox

.. autofunction:: quadratic_bezier_from_3p

.. autofunction:: quadratic_to_cubic_bezier

.. autofunction:: rational_bspline_from_arc

.. autofunction:: rational_bspline_from_ellipse

.. autofunction:: reverse_bezier_curves

.. autofunction:: safe_normal_vector

.. autofunction:: spherical_envelope

.. autofunction:: split_bezier

.. autofunction:: split_polygon_by_plane

.. autofunction:: subdivide_face

.. autofunction:: subdivide_ngons

.. autofunction:: tangents_cubic_bezier_interpolation

Transformation Classes
======================

.. autosummary::
    :nosignatures:

    Matrix44
    OCS
    UCS
    OCSTransform
    WCSTransform
    InsertCoordinateSystem

OCS Class
---------

.. autoclass:: OCS

    .. autoattribute:: ux

    .. autoattribute:: uy

    .. autoattribute:: uz

    .. automethod:: from_wcs

    .. automethod:: points_from_wcs

    .. automethod:: to_wcs

    .. automethod:: points_to_wcs

    .. automethod:: render_axis


UCS Class
---------

.. autoclass:: UCS

    .. autoattribute:: ux

    .. autoattribute:: uy

    .. autoattribute:: uz

    .. autoattribute:: origin

    .. autoattribute:: is_cartesian

    .. automethod:: copy

    .. automethod:: to_wcs

    .. automethod:: points_to_wcs

    .. automethod:: direction_to_wcs

    .. automethod:: from_wcs

    .. automethod:: points_from_wcs

    .. automethod:: direction_from_wcs

    .. automethod:: to_ocs

    .. automethod:: points_to_ocs

    .. automethod:: to_ocs_angle_deg

    .. automethod:: to_ocs_angle_rad

    .. automethod:: ucs_direction_to_ocs_direction

    .. automethod:: transform

    .. automethod:: rotate

    .. automethod:: rotate_local_x

    .. automethod:: rotate_local_y

    .. automethod:: rotate_local_z

    .. automethod:: shift

    .. automethod:: moveto

    .. automethod:: from_x_axis_and_point_in_xy

    .. automethod:: from_x_axis_and_point_in_xz

    .. automethod:: from_y_axis_and_point_in_xy

    .. automethod:: from_y_axis_and_point_in_yz

    .. automethod:: from_z_axis_and_point_in_xz

    .. automethod:: from_z_axis_and_point_in_yz

    .. automethod:: render_axis


Matrix44
--------

.. autoclass:: Matrix44

    .. automethod:: __repr__

    .. automethod:: get_row

    .. automethod:: set_row

    .. automethod:: get_col

    .. automethod:: set_col

    .. automethod:: copy

    .. automethod:: __copy__

    .. automethod:: scale

    .. automethod:: translate

    .. automethod:: x_rotate

    .. automethod:: y_rotate

    .. automethod:: z_rotate

    .. automethod:: axis_rotate

    .. automethod:: xyz_rotate

    .. automethod:: shear_xy

    .. automethod:: perspective_projection

    .. automethod:: perspective_projection_fov

    .. automethod:: chain

    .. automethod:: ucs

    .. automethod:: __hash__

    .. automethod:: __getitem__

    .. automethod:: __setitem__

    .. automethod:: __iter__

    .. automethod:: rows

    .. automethod:: columns

    .. automethod:: __mul__

    .. automethod:: __imul__

    .. automethod:: transform

    .. automethod:: transform_direction

    .. automethod:: transform_vertices

    .. automethod:: fast_2d_transform

    .. automethod:: transform_directions

    .. automethod:: transpose

    .. automethod:: determinant

    .. automethod:: inverse

    .. autoproperty:: is_finite

    .. autoproperty:: is_cartesian

    .. autoproperty:: is_orthogonal

Transform Helpers
-----------------

.. autosummary::
    :nosignatures:

    transform_extrusion
    transform_thickness_and_extrusion_without_ocs

.. autofunction:: transform_extrusion

.. autofunction:: transform_thickness_and_extrusion_without_ocs

.. autoclass:: TransformError

.. autoclass:: NonUniformScalingError

.. autoclass:: InsertTransformationError

OCSTransform Class
------------------

.. autoclass:: OCSTransform

    .. autoattribute:: old_extrusion

    .. autoattribute:: new_extrusion

    .. automethod:: from_ocs

    .. automethod:: transform_length

    .. automethod:: transform_width

    .. automethod:: transform_ocs_direction

    .. automethod:: transform_thickness

    .. automethod:: transform_vertex

    .. automethod:: transform_2d_vertex

    .. automethod:: transform_direction

    .. automethod:: transform_angle

    .. automethod:: transform_deg_angle

    .. automethod:: transform_ccw_arc_angles

    .. automethod:: transform_ccw_arc_angles_deg

    .. automethod:: transform_scale_vector

WCSTransform Class
------------------

.. autoclass:: WCSTransform

    .. automethod:: transform_length

InsertCoordinateSystem Class
----------------------------

.. autoclass:: InsertCoordinateSystem

    .. automethod:: transform

Basic Construction Classes
==========================

.. autosummary::
    :nosignatures:

    BoundingBox
    BoundingBox2d
    ConstructionArc
    ConstructionBox
    ConstructionCircle
    ConstructionEllipse
    ConstructionLine
    ConstructionPolyline
    ConstructionRay
    Plane
    Shape2d
    Vec2
    Vec3

UVec
----

.. class:: UVec

    Type alias for :code:`Union[Sequence[float], Vec2, Vec3]`

Vec3
----

.. autoclass:: Vec3

    .. autoattribute:: x

    .. autoattribute:: y

    .. autoattribute:: z

    .. autoattribute:: xy

    .. autoattribute:: xyz

    .. autoattribute:: vec2

    .. autoattribute:: magnitude

    .. autoattribute:: magnitude_xy

    .. autoattribute:: magnitude_square

    .. autoattribute:: is_null

    .. autoattribute:: is_finite

    .. autoattribute:: angle

    .. autoattribute:: angle_deg

    .. autoattribute:: spatial_angle

    .. autoattribute:: spatial_angle_deg

    .. automethod:: __str__

    .. automethod:: __repr__

    .. automethod:: __len__

    .. automethod:: __hash__

    .. automethod:: copy

    .. automethod:: __copy__

    .. automethod:: __deepcopy__

    .. automethod:: __getitem__

    .. automethod:: __iter__

    .. automethod:: __abs__

    .. automethod:: replace

    .. automethod:: generate

    .. automethod:: list

    .. automethod:: tuple

    .. automethod:: from_angle

    .. automethod:: from_deg_angle

    .. automethod:: orthogonal

    .. automethod:: lerp

    .. automethod:: is_parallel

    .. automethod:: project

    .. automethod:: normalize

    .. automethod:: reversed

    .. automethod:: isclose

    .. automethod:: __neg__

    .. automethod:: __bool__

    .. automethod:: __eq__

    .. automethod:: __lt__

    .. automethod:: __add__

    .. automethod:: __radd__

    .. automethod:: __sub__

    .. automethod:: __rsub__

    .. automethod:: __mul__

    .. automethod:: __rmul__

    .. automethod:: __truediv__

    .. automethod:: dot

    .. automethod:: cross

    .. automethod:: distance

    .. automethod:: angle_about

    .. automethod:: angle_between

    .. automethod:: rotate

    .. automethod:: rotate_deg

    .. automethod:: sum

.. attribute:: X_AXIS

    :code:`Vec3(1, 0, 0)`

.. attribute:: Y_AXIS

    :code:`Vec3(0, 1, 0)`

.. attribute:: Z_AXIS

    :code:`Vec3(0, 0, 1)`

.. attribute:: NULLVEC

    :code:`Vec3(0, 0, 0)`

Vec2
----

.. autoclass:: Vec2

    .. autoattribute:: is_finite


Plane
-----


.. autoclass:: Plane(normal: UVec, distance: float)

    .. autoattribute:: normal

    .. autoattribute:: distance_from_origin

    .. autoattribute:: vector

    .. automethod:: from_3p

    .. automethod:: from_vector

    .. automethod:: copy

    .. automethod:: signed_distance_to

    .. automethod:: distance_to

    .. automethod:: is_coplanar_vertex

    .. automethod:: is_coplanar_plane

    .. automethod:: intersect_line

    .. automethod:: intersect_ray

.. autoclass:: PlaneLocationState


BoundingBox
-----------

.. autoclass:: BoundingBox

    .. attribute:: extmin

        minimum corner of the bounding box as :class:`Vec3`

    .. attribute:: extmax

        maximum corner of the bounding box as :class:`Vec3`

    .. autoproperty:: is_empty

    .. autoproperty:: has_data

    .. autoproperty:: size

    .. autoproperty:: center

    .. automethod:: inside

    .. automethod:: any_inside

    .. automethod:: all_inside

    .. automethod:: has_intersection

    .. automethod:: has_overlap

    .. automethod:: contains

    .. automethod:: extend

    .. automethod:: union

    .. automethod:: intersection

    .. automethod:: rect_vertices

    .. automethod:: cube_vertices

    .. automethod:: grow

BoundingBox2d
-------------

.. autoclass:: BoundingBox2d

    .. attribute:: extmin

        minimum corner of the bounding box as :class:`Vec2`

    .. attribute:: extmax

        maximum corner of the bounding box as :class:`Vec2`

    .. autoproperty:: is_empty

    .. autoproperty:: has_data

    .. autoproperty:: size

    .. autoproperty:: center

    .. automethod:: inside

    .. automethod:: any_inside

    .. automethod:: all_inside

    .. automethod:: has_intersection

    .. automethod:: has_overlap

    .. automethod:: contains

    .. automethod:: extend

    .. automethod:: union

    .. automethod:: intersection

    .. automethod:: rect_vertices

ConstructionRay
---------------

.. autoclass:: ConstructionRay

    .. autoattribute:: location

    .. autoattribute:: direction

    .. autoattribute:: slope

    .. autoattribute:: angle

    .. autoattribute:: angle_deg

    .. autoattribute:: is_vertical

    .. autoattribute:: is_horizontal

    .. automethod:: __str__

    .. automethod:: is_parallel

    .. automethod:: intersect

    .. automethod:: orthogonal

    .. automethod:: bisectrix

    .. automethod:: yof

    .. automethod:: xof

ConstructionLine
----------------

.. autoclass:: ConstructionLine

    .. attribute:: start

        start point as :class:`Vec2`

    .. attribute:: end

        end point as :class:`Vec2`

    .. autoattribute:: bounding_box

    .. autoattribute:: ray

    .. autoattribute:: is_vertical

    .. autoattribute:: is_horizontal

    .. automethod:: __str__

    .. automethod:: translate

    .. automethod:: length

    .. automethod:: midpoint

    .. automethod:: inside_bounding_box

    .. automethod:: intersect

    .. automethod:: has_intersection

    .. automethod:: is_point_left_of_line


ConstructionCircle
------------------

.. autoclass:: ConstructionCircle

    .. attribute:: center

        center point as :class:`Vec2`

    .. attribute:: radius

        radius as float

    .. autoattribute:: bounding_box

    .. automethod:: from_3p

    .. automethod:: __str__

    .. automethod:: translate

    .. automethod:: point_at

    .. automethod:: vertices

    .. automethod:: flattening

    .. automethod:: inside

    .. automethod:: tangent

    .. automethod:: intersect_ray

    .. automethod:: intersect_line

    .. automethod:: intersect_circle

ConstructionArc
---------------

.. autoclass:: ConstructionArc

    .. attribute:: center

        center point as :class:`Vec2`

    .. attribute:: radius

        radius as float

    .. attribute:: start_angle

        start angle in degrees

    .. attribute:: end_angle

        end angle in degrees

    .. autoattribute:: angle_span

    .. autoattribute:: start_angle_rad

    .. autoattribute:: end_angle_rad

    .. autoattribute:: start_point

    .. autoattribute:: end_point

    .. autoattribute:: bounding_box

    .. automethod:: angles

    .. automethod:: vertices

    .. automethod:: tangents

    .. automethod:: translate

    .. automethod:: scale_uniform

    .. automethod:: rotate_z

    .. automethod:: from_2p_angle

    .. automethod:: from_2p_radius

    .. automethod:: from_3p

    .. automethod:: add_to_layout

    .. automethod:: intersect_ray

    .. automethod:: intersect_line

    .. automethod:: intersect_circle

    .. automethod:: intersect_arc

ConstructionEllipse
-------------------

.. autoclass:: ConstructionEllipse

    .. attribute:: center

        center point as :class:`Vec3`

    .. attribute:: major_axis

        major axis as :class:`Vec3`

    .. attribute:: minor_axis

        minor axis as :class:`Vec3`, calculated from :attr:`major_axis`,
        :attr:`extrusion` and :attr:`ratio`.

    .. attribute:: extrusion

        extrusion vector (normal of ellipse plane) as :class:`Vec3`.

    .. attribute:: ratio

        ratio of minor axis to major axis (float).

    .. attribute:: start_param

        start parameter in radians (float).

    .. attribute:: end_param

        end parameter in radians (float).

    .. autoattribute:: start_point

    .. autoattribute:: end_point

    .. autoproperty:: param_span

    .. automethod:: to_ocs

    .. automethod:: params

    .. automethod:: vertices

    .. automethod:: flattening

    .. automethod:: params_from_vertices

    .. automethod:: dxfattribs

    .. automethod:: main_axis_points

    .. automethod:: from_arc

    .. automethod:: transform

    .. automethod:: swap_axis

    .. automethod:: add_to_layout


ConstructionBox
---------------

.. autoclass:: ConstructionBox

    .. autoattribute:: center

    .. autoattribute:: width

    .. autoattribute:: height

    .. autoattribute:: angle

    .. autoattribute:: corners

    .. autoattribute:: bounding_box

    .. autoattribute:: incircle_radius

    .. autoattribute:: circumcircle_radius

    .. automethod:: __iter__

    .. automethod:: __getitem__

    .. automethod:: __repr__

    .. automethod:: from_points

    .. automethod:: translate

    .. automethod:: expand

    .. automethod:: scale

    .. automethod:: rotate

    .. automethod:: is_inside

    .. automethod:: is_any_corner_inside

    .. automethod:: is_overlapping

    .. automethod:: border_lines

    .. automethod:: intersect

ConstructionPolyline
--------------------

.. autoclass:: ConstructionPolyline

    ``ConstructionPolyline`` validates finite vertex coordinates and
    tolerances at construction. Relative tolerance scales with local geometry:
    closure checks use the polyline span and station snapping uses the total
    polyline length. ``divide()`` and ``divide_by_length()`` validate their
    arguments and require at least two vertices before they return an iterator.

    .. autoproperty:: length

    .. autoproperty:: is_closed

    .. automethod:: data

    .. automethod:: index_at

    .. automethod:: vertex_at

    .. automethod:: divide

    .. automethod:: divide_by_length


Shape2d
-------

.. autoclass:: Shape2d

    ``Shape2d`` validates finite 2D vertices at construction and extension.
    Transform methods validate their arguments before they modify the shape.
    Rotation around a center uses a local origin to preserve precision at
    large coordinates. The stored vertices use a ``float64`` NumPy array with
    shape ``(n, 2)``. The ``bounding_box`` property raises
    ``EmptyShapeError`` for an empty shape.

    .. autoproperty:: vertices

    .. autoattribute:: bounding_box

    .. automethod:: __len__

    .. automethod:: __getitem__

    .. automethod:: append

    .. automethod:: extend

    .. automethod:: translate

    .. automethod:: scale

    .. automethod:: scale_uniform

    .. automethod:: rotate

    .. automethod:: rotate_rad

    .. automethod:: offset

    .. automethod:: convex_hull

Curves
======

.. autosummary::
    :nosignatures:

    ApproxParamT
    Basis
    BSpline
    Bezier3P
    Bezier4P
    Evaluator
    EulerSpiral

Basis
-----

.. autoclass:: Basis

    ``Basis`` validates knot and weight values at construction. Knot values
    must be finite, non-decreasing and have a positive domain span. Knot
    multiplicities must not exceed the spline order. Weight values must be
    finite. Zero and negative weights are accepted, but evaluation raises a
    ``ValueError`` if the active weighted sum is zero or non-finite. Rational
    evaluation normalizes active weights before it forms weighted sums.

    .. autoproperty:: order

    .. autoproperty:: degree

    .. autoproperty:: count

    .. autoproperty:: max_t

    .. autoproperty:: knots

    .. autoproperty:: weights

    .. autoproperty:: is_rational

    .. automethod:: basis_vector

    .. automethod:: find_span

    .. automethod:: basis_funcs

    .. automethod:: span_weighting

    .. automethod:: basis_funcs_derivatives

BSpline
-------

.. autoclass:: BSpline

    ``BSpline`` validates control points, order, knots and weights at
    construction. The order must be an integer in the range [2, 12]. A
    ``DXFValueError`` is raised if the order is greater than the control point
    count.

    For unclamped B-splines, the active parameter domain is
    ``[knots[order - 1], knots[count]]``. The public ``max_t`` property
    remains the largest knot value. Query and measurement methods use the
    active parameter domain.

    The ``degree_elevation()`` method supports clamped B-splines only. It
    rejects an elevated order greater than 12 and zero weights.

    Knot insertion and knot refinement accept only knot values inside the open
    active parameter domain ``knots[order - 1] < t < knots[count]``. Other
    values raise ``DXFValueError``.

    Interpolation, degree elevation and knot insertion use local coordinates
    for numeric stability. Fit-point interpolation rejects consecutive equal
    fit points.

    Segment-count arguments accept at most 1000000 segments. Level-based
    approximations reject levels that require more than 1000000 segments.

    .. autoproperty:: control_points

    .. autoproperty:: count

    .. autoproperty:: order

    .. autoproperty:: degree

    .. autoproperty:: max_t

    .. autoproperty:: is_rational

    .. autoproperty:: is_clamped

    .. automethod:: knots

    .. automethod:: weights

    .. automethod:: params

    .. automethod:: reverse

    .. automethod:: transform

    .. automethod:: approximate

    .. automethod:: flattening

    .. automethod:: point

    .. automethod:: points

    .. automethod:: derivative

    .. automethod:: derivatives

    .. automethod:: insert_knot

    .. automethod:: knot_refinement

    .. automethod:: from_ellipse

    .. automethod:: from_arc

    .. automethod:: from_fit_points

    .. automethod:: arc_approximation

    .. automethod:: ellipse_approximation

    .. automethod:: bezier_decomposition

    .. automethod:: cubic_bezier_approximation

    .. automethod:: degree_elevation

    .. automethod:: point_inversion

    .. automethod:: measure

    .. automethod:: split

Evaluator
---------

.. autoclass:: Evaluator

    .. automethod:: point

    .. automethod:: points

    .. automethod:: derivative

    .. automethod:: derivatives


.. autoclass:: ezdxf.math.bspline.Measurement

    The measurement tool validates parameters and handles zero-length curves
    and zero-length approximation segments. The segment count must be in the
    range [1, 1000000].

    .. attribute:: extmin

        minimum extents of the approximated curve as :class:`~ezdxf.math.Vec3`

    .. attribute:: extmax

        maximum extents of the approximated curve as :class:`~ezdxf.math.Vec3`

    .. autoproperty:: length

    .. automethod:: distance

    .. automethod:: param_at

    .. automethod:: divide



Bezier4P
--------

.. autoclass:: Bezier4P

    .. autoattribute:: start_point

    .. autoattribute:: end_point

    .. autoattribute:: control_points

    .. automethod:: reverse

    .. automethod:: transform

    .. automethod:: approximate

    .. automethod:: flattening

    .. automethod:: approximated_length

    .. automethod:: point

    .. automethod:: tangent

Bezier3P
--------

.. autoclass:: Bezier3P

    .. autoattribute:: start_point

    .. autoattribute:: end_point

    .. autoattribute:: control_points

    .. automethod:: reverse

    .. automethod:: transform

    .. automethod:: approximate

    .. automethod:: flattening

    .. automethod:: approximated_length

    .. automethod:: point

    .. automethod:: tangent

ApproxParamT
------------

.. autoclass:: ApproxParamT(curve, *, max_t: float = 1.0, segments: int = 100)

    ``ApproxParamT`` validates the curve object, `max_t` and `segments` at
    construction. `max_t` must be finite and greater than 0. `segments` must
    be an integer greater than or equal to 1. Parameter and distance queries
    validate finite real numbers.

    .. autoproperty:: max_t

    .. autoproperty:: polyline

    .. automethod:: param_t

    .. automethod:: distance


EulerSpiral
-----------

.. autoclass:: EulerSpiral

    ``EulerSpiral`` validates the clothoid scale parameter ``A`` at
    construction. The parameter must be a finite value greater than 0. The
    radius of curvature at arc length `t` is ``A**2 / t``. The radius is
    infinite at ``t = 0``, and ``circle_center()`` requires ``t > 0``. Typical
    civil engineering transition curves have lengths and radii between
    millimetres and a few kilometres.

    The implementation evaluates the curve with the dimensionless parameter
    ``q = t / A``. It uses a convergent series for moderate ``abs(q)`` and an
    asymptotic expansion for large ``abs(q)``. Point coordinates preserve odd
    symmetry and stay finite for finite `t` and `curvature`. For very large
    ``abs(q)``, the point approaches the Fresnel limit and the tangent phase
    loses precision.

    .. automethod:: radius

    .. automethod:: tangent

    .. automethod:: distance

    .. automethod:: point

    .. automethod:: circle_center

    .. automethod:: approximate

    .. automethod:: bspline

.. _Global Curve Interpolation: http://pages.mtu.edu/~shene/COURSES/cs3621/NOTES/INT-APP/CURVE-INT-global.html
.. _uniform: https://pages.mtu.edu/~shene/COURSES/cs3621/NOTES/INT-APP/PARA-uniform.html
.. _chord length: https://pages.mtu.edu/~shene/COURSES/cs3621/NOTES/INT-APP/PARA-chord-length.html
.. _centripetal: https://pages.mtu.edu/~shene/COURSES/cs3621/NOTES/INT-APP/PARA-centripetal.html
.. _knot: http://pages.mtu.edu/~shene/COURSES/cs3621/NOTES/INT-APP/PARA-knot-generation.html
.. _clamped curve: http://pages.mtu.edu/~shene/COURSES/cs3621/NOTES/spline/B-spline/bspline-curve.html
.. _open curve: http://pages.mtu.edu/~shene/COURSES/cs3621/NOTES/spline/B-spline/bspline-curve-open.html
.. _closed curve: http://pages.mtu.edu/~shene/COURSES/cs3621/NOTES/spline/B-spline/bspline-curve-closed.html
.. _basis: http://pages.mtu.edu/~shene/COURSES/cs3621/NOTES/spline/B-spline/bspline-basis_vector.html
.. _B-spline: https://en.wikipedia.org/wiki/B-spline
.. _Bézier curve: https://en.wikipedia.org/wiki/B%C3%A9zier_curve
.. _Lee Mac: http://www.lee-mac.com/bulgeconversion.html
.. _sagitta: https://en.wikipedia.org/wiki/Sagitta_(geometry)