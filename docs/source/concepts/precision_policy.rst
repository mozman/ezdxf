.. _precision_policy:

Precision Policy
================

`ezdxf` is a CAD library for normal finite drawing coordinates. The geometry
classes and functions use double-precision floating-point values and target the
coordinate ranges found in typical drafting, survey, and GIS data.

Supported Domain
----------------

- Finite real coordinates in normal CAD ranges.
- Normal drawing units and segment lengths.
- Local geometry and tolerances around large coordinates, such as survey
  coordinates far from the world origin, where the implementation provides
  local tolerance handling.

Unsupported Domain
------------------

Extreme synthetic coordinate ranges are not supported. This includes:

- values such as ``1e±200`` or ``1e308``,
- subnormal coordinates and segment lengths,
- geometry whose derived lengths, products, determinants, or other intermediate
  values overflow or underflow the ``float64`` range,
- calculations that require exact or reproducible geometry results outside the
  normal floating-point range.

These values are not a compatibility target. Out-of-range calculations can
return ordinary floating-point limits, return no result, or raise a validation
error. Do not rely on a specific result for unsupported ranges.

Performance and Scope
---------------------

Checking every geometry operation for extreme coordinate ranges adds branches
and validation work to the normal path. Typical CAD drawings never reach these
ranges, so this work costs all users without a practical benefit. `ezdxf`
keeps the common path fast and treats extreme ranges as unsupported.

If an application requires guaranteed precision or arbitrary coordinate ranges,
use a dedicated numerical or geometry library for that calculation.

Input Validation
----------------

Public functions and constructors validate argument types and reject non-finite
coordinates where documented. This validation protects normal API usage and
keeps invalid values out of geometry calculations. It does not provide
arbitrary-scale precision, overflow recovery, or support for the unsupported
domain.

Working with Large Coordinates
------------------------------

The floating-point type has a limited number of significant digits. Geometry
far from the world origin loses precision when small features are represented
relative to large coordinates.

For large survey or GIS coordinates:

- Translate geometry to a local origin before construction and geometric
  operations, then translate the result back.
- Keep local feature sizes and segment lengths in a normal range.
- Use the documented tolerance arguments and account for the drawing unit.
- Check the combined coordinate ranges before mixing extreme scales.

.. seealso::

    - :ref:`Coordinate Systems`
    - :ref:`math_core`
