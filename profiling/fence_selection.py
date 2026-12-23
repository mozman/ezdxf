# License: MIT License
"""Time bbox_crosses_fence on a grid of LINE entities or a DXF file.

Run this script with PYTHONPATH set to each checkout's src directory.
"""

import argparse
import gc
import json
import math
import platform
import random
import statistics
import time
from pathlib import Path

import ezdxf
from ezdxf import bbox, select


def grid(count):
    msp = ezdxf.new().modelspace()
    for i in range(count):
        x, y = i % 50, i // 50
        msp.add_line((x, y), (x + 0.6, y + 0.4))
    return list(msp)


def fence(entities, segments, scattered):
    bounds = bbox.extents(entities, fast=True)
    if not bounds.has_data:
        raise ValueError("drawing has no bounding box")
    left, bottom, _ = bounds.extmin
    width, height, _ = bounds.size
    rng = random.Random(427)
    points = []
    for i in range(segments + 1):
        if scattered:
            x, y = rng.random(), rng.random()
        else:
            x = i / segments
            y = 0.5 + 0.48 * math.sin(2 * math.tau * x)
        points.append((left + x * width, bottom + y * height))
    return points


def peak_bytes(operation):
    try:
        import tracemalloc
    except ImportError:  # PyPy
        return None
    gc.collect()
    tracemalloc.start()
    operation()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return peak


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dxf", type=Path)
    parser.add_argument("--entities", type=int, default=2000)
    parser.add_argument("--segments", type=int, default=512)
    parser.add_argument("--scattered", action="store_true")
    parser.add_argument("--cache", choices=("none", "cold", "warm"), default="none")
    parser.add_argument(
        "--setup-only", action="store_true", help="use an empty selection pool"
    )
    parser.add_argument("--repeat", type=int, default=10)
    args = parser.parse_args()
    if min(args.entities, args.segments, args.repeat) < 1:
        parser.error("entity, segment and repeat counts must be positive")

    if args.dxf:
        entities = list(ezdxf.readfile(args.dxf).modelspace())
    else:
        entities = grid(args.entities)
    vertices = fence(entities, args.segments, args.scattered)
    entity_count = len(entities)
    if args.setup_only:
        entities = []
    cache = bbox.Cache() if args.cache == "warm" else None

    def operation():
        return select.bbox_crosses_fence(
            vertices, entities, cache=bbox.Cache() if args.cache == "cold" else cache
        )

    expected = list(operation())
    operation()  # warm-up
    samples = []
    for _ in range(args.repeat):
        gc.collect()
        start = time.perf_counter()
        result = operation()
        samples.append((time.perf_counter() - start) * 1000)
        assert list(result) == expected

    median = statistics.median(samples)
    report = {
        "python": platform.python_version(),
        "source": ezdxf.__file__,
        "native_extensions": ezdxf.options.use_c_ext,
        "drawing": str(args.dxf or "grid"),
        "entities": entity_count,
        "setup_only": args.setup_only,
        "segments": args.segments,
        "scattered": args.scattered,
        "cache": args.cache,
        "selected": len(expected),
        "median_ms": median,
        "mad_ms": statistics.median(abs(t - median) for t in samples),
        "peak_bytes": peak_bytes(operation),
        "samples_ms": samples,
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
