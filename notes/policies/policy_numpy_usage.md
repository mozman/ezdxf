# Policy: Use NumPy Only Where It Provides a Real Benefit

## Rule

NumPy is a hard dependency, but the Cython tools in `ezdxf.acc` are the primary
hot path. Apply these rules when adding or recommending NumPy code:

- Use NumPy only where it clearly improves an `ndarray` consumer or a bulk
  array operation without adding per-point Python conversions.
- Do not convert arbitrary iterables, lists of `Vec2`/`Vec3` objects, or small
  point sets into NumPy arrays just to vectorize a loop. Prefer validated
  `Vec2`/`Vec3` loops or Cython vector loops for generic iterables and small
  inputs.
- Keep the list/array split explicit:
  - use `as_vec2_list()` and `as_vec3_list()` for arbitrary point iterables
  - use `as_vec2_array()` and `as_vec3_array()` only for consumers that
    genuinely require a NumPy array, such as large `ndarray` batch
    transformations
- Use the existing validation tools in `src/ezdxf/math/typesafe.py` and
  `src/ezdxf/math/typesafe_vectors.py`. Do not reinvent validation helpers.
- Preserve the "validate all inputs before the first yield" contract for
  generators, including `ndarray` input paths.
- Do not leak NumPy `RuntimeWarning` messages. Do not silence them with
  `np.errstate()` on Cython paths. Use numerically stable translation or
  scaling, or overflow fallbacks instead. Suppressing warnings is acceptable
  only on pure-Python fallback paths where overflow is expected and handled.
- Preserve precision. Translate coordinates to a local origin before scaling.
  Use absolute-coordinate pre-scaling only as an overflow fallback. Avoid
  multiplying unscaled shoelace or cross-product terms that can overflow.
- Verify both the Cython-enabled path and the pure-Python fallback with
  `EZDXF_DISABLE_C_EXT=1`. The pure-Python implementation is second-class and
  does not need to be fast, but it must remain correct and warning-clean.

Do not write:

```python
points = np.array([(v.x, v.y) for v in vertices], dtype=float)
```

Write this instead:

```python
points = as_vec2_array(vertices)
```

Use `as_vec2_list(vertices)` or `as_vec3_list(vertices)` when the consumer works
with vectors and does not require an `ndarray`.

## Reason

NumPy is efficient only when the data is already an array, or when the caller
needs bulk array operations on real array input. Converting generic iterables
or small vector lists item by item adds Python overhead and can bypass the
validated vector and Cython paths. Clear list/array helpers keep input
validation consistent, preserve generator error behavior, and avoid leaking
intermediate arrays into code that only needs vectors.

Numerically unstable array expressions can overflow or lose precision for
large coordinates, and NumPy reports these conditions as `RuntimeWarning`
messages. Translation to a local origin and careful scaling keep results
finite and accurate on both the Cython and pure-Python paths.

## Allowed Exceptions

NumPy use is allowed when:

- the input is already an `ndarray`, or the API contract requires an
  `ndarray` result
- a bulk batch transformation operates on large arrays and one-time conversion
  is not a per-point cost in the hot path
- a numerical algorithm needs vectorized array operations for performance,
  with validated input and stable scaling
- the code implements an `ndarray`-specific path and has a correct, warning-clean
  pure-Python fallback

If a missing helper would force ad hoc validation or conversion code, add or
extend the helpers in `typesafe.py` or `typesafe_vectors.py`. Do not duplicate
their rules locally.

## Review Check

Reject changes that:

- convert arbitrary point iterables or small `Vec2`/`Vec3` lists into NumPy
  arrays only to vectorize a loop
- use `as_vec2_array()` or `as_vec3_array()` where a list or vector loop is
  sufficient
- generate without validating all inputs before the first `yield`
- silence overflow or invalid-value warnings with `np.errstate()` on a Cython
  path instead of using stable scaling or an overflow fallback
- compute unscaled shoelace or cross-product terms that can overflow
- duplicate validation logic instead of using `typesafe.py` or
  `typesafe_vectors.py`
- leave the pure-Python fallback untested or emit warnings with
  `EZDXF_DISABLE_C_EXT=1`
