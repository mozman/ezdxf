#  License: MIT License

import pytest
import ezdxf
from ezdxf.addons import MTextExplode
from ezdxf.tools import _bidi
from ezdxf.tools import text_layout as tl
from ezdxf.tools.text_size import WordSizeDetector, mtext_size


def _explode_entities(mtext_content: str, **dxfattribs):
    doc = ezdxf.new()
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


def test_rtl_wrapping_preserves_logical_line_membership():
    lines, _ = _explode_lines("ראשון שני שלישי רביעי", char_height=1.0, width=10.0)
    assert len(lines) >= 2
    assert lines[0][-1] == "ראשון"
    assert lines[-1][0] == "רביעי"
    reconstructed = [word for line in lines for word in reversed(line)]
    assert reconstructed == ["ראשון", "שני", "שלישי", "רביעי"]


def test_rtl_with_embedded_ltr_and_numbers():
    lines, _ = _explode_lines("שלום hello world 123 עולם", char_height=1.0, width=200.0)
    assert lines == [["עולם", "hello", "world", "123", "שלום"]]


def test_ltr_paragraph_with_embedded_hebrew_and_trailing_period():
    lines, _ = _explode_lines("Say שלום עולם.", char_height=1.0, width=200.0)
    assert lines == [["Say", "עולם", "שלום", "."]]


def test_rtl_mirrored_brackets_around_number():
    lines, _ = _explode_lines("ערך (123) סוף", char_height=1.0, width=200.0)
    assert lines == [["סוף", "(", "123", ")", "ערך"]]


def test_rtl_fullwidth_brackets_and_math_mirror():
    lines, _ = _explode_lines("ערך （123） סוף", char_height=1.0, width=200.0)
    assert lines == [["סוף", "（", "123", "）", "ערך"]]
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
    lines, _ = _explode_lines("\u202e123\u202c", char_height=1.0, width=100.0)
    assert lines == [["321"]]

    # LTR-only controls and controls inside stacked fractions are also stripped.
    lines_ltr, _ = _explode_lines("\u202aABC\u202c", char_height=1.0, width=100.0)
    assert lines_ltr == [["ABC"]]
    texts_stack, _ = _explode_entities(
        "שלום \\S\u202a1\u202c/\u202a2\u202c;", char_height=1.0, width=100.0
    )
    assert {e.dxf.text for e in texts_stack} == {"שלום", "1", "2"}

    zwj_word = "ש\u200dל"
    lines_zwj, _ = _explode_lines(f"Say {zwj_word}", char_height=1.0, width=100.0)
    assert lines_zwj == [["Say", zwj_word]]


def test_mixed_direction_rigid_connection_bbox_covers_all_children():
    doc = ezdxf.new()
    msp = doc.modelspace()
    mtext = msp.add_mtext("\u05d0A B", dxfattribs={"char_height": 1.0, "width": 100.0})
    layout = WordSizeDetector().layout_engine(mtext)
    layout.place()
    for col in layout:
        for para in col:
            for line in para:
                for cell in line.cells():
                    if isinstance(cell, tl.RigidConnection):
                        box = cell.bbox()
                        for child in cell:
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
    assert by_text["עולם"] < by_text["1"] < by_text["שלום"]

    # Divider-free \Sword; behaves like a normal word.
    lines_no_div, _ = _explode_lines(r"\Sשלום; ABC", char_height=1.0, width=100.0)
    assert lines_no_div == [["ABC", "שלום"]]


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


def test_rtl_justified_last_line_aligns_right_and_updates_line_bbox():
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
    assert max_cell_right == pytest.approx(10.0 + 12.0, abs=1e-6)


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


if __name__ == "__main__":
    pytest.main([__file__])
