# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
"""Check the embedded bidi tables against a local Unicode 16.0.0 directory.

Run python tools/check_bidi_tables.py UCD_DIR with BidiBrackets.txt and
BidiMirroring.txt from https://www.unicode.org/Public/16.0.0/ucd/.

For the separate conformance test, set EZDXF_BIDI_CHARACTER_TEST to the
path of BidiCharacterTest.txt. Run python -m pytest -k optional_bidi_character_data
tests/test_10_issues/test_issue_1259_rtl_mtext.py.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from runpy import run_path
import sys

VERSION = "16.0.0"


def read_mappings(path: Path, kinds: dict[str, dict[str, str]]) -> None:
    with path.open(encoding="utf8") as data:
        header = f"# {path.stem}-{VERSION}.txt"
        if data.readline().strip() != header:
            raise ValueError(f"{path}: expected {header!r}")
        for number, line in enumerate(data, 2):
            row = line.partition("#")[0].strip()
            if not row:
                continue
            fields = [field.strip() for field in row.split(";")]
            try:
                if "" in kinds:
                    source, target = fields
                    kind = ""
                else:
                    source, target, kind = fields
                table = kinds[kind]
                char = chr(int(source, 16))
                if char in table:
                    raise ValueError("duplicate mapping")
                table[char] = chr(int(target, 16))
            except (ValueError, KeyError, OverflowError) as error:
                raise ValueError(f"{path}:{number}: invalid mapping {row!r}") from error


def compare(name: str, expected: dict[str, str], actual: dict[str, str]) -> int:
    errors = 0
    for char in sorted(expected.keys() | actual.keys()):
        prefix = f"{name} U+{ord(char):04X}"
        if char not in actual:
            detail = f"missing mapping to U+{ord(expected[char]):04X}"
        elif char not in expected:
            detail = f"extra mapping to U+{ord(actual[char]):04X}"
        elif actual[char] != expected[char]:
            detail = (
                f"incorrect mapping to U+{ord(actual[char]):04X}, "
                f"expected U+{ord(expected[char]):04X}"
            )
        else:
            continue
        print(f"{prefix}: {detail}", file=sys.stderr)
        errors += 1
    if not errors:
        print(f"{name}: {len(actual)} mappings match Unicode {VERSION}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ucd_dir", type=Path)
    directory = parser.parse_args().ucd_dir
    # Check this checkout even if a different ezdxf version is installed.
    source = Path(__file__).resolve().parents[1] / "src/ezdxf/tools/_bidi.py"
    tables = run_path(str(source))
    if tables["UNICODE_TABLES_VERSION"] != VERSION:
        parser.error(f"expected Unicode {VERSION} in {source}")
    opening: dict[str, str] = {}
    closing: dict[str, str] = {}
    mirrors: dict[str, str] = {}
    try:
        read_mappings(directory / "BidiBrackets.txt", {"o": opening, "c": closing})
        read_mappings(directory / "BidiMirroring.txt", {"": mirrors})
    except (OSError, ValueError) as error:
        parser.error(str(error))
    errors = compare("_OPEN_TO_CLOSE", opening, tables["_OPEN_TO_CLOSE"])
    errors += compare("_CLOSE_TO_OPEN", closing, tables["_CLOSE_TO_OPEN"])
    errors += compare("_MIRROR_MAP", mirrors, tables["_MIRROR_MAP"])
    return int(errors != 0)


if __name__ == "__main__":
    sys.exit(main())
