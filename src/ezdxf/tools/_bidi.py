# Copyright (c) 2026, Manfred Moitzi
# License: MIT License
"""Unicode Bidirectional Algorithm helpers for horizontal MTEXT layout.

Resolves paragraph embedding levels and per-line visual order using only the
Python standard library ``unicodedata`` module.
"""

from __future__ import annotations
from typing import Optional, Sequence
import unicodedata

_RTL_TRIGGER_CLASSES = frozenset({"R", "AL", "AN", "RLE", "RLO", "RLI"})
_STRONG_RTL_CLASSES = frozenset({"R", "AL"})
_NEUTRAL_AND_ISOLATE = frozenset({"B", "S", "WS", "ON", "FSI", "LRI", "RLI", "PDI"})
_ISOLATE_INITIATORS = frozenset({"LRI", "RLI", "FSI"})
_MAX_DEPTH = 125
_MAX_BRACKET_STACK = 63

# Explicit directional formatting controls stripped from rendered TEXT runs.
# Shaping joiners (ZWJ, ZWNJ) are intentionally excluded so cursive shaping stays intact.
_BIDI_CONTROL_CHARS = frozenset(
    {
        "\u200e",  # LRM
        "\u200f",  # RLM
        "\u061c",  # ALM
        "\u202a",  # LRE
        "\u202b",  # RLE
        "\u202c",  # PDF
        "\u202d",  # LRO
        "\u202e",  # RLO
        "\u2066",  # LRI
        "\u2067",  # RLI
        "\u2068",  # FSI
        "\u2069",  # PDI
    }
)

# Paired brackets from Unicode BidiBrackets.txt used by UAX #9 rule N0.
# Angle operators (<, >) and guillemets are not paired brackets in BidiBrackets.txt.
_OPEN_TO_CLOSE = {
    "(": ")",
    "[": "]",
    "{": "}",
    "\u2045": "\u2046",  # ⁅ ⁆
    "\u207d": "\u207e",  # ⁽ ⁾
    "\u208d": "\u208e",  # ₍ ₎
    "\u2308": "\u2309",  # ⌈ ⌉
    "\u230a": "\u230b",  # ⌊ ⌋
    "\u2329": "\u232a",  # 〈 〉
    "\u2768": "\u2769",  # ❨ ❩
    "\u276a": "\u276b",  # ❪ ❫
    "\u276c": "\u276d",  # ❬ ❭
    "\u276e": "\u276f",  # ❮ ❯
    "\u2770": "\u2771",  # ❰ ❱
    "\u2772": "\u2773",  # ❲ ❳
    "\u2774": "\u2775",  # ❴ ❵
    "\u27c5": "\u27c6",  # ⟅ ⟆
    "\u27e6": "\u27e7",  # ⟦ ⟧
    "\u27e8": "\u27e9",  # ⟨ ⟩
    "\u27ea": "\u27eb",  # ⟪ ⟫
    "\u27ec": "\u27ed",  # ⟬ ⟭
    "\u27ee": "\u27ef",  # ⟮ ⟯
    "\u2983": "\u2984",  # ⦃ ⦄
    "\u2985": "\u2986",  # ⦅ ⦆
    "\u2987": "\u2988",  # ⦇ ⦈
    "\u2989": "\u298a",  # ⦉ ⦊
    "\u298b": "\u298c",  # ⦋ ⦌
    "\u298d": "\u2990",  # ⦍ ⦐
    "\u298f": "\u298e",  # ⦏ ⦎
    "\u2991": "\u2992",  # ⦑ ⦒
    "\u2993": "\u2994",  # ⦓ ⦔
    "\u2995": "\u2996",  # ⦕ ⦖
    "\u2997": "\u2998",  # ⦗ ⦘
    "\u29d8": "\u29d9",  # ⧘ ⧙
    "\u29da": "\u29db",  # ⧚ ⧛
    "\u29fc": "\u29fd",  # ⧼ ⧽
    "\u3008": "\u3009",  # 〈 〉
    "\u300a": "\u300b",  # 《 》
    "\u300c": "\u300d",  # 「 」
    "\u300e": "\u300f",  # 『 』
    "\u3010": "\u3011",  # 【 】
    "\u3014": "\u3015",  # 〔 〕
    "\u3016": "\u3017",  # 〖 〗
    "\u3018": "\u3019",  # 〘 〙
    "\u301a": "\u301b",  # 〚 〛
    "\ufe59": "\ufe5a",  # ﹙ ﹚
    "\ufe5b": "\ufe5c",  # ﹛ ﹜
    "\ufe5d": "\ufe5e",  # ﹝ ﹞
    "\uff08": "\uff09",  # （ ）
    "\uff3b": "\uff3d",  # ［ ］
    "\uff5b": "\uff5d",  # ｛ ｝
    "\uff5f": "\uff60",  # ｟ ｠
    "\uff62": "\uff63",  # ｢ ｣
}
_CLOSE_TO_OPEN = {close: open_ for open_, close in _OPEN_TO_CLOSE.items()}
_CANONICAL_BRACKET = {
    "\u2329": "\u3008",
    "\u232a": "\u3009",
}

# Glyph mirroring pairs from Unicode BidiMirroring.txt used by UAX #9 rule L4.
_EXTRA_MIRROR_PAIRS = (
    ("<", ">"),
    ("\u00ab", "\u00bb"),  # « »
    ("\u2039", "\u203a"),  # ‹ ›
    ("\u2208", "\u220b"),  # ∈ ∋
    ("\u2209", "\u220c"),  # ∉ ∌
    ("\u220a", "\u220d"),  # ∊ ∍
    ("\u2264", "\u2265"),  # ≤ ≥
    ("\u2266", "\u2267"),  # ≦ ≧
    ("\u2268", "\u2269"),  # ≨ ≩
    ("\u226a", "\u226b"),  # ≪ ≫
    ("\u226e", "\u226f"),  # ≮ ≯
    ("\u2270", "\u2271"),  # ≰ ≱
    ("\u2272", "\u2273"),  # ≲ ≳
    ("\u227a", "\u227b"),  # ≺ ≻
    ("\u2282", "\u2283"),  # ⊂ ⊃
    ("\u2284", "\u2285"),  # ⊄ ⊅
    ("\u2286", "\u2287"),  # ⊆ ⊇
    ("\u2288", "\u2289"),  # ⊈ ⊉
    ("\uff1c", "\uff1e"),  # ＜ ＞
)
_MIRROR_MAP: dict[str, str] = {}
for _left, _right in list(_OPEN_TO_CLOSE.items()) + list(_EXTRA_MIRROR_PAIRS):
    _MIRROR_MAP[_left] = _right
    _MIRROR_MAP[_right] = _left


def has_rtl(text: str) -> bool:
    """Return ``True`` when `text` contains an RTL character or bidi control."""
    return any(
        unicodedata.bidirectional(ch) in _RTL_TRIGGER_CLASSES
        or ch in _BIDI_CONTROL_CHARS
        for ch in text
    )


def has_strong_rtl(text: str) -> bool:
    """Return ``True`` when `text` contains a strong RTL character."""
    return any(unicodedata.bidirectional(ch) in _STRONG_RTL_CLASSES for ch in text)


def strip_bidi_controls(text: str) -> str:
    """Remove explicit Unicode bidirectional formatting controls from `text`."""
    if not any(ch in _BIDI_CONTROL_CHARS for ch in text):
        return text
    return "".join(ch for ch in text if ch not in _BIDI_CONTROL_CHARS)


def _is_combining_or_variation(ch: str) -> bool:
    code = ord(ch)
    if 0xFE00 <= code <= 0xFE0F or 0xE0100 <= code <= 0xE01EF:
        return True
    return unicodedata.category(ch) in ("Mn", "Mc", "Me")


def mirror_neutral_rtl(text: str) -> str:
    """Reverse neutral clusters and mirror glyphs for standalone odd-level cells.

    Combining marks and variation selectors stay attached to their base
    character (UAX #9 rule L3).
    """
    if not text:
        return text
    clusters: list[str] = []
    for ch in text:
        if clusters and _is_combining_or_variation(ch):
            clusters[-1] += ch
        else:
            clusters.append(ch)

    mirrored: list[str] = []
    for cluster in reversed(clusters):
        base = _MIRROR_MAP.get(cluster[0], cluster[0])
        mirrored.append(base + cluster[1:])
    return "".join(mirrored)


def _match_isolates(classes: Sequence[str]) -> tuple[dict[int, int], dict[int, int]]:
    """Precompute matching isolate initiator and PDI indices in O(n) time."""
    stack: list[int] = []
    match_pdi: dict[int, int] = {}
    match_open: dict[int, int] = {}
    for idx, cls in enumerate(classes):
        if cls in _ISOLATE_INITIATORS:
            stack.append(idx)
        elif cls == "PDI" and stack:
            open_idx = stack.pop()
            match_pdi[open_idx] = idx
            match_open[idx] = open_idx
    return match_pdi, match_open


def _first_strong_level(
    classes: Sequence[str],
    start: int,
    end: int,
    match_pdi: dict[int, int],
    stop_at_pdi: bool = False,
) -> int:
    """Return base embedding level (0 = LTR, 1 = RTL) from the first strong char."""
    idx = start
    while idx < end:
        cls = classes[idx]
        if cls in _ISOLATE_INITIATORS:
            pdi = match_pdi.get(idx)
            if pdi is None:
                return 0
            idx = pdi + 1
            continue
        if cls == "PDI":
            if stop_at_pdi:
                return 0
            idx += 1
            continue
        if cls == "L":
            return 0
        if cls in ("R", "AL"):
            return 1
        idx += 1
    return 0


def resolve_levels(
    text: str, base_level: Optional[int] = None
) -> tuple[int, list[int]]:
    """Resolve per-character bidirectional embedding levels for one paragraph.

    Args:
        text: Logical paragraph text.
        base_level: Optional base embedding level (``0`` for LTR, ``1`` for RTL).
            When ``None``, the first strong character selects the base level.

    Returns:
        Tuple of ``(base_level, levels)`` with one level per character.
    """
    n = len(text)
    if n == 0:
        return (base_level or 0), []

    orig_classes = [unicodedata.bidirectional(ch) for ch in text]
    match_pdi, match_open = _match_isolates(orig_classes)
    if base_level is None:
        base_level = _first_strong_level(
            orig_classes, 0, n, match_pdi, stop_at_pdi=False
        )

    # X1-X8: Resolve explicit embeddings, overrides, and isolates.
    explicit_levels = [base_level] * n
    types = list(orig_classes)
    # Stack items: (level, override_type_or_None, is_isolate)
    stack: list[tuple[int, Optional[str], bool]] = [(base_level, None, False)]
    overflow_isolate = 0
    overflow_embedding = 0
    valid_isolate = 0

    for i, cls in enumerate(orig_classes):
        cur_level, cur_override, _ = stack[-1]
        if cls in ("RLE", "LRE", "RLO", "LRO"):
            next_lvl = (
                (cur_level + 1) | 1 if cls in ("RLE", "RLO") else (cur_level + 2) & ~1
            )
            if (
                next_lvl <= _MAX_DEPTH
                and overflow_isolate == 0
                and overflow_embedding == 0
            ):
                override = "R" if cls == "RLO" else ("L" if cls == "LRO" else None)
                stack.append((next_lvl, override, False))
            elif overflow_isolate == 0:
                overflow_embedding += 1
            explicit_levels[i] = cur_level
            types[i] = "BN"
        elif cls in _ISOLATE_INITIATORS:
            explicit_levels[i] = cur_level
            if cur_override is not None:
                types[i] = cur_override
            if overflow_isolate == 0 and overflow_embedding == 0:
                if cls == "FSI":
                    iso_end = match_pdi.get(i, n)
                    iso_dir = _first_strong_level(
                        orig_classes, i + 1, iso_end, match_pdi, stop_at_pdi=True
                    )
                    next_lvl = (
                        (cur_level + 1) | 1 if iso_dir == 1 else (cur_level + 2) & ~1
                    )
                elif cls == "RLI":
                    next_lvl = (cur_level + 1) | 1
                else:
                    next_lvl = (cur_level + 2) & ~1
                if next_lvl <= _MAX_DEPTH:
                    valid_isolate += 1
                    stack.append((next_lvl, None, True))
                else:
                    overflow_isolate += 1
            else:
                overflow_isolate += 1
        elif cls == "PDI":
            if overflow_isolate > 0:
                overflow_isolate -= 1
            elif valid_isolate > 0:
                overflow_embedding = 0
                while len(stack) > 1 and not stack[-1][2]:
                    stack.pop()
                if len(stack) > 1:
                    stack.pop()
                valid_isolate -= 1
            explicit_levels[i] = stack[-1][0]
            if stack[-1][1] is not None:
                types[i] = stack[-1][1]
        elif cls == "PDF":
            explicit_levels[i] = cur_level
            types[i] = "BN"
            if overflow_isolate > 0:
                pass
            elif overflow_embedding > 0:
                overflow_embedding -= 1
            elif len(stack) > 1 and not stack[-1][2]:
                stack.pop()
        elif cls == "B":
            explicit_levels[i] = base_level
        else:
            explicit_levels[i] = cur_level
            if cur_override is not None:
                types[i] = cur_override

    # X9-X10 / BD13: Partition non-BN indices into level runs and chain isolating run sequences.
    level_runs: list[list[int]] = []
    run_by_start: dict[int, int] = {}
    current_run: list[int] = []
    current_lvl = -1
    for i in range(n):
        if types[i] == "BN":
            continue
        lvl = explicit_levels[i]
        if current_run and lvl != current_lvl:
            run_by_start[current_run[0]] = len(level_runs)
            level_runs.append(current_run)
            current_run = [i]
            current_lvl = lvl
        else:
            current_run.append(i)
            current_lvl = lvl
    if current_run:
        run_by_start[current_run[0]] = len(level_runs)
        level_runs.append(current_run)

    # Precompute previous and next non-BN indices for immutable explicit boundary checks.
    prev_non_bn: list[int] = [-1] * n
    last_seen = -1
    for i in range(n):
        prev_non_bn[i] = last_seen
        if types[i] != "BN":
            last_seen = i

    next_non_bn: list[int] = [-1] * n
    next_seen = -1
    for i in range(n - 1, -1, -1):
        next_non_bn[i] = next_seen
        if types[i] != "BN":
            next_seen = i

    # Chain level runs into BD13 isolating run sequences.
    iso_sequences: list[list[int]] = []
    for run_idx, run in enumerate(level_runs):
        first_i = run[0]
        if orig_classes[first_i] == "PDI" and first_i in match_open:
            open_i = match_open[first_i]
            if explicit_levels[open_i] == explicit_levels[first_i]:
                continue
        seq = list(run)
        cur_run = run
        while True:
            last_i = cur_run[-1]
            if orig_classes[last_i] in _ISOLATE_INITIATORS and last_i in match_pdi:
                pdi_i = match_pdi[last_i]
                next_run_idx = run_by_start.get(pdi_i)
                if (
                    next_run_idx is not None
                    and explicit_levels[pdi_i] == explicit_levels[last_i]
                ):
                    cur_run = level_runs[next_run_idx]
                    seq.extend(cur_run)
                    continue
            break
        iso_sequences.append(seq)

    resolved_levels = list(explicit_levels)

    for seq in iso_sequences:
        run_level = explicit_levels[seq[0]]
        p_idx = prev_non_bn[seq[0]]
        prev_level = base_level if p_idx < 0 else explicit_levels[p_idx]
        last_i = seq[-1]
        if orig_classes[last_i] in _ISOLATE_INITIATORS and last_i not in match_pdi:
            next_level = base_level
        else:
            n_idx = next_non_bn[last_i]
            next_level = base_level if n_idx < 0 else explicit_levels[n_idx]

        sos = "R" if max(prev_level, run_level) % 2 == 1 else "L"
        eos = "R" if max(run_level, next_level) % 2 == 1 else "L"
        embed_dir = "R" if run_level % 2 == 1 else "L"

        # W1: NSM takes previous character type (or sos), ON after isolate initiator/PDI.
        prev_type = sos
        for idx in seq:
            if types[idx] == "NSM":
                types[idx] = (
                    "ON" if prev_type in ("LRI", "RLI", "FSI", "PDI") else prev_type
                )
            prev_type = types[idx]

        # W2: EN becomes AN when the last strong type is AL.
        last_strong = sos
        for idx in seq:
            t = types[idx]
            if t in ("L", "R", "AL"):
                last_strong = t
            elif t == "EN" and last_strong == "AL":
                types[idx] = "AN"

        # W3: AL becomes R.
        for idx in seq:
            if types[idx] == "AL":
                types[idx] = "R"

        # W4: Single ES between ENs becomes EN; single CS between matching EN/AN adopts it.
        seq_len = len(seq)
        for pos in range(1, seq_len - 1):
            idx = seq[pos]
            t = types[idx]
            prev_t = types[seq[pos - 1]]
            next_t = types[seq[pos + 1]]
            if t == "ES" and prev_t == "EN" and next_t == "EN":
                types[idx] = "EN"
            elif t == "CS" and prev_t == next_t and prev_t in ("EN", "AN"):
                types[idx] = prev_t

        # W5: ET sequence adjacent to EN becomes EN.
        pos = 0
        while pos < seq_len:
            if types[seq[pos]] == "ET":
                end_pos = pos
                while end_pos < seq_len and types[seq[end_pos]] == "ET":
                    end_pos += 1
                left_en = pos > 0 and types[seq[pos - 1]] == "EN"
                right_en = end_pos < seq_len and types[seq[end_pos]] == "EN"
                if left_en or right_en:
                    for k in range(pos, end_pos):
                        types[seq[k]] = "EN"
                pos = end_pos
            else:
                pos += 1

        # W6: Remaining ES, ET, and CS become ON.
        for idx in seq:
            if types[idx] in ("ES", "ET", "CS"):
                types[idx] = "ON"

        # W7: EN becomes L when the last strong type is L.
        last_strong = sos
        for idx in seq:
            t = types[idx]
            if t in ("L", "R"):
                last_strong = t
            elif t == "EN" and last_strong == "L":
                types[idx] = "L"

        # N0: Resolve paired brackets and propagate to trailing original NSMs.
        _resolve_paired_brackets(text, seq, orig_classes, types, sos, embed_dir)

        # N1 & N2: Resolve neutrals and isolates.
        pos = 0
        while pos < seq_len:
            if types[seq[pos]] in _NEUTRAL_AND_ISOLATE:
                end_pos = pos
                while end_pos < seq_len and types[seq[end_pos]] in _NEUTRAL_AND_ISOLATE:
                    end_pos += 1
                before = sos if pos == 0 else types[seq[pos - 1]]
                after = eos if end_pos == seq_len else types[seq[end_pos]]
                before_dir = "R" if before in ("R", "EN", "AN") else before
                after_dir = "R" if after in ("R", "EN", "AN") else after
                resolved = (
                    before_dir
                    if before_dir == after_dir and before_dir in ("L", "R")
                    else embed_dir
                )
                for k in range(pos, end_pos):
                    types[seq[k]] = resolved
                pos = end_pos
            else:
                pos += 1

        # I1 & I2: Apply implicit embedding level increments.
        for idx in seq:
            t = types[idx]
            if run_level % 2 == 0:
                if t == "R":
                    resolved_levels[idx] = run_level + 1
                elif t in ("AN", "EN"):
                    resolved_levels[idx] = run_level + 2
            else:
                if t in ("L", "EN", "AN"):
                    resolved_levels[idx] = run_level + 1

    # Propagate adjacent resolved levels to BN characters (including ZWJ/ZWNJ)
    # so joiners stay attached to their surrounding text run.
    for i in range(n):
        if types[i] == "BN":
            if prev_non_bn[i] >= 0:
                resolved_levels[i] = resolved_levels[prev_non_bn[i]]
            elif next_non_bn[i] >= 0:
                resolved_levels[i] = resolved_levels[next_non_bn[i]]
            else:
                resolved_levels[i] = base_level

    return base_level, resolved_levels


def _resolve_paired_brackets(
    text: str,
    seq: list[int],
    orig_classes: Sequence[str],
    types: list[str],
    sos: str,
    embed_dir: str,
) -> None:
    """Resolve paired brackets in `seq` according to UAX #9 rule N0 and BD16."""
    open_stack: list[tuple[int, str]] = []
    pairs: list[tuple[int, int]] = []
    for pos, idx in enumerate(seq):
        if types[idx] != "ON":
            continue
        ch = _CANONICAL_BRACKET.get(text[idx], text[idx])
        if ch in _OPEN_TO_CLOSE:
            if len(open_stack) >= _MAX_BRACKET_STACK:
                break
            open_stack.append((pos, _OPEN_TO_CLOSE[ch]))
        elif ch in _CLOSE_TO_OPEN:
            for s_idx in range(len(open_stack) - 1, -1, -1):
                if open_stack[s_idx][1] == ch:
                    pairs.append((open_stack[s_idx][0], pos))
                    del open_stack[s_idx:]
                    break

    pairs.sort()
    seq_len = len(seq)
    opposite_dir = "L" if embed_dir == "R" else "R"

    def set_with_trailing_nsm(bracket_pos: int, direction: str) -> None:
        types[seq[bracket_pos]] = direction
        k = bracket_pos + 1
        while k < seq_len and orig_classes[seq[k]] == "NSM":
            types[seq[k]] = direction
            k += 1

    for open_pos, close_pos in pairs:
        found_embed = False
        found_opposite = False
        for p in range(open_pos + 1, close_pos):
            t = types[seq[p]]
            strong = "R" if t in ("R", "EN", "AN") else ("L" if t == "L" else None)
            if strong == embed_dir:
                found_embed = True
                break
            if strong == opposite_dir:
                found_opposite = True
        if found_embed:
            resolved = embed_dir
        elif found_opposite:
            prev_strong = sos
            for p in range(open_pos - 1, -1, -1):
                t = types[seq[p]]
                if t in ("L", "R", "EN", "AN"):
                    prev_strong = "R" if t in ("R", "EN", "AN") else "L"
                    break
            resolved = prev_strong if prev_strong == opposite_dir else embed_dir
        else:
            continue
        set_with_trailing_nsm(open_pos, resolved)
        set_with_trailing_nsm(close_pos, resolved)


def reorder_visual_indices(
    levels: Sequence[int],
    is_whitespace: Sequence[bool],
    base_level: int,
) -> list[int]:
    """Return visual left-to-right item indices for one line (UAX #9 L1 and L2).

    Args:
        levels: Resolved embedding level per item on the line.
        is_whitespace: Flag per item indicating whitespace or glue.
        base_level: Paragraph base embedding level (``0`` or ``1``).

    Returns:
        List of original item indices in left-to-right visual order.
    """
    n = len(levels)
    if n <= 1:
        return list(range(n))

    line_levels = list(levels)
    # L1: Reset trailing whitespace on the line to the paragraph base level.
    idx = n - 1
    while idx >= 0 and is_whitespace[idx]:
        line_levels[idx] = base_level
        idx -= 1

    max_level = max(line_levels)
    if max_level == 0:
        return list(range(n))

    min_odd = min((lvl for lvl in line_levels if lvl % 2 == 1), default=max_level + 1)
    if min_odd > max_level:
        return list(range(n))

    order = list(range(n))
    # L2: Reverse contiguous sequences at or above each level down to min_odd.
    for level in range(max_level, min_odd - 1, -1):
        i = 0
        while i < n:
            if line_levels[order[i]] >= level:
                j = i + 1
                while j < n and line_levels[order[j]] >= level:
                    j += 1
                order[i:j] = reversed(order[i:j])
                i = j
            else:
                i += 1
    return order
