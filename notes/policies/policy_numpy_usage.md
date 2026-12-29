# Policy: Use NumPy Only Where It Provides a Real Benefit

## Rule

NumPy is a hard dependency, but the Cython tools in `ezdxf.acc` are the primary
hot path. Apply these rules when adding or recommending NumPy code.

These rules apply to the supported coordinate domain of the precision policy
(`precision_policy.md`). Extreme synthetic ranges, subnormal values, and
overflowing intermediates are unsupported. Do not add overflow fallbacks or
validation branches for them.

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
- Keep supported coordinate paths free of NumPy `RuntimeWarning` messages.
  Do not hide warnings for supported inputs with `np.errstate()` on Cython
  paths. Use local-origin translation and numerically stable formulations to
  preserve precision. Unsupported extreme inputs do not require warning-free
  results.
- Preserve precision for far-from-origin coordinates. Translate coordinates
  to a local origin before scaling or forming products. Do not add
  absolute-coordinate pre-scaling or overflow fallbacks for unsupported
  extreme ranges. Avoid forming shoelace or cross-product terms from absolute
  far-from-origin coordinates without local translation.
- Verify both the Cython-enabled path and the pure-Python fallback with
  `EZDXF_DISABLE_C_EXT=1`. The pure-Python implementation is second-class and
  does not need to be fast, but it must remain correct and warning-clean for
  supported inputs.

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

Numerically unstable array expressions can lose precision for far-from-origin
coordinates, and extreme values can overflow and emit NumPy `RuntimeWarning`
messages. Translation to a local origin preserves precision for supported
survey and GIS coordinates on both the Cython and pure-Python paths. Extreme
ranges are unsupported and do not have a guaranteed result.

## Allowed Exceptions

NumPy use is allowed when:

- the input is already an `ndarray`, or the API contract requires an
  `ndarray` result
- a bulk batch transformation operates on large arrays and one-time conversion
  is not a per-point cost in the hot path
- a numerical algorithm needs vectorized array operations for performance,
  with validated input in the supported coordinate domain and local-origin
  translation for far-from-origin coordinates
- the code implements an `ndarray`-specific path and has a correct, warning-clean
  pure-Python fallback for supported inputs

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
- hide overflow or invalid-value warnings for supported inputs with
  `np.errstate()` on a Cython path instead of using local-origin translation
  or a numerically stable formulation
- compute shoelace or cross-product terms from absolute far-from-origin
  coordinates without local translation
- add overflow fallbacks or validation branches for unsupported extreme ranges
- duplicate validation logic instead of using `typesafe.py` or
  `typesafe_vectors.py`
- leave the pure-Python fallback untested for supported inputs or emit
  warnings for supported inputs with `EZDXF_DISABLE_C_EXT=1`
