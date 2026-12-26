#  Copyright (c) 2026, Manfred Moitzi
#  License: MIT License
"""Create 40-case RTL/bidirectional MTEXT DXF examples for visual CAD checks.

Generates ``mtext_rtl_source.dxf`` (original MTEXT entities) and
``mtext_rtl_exploded.dxf`` (exploded via :class:`ezdxf.addons.MTextExplode`)
using the free ``DejaVuSans.ttf`` font (https://dejavu-fonts.github.io/).
"""

from __future__ import annotations
import argparse
from pathlib import Path
import ezdxf
from ezdxf.addons.mtxpl import MTextExplode
from ezdxf.fonts import fonts

FONT = "DejaVuSans.ttf"
STYLE = "ReproDejaVuSans"

ROWS: list[tuple[str, str, float]] = [
    ("AR_PURE", "تفاصيل تسليح الجسر", 95),
    ("HE_PURE", "פרטי קורת בטון", 95),
    ("AR_MIXED", "تفاصيل الجسر (B-12) — 250 mm", 95),
    ("HE_MIXED", "פרטי קורת בטון (B-12) — 250 mm", 95),
    ("EN_CONTROL", "Beam B-12 — 250 mm", 95),
    ("EN_MIXED_HE", "Beam B-12: פרטי קורת בטון (250 mm)", 95),
    ("AR_NUM", "الجسر ١٢٣٤ — B-12", 95),
    ("AR_WRAP", "تفاصيل الجسر (B-12) — 250 mm وتفاصيل التسليح", 33),
    ("HE_WRAP", "פרטי קורת בטון (B-12) — 250 mm פרטי חיזוק", 33),
    ("AR_LEFT", r"\pxql;" + "تفاصيل الجسر (B-12) 250 mm وتفاصيل التسليح", 45),
    ("AR_RIGHT", r"\pxqr;" + "تفاصيل الجسر (B-12) 250 mm وتفاصيل التسليح", 45),
    ("AR_CENTER", r"\pxqc;" + "تفاصيل الجسر (B-12) 250 mm وتفاصيل التسليح", 45),
    ("AR_JUSTIFY", r"\pxqj;" + "تفاصيل الجسر (B-12) 250 mm وتفاصيل التسليح", 45),
    ("HE_TAB", r"\pxt20,45;" + "שלום\tעולם שני", 95),
    ("AR_FRACTION", "تفاصيل " + r"\S1/2;" + " الجسر", 95),
    ("AR_INLINE", "تف" + r"{\C1;اص}" + "يل " + r"{\H1.3x;" + "الجسر" + "}", 95),
    (
        "AR_STROKES",
        r"\L" + "تفاصيل B-12 الجسر" + r"\l \O" + "تسليح" + r"\o \K" + "250 mm" + r"\k",
        95,
    ),
    ("EN_LRM", "Beam\u200e B-12 (250 mm)", 95),
    ("AR_JOIN", "تس\u200dليح B-12", 95),
    # Additional Arabic cases from 05-arabic-native.dxf (AutoCAD 2027).
    ("AR01", "تفاصيل تسليح الجسر", 95),
    ("AR02", "تفاصيل الجسر (B-12) — 250 mm", 95),
    ("AR03", "عرض الجسر 250 مم", 95),
    ("AR04", "عرض الجسر ٢٥٠ مم", 95),
    ("AR05", "تسليح الجسر 250 mm", 95),
    ("AR06", "مقطع العمود C-04", 95),
    ("AR07", "منسوب الطابق +3.25 m", 95),
    ("AR08", "تباعد القضبان ١٢٫٥ سم", 95),
    ("AR09", "قطر القضيب Ø16 mm", 95),
    ("AR10", "الطابق الأوّل", 95),
    ("AR11", "تَفَاصِيلُ التَّسْلِيحِ", 95),
    ("AR12", "لا يوجد تداخل", 95),
    ("AR13", "تس\u200dليح الجسر", 95),
    ("AR14", "تس\u200cليح الجسر", 95),
    ("AR15", r"تف{\C1;اص}يل الجسر", 95),
    ("AR16", r"تفاصيل {\C1;تسليح} الجسر", 95),
    ("AR17", "الجسر\tعرض المقطع", 95),
    ("AR18", r"مقياس الرسم \S1/2;", 95),
    ("AR19", r"\pxqr;تسليح الجسر 250 mm", 95),
    ("AR20", "عرض المقطع 250 mm وارتفاعه 500 mm", 95),
]
COLUMNS = ("AR_COLUMNS", ["تفاصيل الجسر B-12", "تسليح الجسر 250 mm"])


def create_source_dxf(output: Path) -> None:
    doc = ezdxf.new("R2018")
    style = doc.styles.new(STYLE, dxfattribs={"font": FONT})
    style.set_extended_font_data("DejaVu Sans")
    msp = doc.modelspace()
    for i, (name, value, width) in enumerate(ROWS):
        y = -i * 48
        doc.layers.new(name)
        msp.add_text(
            name,
            dxfattribs={"insert": (0, y - 3), "height": 2.1, "style": STYLE},
        )
        msp.add_mtext(
            value,
            dxfattribs={
                "style": STYLE,
                "layer": name,
                "insert": (42, y),
                "char_height": 3,
                "width": width,
                "attachment_point": 1,
            },
        )
    name, content = COLUMNS
    y = -len(ROWS) * 48
    doc.layers.new(name)
    msp.add_text(
        name,
        dxfattribs={"insert": (0, y - 3), "height": 2.1, "style": STYLE},
    )
    msp.add_mtext_static_columns(
        content,
        width=42,
        gutter_width=5,
        height=30,
        dxfattribs={
            "style": STYLE,
            "layer": name,
            "insert": (42, y),
            "char_height": 3,
            "attachment_point": 1,
        },
    )
    doc.set_modelspace_vport(height=48 * (len(ROWS) + 1) + 15, center=(75, y / 2))
    doc.saveas(output)


def explode_dxf(source: Path, output: Path) -> None:
    doc = ezdxf.readfile(source)
    msp = doc.modelspace()
    fonts.build_system_font_cache()
    face = fonts.find_font_face(FONT)
    if face.family.lower().replace(" ", "") != "dejavusans":
        raise RuntimeError(
            f"Expected DejaVu Sans, not {face!r}. Install DejaVuSans.ttf and rebuild font cache."
        )
    with MTextExplode(msp) as xpl:
        for entity in list(msp.query("MTEXT")):
            xpl.explode(entity)
    doc.saveas(output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--outdir",
        type=Path,
        default=Path("."),
        help="Directory for generated DXF files.",
    )
    args = parser.parse_args()
    args.outdir.mkdir(parents=True, exist_ok=True)
    source = args.outdir / "mtext_rtl_source.dxf"
    exploded = args.outdir / "mtext_rtl_exploded.dxf"
    create_source_dxf(source)
    explode_dxf(source, exploded)
    print(f"Created {source} and {exploded}")


if __name__ == "__main__":
    main()
