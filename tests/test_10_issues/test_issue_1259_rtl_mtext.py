#  Copyright (c) 2026, Hasan Zayni
#  License: MIT License

import os
import unicodedata
import pytest
import ezdxf
from ezdxf.addons import MTextExplode
from ezdxf.addons.drawing import RenderContext
from ezdxf.addons.drawing.mtext_complex import ComplexMTextRenderer
from ezdxf.entities import get_font_name
from ezdxf.enums import MTextEntityAlignment
from ezdxf.fonts import fonts
from ezdxf.tools import _bidi
from ezdxf.tools import text_layout as tl
from ezdxf.tools.text_size import WordSizeDetector, mtext_size


def _explode_entities(mtext_content: str, *, font: str = "", **dxfattribs):
    doc = ezdxf.new()
    if font:
        doc.styles.get("Standard").dxf.font = font
    msp = doc.modelspace()
    mtext = msp.add_mtext(mtext_content, dxfattribs=dxfattribs)
    with MTextExplode(msp) as explode:
        explode.explode(mtext, destroy=True)
    return list(msp.query("TEXT")), list(msp.query("LINE"))


def _explode_lines(mtext_content: str, **dxfattribs) -> tuple[list[list[str]], list]:
    texts, stroke_lines = _explode_entities(mtext_content, **dxfattribs)
    lines_by_y: dict[float, list] = {}
    for entity in texts:
        y = round(entity.dxf.insert.y, 4)
        lines_by_y.setdefault(y, []).append(entity)

    ordered_lines: list[list[str]] = []
    for y in sorted(lines_by_y.keys(), reverse=True):
        row = sorted(lines_by_y[y], key=lambda e: e.dxf.insert.x)
        ordered_lines.append([e.dxf.text for e in row])
    return ordered_lines, stroke_lines


def test_hebrew_single_line_word_order():
    lines, _ = _explode_lines("החתול בתוך השק", char_height=1.0, width=100.0)
    assert lines == [["השק", "בתוך", "החתול"]]


def test_arabic_single_line_word_order():
    lines, _ = _explode_lines("القط في الحقيبة", char_height=1.0, width=100.0)
    assert lines == [["الحقيبة", "في", "القط"]]


@pytest.mark.parametrize("attachment", list(MTextEntityAlignment))
@pytest.mark.parametrize(
    "prefix,alignment", [("", None), (r"\pxql;", 0), (r"\pxqc;", 1), (r"\pxqr;", 2)]
)
@pytest.mark.parametrize(
    "content,expected",
    [
        ("פרטי קורת בטון", ["בטון", "קורת", "פרטי"]),
        ("פרטי קורת בטון (B-12)", ["בטון", "קורת", "פרטי", "(B-12)"]),
        ("تفاصيل تسليح الجسر", ["الجسر", "تسليح", "تفاصيل"]),
        ("تفاصيل الجسر 250 mm", ["الجسر", "تفاصيل", "250", "mm"]),
    ],
    ids=["hebrew", "mixed-hebrew", "arabic", "mixed-arabic"],
)
def test_rtl_attachment_point(attachment, prefix, alignment, content, expected):
    width, height = 60, 2
    texts, _ = _explode_entities(
        prefix + content,
        insert=(100, 50),
        width=width,
        char_height=height,
        attachment_point=attachment,
    )
    texts.sort(key=lambda e: e.dxf.insert.x)
    assert [e.dxf.text for e in texts] == expected
    font = fonts.make_font(get_font_name(texts[0]), height)
    offsets = [0.0]
    for word in expected[:-1]:
        offsets.append(offsets[-1] + font.text_width(word) + font.space_width())
    line_width = offsets[-1] + font.text_width(expected[-1])
    row, column = divmod(attachment - 1, 3)
    if alignment is None:
        alignment = column
    left = 100 - column * width / 2 + alignment * (width - line_width) / 2
    baseline = 50 - height + row * height / 2
    for entity, offset in zip(texts, offsets):
        assert entity.dxf.insert.x == pytest.approx(left + offset)
        assert entity.dxf.insert.y == pytest.approx(baseline)


@pytest.mark.parametrize(
    "content,expected",
    [
        ("א\u200eב", ["א", "ב"]),
        ("\u2067אב\u2069\u2067גד\u2069", ["אב", "גד"]),
    ],
    ids=["lrm", "adjacent-rtl-isolates"],
)
def test_control_only_runs_separate_rtl_runs_without_adding_width(content, expected):
    texts, _ = _explode_entities(content, char_height=1, width=100)
    texts.sort(key=lambda e: e.dxf.insert.x)
    assert [e.dxf.text for e in texts] == expected
    font = fonts.make_font(get_font_name(texts[0]), 1)
    assert texts[0].dxf.insert.x == pytest.approx(0)
    assert texts[1].dxf.insert.x == pytest.approx(font.text_width(expected[0]))


def test_control_only_paragraph_preserves_blank_line_height():
    def baselines(middle):
        texts, _ = _explode_entities(f"א\\P{middle}\\Pב", char_height=1, width=100)
        return [e.dxf.insert.y for e in texts]

    assert baselines("\u2067\u2069") == pytest.approx(baselines(""))


def test_rtl_wrapping_preserves_logical_line_membership():
    lines, _ = _explode_lines("ראשון שני שלישי רביעי", char_height=1.0, width=10.0)
    assert len(lines) >= 2
    assert lines[0][-1] == "ראשון"
    assert lines[-1][0] == "רביעי"
    reconstructed = [word for line in lines for word in reversed(line)]
    assert reconstructed == ["ראשון", "שני", "שלישי", "רביעי"]


def test_rtl_with_embedded_ltr_and_numbers():
    lines, _ = _explode_lines("שלום hello world 123 עולם", char_height=1.0, width=200.0)
    assert lines == [["שלום", "hello", "world", "123", "עולם"]]


def test_ltr_paragraph_with_embedded_hebrew_and_trailing_period():
    lines, _ = _explode_lines("Say שלום עולם.", char_height=1.0, width=200.0)
    assert lines == [["Say", "עולם", "שלום", "."]]


def test_autocad_parenthesized_number_between_rtl_runs():
    lines, _ = _explode_lines("ערך (123) סוף", char_height=1.0, width=200.0)
    assert lines == [["ערך", "(123)", "סוף"]]


def test_rtl_fullwidth_brackets_and_math_mirror():
    lines, _ = _explode_lines("ערך （123） סוף", char_height=1.0, width=200.0)
    assert lines == [["ערך", "（123）", "סוף"]]
    assert _bidi.mirror_neutral_rtl("≤") == "≥"


def test_rtl_combining_marks_and_variation_selector_preserved():
    assert _bidi.mirror_neutral_rtl("!\u0301") == "!\u0301"
    assert _bidi.mirror_neutral_rtl("\u2764\ufe0f") == "\u2764\ufe0f"


def test_bidi_isolating_run_sequence_and_explicit_levels():
    base, levels = _bidi.resolve_levels("A\u2067\u05d0\u05d0\u2069 123")
    assert base == 0
    assert levels == [0, 0, 1, 1, 0, 0, 0, 0, 0]

    base2, levels2 = _bidi.resolve_levels("A\u202babc\u202c123")
    assert base2 == 0
    assert levels2[-3:] == [2, 2, 2]

    # Unmatched PDI must be ignored during paragraph base direction (UAX #9 P2).
    base3, _ = _bidi.resolve_levels("\u2069שלום")
    assert base3 == 1

    # N0 propagates resolved bracket direction to trailing original NSMs.
    _, levels4 = _bidi.resolve_levels("A\u05d0(\u05d1)\u0301A")
    assert levels4[4] == levels4[5] == 1


def test_explicit_controls_stripped_and_zwj_preserved():
    # Explicit RTL override activates bidi and strips controls.
    lines, _ = _explode_lines("\u202e123\u202c", char_height=1.0, width=100.0)
    assert lines == [["321"]]

    # Controls inside stacked fractions in an RTL paragraph are stripped.
    texts_stack, _ = _explode_entities(
        "שלום \\S\u202a1\u202c/\u202a2\u202c;", char_height=1.0, width=100.0
    )
    assert {e.dxf.text for e in texts_stack} == {"שלום", "1", "2"}

    # Backward compatibility: pure-LTR paragraphs with LRM/RLM/ALM/LRE or
    # standalone Arabic-Indic digits (AN) stay on the unchanged LTR path.
    assert _explode_lines("Beam\u200e B-12", char_height=1.0, width=100.0)[0] == [
        ["Beam\u200e", "B-12"]
    ]
    assert _explode_lines("Beam\u200f B-12", char_height=1.0, width=100.0)[0] == [
        ["Beam\u200f", "B-12"]
    ]
    assert _explode_lines("Beam\u061c B-12", char_height=1.0, width=100.0)[0] == [
        ["Beam\u061c", "B-12"]
    ]
    assert _explode_lines("\u202aABC\u202c", char_height=1.0, width=100.0)[0] == [
        ["\u202aABC\u202c"]
    ]
    assert _explode_lines("Beam ١٢٣٤", char_height=1.0, width=100.0)[0] == [
        ["Beam", "١٢٣٤"]
    ]

    # Shaping joiners (ZWJ, ZWNJ) are preserved in bidi-activated paragraphs.
    zwj_word = "تس\u200dليح"
    zwnj_word = "می\u200cخواهم"
    lines_zwj, _ = _explode_lines(
        f"{zwj_word} {zwnj_word} B-12", char_height=1.0, width=100.0
    )
    assert lines_zwj == [[zwnj_word, zwj_word, "B-12"]]


def test_bidi_classification_uses_python_unicode_database():
    # Unicode 16.0 added GARAY CAPITAL LETTER A.
    letter = "\U00010d50"
    is_rtl = unicodedata.bidirectional(letter) == "R"
    assert _bidi.has_rtl(letter) is is_rtl
    assert _bidi.resolve_levels(letter) == (int(is_rtl), [int(is_rtl)])


def test_unicode_bidi_tables_completeness_and_symmetry():
    assert _bidi.UNICODE_TABLES_VERSION == "16.0.0"
    assert len(_bidi._OPEN_TO_CLOSE) == 64
    assert len(_bidi._CLOSE_TO_OPEN) == 64
    assert len(_bidi._MIRROR_MAP) == 428
    # Specific math/operator mirrors from Unicode BidiMirroring.txt
    assert _bidi.mirror_neutral_rtl("\u2215") == "\u29f5"
    assert _bidi.mirror_neutral_rtl("\u223c") == "\u223d"
    assert _bidi.mirror_neutral_rtl("\u2243") == "\u22cd"
    for ch, mirrored in _bidi._MIRROR_MAP.items():
        assert _bidi._MIRROR_MAP[mirrored] == ch
        # Skip code points unassigned in older Python unicodedata (e.g. U+2E55..U+2E5C on Python 3.10)
        if unicodedata.category(ch) != "Cn":
            assert unicodedata.mirrored(ch) == 1


@pytest.mark.parametrize(
    "text,base_arg,exp_base,exp_levels,exp_order",
    [
        # Nested brackets (Unicode BidiCharacterTest.txt line 42)
        (
            "\u05d0\u05d1(\u05d2\u05d3[&ef].)\u0067\u0068",
            0,
            0,
            [1, 1, 0, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0],
            [1, 0, 2, 4, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13],
        ),
        # Overrides mixed with isolates (BidiCharacterTest.txt line 59)
        (
            "\u202ea\u202ab\u202c\u2066c\u2069\u202ad\u202ce\u202c",
            None,
            0,
            [None, 1, None, 2, None, 1, 2, 1, None, 2, None, 1, None],
            [11, 9, 7, 6, 5, 3, 1],
        ),
        # FSI + LRO + RLE mixed (BidiCharacterTest.txt line 61)
        (
            "\u202d\u05d0\u202b\u05d1\u202c\u2068\u05d2\u2069\u202b\u05d3\u202c\u05d4\u202c",
            None,
            1,
            [None, 2, None, 3, None, 2, 3, 2, None, 3, None, 2, None],
            [1, 3, 5, 6, 7, 9, 11],
        ),
        # NSM after closing bracket (BidiCharacterTest.txt line 87)
        (
            "\u0661(\u0662)\u0331",
            0,
            0,
            [2, 1, 2, 1, 1],
            [4, 3, 2, 1, 0],
        ),
        # Unmatched isolate initiator (BidiCharacterTest.txt line 127)
        (
            "\u05d0\u2067\u202aA",
            1,
            1,
            [1, 1, None, 4],
            [3, 1, 0],
        ),
        # L1 reset before segment separator TAB (BidiCharacterTest.txt line 254)
        (
            "\u0661\t(\u0662)",
            None,
            0,
            [2, 0, 1, 2, 1],
            [0, 1, 4, 3, 2],
        ),
        # Unmatched PDI (BidiCharacterTest.txt line 267)
        (
            "\u0661\u2069(\u0662)",
            None,
            0,
            [2, 1, 1, 2, 1],
            [4, 3, 2, 1, 0],
        ),
        # UAX #9 X6: BN exempt from RLO override (BidiTest.txt line 34605 / 67006)
        (
            "\u202e\u200b\u202c0",
            0,
            0,
            [None, None, None, 0],
            [3],
        ),
        (
            "\u05d0+\u202e\u200b",
            0,
            0,
            [1, 0, None, None],
            [0, 1],
        ),
        # L1 reset before paragraph separator B
        (
            "\u05d0 \nA",
            0,
            0,
            [1, 0, 0, 0],
            [0, 1, 2, 3],
        ),
    ],
)
def test_uax9_official_conformance_vectors(
    text, base_arg, exp_base, exp_levels, exp_order
):
    got_base, got_levels = _bidi.resolve_levels(text, base_level=base_arg)
    assert got_base == exp_base

    classes = [unicodedata.bidirectional(ch) for ch in text]
    is_sep = [c in ("B", "S") for c in classes]
    is_ws = [
        c in ("WS", "FSI", "LRI", "RLI", "PDI", "BN", "LRE", "RLE", "LRO", "RLO", "PDF")
        for c in classes
    ]
    got_full_order = _bidi.reorder_visual_indices(
        got_levels, is_ws, got_base, is_separator=is_sep
    )
    got_order = [i for i in got_full_order if exp_levels[i] is not None]
    assert got_order == exp_order

    # Verify L1-adjusted levels via _bidi.apply_l1_levels match official expectations.
    l1_levels = _bidi.apply_l1_levels(got_levels, is_ws, got_base, is_separator=is_sep)
    for got_lvl, exp_lvl in zip(l1_levels, exp_levels):
        if exp_lvl is not None:
            assert got_lvl == exp_lvl


def test_uax9_depth_and_bracket_overflow_and_mismatched_brackets():
    # Explicit embedding depth caps at max_depth=125; I2 adds +1 for 'L' -> resolved 126.
    deep_rle_l = "\u202b" * 140 + "A" + "\u202c" * 140
    base, levels = _bidi.resolve_levels(deep_rle_l, base_level=0)
    assert base == 0
    assert max(levels) == 126

    deep_rle_r = "\u202b" * 140 + "\u05d0" + "\u202c" * 140
    _, levels_r = _bidi.resolve_levels(deep_rle_r, base_level=0)
    assert max(levels_r) == 125

    deep_iso = "\u2067" * 140 + "A" + "\u2069" * 140
    base_i, levels_i = _bidi.resolve_levels(deep_iso, base_level=0)
    assert base_i == 0
    assert max(levels_i) == 126

    # Bracket stack overflow (> 63 nested '(') per BD16 stops pairing before any ')':
    # at 63 nested brackets, closing ')' pairs via N0 to L (level 0);
    # at 64 nested brackets, overflow leaves ')' unpaired between two R chars -> level 1.
    s_ok = "(" * 63 + "A\u05d0" + ")" * 63 + "\u05d1"
    s_ov = "(" * 64 + "A\u05d0" + ")" * 64 + "\u05d1"
    _, l_ok = _bidi.resolve_levels(s_ok, base_level=0)
    _, l_ov = _bidi.resolve_levels(s_ov, base_level=0)
    assert l_ok[63 + 2 + 62] == 0
    assert l_ov[64 + 2 + 63] == 1

    # Mismatched brackets: outer () pairs around 'A' with RTL base -> level 1;
    # unmatched '[' stays ON and resolves via N2 to embed_dir (level 1).
    _, m_levels = _bidi.resolve_levels("\u05d0([A)]", base_level=1)
    assert m_levels == [1, 1, 1, 2, 1, 1]


@pytest.mark.parametrize("number", ["250", "12.5", "1/2"])
def test_autocad_western_numbers_follow_arabic_run(number):
    lines, _ = _explode_lines(f"تسليح الجسر {number} mm", char_height=1, width=200)
    assert lines == [["الجسر", "تسليح", number, "mm"]]


def test_arabic_indic_digits_keep_their_bidi_class():
    lines, _ = _explode_lines("الجسر ١٢٣٤ — B-12", char_height=1, width=200)
    assert lines == [["١٢٣٤", "الجسر", "—", "B-12"]]


def test_even_level_parity_counterexample_requires_exact_level_split():
    # Logical token "A\u0661\u05d0" has resolved levels [0, 2, 1]:
    # L2 must produce visual order ["A", "\u05d0", "\u0661"]; coalescing even levels
    # 0 and 2 before L2 would fail to place "\u05d0" between "A" and "\u0661".
    base, levels = _bidi.resolve_levels("A\u0661\u05d0")
    assert base == 0
    assert levels == [0, 2, 1]
    assert _bidi.reorder_visual_indices(levels, [False, False, False], base) == [
        0,
        2,
        1,
    ]
    lines, _ = _explode_lines("A\u0661\u05d0", char_height=1.0, width=100.0)
    assert lines == [["A", "\u05d0", "\u0661"]]


def test_line_constructor_base_bidi_level_and_cached_flag():
    ltr_line = tl.LeftLine(width=20.0)
    ltr_line.append(tl.Text(width=3.0, height=1.0))
    assert ltr_line._has_bidi() is False

    rtl_line = tl.RightLine(width=20.0, base_bidi_level=1)
    assert rtl_line._has_bidi() is True

    mixed_line = tl.LeftLine(width=20.0, base_bidi_level=0)
    rtl_cell = tl.Text(width=3.0, height=1.0)
    rtl_cell.bidi_level = 1
    mixed_line.append(tl.RigidConnection([tl.Text(width=2.0, height=1.0), rtl_cell]))
    assert mixed_line._has_bidi() is True


def test_drawing_addon_hebrew_word_placement_and_logical_cell_passthrough():
    """Verify ComplexMTextRenderer places Hebrew words in visual RTL order.

    Note: ezdxf.fonts.ttfonts renders each cell's characters in logical order
    without intra-cell bidi reordering or Arabic contextual shaping.
    """
    doc = ezdxf.new()
    msp = doc.modelspace()
    mtext = msp.add_mtext("שלום עולם", dxfattribs={"char_height": 3.0, "width": 100.0})

    recorded: list[tuple[str, float]] = []

    class CaptureBackend:
        def draw_line(self, start, end, properties):
            pass

        def draw_filled_polygon(self, points, properties):
            pass

        def draw_text(self, text, transform, properties, cap_height):
            recorded.append((text, float(transform[3, 0])))

    ctx = RenderContext(doc)
    props = ctx.resolve_all(mtext)
    cmr = ComplexMTextRenderer(ctx, CaptureBackend(), props)
    layout = cmr.layout_engine(mtext)
    layout.place()
    layout.render(mtext.ucs().matrix)

    ordered = sorted(recorded, key=lambda item: item[1])
    assert [word for word, _ in ordered] == ["עולם", "שלום"]
    assert ordered[0][1] < ordered[1][1]


@pytest.mark.parametrize("level,short_x,tall_x", [(0, 0, 1), (1, 1, 0)])
def test_rigid_connection_aligns_mixed_heights_at_the_top(level, short_x, tall_x):
    short = tl.Text(1, 1)
    gap = tl.NonBreakingSpace(0)
    tall = tl.Text(1, 2)
    short.bidi_level = gap.bidi_level = tall.bidi_level = level
    group = tl.RigidConnection([short, gap, tall])
    line = tl.LeftLine(10)
    line.append(group)
    line.place(0, 10)

    assert group.final_location() == (0, 10)
    assert short.final_location() == (short_x, 10)
    assert tall.final_location() == (tall_x, 10)


def test_bidi_uses_outer_rigid_connection_alignment():
    short = tl.Text(1, 1, valign=tl.CellAlignment.TOP)
    mid = tl.Text(1, 2)
    tall = tl.Text(1, 3)
    short.bidi_level = mid.bidi_level = tall.bidi_level = 1
    nested = tl.RigidConnection([short, mid])
    group = tl.RigidConnection([nested, tall], valign=tl.CellAlignment.CENTER)
    filler = tl.Text(1, 5)
    line = tl.LeftLine(10)
    line.append(group)
    line.append(filler)
    line.place(0, 10)

    assert group.final_location() == tall.final_location() == (0, 9)
    assert nested.final_location() == mid.final_location() == (1, 9)
    assert short.final_location() == (2, 9)
    assert nested.bbox().extmin.isclose((1, 7))
    assert nested.bbox().extmax.isclose((3, 9))
    assert group.bbox().extmin.isclose((0, 6))
    assert group.bbox().extmax.isclose((3, 9))
    assert list(line.flatten()) == [short, mid, tall, filler]


def test_mixed_direction_rigid_connection_bbox_covers_all_children():
    doc = ezdxf.new()
    msp = doc.modelspace()
    mtext = msp.add_mtext("A\u05d0 \u05d1", dxfattribs={"char_height": 1, "width": 100})
    layout = WordSizeDetector().layout_engine(mtext)
    layout.place()
    groups = [
        cell
        for col in layout
        for para in col
        for line in para
        for cell in line.cells()
        if isinstance(cell, tl.RigidConnection)
    ]
    assert len(groups) == 1
    group = groups[0]
    box = group.bbox()
    # The other Hebrew word lies between the children.
    assert box.size.x > group.total_width
    for child in group:
        if child.is_visible:
            child_box = child.bbox()
            assert box.extmin.x <= child_box.extmin.x + 1e-6
            assert box.extmax.x >= child_box.extmax.x - 1e-6


def test_rtl_inline_color_split_word_and_rigid_connection_location():
    doc = ezdxf.new()
    msp = doc.modelspace()
    mtext = msp.add_mtext(
        r"{\C1;שלו}{\C2;ם}", dxfattribs={"char_height": 1.0, "width": 100.0}
    )
    detector = WordSizeDetector()
    layout = detector.layout_engine(mtext)
    layout.place()
    for col in layout:
        for para in col:
            for line in para:
                for cell in line.cells():
                    loc = cell.final_location()
                    assert loc[0] is not None and loc[1] is not None

    lines, _ = _explode_lines(r"{\C1;שלו}{\C2;ם}", char_height=1.0, width=100.0)
    assert lines == [["ם", "שלו"]]


def test_rtl_nbsp_and_stack_fraction_preserve_order():
    lines_nbsp1, _ = _explode_lines(r"שלום\~ עולם", char_height=1.0, width=100.0)
    assert lines_nbsp1 == [["עולם", "שלום"]]

    lines_nbsp2, _ = _explode_lines(r"שלום \~עולם", char_height=1.0, width=100.0)
    assert lines_nbsp2 == [["עולם", "שלום"]]

    # 1\S1/2; stays together between "שלום" (right) and "עולם" (left).
    texts, _ = _explode_entities(r"שלום 1\S1/2; עולם", char_height=1.0, width=100.0)
    by_text = {e.dxf.text: e.dxf.insert.x for e in texts}
    assert by_text["שלום"] < by_text["1"] < by_text["עולם"]

    # Divider-free \Sword; behaves like a normal word.
    lines_no_div, _ = _explode_lines(r"\Sשלום; ABC", char_height=1.0, width=100.0)
    assert lines_no_div == [["שלום", "ABC"]]


def test_trailing_ignored_wrap_at_dimline_creates_no_extra_paragraph():
    doc = ezdxf.new()
    msp = doc.modelspace()
    m1 = msp.add_mtext(r"ABC\P", dxfattribs={"char_height": 1.0, "width": 100.0})
    m2 = msp.add_mtext(r"ABC\P\X", dxfattribs={"char_height": 1.0, "width": 100.0})
    assert mtext_size(m1).total_height == pytest.approx(mtext_size(m2).total_height)


def test_rtl_tab_field_reorders_without_collision():
    texts, _ = _explode_entities("שלום\tעולם שני", char_height=1.0, width=100.0)
    ordered = sorted(texts, key=lambda e: e.dxf.insert.x)
    assert [e.dxf.text for e in ordered] == ["שלום", "שני", "עולם"]
    # Second field words must have positive separation, not collide at the same X.
    assert ordered[2].dxf.insert.x - ordered[1].dxf.insert.x > 1.5


def test_underline_continuous_in_rtl_and_mixed_direction_runs():
    def assert_contiguous_strokes(stroke_lines):
        spans = sorted(
            (round(line.dxf.start.x, 4), round(line.dxf.end.x, 4))
            for line in stroke_lines
        )
        assert len(spans) >= 2
        for prev_span, next_span in zip(spans, spans[1:]):
            assert prev_span[1] == pytest.approx(next_span[0], abs=1e-4)

    _, rtl_strokes = _explode_lines(r"\Lשלום עולם\l", char_height=1.0, width=100.0)
    assert_contiguous_strokes(rtl_strokes)

    _, mixed_rtl_strokes = _explode_lines(
        r"\Lשלום ABC DEF עולם\l", char_height=1.0, width=200.0
    )
    assert_contiguous_strokes(mixed_rtl_strokes)

    _, mixed_ltr_strokes = _explode_lines(
        r"\LSay שלום עולם now\l", char_height=1.0, width=200.0
    )
    assert_contiguous_strokes(mixed_ltr_strokes)


def test_rtl_justified_last_line_starts_at_left_margin():
    doc = ezdxf.new()
    msp = doc.modelspace()
    mtext = msp.add_mtext(
        r"\pqj;ראשון שני שלישי רביעי חמישי",
        dxfattribs={"char_height": 1.0, "width": 12.0},
    )
    detector = WordSizeDetector()
    layout = detector.layout_engine(mtext)
    layout.place(x=10.0, y=0.0)
    lines = [line for col in layout for para in col for line in para]
    assert len(lines) >= 2
    last_line = lines[-1]
    line_x, _ = last_line.final_location()
    text_cells = [c for c in last_line if isinstance(c, tl.Text)]
    min_cell_x = min(c.final_location()[0] for c in text_cells)
    max_cell_right = max(c.final_location()[0] + c.total_width for c in text_cells)
    assert line_x == pytest.approx(min_cell_x, abs=1e-6)
    assert line_x == pytest.approx(10.0)
    assert max_cell_right < 22.0


def test_text_render_stroke_extend_left_preserves_right_border():
    recorded: list[tuple[float, float]] = []

    class Recorder(tl.DoNothingRenderer):
        def line(self, x1, y1, x2, y2, m=None):
            recorded.append((x1, x2))

    cell = tl.Text(
        width=10.0, height=2.0, stroke=tl.Stroke.UNDERLINE, renderer=Recorder()
    )
    cell.place(5.0, 2.0)
    cell.render_stroke(extend_left=2.0, extend_right=0.0)
    assert recorded == [(3.0, 15.0)]


def test_repeated_place_is_idempotent_and_matches_word_size_detector():
    doc = ezdxf.new()
    msp = doc.modelspace()
    mtext = msp.add_mtext(
        "החתול בתוך השק", dxfattribs={"char_height": 1.0, "width": 100.0}
    )

    detector = WordSizeDetector()
    layout = detector.layout_engine(mtext)
    layout.place()
    first_boxes = [
        cell.final_location()
        for col in layout
        for para in col
        for line in para
        for cell in line
        if isinstance(cell, tl.Text)
    ]
    layout.place()
    second_boxes = [
        cell.final_location()
        for col in layout
        for para in col
        for line in para
        if isinstance(line, tl.AbstractLine)
        for cell in line
        if isinstance(cell, tl.Text)
    ]
    assert first_boxes == second_boxes
    assert first_boxes[0][0] > first_boxes[1][0] > first_boxes[2][0]


@pytest.mark.parametrize("line_type", [tl.LeftLine, tl.CenterLine, tl.RightLine])
def test_unlocked_tab_resets_preceding_space(line_type):
    # The Hebrew words in "A אב \tגד" straddle a segment separator.
    line = line_type(20)
    first = tl.Text(2, 1)
    second = tl.Text(2, 1)
    space = tl.Space(1)
    tab = tl.Tabulator(1)
    first.bidi_level = space.bidi_level = tab.bidi_level = second.bidi_level = 1
    line.append(tl.Text(1, 1))
    line.append(tl.Space(1))
    line.append(first)
    line.append(space)
    if line.has_tab_support:
        line.append_with_tab(second, tab)
    else:
        line.append(tab)
        line.append(second)
    line.place(0, 0)
    offsets = dict(line._visual_layout())
    assert offsets[first] < offsets[space] < offsets[second]
    assert second.final_location()[0] - first.final_location()[0] == pytest.approx(4)


@pytest.mark.parametrize("label", ["تفاصيل الجسر", "פרטי קורת בטון"])
def test_mixed_mtext_preserves_autocad_suffix(label):
    lines, _ = _explode_lines(label + " (B-12) — 250 mm", char_height=3, width=95)
    assert lines == [[*reversed(label.split()), "(B-12)", "—", "250", "mm"]]


def test_optional_bidi_character_data():
    path = os.getenv("EZDXF_BIDI_CHARACTER_TEST")
    if not path:
        pytest.skip(
            "Set EZDXF_BIDI_CHARACTER_TEST to the Unicode BidiCharacterTest.txt file"
        )
    count = 0
    with open(path, encoding="utf8") as data:
        for row in data:
            if not row.strip() or row.startswith("#"):
                continue
            codes, direction, base, levels, order = row.split(";")
            test_uax9_official_conformance_vectors(
                "".join(chr(int(c, 16)) for c in codes.split()),
                None if direction == "2" else int(direction),
                int(base),
                [None if x == "x" else int(x) for x in levels.split()],
                list(map(int, order.split())),
            )
            count += 1
    assert count > 0


def test_plain_gap_between_independent_strokes():
    lines, _ = _explode_lines(r"\Lتفاصيل الجسر\l \Oتسليح\o", char_height=1, width=100)
    assert lines == [["الجسر", "تفاصيل", "تسليح"]]
    lines, _ = _explode_lines(r"\Lتفاصيل الجسر تسليح\l", char_height=1, width=100)
    assert lines == [["تسليح", "الجسر", "تفاصيل"]]


@pytest.mark.parametrize("align", list(tl.ParagraphAlignment))
@pytest.mark.parametrize(
    "width,indent,expected",
    [
        (8, (0, 0, 0), [1, 2]),
        (6, (0, 0, 0), [1, 1, 1]),
        (11, (0, 0, 0), [3]),
        (7, (0, 0, 0), [1, 2]),
        (8, (0, 2, 0), [2, 1]),
    ],
)
def test_rtl_word_wraps_with_latin_label_only_if_the_pair_fits(
    align, width, indent, expected
):
    para = tl.Paragraph(width=width, indent=indent, align=align)
    words = [tl.Text(3, 1) for _ in range(3)]
    words[0].bidi_level = words[1].bidi_level = 1
    para.append_content([words[0], tl.Space(1), words[1], tl.Space(1), words[2]])
    para.distribute_content()
    assert [sum(isinstance(c, tl.Text) for c in line) for line in para] == expected


@pytest.mark.parametrize(
    "split_rtl,split_label", [(True, False), (False, True), (True, True)]
)
def test_inline_style_splits_do_not_change_rtl_wrapping(split_rtl, split_label):
    def word(level, split):
        parts = [tl.Text(1, 1), tl.NonBreakingSpace(0, max_width=0), tl.Text(2, 1)]
        if not split:
            parts = [tl.Text(3, 1)]
        for part in parts:
            part.bidi_level = level
        return parts

    para = tl.Paragraph(width=8)
    para.append_content(
        [
            *word(1, False),
            tl.Space(1),
            *word(1, split_rtl),
            tl.Space(1),
            *word(0, split_label),
        ]
    )
    para.distribute_content()
    assert [line.total_width for line in para] == [3, 7]


@pytest.mark.parametrize("line_type", [tl.CenterLine, tl.RightLine])
def test_exact_fit_preserves_ltr_no_tab_line_behavior(line_type):
    line = line_type(6)
    assert line.append(tl.Text(3, 1)) == tl.AppendType.SUCCESS
    assert line.append(tl.Text(3, 1)) == tl.AppendType.FAIL


def test_arabic_label_with_arabic_indic_measurement():
    # AR04 in create_mtext_rtl_examples.py
    lines, _ = _explode_lines(
        "عرض الجسر ٢٥٠ مم", char_height=3, width=95, font="DejaVuSans.ttf"
    )
    assert lines == [["مم", "٢٥٠", "الجسر", "عرض"]]


@pytest.mark.parametrize(
    "content,expected",
    [
        ("عرض الجسر 250 مم", ["الجسر", "عرض", "250", "مم"]),
        ("منسوب الطابق +3.25 m", ["الطابق", "منسوب", "+3.25", "m"]),
        ("تباعد القضبان ١٢٫٥ سم", ["سم", "١٢٫٥", "القضبان", "تباعد"]),
        ("تس\u200dليح الجسر", ["الجسر", "تس\u200dليح"]),
        ("تس\u200cليح الجسر", ["الجسر", "تس\u200cليح"]),
        (
            "عرض المقطع 250 mm وارتفاعه 500 mm",
            ["المقطع", "عرض", "250", "mm", "وارتفاعه", "500", "mm"],
        ),
    ],
    ids=["AR03", "AR07", "AR08", "AR13", "AR14", "AR20"],
)
def test_autocad_arabic_word_order(content, expected):
    lines, _ = _explode_lines(content, char_height=3, width=95, font="DejaVuSans.ttf")
    assert lines == [expected]


@pytest.mark.parametrize(
    "content,expected,red",
    [
        (r"تف{\C1;اص}يل الجسر", ["الجسر", "يل", "اص", "تف"], "اص"),
        (r"تفاصيل {\C1;تسليح} الجسر", ["الجسر", "تسليح", "تفاصيل"], "تسليح"),
    ],
    ids=["AR15", "AR16"],
)
def test_autocad_arabic_color_changes(content, expected, red):
    texts, _ = _explode_entities(
        content, char_height=3, width=95, font="DejaVuSans.ttf"
    )
    texts.sort(key=lambda e: e.dxf.insert.x)
    assert [e.dxf.text for e in texts] == expected
    assert [e.dxf.text for e in texts if e.dxf.color == 1] == [red]


def test_ar17_arabic_tab_fields():
    texts, _ = _explode_entities(
        "الجسر\tعرض المقطع", char_height=3, width=95, font="DejaVuSans.ttf"
    )
    texts.sort(key=lambda e: e.dxf.insert.x)
    assert [e.dxf.text for e in texts] == ["الجسر", "المقطع", "عرض"]
    # The first word extends past the first default tab stop at 12.
    assert texts[1].dxf.insert.x == pytest.approx(24)


def test_ar18_arabic_stacked_fraction():
    texts, dividers = _explode_entities(
        r"مقياس الرسم \S1/2;", char_height=3, width=95, font="DejaVuSans.ttf"
    )
    positions = {e.dxf.text: e.dxf.insert for e in texts}
    assert positions["الرسم"].x < positions["مقياس"].x < positions["1"].x
    assert positions["1"].x == pytest.approx(positions["2"].x)
    assert len(dividers) == 1
    assert positions["1"].y > dividers[0].dxf.start.y > positions["2"].y


def test_ar19_arabic_right_aligned_measurement():
    texts, _ = _explode_entities(
        r"\pxqr;تسليح الجسر 250 mm", char_height=3, width=95, font="DejaVuSans.ttf"
    )
    texts.sort(key=lambda e: e.dxf.insert.x)
    assert [e.dxf.text for e in texts] == ["الجسر", "تسليح", "250", "mm"]
    font = fonts.make_font("DejaVuSans.ttf", 3)
    assert texts[-1].dxf.insert.x + font.text_width("mm") == pytest.approx(95)


if __name__ == "__main__":
    pytest.main([__file__])
