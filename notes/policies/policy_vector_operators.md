# Policy: Use `Vec2`/`Vec3` Operators and Properties

## Rule

Code that operates on `Vec2`, `Vec3`, or compatible vector objects must use the
vector operators and properties. Do not rebuild vectors from their `.x`, `.y`,
and `.z` components.

These rules apply to the supported coordinate domain of the precision policy
(`precision_policy.md`). Extreme and subnormal inputs are not a compatibility
target.

Use:

- arithmetic: `a + b`, `a - b`, `a * s`, `s * a`, `a / s`, `-a`
- geometry methods: `.orthogonal()`, `.normalize(length)`, `.rotate(angle)`,
  `.distance()`, `.dot()`, `.det()`, `.isclose()`
- predicates: `.is_finite`, `.is_null`

Do not write:

```python
Vec2(a.x + b.x, a.y + b.y)
Vec2(a.x - b.x, a.y - b.y)
Vec2(a.x * scale, a.y * scale)
math.isfinite(v.x) and math.isfinite(v.y)
```

Write this instead:

```python
a + b
a - b
a * scale
v.is_finite
```

## Reason

Component arithmetic bypasses the vector operators, which the Cython vector
implementation accelerates. It also loses behavior that the vector methods
already implement: normalization through the shared magnitude calculation,
exact vector equality, finite checks, and consistent error handling. Manual
component math duplicates these rules and drifts when the vector classes
change.

## Allowed Exceptions

Component access is allowed only when:

- constructing a vector from external scalar input
- passing scalar coordinates to an API that requires numbers, such as
  `math.atan2(v.y, v.x)`
- implementing the vector classes or the accelerated kernels themselves
- an algorithm needs one component for scalar math and has no vector
  equivalent; add a short comment when the reason is not obvious

If a vector operation or predicate is missing, add it to the vector
implementation or use an existing method. Do not work around it with component
arithmetic.

## Review Check

Reject changes that contain `Vec2(a.x ± b.x, a.y ± b.y)` or similar
component-wise rebuilding unless one of the allowed exceptions applies.
