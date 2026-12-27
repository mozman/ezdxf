# Copyright (c) 2021-2025, Manfred Moitzi
# License: MIT License

# This is the abstract link between the text layout engine implemented in
# ezdxf.tools.text_layout and a concrete MTEXT renderer implementation like
# MTextExplode or ComplexMTextRenderer.
from __future__ import annotations
from typing import Sequence, Optional
import abc
import functools
import unicodedata
from ezdxf.lldxf import const
from ezdxf import colors
from ezdxf.entities.mtext import MText, MTextColumns
from ezdxf.entities.textstyle import get_textstyle
from ezdxf.enums import (
    MTextParagraphAlignment,
)
from ezdxf.fonts import fonts
from ezdxf.tools import _bidi
from ezdxf.tools import text_layout as tl
from ezdxf.tools.text import (
    MTextParser,
    MTextContext,
    MTextToken,
    TokenType,
    ParagraphProperties,
    estimate_mtext_extents,
    valid_text_height,
)

__all__ = ["AbstractMTextRenderer"]

ALIGN = {
    MTextParagraphAlignment.LEFT: tl.ParagraphAlignment.LEFT,
    MTextParagraphAlignment.RIGHT: tl.ParagraphAlignment.RIGHT,
    MTextParagraphAlignment.CENTER: tl.ParagraphAlignment.CENTER,
    MTextParagraphAlignment.JUSTIFIED: tl.ParagraphAlignment.JUSTIFIED,
    MTextParagraphAlignment.DISTRIBUTED: tl.ParagraphAlignment.JUSTIFIED,
    MTextParagraphAlignment.DEFAULT: tl.ParagraphAlignment.LEFT,
}

ATTACHMENT_POINT_TO_ALIGN = {
    const.MTEXT_TOP_LEFT: tl.ParagraphAlignment.LEFT,
    const.MTEXT_MIDDLE_LEFT: tl.ParagraphAlignment.LEFT,
    const.MTEXT_BOTTOM_LEFT: tl.ParagraphAlignment.LEFT,
    const.MTEXT_TOP_CENTER: tl.ParagraphAlignment.CENTER,
    const.MTEXT_MIDDLE_CENTER: tl.ParagraphAlignment.CENTER,
    const.MTEXT_BOTTOM_CENTER: tl.ParagraphAlignment.CENTER,
    const.MTEXT_TOP_RIGHT: tl.ParagraphAlignment.RIGHT,
    const.MTEXT_MIDDLE_RIGHT: tl.ParagraphAlignment.RIGHT,
    const.MTEXT_BOTTOM_RIGHT: tl.ParagraphAlignment.RIGHT,
}

STACKING = {
    "^": tl.Stacking.OVER,
    "/": tl.Stacking.LINE,
    "#": tl.Stacking.SLANTED,
}


def make_default_tab_stops(cap_height: float, width: float) -> list[tl.TabStop]:
    tab_stops = []
    cap_height = valid_text_height(cap_height)
    step = 4.0 * cap_height
    pos = step
    while pos < width:
        tab_stops.append(tl.TabStop(pos, tl.TabStopType.LEFT))
        pos += step
    return tab_stops


def append_default_tab_stops(
    tab_stops: list[tl.TabStop], default_stops: Sequence[tl.TabStop]
) -> None:
    last_pos = 0.0
    if tab_stops:
        last_pos = tab_stops[-1].pos
    tab_stops.extend(stop for stop in default_stops if stop.pos > last_pos)


def make_tab_stops(
    cap_height: float,
    width: float,
    tab_stops: Sequence,
    default_stops: Sequence[tl.TabStop],
) -> list[tl.TabStop]:
    cap_height = valid_text_height(cap_height)
    _tab_stops = []
    for stop in tab_stops:
        if isinstance(stop, str):
            value = float(stop[1:])
            if stop[0] == "c":
                kind = tl.TabStopType.CENTER
            else:
                kind = tl.TabStopType.RIGHT
        else:
            kind = tl.TabStopType.LEFT
            value = float(stop)
        pos = value * cap_height
        if pos < width:
            _tab_stops.append(tl.TabStop(pos, kind))

    append_default_tab_stops(_tab_stops, default_stops)
    return _tab_stops


def get_stroke(ctx: MTextContext) -> int:
    stroke = 0
    if ctx.underline:
        stroke += tl.Stroke.UNDERLINE
    if ctx.strike_through:
        stroke += tl.Stroke.STRIKE_THROUGH
    if ctx.overline:
        stroke += tl.Stroke.OVERLINE
    if ctx.continue_stroke:
        stroke += tl.Stroke.CONTINUE
    return stroke


def new_paragraph(
    cells: list,
    ctx: MTextContext,
    cap_height: float,
    line_spacing: float = 1,
    width: float = 0,
    default_stops: Optional[Sequence[tl.TabStop]] = None,
    base_bidi_level: int = 0,
):
    cap_height = valid_text_height(cap_height)
    if cells:
        p = ctx.paragraph
        align = ALIGN.get(p.align, tl.ParagraphAlignment.LEFT)
        left = p.left * cap_height
        right = p.right * cap_height
        first = left + p.indent * cap_height  # relative to left
        _default_stops: Sequence[tl.TabStop] = default_stops or []
        tab_stops = _default_stops
        if p.tab_stops:
            tab_stops = make_tab_stops(cap_height, width, p.tab_stops, _default_stops)
        paragraph = tl.Paragraph(
            align=align,
            indent=(first, left, right),
            line_spacing=line_spacing,
            tab_stops=tab_stops,
            base_bidi_level=base_bidi_level,
        )
        paragraph.append_content(cells)
    else:
        paragraph = tl.EmptyParagraph(  # type: ignore
            cap_height=ctx.cap_height, line_spacing=line_spacing
        )
    return paragraph


def super_glue():
    return tl.NonBreakingSpace(width=0, min_width=0, max_width=0)


def break_glue():
    return tl.Space(width=0, min_width=0, max_width=0)


_CJK_RANGES = (
    (0x2E80, 0x2FDF),  # CJK radicals
    (0x3000, 0x303F),  # CJK symbols and punctuation
    (0x3040, 0x30FF),  # Hiragana, Katakana
    (0x3100, 0x31FF),  # Bopomofo, Hangul compatibility jamo, Katakana extensions
    (0x3400, 0x4DBF),  # CJK unified ideographs extension A
    (0x4E00, 0x9FFF),  # CJK unified ideographs
    (0xAC00, 0xD7AF),  # Hangul syllables
    (0xF900, 0xFAFF),  # CJK compatibility ideographs
    (0xFF00, 0xFFEF),  # halfwidth and fullwidth forms
    (0x20000, 0x2FA1F),  # CJK unified ideographs extensions B-F and supplement
)

# characters which should not start or end a line in CJK text
_NO_BREAK_BEFORE = set(
    "、。，．・：；？！）〕］｝〉》」』】〙〗〟’”ーゝゞ々ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶ"
)
_NO_BREAK_AFTER = set("（〔［｛〈《「『【〘〖〝‘“")


@functools.lru_cache(maxsize=1024)
def is_cjk(char: str) -> bool:
    code = ord(char)
    return any(start <= code <= end for start, end in _CJK_RANGES)


def split_cjk_word(word: str) -> list[str]:
    """Split a word into parts which can be broken between, CJK text can be
    broken between most characters, other text only at spaces.
    """
    parts: list[str] = []
    start = 0
    for index in range(1, len(word)):
        prev = word[index - 1]
        char = word[index]
        if (
            (is_cjk(prev) or is_cjk(char))
            and char not in _NO_BREAK_BEFORE
            and prev not in _NO_BREAK_AFTER
        ):
            parts.append(word[start:index])
            start = index
    parts.append(word[start:])
    return parts


_CONTENT_TOKEN_TYPES = frozenset(
    {
        TokenType.SPACE,
        TokenType.NBSP,
        TokenType.TABULATOR,
        TokenType.WORD,
        TokenType.STACK,
    }
)


# AutoCAD horizontal MTEXT behaviour, not UAX #9. See AR_MIXED, HE_MIXED
# and AR03/AR04 in create_mtext_rtl_examples.py. The paragraph base stays
# LTR for all attachment points and alignments. ASCII digits act like letters.
_AUTOCAD_MTEXT_BASE_LEVEL = 0
_AUTOCAD_MTEXT_DIGITS = str.maketrans("0123456789", "AAAAAAAAAA")


def _is_autocad_stroke_boundary(tokens: Sequence[MTextToken], index: int) -> bool:
    # A plain space separates two decorated runs. See AR_STROKES and
    # test_plain_gap_between_independent_strokes.
    return (
        0 < index < len(tokens) - 1
        and not tokens[index].ctx.has_any_stroke
        and tokens[index - 1].ctx.has_any_stroke
        and tokens[index + 1].ctx.has_any_stroke
    )


def _autocad_mtext_analysis_text(
    tokens: Sequence[MTextToken],
) -> tuple[str, list[tuple[int, int]]]:
    """Return the text for level resolution and the span of each source token."""
    pieces: list[str] = []
    spans: list[tuple[int, int]] = []
    offset = 0
    for i, token in enumerate(tokens):
        if token.type == TokenType.SPACE:
            piece = "\u200e" if _is_autocad_stroke_boundary(tokens, i) else " "
        elif token.type == TokenType.NBSP:
            piece = "\u00a0"
        elif token.type == TokenType.TABULATOR:
            piece = "\t"
        elif token.type == TokenType.WORD:
            piece = token.data
        elif token.type == TokenType.STACK:
            upr, lwr, type_ = token.data
            piece = _stack_bidi_placeholder(upr, lwr) if type_ else upr
        else:
            piece = ""
        pieces.append(piece)
        spans.append((offset, offset + len(piece)))
        offset += len(piece)
    # One-to-one substitutions preserve offsets. Rendering uses the source tokens.
    return "".join(pieces).translate(_AUTOCAD_MTEXT_DIGITS), spans


def _stack_bidi_placeholder(upr: str, lwr: str) -> str:
    """Return a single representative character for a stacked fraction in bidi analysis."""
    combined = f"{upr}{lwr}"
    classes = [unicodedata.bidirectional(ch) for ch in combined]
    if "AL" in classes:
        return "\u0627"
    if "R" in classes:
        return "\u05d0"
    if "AN" in classes:
        return "\u0660"
    if "L" in classes:
        return "A"
    if "EN" in classes:
        return "0"
    return "\ufffc"


def defined_width(mtext: MText) -> float:
    width = mtext.dxf.get("width", 0.0)
    if width < 1e-6:
        width, height = estimate_mtext_extents(mtext)
    return width


def column_heights(columns: MTextColumns) -> list[Optional[float]]:
    heights: list[Optional[float]]
    if columns.heights:  # dynamic manual
        heights = list(columns.heights)
        # last height has to be auto height = None
        heights[-1] = None
        return heights
    # static, dynamic auto
    defined_height = abs(columns.defined_height)
    if defined_height < 1e-6:
        return [None]
    return [defined_height] * columns.count


class AbstractMTextRenderer(abc.ABC):
    def __init__(self) -> None:
        self._font_cache: dict[tuple[str, float, float], fonts.AbstractFont] = {}

    @abc.abstractmethod
    def word(self, test: str, ctx: MTextContext) -> tl.ContentCell: ...

    @abc.abstractmethod
    def fraction(
        self, data: tuple[str, str, str], ctx: MTextContext
    ) -> tl.ContentCell: ...

    @abc.abstractmethod
    def get_font_face(self, mtext: MText) -> fonts.FontFace: ...

    @abc.abstractmethod
    def make_bg_renderer(self, mtext: MText) -> tl.ContentRenderer: ...

    def make_mtext_context(self, mtext: MText) -> MTextContext:
        ctx = MTextContext()
        ctx.paragraph = ParagraphProperties(
            align=ATTACHMENT_POINT_TO_ALIGN.get(  # type: ignore
                mtext.dxf.attachment_point, tl.ParagraphAlignment.LEFT
            )
        )
        ctx.font_face = self.get_font_face(mtext)
        ctx.cap_height = valid_text_height(mtext.dxf.char_height)
        ctx.aci = mtext.dxf.color
        textstyle = get_textstyle(mtext)
        ctx.width_factor = textstyle.dxf.width
        ctx.oblique = textstyle.dxf.oblique
        rgb = mtext.rgb
        if rgb is not None:
            ctx.rgb = colors.RGB(*rgb)
        return ctx

    def get_font(self, ctx: MTextContext) -> fonts.AbstractFont:
        ttf = fonts.find_font_file_name(ctx.font_face)  # 1st call is very slow
        key = (ttf, ctx.cap_height, ctx.width_factor)
        font = self._font_cache.get(key)
        if font is None:
            font = fonts.make_font(ttf, ctx.cap_height, ctx.width_factor)
            self._font_cache[key] = font
        return font

    def get_stroke(self, ctx: MTextContext) -> int:
        return get_stroke(ctx)

    def get_stacking(self, type_: str) -> tl.Stacking:
        return STACKING.get(type_, tl.Stacking.LINE)

    def space_width(self, ctx: MTextContext) -> float:
        return self.get_font(ctx).space_width()

    def space(self, ctx: MTextContext):
        return tl.Space(width=self.space_width(ctx))

    def tabulator(self, ctx: MTextContext):
        return tl.Tabulator(width=self.space_width(ctx))

    def non_breaking_space(self, ctx: MTextContext):
        return tl.NonBreakingSpace(width=self.space_width(ctx))

    def _build_paragraph_cells(
        self, tokens: Sequence[MTextToken]
    ) -> tuple[list[tl.Cell], int]:
        cells: list[tl.Cell] = []
        if not tokens:
            return cells, 0

        # Scan paragraph tokens once; pure ASCII and LTR-only paragraphs bypass
        # UAX #9 resolution and preserve all characters unchanged.
        has_rtl = False
        for token in tokens:
            if token.type == TokenType.WORD:
                if _bidi.has_rtl(token.data):
                    has_rtl = True
                    break
            elif token.type == TokenType.STACK:
                if _bidi.has_rtl(token.data[0]) or _bidi.has_rtl(token.data[1]):
                    has_rtl = True
                    break
        if not has_rtl:
            for token in tokens:
                ctx = token.ctx
                if token.type == TokenType.SPACE:
                    cells.append(self.space(ctx))
                elif token.type == TokenType.NBSP:
                    cells.append(self.non_breaking_space(ctx))
                elif token.type == TokenType.TABULATOR:
                    cells.append(self.tabulator(ctx))
                elif token.type == TokenType.WORD:
                    if cells and isinstance(cells[-1], (tl.Text, tl.Fraction)):
                        # Create an unbreakable connection between those two parts.
                        cells.append(super_glue())
                    for index, part in enumerate(split_cjk_word(token.data)):
                        if index:
                            # CJK text can be broken between characters
                            cells.append(break_glue())
                        cells.append(self.word(part, ctx))
                elif token.type == TokenType.STACK:
                    if cells and isinstance(cells[-1], (tl.Text, tl.Fraction)):
                        # Create an unbreakable connection between those two parts.
                        cells.append(super_glue())
                    cells.append(self.fraction(token.data, ctx))
            return cells, 0

        analysis, spans = _autocad_mtext_analysis_text(tokens)
        base_level, levels = _bidi.resolve_levels(
            analysis, base_level=_AUTOCAD_MTEXT_BASE_LEVEL
        )

        def append_glue_between(next_level: int) -> None:
            if cells and isinstance(cells[-1], (tl.Text, tl.Fraction)):
                glue = super_glue()
                glue.bidi_level = min(cells[-1].bidi_level, next_level)
                cells.append(glue)

        def append_word_runs(word_text: str, start: int, ctx: MTextContext) -> None:
            # Keep exact UAX #9 level boundaries before L2 line reordering so
            # nested embeddings (e.g. levels 0, 2, 1 -> visual 0, 1, 2) reorder
            # accurately; splitting a single token can produce multiple TEXT
            # cells at level transitions.
            if not word_text:
                return
            run_start = 0
            run_level = levels[start]
            for idx in range(1, len(word_text) + 1):
                if idx == len(word_text) or levels[start + idx] != run_level:
                    run = word_text[run_start:idx]
                    sub = _bidi.strip_bidi_controls(run)
                    if sub:
                        if run_level % 2 == 1 and not _bidi.has_strong_rtl(sub):
                            sub = _bidi.mirror_neutral_rtl(sub)
                        append_glue_between(run_level)
                        for part_index, part in enumerate(split_cjk_word(sub)):
                            if part_index:
                                glue = break_glue()
                                glue.bidi_level = run_level
                                cells.append(glue)
                            word_cell = self.word(part, ctx)
                            word_cell.bidi_level = run_level
                            cells.append(word_cell)
                    else:
                        # L2 needs the level between visible runs even when the
                        # boundary itself produces no TEXT entity.
                        cells.append(tl._BidiControl(run_level, run))
                    if idx < len(word_text):
                        run_start = idx
                        run_level = levels[start + idx]

        for token, (start, end) in zip(tokens, spans):
            ctx = token.ctx
            if token.type == TokenType.SPACE:
                cell: tl.Cell = self.space(ctx)
                cell.bidi_level = levels[start]
                cells.append(cell)
            elif token.type == TokenType.NBSP:
                cell = self.non_breaking_space(ctx)
                cell.bidi_level = levels[start]
                cells.append(cell)
            elif token.type == TokenType.TABULATOR:
                cell = self.tabulator(ctx)
                cell.bidi_level = levels[start]
                cells.append(cell)
            elif token.type == TokenType.WORD:
                append_word_runs(token.data, start, ctx)
            elif token.type == TokenType.STACK:
                upr, lwr, type_ = token.data
                if not type_:
                    append_word_runs(upr, start, ctx)
                else:
                    stack_level = levels[start] if start < end else base_level
                    append_glue_between(stack_level)
                    cleaned_stack = (
                        _bidi.strip_bidi_controls(upr),
                        _bidi.strip_bidi_controls(lwr),
                        type_,
                    )
                    frac_cell = self.fraction(cleaned_stack, ctx)
                    frac_cell.bidi_level = stack_level
                    cells.append(frac_cell)

        # A paragraph with only controls still needs the empty line height.
        if not any(cell.is_visible for cell in cells):
            return [], base_level
        return cells, base_level

    def layout_engine(self, mtext: MText) -> tl.Layout:
        initial_cap_height = valid_text_height(mtext.dxf.char_height)
        line_spacing = mtext.dxf.line_spacing_factor

        def append_paragraph():
            cells, base_bidi_level = self._build_paragraph_cells(para_tokens)
            paragraph = new_paragraph(
                cells,
                ctx,
                initial_cap_height,
                line_spacing,
                width,
                default_stops,
                base_bidi_level=base_bidi_level,
            )
            layout.append_paragraphs([paragraph])
            para_tokens.clear()

        bg_renderer = self.make_bg_renderer(mtext)
        width = defined_width(mtext)
        default_stops = make_default_tab_stops(initial_cap_height, width)
        layout = tl.Layout(width=width)
        if mtext.has_columns:
            columns = mtext.columns
            assert columns is not None
            for height in column_heights(columns):
                layout.append_column(
                    width=columns.width,
                    height=height,
                    gutter=columns.gutter_width,
                    renderer=bg_renderer,
                )
        else:
            # column with auto height and default width
            layout.append_column(renderer=bg_renderer)

        content = mtext.all_columns_raw_content()
        ctx = self.make_mtext_context(mtext)
        para_tokens: list[MTextToken] = []
        for token in MTextParser(content, ctx):
            ctx = token.ctx
            if token.type == TokenType.NEW_PARAGRAPH:
                append_paragraph()
            elif token.type == TokenType.NEW_COLUMN:
                append_paragraph()
                layout.next_column()
            elif token.type in _CONTENT_TOKEN_TYPES:
                para_tokens.append(token)

        if para_tokens:
            append_paragraph()

        return layout
