
.. module:: ezdxf.math.linalg

.. _math_linalg:

Linear Algebra
==============

Linear algebra module for internal usage: :mod:`ezdxf.math.linalg`

All functions and classes reject non-finite real numbers with
:class:`ValueError` unless a function documents different behavior.

Functions
---------

.. autofunction:: tridiagonal_vector_solver

.. autofunction:: tridiagonal_matrix_solver

.. autofunction:: banded_matrix

.. autofunction:: detect_banded_matrix

.. autofunction:: compact_banded_matrix

.. autofunction:: numpy_matrix_solver

.. autofunction:: numpy_vector_solver

.. autofunction:: quadratic_equation

.. autofunction:: cubic_equation

.. autofunction:: binomial_coefficient


Matrix Class
------------

.. autoclass:: Matrix

    .. autoattribute:: nrows

    .. autoattribute:: ncols

    .. autoattribute:: shape

    .. autoattribute:: abs_tol

    .. automethod:: append_col

    .. automethod:: append_row

    .. automethod:: col

    .. automethod:: cols

    .. automethod:: determinant

    .. automethod:: diag

    .. automethod:: freeze

    .. automethod:: identity

    .. automethod:: inverse

    .. automethod:: isclose

    .. automethod:: reshape

    .. automethod:: row

    .. automethod:: rows

    .. automethod:: set_col

    .. automethod:: set_diag

    .. automethod:: set_row

    .. automethod:: transpose

    .. automethod:: __getitem__

    .. automethod:: __setitem__

    .. automethod:: __eq__

    .. automethod:: __add__

    .. automethod:: __sub__

    .. automethod:: __mul__


NumpySolver
-----------

.. autoclass:: NumpySolver

    .. automethod:: solve_vector

    .. automethod:: solve_matrix


BandedMatrixLU Class
--------------------

.. autoclass:: BandedMatrixLU

    .. attribute:: upper

        Upper triangular matrix as ``float64`` NumPy array.

    .. attribute:: lower

        Lower triangular matrix as ``float64`` NumPy array.

    .. attribute:: m1

        Lower band count, excluding the main matrix diagonal.

    .. attribute:: m2

        Upper band count, excluding the main matrix diagonal.

    .. attribute:: index

        1-based pivot row indices as ``int32`` NumPy array.

    .. autoattribute:: nrows

    .. automethod:: solve_vector

    .. automethod:: solve_matrix


.. _Gauss-Jordan: https://en.wikipedia.org/wiki/Gaussian_elimination
.. _Gauss-Elimination: https://en.wikipedia.org/wiki/Gaussian_elimination
.. _LU Decomposition: https://en.wikipedia.org/wiki/LU_decomposition
