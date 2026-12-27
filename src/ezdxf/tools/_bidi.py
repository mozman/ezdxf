#  Copyright (c) 2026, Hasan Zayni
#  License: MIT License
"""Unicode Bidirectional Algorithm helpers for horizontal MTEXT layout.

``has_rtl()`` and ``resolve_levels()`` use ``unicodedata.bidirectional()`` to
classify characters. The Unicode database version bundled with Python determines
these classes. The bracket and mirroring tables are pinned to Unicode 16.0.0.
"""

from __future__ import annotations
from typing import Optional, Sequence
import unicodedata

_RTL_TRIGGER_CLASSES = frozenset({"R", "AL", "RLE", "RLO", "RLI"})
_RTL_DIRECTIONAL_MARKS = frozenset({"\u200f", "\u061c"})  # RLM, ALM
_STRONG_RTL_CLASSES = frozenset({"R", "AL"})
_NEUTRAL_AND_ISOLATE = frozenset({"B", "S", "WS", "ON", "FSI", "LRI", "RLI", "PDI"})
_ISOLATE_INITIATORS = frozenset({"LRI", "RLI", "FSI"})
_MAX_DEPTH = 125
_MAX_BRACKET_STACK = 63

# Pinned Unicode Character Database version for BidiBrackets.txt and BidiMirroring.txt.
# Verified identical between Unicode 16.0.0 and 17.0.0. Code points U+2E55..U+2E5C
# were added in Unicode 14.0 (Python 3.11+); on Python 3.10 (Unicode 13.0) those
# unassigned code points remain harmless table entries.
# Regenerate from https://www.unicode.org/Public/<version>/ucd/{BidiBrackets,BidiMirroring}.txt
# (Unicode License v3).
UNICODE_TABLES_VERSION = "16.0.0"

# Explicit directional formatting controls stripped from rendered TEXT runs in
# bidi-activated paragraphs. Shaping joiners (ZWJ, ZWNJ) are intentionally
# excluded so cursive shaping stays intact.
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

# Complete open/close paired brackets from Unicode 16.0.0 BidiBrackets.txt (64 pairs, 128 entries)
# used by UAX #9 rule N0. Angle operators (<, >) and guillemets are not paired brackets.
# fmt: off
_BRACKET_PAIRS: tuple[tuple[int, int], ...] = (
    (0x0028, 0x0029), (0x005B, 0x005D), (0x007B, 0x007D), (0x0F3A, 0x0F3B),
    (0x0F3C, 0x0F3D), (0x169B, 0x169C), (0x2045, 0x2046), (0x207D, 0x207E),
    (0x208D, 0x208E), (0x2308, 0x2309), (0x230A, 0x230B), (0x2329, 0x232A),
    (0x2768, 0x2769), (0x276A, 0x276B), (0x276C, 0x276D), (0x276E, 0x276F),
    (0x2770, 0x2771), (0x2772, 0x2773), (0x2774, 0x2775), (0x27C5, 0x27C6),
    (0x27E6, 0x27E7), (0x27E8, 0x27E9), (0x27EA, 0x27EB), (0x27EC, 0x27ED),
    (0x27EE, 0x27EF), (0x2983, 0x2984), (0x2985, 0x2986), (0x2987, 0x2988),
    (0x2989, 0x298A), (0x298B, 0x298C), (0x298D, 0x2990), (0x298F, 0x298E),
    (0x2991, 0x2992), (0x2993, 0x2994), (0x2995, 0x2996), (0x2997, 0x2998),
    (0x29D8, 0x29D9), (0x29DA, 0x29DB), (0x29FC, 0x29FD), (0x2E22, 0x2E23),
    (0x2E24, 0x2E25), (0x2E26, 0x2E27), (0x2E28, 0x2E29), (0x2E55, 0x2E56),
    (0x2E57, 0x2E58), (0x2E59, 0x2E5A), (0x2E5B, 0x2E5C), (0x3008, 0x3009),
    (0x300A, 0x300B), (0x300C, 0x300D), (0x300E, 0x300F), (0x3010, 0x3011),
    (0x3014, 0x3015), (0x3016, 0x3017), (0x3018, 0x3019), (0x301A, 0x301B),
    (0xFE59, 0xFE5A), (0xFE5B, 0xFE5C), (0xFE5D, 0xFE5E), (0xFF08, 0xFF09),
    (0xFF3B, 0xFF3D), (0xFF5B, 0xFF5D), (0xFF5F, 0xFF60), (0xFF62, 0xFF63),
)

# Remaining symmetric mirroring pairs from Unicode 16.0.0 BidiMirroring.txt (150 pairs,
# 300 entries). Combined with _BRACKET_PAIRS this provides all 428 entries in BidiMirroring.txt.
_EXTRA_MIRROR_PAIRS: tuple[tuple[int, int], ...] = (
    (0x003C, 0x003E), (0x00AB, 0x00BB), (0x2039, 0x203A), (0x2208, 0x220B),
    (0x2209, 0x220C), (0x220A, 0x220D), (0x2215, 0x29F5), (0x221F, 0x2BFE),
    (0x2220, 0x29A3), (0x2221, 0x299B), (0x2222, 0x29A0), (0x2224, 0x2AEE),
    (0x223C, 0x223D), (0x2243, 0x22CD), (0x2245, 0x224C), (0x2252, 0x2253),
    (0x2254, 0x2255), (0x2264, 0x2265), (0x2266, 0x2267), (0x2268, 0x2269),
    (0x226A, 0x226B), (0x226E, 0x226F), (0x2270, 0x2271), (0x2272, 0x2273),
    (0x2274, 0x2275), (0x2276, 0x2277), (0x2278, 0x2279), (0x227A, 0x227B),
    (0x227C, 0x227D), (0x227E, 0x227F), (0x2280, 0x2281), (0x2282, 0x2283),
    (0x2284, 0x2285), (0x2286, 0x2287), (0x2288, 0x2289), (0x228A, 0x228B),
    (0x228F, 0x2290), (0x2291, 0x2292), (0x2298, 0x29B8), (0x22A2, 0x22A3),
    (0x22A6, 0x2ADE), (0x22A8, 0x2AE4), (0x22A9, 0x2AE3), (0x22AB, 0x2AE5),
    (0x22B0, 0x22B1), (0x22B2, 0x22B3), (0x22B4, 0x22B5), (0x22B6, 0x22B7),
    (0x22B8, 0x27DC), (0x22C9, 0x22CA), (0x22CB, 0x22CC), (0x22D0, 0x22D1),
    (0x22D6, 0x22D7), (0x22D8, 0x22D9), (0x22DA, 0x22DB), (0x22DC, 0x22DD),
    (0x22DE, 0x22DF), (0x22E0, 0x22E1), (0x22E2, 0x22E3), (0x22E4, 0x22E5),
    (0x22E6, 0x22E7), (0x22E8, 0x22E9), (0x22EA, 0x22EB), (0x22EC, 0x22ED),
    (0x22F0, 0x22F1), (0x22F2, 0x22FA), (0x22F3, 0x22FB), (0x22F4, 0x22FC),
    (0x22F6, 0x22FD), (0x22F7, 0x22FE), (0x27C3, 0x27C4), (0x27C8, 0x27C9),
    (0x27CB, 0x27CD), (0x27D5, 0x27D6), (0x27DD, 0x27DE), (0x27E2, 0x27E3),
    (0x27E4, 0x27E5), (0x29A4, 0x29A5), (0x29A8, 0x29A9), (0x29AA, 0x29AB),
    (0x29AC, 0x29AD), (0x29AE, 0x29AF), (0x29C0, 0x29C1), (0x29C4, 0x29C5),
    (0x29CF, 0x29D0), (0x29D1, 0x29D2), (0x29D4, 0x29D5), (0x29E8, 0x29E9),
    (0x29F8, 0x29F9), (0x2A2B, 0x2A2C), (0x2A2D, 0x2A2E), (0x2A34, 0x2A35),
    (0x2A3C, 0x2A3D), (0x2A64, 0x2A65), (0x2A79, 0x2A7A), (0x2A7B, 0x2A7C),
    (0x2A7D, 0x2A7E), (0x2A7F, 0x2A80), (0x2A81, 0x2A82), (0x2A83, 0x2A84),
    (0x2A85, 0x2A86), (0x2A87, 0x2A88), (0x2A89, 0x2A8A), (0x2A8B, 0x2A8C),
    (0x2A8D, 0x2A8E), (0x2A8F, 0x2A90), (0x2A91, 0x2A92), (0x2A93, 0x2A94),
    (0x2A95, 0x2A96), (0x2A97, 0x2A98), (0x2A99, 0x2A9A), (0x2A9B, 0x2A9C),
    (0x2A9D, 0x2A9E), (0x2A9F, 0x2AA0), (0x2AA1, 0x2AA2), (0x2AA6, 0x2AA7),
    (0x2AA8, 0x2AA9), (0x2AAA, 0x2AAB), (0x2AAC, 0x2AAD), (0x2AAF, 0x2AB0),
    (0x2AB1, 0x2AB2), (0x2AB3, 0x2AB4), (0x2AB5, 0x2AB6), (0x2AB7, 0x2AB8),
    (0x2AB9, 0x2ABA), (0x2ABB, 0x2ABC), (0x2ABD, 0x2ABE), (0x2ABF, 0x2AC0),
    (0x2AC1, 0x2AC2), (0x2AC3, 0x2AC4), (0x2AC5, 0x2AC6), (0x2AC7, 0x2AC8),
    (0x2AC9, 0x2ACA), (0x2ACB, 0x2ACC), (0x2ACD, 0x2ACE), (0x2ACF, 0x2AD0),
    (0x2AD1, 0x2AD2), (0x2AD3, 0x2AD4), (0x2AD5, 0x2AD6), (0x2AEC, 0x2AED),
    (0x2AF7, 0x2AF8), (0x2AF9, 0x2AFA), (0x2E02, 0x2E03), (0x2E04, 0x2E05),
    (0x2E09, 0x2E0A), (0x2E0C, 0x2E0D), (0x2E1C, 0x2E1D), (0x2E20, 0x2E21),
    (0xFE64, 0xFE65), (0xFF1C, 0xFF1E),
)
# fmt: on

_OPEN_TO_CLOSE: dict[str, str] = {
    chr(open_cp): chr(close_cp) for open_cp, close_cp in _BRACKET_PAIRS
}
_CLOSE_TO_OPEN: dict[str, str] = {
    close_: open_ for open_, close_ in _OPEN_TO_CLOSE.items()
}
_CANONICAL_BRACKET = {
    "\u2329": "\u3008",
    "\u232a": "\u3009",
}
_MIRROR_MAP: dict[str, str] = {}
for _left_cp, _right_cp in _BRACKET_PAIRS + _EXTRA_MIRROR_PAIRS:
    _left = chr(_left_cp)
    _right = chr(_right_cp)
    _MIRROR_MAP[_left] = _right
    _MIRROR_MAP[_right] = _left


def has_rtl(text: str) -> bool:
    """Return ``True`` when `text` should enter the bidirectional layout path.

    Activates only for strong RTL letters (``R``/``AL``, excluding RLM/ALM marks)
    or explicit RTL directional controls (``RLE``/``RLO``/``RLI``). Pure ASCII,
    LTR-only mark text (LRM/RLM/ALM/LRE/LRO/LRI), and standalone Arabic-Indic
    digits (``AN``) stay on the unchanged LTR path for backward compatibility.
    """
    if text.isascii():
        return False
    for ch in text:
        if ch in _RTL_DIRECTIONAL_MARKS:
            continue
        if unicodedata.bidirectional(ch) in _RTL_TRIGGER_CLASSES:
            return True
    return False


def has_strong_rtl(text: str) -> bool:
    """Return ``True`` when `text` contains a strong RTL character."""
    if text.isascii():
        return False
    return any(
        ch not in _RTL_DIRECTIONAL_MARKS
        and unicodedata.bidirectional(ch) in _STRONG_RTL_CLASSES
        for ch in text
    )


def strip_bidi_controls(text: str) -> str:
    """Remove explicit Unicode bidirectional formatting controls from `text`."""
    if text.isascii():
        return text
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
        elif cls == "BN":
            # UAX #9 X6: BN is exempt from directional override status.
            explicit_levels[i] = cur_level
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


def apply_l1_levels(
    levels: Sequence[int],
    is_whitespace: Sequence[bool],
    base_level: int,
    is_separator: Optional[Sequence[bool]] = None,
) -> list[int]:
    """Apply UAX #9 rule L1 level resets for one line.

    Resets segment/paragraph separators (``is_separator``) and any immediately
    preceding resettable whitespace/isolates/BN items (``is_whitespace``), plus
    trailing resettable items at the end of the line, to ``base_level``.
    """
    line_levels = list(levels)
    if is_separator is not None:
        for sep_idx, sep in enumerate(is_separator):
            if sep:
                line_levels[sep_idx] = base_level
                j = sep_idx - 1
                while j >= 0 and is_whitespace[j]:
                    line_levels[j] = base_level
                    j -= 1

    idx = len(line_levels) - 1
    while idx >= 0 and is_whitespace[idx]:
        line_levels[idx] = base_level
        idx -= 1
    return line_levels


def reorder_visual_indices(
    levels: Sequence[int],
    is_whitespace: Sequence[bool],
    base_level: int,
    is_separator: Optional[Sequence[bool]] = None,
) -> list[int]:
    """Return visual left-to-right item indices for one line (UAX #9 L1 and L2).

    Args:
        levels: Resolved embedding level per item on the line.
        is_whitespace: Flag per item indicating whitespace/isolate/BN resettable
            by UAX #9 rule L1.
        base_level: Paragraph base embedding level (``0`` or ``1``).
        is_separator: Optional flag per item indicating segment or paragraph
            separators (``S`` / ``B``) for full UAX #9 L1 resets.

    Returns:
        List of original item indices in left-to-right visual order.
    """
    n = len(levels)
    if n <= 1:
        return list(range(n))

    line_levels = apply_l1_levels(levels, is_whitespace, base_level, is_separator)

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
