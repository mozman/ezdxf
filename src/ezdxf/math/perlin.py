# Copyright (c) 2008, Casey Duncan (casey dot duncan at gmail dot com)
# License: MIT License
"""Pure Python Perlin simplex noise and tileable improved Perlin noise.

The module provides the noise generators :class:`SimplexNoise` and
:class:`TileableNoise` and the default functions :func:`snoise2`,
:func:`snoise3` and :func:`tnoise3`. The functions :func:`lerp` and
:func:`grad3` are low-level helpers.

Noise coordinates must be finite real numbers with an absolute value of at
most 1e150. The default permutation table is the unchanged upstream table.
It contains the value 9 twice and omits the value 19. Golden tests pin the
resulting values because fixing the table changes all default noise values.

Simplex noise cannot be reduced modulo the period because the skew factor is
irrational. Use :class:`TileableNoise` for periodic noise. Tileable noise
loses all fractional coordinate bits for absolute coordinate values greater
than or equal to 2**52.
"""
from __future__ import annotations
from math import floor, sqrt
from random import randint
from typing import Any, Iterable

from .typesafe import as_float, as_int

__all__ = [
    "BaseNoise",
    "SimplexNoise",
    "TileableNoise",
    "grad3",
    "lerp",
    "snoise2",
    "snoise3",
    "tnoise3",
]

_MAX_COORDINATE = 1e150

# 3D Gradient vector components
# fmt: off
_GRAD3_X = (
    1, -1, 1, -1, 1, -1, 1, -1,
    0, 0, 0, 0, 1, 0, -1, 0,
)
_GRAD3_Y = (
    1, 1, -1, -1, 0, 0, 0, 0,
    1, -1, 1, -1, 1, -1, 1, -1,
)
_GRAD3_Z = (
    0, 0, 0, 0, 1, 1, -1, -1,
    1, 1, -1, -1, 0, 1, 0, -1,
)
# fmt: on
# Keep the combined gradient table as a plain tuple of tuples for compatibility.
_GRAD3 = tuple(zip(_GRAD3_X, _GRAD3_Y, _GRAD3_Z))

# Simplex skew constants
_F2 = 0.5 * (sqrt(3.0) - 1.0)
_G2 = (3.0 - sqrt(3.0)) / 6.0
_F3 = 1.0 / 3.0
_G3 = 1.0 / 6.0

# Known compatibility quirk: the value 9 appears twice and the value 19 is
# missing. This upstream table is kept unchanged because any correction
# changes all default noise values.
# fmt: off
_permutation = (
    151, 160, 137, 91, 90, 15, 131, 13, 201, 95, 96, 53, 194, 233, 7, 225,
    140, 36, 103, 30, 69, 142, 8, 99, 37, 240, 21, 10, 23, 190, 6, 148, 247,
    120, 234, 75, 0, 26, 197, 62, 94, 252, 219, 203, 117, 35, 11, 32, 57,
    177, 33, 88, 237, 149, 56, 87, 174, 20, 125, 136, 171, 168, 68, 175, 74,
    165, 71, 134, 139, 48, 27, 166, 77, 146, 158, 231, 83, 111, 229, 122,
    60, 211, 133, 230, 220, 105, 92, 41, 55, 46, 245, 40, 244, 102, 143, 54,
    65, 25, 63, 161, 1, 216, 80, 73, 209, 76, 132, 187, 208, 89, 18, 169,
    200, 196, 135, 130, 116, 188, 159, 86, 164, 100, 109, 198, 173, 186, 3,
    64, 52, 217, 226, 250, 124, 123, 5, 202, 38, 147, 118, 126, 255, 82, 85,
    212, 207, 206, 59, 227, 47, 16, 58, 17, 182, 189, 28, 42, 223, 183, 170,
    213, 119, 248, 152, 2, 44, 154, 163, 70, 221, 153, 101, 155, 167, 43,
    172, 9, 129, 22, 39, 253, 9, 98, 108, 110, 79, 113, 224, 232, 178, 185,
    112, 104, 218, 246, 97, 228, 251, 34, 242, 193, 238, 210, 144, 12, 191,
    179, 162, 241, 81, 51, 145, 235, 249, 14, 239, 107, 49, 192, 214, 31,
    181, 199, 106, 157, 184, 84, 204, 176, 115, 121, 50, 45, 127, 4, 150,
    254, 138, 236, 205, 93, 222, 114, 67, 29, 24, 72, 243, 141, 128, 195,
    78, 66, 215, 61, 156, 180
)
# fmt: on


def _as_coordinate(value: Any, name: str) -> float:
    coordinate = as_float(value, name)
    if coordinate > _MAX_COORDINATE or coordinate < -_MAX_COORDINATE:
        raise ValueError(f"{name} magnitude is too large")
    return coordinate


def _as_period(value: Any, name: str = "period") -> int:
    period = as_int(value, name)
    if period <= 0:
        raise ValueError(f"{name} must be positive")
    return period


class BaseNoise:
    """Base class for noise generators.

    The class manages the permutation table and the period of a noise
    generator. The default period is 256 and the default permutation table
    produces the same noise values for the same inputs.

    Attributes:
        period: Number of entries in one permutation sequence.
        permutation: Doubled permutation table of length 2 * period.

    """

    period: int = len(_permutation)
    # Double permutation array so we don't need to wrap
    permutation: tuple[int, ...] = _permutation * 2

    def __init__(
        self,
        period: int | None = None,
        permutation_table: Iterable[int] | None = None,
    ) -> None:
        """Initialize the noise generator.

        With no arguments, the generator uses the default period of 256 and
        the default permutation table. Specify `period` to generate a random
        permutation table with `period` entries. Specify `permutation_table`
        to use an explicit iterable of integer table entries. The table is
        materialized before validation.

        The `period` argument determines the integer interval at which noise
        patterns can repeat. The period does not have to be a power of two.

        Args:
            period: positive integer period for a generated permutation table
            permutation_table: non-empty iterable of integers in the range
                ``[0, period)``

        Raises:
            ValueError: if both arguments are given, if `period` is not
                positive, if the table is empty, or if a table entry is out of
                range
            TypeError: if `period` or a table entry is not an integer

        """
        if period is not None and permutation_table is not None:
            raise ValueError("Can specify either period or permutation_table, not both")
        if period is not None:
            self.randomize(period)
        elif permutation_table is not None:
            table = tuple(permutation_table)
            if not table:
                raise ValueError("permutation_table must not be empty")
            table_period = len(table)
            entries: list[int] = []
            for entry in table:
                index = as_int(entry, "permutation_table entry")
                if index < 0 or index >= table_period:
                    raise ValueError(
                        "permutation_table entries must be in the range "
                        f"[0, {table_period})"
                    )
                entries.append(index)
            self.period = table_period
            self.permutation = tuple(entries) * 2

    def randomize(self, period: int | None = None) -> None:
        """Create a new random permutation table.

        The method uses an unbiased Fisher-Yates shuffle. Use
        :func:`random.seed` to make the generated table reproducible.

        Args:
            period: optional positive integer period; if omitted, the current
                period is used

        Raises:
            ValueError: if `period` is not positive
            TypeError: if `period` is not an integer

        """
        if period is not None:
            new_period = _as_period(period)
        else:
            new_period = _as_period(self.period)
        perm = list(range(new_period))
        perm_right = new_period - 1
        for i in range(perm_right):
            j = randint(i, perm_right)
            perm[i], perm[j] = perm[j], perm[i]
        self.period = new_period
        self.permutation = tuple(perm) * 2


class SimplexNoise(BaseNoise):
    """Perlin simplex noise generator.

    The implementation is adapted from Stefan Gustavson's Java
    implementation of Ken Perlin's simplex noise. Simplex noise values are
    continuous and in the range [-1, 1]. Simplex noise cannot be reduced
    modulo the period because the skew factor is irrational.

    """

    def noise2(self, x: float, y: float) -> float:
        """Return 2D Perlin simplex noise for the coordinates `x` and `y`.

        The same coordinates return the same value unless the permutation
        table changes. Simplex noise cannot be reduced modulo the period
        because the skew factor is irrational.

        Args:
            x: finite x-axis coordinate with magnitude <= 1e150
            y: finite y-axis coordinate with magnitude <= 1e150

        Returns:
            noise value in the range [-1, 1]

        Raises:
            TypeError: if a coordinate is not a real number
            ValueError: if a coordinate is NaN, infinite or too large

        """
        x = _as_coordinate(x, "x")
        y = _as_coordinate(y, "y")
        # Skew input space to determine which simplex (triangle) we are in
        s = (x + y) * _F2
        i = floor(x + s)
        j = floor(y + s)
        t = (i + j) * _G2
        x0 = (x - i) + t  # "Unskewed" distances from cell origin
        y0 = (y - j) + t

        if x0 > y0:
            i1 = 1
            j1 = 0  # Lower triangle, XY order: (0,0)->(1,0)->(1,1)
        else:
            i1 = 0
            j1 = 1  # Upper triangle, YX order: (0,0)->(0,1)->(1,1)

        x1 = x0 - i1 + _G2  # Offsets for middle corner in (x,y) unskewed coords
        y1 = y0 - j1 + _G2
        x2 = x0 + _G2 * 2.0 - 1.0  # Offsets for last corner in (x,y) unskewed coords
        y2 = y0 + _G2 * 2.0 - 1.0

        # Determine hashed gradient indices of the three simplex corners
        perm = self.permutation
        period = len(perm) // 2
        ii = i % period
        jj = j % period
        gi0 = perm[ii + perm[jj]] % 12
        gi1 = perm[ii + i1 + perm[jj + j1]] % 12
        gi2 = perm[ii + 1 + perm[jj + 1]] % 12

        # Calculate the contribution from the three corners
        grad_x = _GRAD3_X
        grad_y = _GRAD3_Y
        tt = 0.5 - x0**2 - y0**2
        if tt > 0:
            noise = tt**4 * (grad_x[gi0] * x0 + grad_y[gi0] * y0)
        else:
            noise = 0.0

        tt = 0.5 - x1**2 - y1**2
        if tt > 0:
            noise += tt**4 * (grad_x[gi1] * x1 + grad_y[gi1] * y1)

        tt = 0.5 - x2**2 - y2**2
        if tt > 0:
            noise += tt**4 * (grad_x[gi2] * x2 + grad_y[gi2] * y2)

        return noise * 70.0  # scale noise to [-1, 1]

    def noise3(self, x: float, y: float, z: float) -> float:
        """Return 3D Perlin simplex noise for the coordinates `x`, `y` and `z`.

        The same coordinates return the same value unless the permutation
        table changes. Simplex noise cannot be reduced modulo the period
        because the skew factor is irrational.

        Args:
            x: finite x-axis coordinate with magnitude <= 1e150
            y: finite y-axis coordinate with magnitude <= 1e150
            z: finite z-axis coordinate with magnitude <= 1e150

        Returns:
            noise value in the range [-1, 1]

        Raises:
            TypeError: if a coordinate is not a real number
            ValueError: if a coordinate is NaN, infinite or too large

        """
        x = _as_coordinate(x, "x")
        y = _as_coordinate(y, "y")
        z = _as_coordinate(z, "z")
        # Skew the input space to determine which simplex cell we're in
        s = (x + y + z) * _F3
        i = floor(x + s)
        j = floor(y + s)
        k = floor(z + s)
        t = (i + j + k) * _G3
        x0 = (x - i) + t  # "Unskewed" distances from cell origin
        y0 = (y - j) + t
        z0 = (z - k) + t

        # For the 3D case, the simplex shape is a slightly irregular tetrahedron.
        # Determine which simplex we are in.
        if x0 >= y0:
            if y0 >= z0:
                i1 = 1
                j1 = 0
                k1 = 0
                i2 = 1
                j2 = 1
                k2 = 0
            elif x0 >= z0:
                i1 = 1
                j1 = 0
                k1 = 0
                i2 = 1
                j2 = 0
                k2 = 1
            else:
                i1 = 0
                j1 = 0
                k1 = 1
                i2 = 1
                j2 = 0
                k2 = 1
        else:  # x0 < y0
            if y0 < z0:
                i1 = 0
                j1 = 0
                k1 = 1
                i2 = 0
                j2 = 1
                k2 = 1
            elif x0 < z0:
                i1 = 0
                j1 = 1
                k1 = 0
                i2 = 0
                j2 = 1
                k2 = 1
            else:
                i1 = 0
                j1 = 1
                k1 = 0
                i2 = 1
                j2 = 1
                k2 = 0

        # Offsets for remaining corners
        x1 = x0 - i1 + _G3
        y1 = y0 - j1 + _G3
        z1 = z0 - k1 + _G3
        x2 = x0 - i2 + 2.0 * _G3
        y2 = y0 - j2 + 2.0 * _G3
        z2 = z0 - k2 + 2.0 * _G3
        x3 = x0 - 1.0 + 3.0 * _G3
        y3 = y0 - 1.0 + 3.0 * _G3
        z3 = z0 - 1.0 + 3.0 * _G3

        # Calculate the hashed gradient indices of the four simplex corners
        perm = self.permutation
        period = len(perm) // 2
        ii = i % period
        jj = j % period
        kk = k % period
        gi0 = perm[ii + perm[jj + perm[kk]]] % 12
        gi1 = perm[ii + i1 + perm[jj + j1 + perm[kk + k1]]] % 12
        gi2 = perm[ii + i2 + perm[jj + j2 + perm[kk + k2]]] % 12
        gi3 = perm[ii + 1 + perm[jj + 1 + perm[kk + 1]]] % 12

        # Calculate the contribution from the four corners
        noise = 0.0
        grad_x = _GRAD3_X
        grad_y = _GRAD3_Y
        grad_z = _GRAD3_Z
        tt = 0.6 - x0**2 - y0**2 - z0**2
        if tt > 0:
            noise = tt**4 * (grad_x[gi0] * x0 + grad_y[gi0] * y0 + grad_z[gi0] * z0)

        tt = 0.6 - x1**2 - y1**2 - z1**2
        if tt > 0:
            noise += tt**4 * (grad_x[gi1] * x1 + grad_y[gi1] * y1 + grad_z[gi1] * z1)

        tt = 0.6 - x2**2 - y2**2 - z2**2
        if tt > 0:
            noise += tt**4 * (grad_x[gi2] * x2 + grad_y[gi2] * y2 + grad_z[gi2] * z2)

        tt = 0.6 - x3**2 - y3**2 - z3**2
        if tt > 0:
            noise += tt**4 * (grad_x[gi3] * x3 + grad_y[gi3] * y3 + grad_z[gi3] * z3)

        return noise * 32.0


def lerp(t: float, a: float, b: float) -> float:
    """Return the linear interpolation between `a` and `b` at factor `t`.

    Args:
        t: interpolation factor
        a: value at factor 0
        b: value at factor 1

    Returns:
        interpolated value

    """
    return a + t * (b - a)


def grad3(hash: int, x: float, y: float, z: float) -> float:
    """Return the dot product of a 3D gradient vector and a coordinate vector.

    The function selects the gradient vector by ``hash % 16``.

    Args:
        hash: hash value for gradient selection
        x: x-axis component
        y: y-axis component
        z: z-axis component

    Returns:
        dot product of the selected gradient vector and the coordinate vector

    """
    index = hash % 16
    return x * _GRAD3_X[index] + y * _GRAD3_Y[index] + z * _GRAD3_Z[index]


class TileableNoise(BaseNoise):
    """Tileable 3D improved Perlin noise generator.

    The implementation follows Ken Perlin's improved noise reference. The
    :meth:`noise3` method repeats the noise pattern in each dimension at the
    requested integer interval.

    """

    def noise3(self, x: float, y: float, z: float, repeat: int, base: int = 0) -> float:
        """Return tileable 3D improved Perlin noise for the coordinates.

        The noise pattern repeats in each dimension at the integer interval
        `repeat`. Positive and negative coordinates tile across zero. Use
        `base` to select a different pattern for the same repetition
        interval.

        The fractional parts of coordinates lose all precision for absolute
        coordinate values greater than or equal to 2**52. The default period
        is 256. A custom noise generator has the period of its permutation
        table.

        Args:
            x: finite x-axis coordinate with magnitude <= 1e150
            y: finite y-axis coordinate with magnitude <= 1e150
            z: finite z-axis coordinate with magnitude <= 1e150
            repeat: positive integer repetition interval in the range
                ``[1, period]``
            base: non-negative integer offset with ``base + repeat <= period``

        Returns:
            noise value in the range [-1, 1]

        Raises:
            TypeError: if a coordinate is not a real number or `repeat` or
                `base` is not an integer
            ValueError: if a coordinate is NaN, infinite or too large, if
                `repeat` is outside the range ``[1, period]``, or if `base`
                is negative or `base + repeat` exceeds the period

        """
        x = _as_coordinate(x, "x")
        y = _as_coordinate(y, "y")
        z = _as_coordinate(z, "z")
        repeat = as_int(repeat, "repeat")
        base = as_int(base, "base")
        perm = self.permutation
        period = len(perm) // 2
        if repeat < 1 or repeat > period:
            raise ValueError(f"repeat must be in the range [1, {period}]")
        if base < 0:
            raise ValueError("base must be non-negative")
        if base + repeat > period:
            raise ValueError(f"base + repeat must not be greater than period {period}")

        ix = floor(x)
        iy = floor(y)
        iz = floor(z)
        i = ix % repeat
        j = iy % repeat
        k = iz % repeat
        ii = (i + 1) % repeat
        jj = (j + 1) % repeat
        kk = (k + 1) % repeat
        if base:
            i += base
            j += base
            k += base
            ii += base
            jj += base
            kk += base

        x -= ix
        y -= iy
        z -= iz
        fx = x**3 * (x * (x * 6 - 15) + 10)
        fy = y**3 * (y * (y * 6 - 15) + 10)
        fz = z**3 * (z * (z * 6 - 15) + 10)

        A = perm[i]
        AA = perm[A + j]
        AB = perm[A + jj]
        B = perm[ii]
        BA = perm[B + j]
        BB = perm[B + jj]

        return lerp(
            fz,
            lerp(
                fy,
                lerp(
                    fx,
                    grad3(perm[AA + k], x, y, z),
                    grad3(perm[BA + k], x - 1, y, z),
                ),
                lerp(
                    fx,
                    grad3(perm[AB + k], x, y - 1, z),
                    grad3(perm[BB + k], x - 1, y - 1, z),
                ),
            ),
            lerp(
                fy,
                lerp(
                    fx,
                    grad3(perm[AA + kk], x, y, z - 1),
                    grad3(perm[BA + kk], x - 1, y, z - 1),
                ),
                lerp(
                    fx,
                    grad3(perm[AB + kk], x, y - 1, z - 1),
                    grad3(perm[BB + kk], x - 1, y - 1, z - 1),
                ),
            ),
        )


_simplex = SimplexNoise()
snoise2 = _simplex.noise2
snoise3 = _simplex.noise3
_tileable = TileableNoise()
tnoise3 = _tileable.noise3
