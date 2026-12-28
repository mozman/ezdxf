.. module:: ezdxf.math.perlin
.. _math_perlin:

Perlin Noise
============

Perlin noise module: :mod:`ezdxf.math.perlin`

The module provides pure Python Perlin simplex noise generators for 2D and 3D
coordinates and a tileable 3D improved Perlin noise generator. Coordinates
must be finite real numbers with an absolute value of at most 1e150.

Simplex noise cannot be reduced modulo the period because the skew factor is
irrational. Tileable noise loses fractional coordinate bits for absolute
coordinate values greater than or equal to 2**52.

The default permutation table is the unchanged upstream table. It contains
the value 9 twice and omits the value 19. The module keeps this compatibility
quirk because a correction changes all default noise values.

Default Functions
-----------------

.. autofunction:: snoise2

.. autofunction:: snoise3

.. autofunction:: tnoise3

Noise Generators
----------------

.. autoclass:: BaseNoise

    .. automethod:: randomize

.. autoclass:: SimplexNoise

    .. automethod:: noise2

    .. automethod:: noise3

.. autoclass:: TileableNoise

    .. automethod:: noise3

Low-Level Helpers
-----------------

.. autofunction:: lerp

.. autofunction:: grad3
