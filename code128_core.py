#!/usr/bin/env python3
"""
code128_core.py — Code 128 (ISO/IEC 15417) engine with full instrumentation.

Implemented from the symbology specification rather than delegated to a library,
so every internal decision is inspectable: code-set transitions, the weighted
modulo-103 check character, module arithmetic and FNC function characters.

SPECIFICATION FACTS THIS MODULE ENCODES
---------------------------------------
Symbol inventory
  * 108 symbol characters: 103 data values (0–102), 3 start characters
    (Start A = 103, Start B = 104, Start C = 105) and the stop character (106).
    The "108th" is the reverse-stop: the same pattern read right-to-left, which
    is what makes the symbology bidirectionally decodable.
  * Each symbol character = 3 bars + 3 spaces, each 1–4 modules wide, total
    11 modules. The Stop is 4 bars + 3 spaces = 13 modules.
  * Character self-checking: the bar modules of every character always sum to an
    even number, and the space modules to an odd number.
  * Non-data overhead = 35 modules (start + check + stop: 11 + 11 + 13).

Code sets
  * Set A: ASCII 0–95 (control characters, digits, uppercase, punctuation)
  * Set B: ASCII 32–127 (digits, letters both cases, punctuation)
  * Set C: the 100 digit pairs 00–99 — two digits per symbol character, i.e.
    5.5 modules per numeric character instead of 11.

Special values
  value 96  FNC3 (A/B)
  value 97  FNC2 (A/B)
  value 98  SHIFT (A/B) — swaps the code set for exactly one character
  value 99  CODE C (A/B)
  value 100 CODE B (A) / FNC4 (B) / CODE B (C)
  value 101 CODE A (B) / FNC4 (A) / CODE A (C)
  value 102 FNC1 (A/B/C)

Check character
  Weighted modulo 103. The start character has value = its code and weight 1;
  each data character is multiplied by its 1-based position; the sum modulo 103
  is the check value, placed between the last data character and the stop.
  The check character is never printed in the human-readable line and never
  transmitted by a scanner.

Function characters
  FNC1 — in the first position after the start it is reserved by AIM/GS1 and
         identifies a GS1-128 symbol; otherwise it separates variable-length
         GS1 element strings. Scanners transmit it as GS (ASCII 29).
  FNC2 — Message Append: concatenate the data with the next symbol.
  FNC3 — Initialise: companion scanners treat the data as reader programming
         commands and do NOT transmit it. Never emit this in ID-card work.
  FNC4 — Extended ASCII: adds 128 to the next character (single FNC4) or shifts
         a run of characters (two consecutive FNC4), giving access to the
         ISO/IEC 8859-1 (Latin-1) range 128–255. Not used in GS1-128.

Reference: ISO/IEC 15417:2007; AIM Uniform Symbology Specification Code 128.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import fonts as _fonts

# ---------------------------------------------------------------------------
# Element width patterns — one entry per symbol value 0..106.
# Digits are module widths, alternating bar, space, bar, space, bar, space.
# ---------------------------------------------------------------------------
PATTERNS: list[str] = [
    "212222", "222122", "222221", "121223", "121322", "131222", "122213",
    "122312", "132212", "221213", "221312", "231212", "112232", "122132",
    "122231", "113222", "123122", "123221", "223211", "221132", "221231",
    "213212", "223112", "312131", "311222", "321122", "321221", "312212",
    "322112", "322211", "212123", "212321", "232121", "111323", "131123",
    "131321", "112313", "132113", "132311", "211313", "231113", "231311",
    "112133", "112331", "132131", "113123", "113321", "133121", "313121",
    "211331", "231131", "213113", "213311", "213131", "311123", "311321",
    "331121", "312113", "312311", "332111", "314111", "221411", "431111",
    "111224", "111422", "121124", "121421", "141122", "141221", "112214",
    "112412", "122114", "122411", "142112", "142211", "241211", "221114",
    "413111", "241112", "134111", "111242", "121142", "121241", "114212",
    "124112", "124211", "411212", "421112", "421211", "212141", "214121",
    "412121", "111143", "111341", "131141", "114113", "114311", "411113",
    "411311", "113141", "114131", "311141", "411131", "211412", "211214",
    "211232", "2331112",
]

START_A, START_B, START_C = 103, 104, 105
STOP = 106
MAX_DATA_VALUE = 102

# Named special values per code set
SPECIALS = {
    "A": {96: "FNC3", 97: "FNC2", 98: "SHIFT", 99: "CODE C", 100: "CODE B",
          101: "FNC4", 102: "FNC1"},
    "B": {96: "FNC3", 97: "FNC2", 98: "SHIFT", 99: "CODE C", 100: "FNC4",
          101: "CODE A", 102: "FNC1"},
    "C": {100: "CODE B", 101: "CODE A", 102: "FNC1"},
}

# Values used to switch / shift
CODE_C = 99          # in sets A and B
CODE_B_FROM_A = 100
CODE_B_FROM_C = 100
CODE_A_FROM_B = 101
CODE_A_FROM_C = 101
SHIFT = 98
FNC1, FNC2, FNC3 = 102, 97, 96
FNC4_A, FNC4_B = 101, 100

QUIET_ZONE_MODULES = 10          # 10X each side (Code 128 requirement)
OVERHEAD_MODULES = 35            # start 11 + check 11 + stop 13
GS1_EXTRA_OVERHEAD = 11          # FNC1 immediately after start
DEFAULT_MIN_X_MM = 0.191         # 7.5 mil, AIM USS minimum
GS1_MIN_X_MM = 0.495             # GS1 general distribution minimum
GS1_MIN_HEIGHT_MM = 12.70        # GS1-128 minimum symbol height


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------
@dataclass
class Codeword:
    """One symbol character in the final symbol."""
    value: int
    kind: str              # start | data | switch | shift | fnc | check | stop
    code_set: str          # 'A' | 'B' | 'C'
    pattern: str
    label: str = ""        # human meaning, e.g. 'FNC1' or the encoded character

    @property
    def modules(self) -> int:
        return sum(int(c) for c in self.pattern)

    @property
    def bar_modules(self) -> int:
        return sum(int(self.pattern[i]) for i in range(0, len(self.pattern), 2))

    @property
    def space_modules(self) -> int:
        return sum(int(self.pattern[i]) for i in range(1, len(self.pattern), 2))

    @property
    def self_check_ok(self) -> bool:
        """Bar modules must be even and space modules odd."""
        return self.bar_modules % 2 == 0 and self.space_modules % 2 == 1


@dataclass
class Encoding:
    """Result of encoding a string."""
    data: str
    codewords: list[Codeword] = field(default_factory=list)
    check_value: int = 0
    check_char: str = ""
    check_trace: list[tuple] = field(default_factory=list)
    start_set: str = "B"
    sets_used: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    is_gs1: bool = False

    # ---- derived -----------------------------------------------------------
    @property
    def symbol_chars(self) -> int:
        """Characters between the quiet zones, check included, stop excluded."""
        return len([c for c in self.codewords if c.kind != "stop"])

    @property
    def total_modules(self) -> int:
        return sum(c.modules for c in self.codewords)

    @property
    def width_modules_incl_quiet(self) -> int:
        return self.total_modules + 2 * QUIET_ZONE_MODULES

    def width_mm(self, x_mm: float) -> float:
        return self.width_modules_incl_quiet * x_mm

    def width_mm_bars_only(self, x_mm: float) -> float:
        return self.total_modules * x_mm

    def hri(self) -> str:
        """Human-readable interpretation: the data, with GS1 AIs bracketed."""
        return self.data


# ---------------------------------------------------------------------------
# Character ↔ value mapping
# ---------------------------------------------------------------------------
def value_in_set(ch: str, code_set: str) -> int | None:
    """Return the Code 128 symbol value for `ch` in `code_set`.

    The mapping is NOT the ASCII code. Per ISO/IEC 15417 Table 1:
      Set A: value 0–63  → ASCII 32–95   (so value = ASCII − 32)
             value 64–95 → ASCII 0–31    (so value = ASCII + 64)
      Set B: value 0–94  → ASCII 32–126  (so value = ASCII − 32)
      Set C: digit pairs, handled pairwise
    """
    o = ord(ch)
    if o > 127:
        return None
    if code_set == "A":
        if 0 <= o <= 31:
            return o + 64
        if 32 <= o <= 95:
            return o - 32
        return None
    if code_set == "B":
        return o - 32 if 32 <= o <= 127 else None
    if code_set == "C":
        return None  # handled pairwise
    raise ValueError(code_set)


def char_for_value(value: int, code_set: str) -> str:
    """Inverse of value_in_set, for display purposes."""
    if value in SPECIALS.get(code_set, {}):
        return SPECIALS[code_set][value]
    if code_set == "A" and 0 <= value <= 95:
        if value <= 63:
            return chr(value + 32)
        return f"<CTRL {value - 64:02d}>"
    if code_set == "B" and 0 <= value <= 94:
        return chr(value + 32)
    if code_set == "C" and 0 <= value <= 99:
        return f"{value:02d}"
    return f"[{value}]"


def _digit_run(data: str, i: int) -> int:
    j = i
    while j < len(data) and data[j].isdigit():
        j += 1
    return j - i


def _has_control_before_lower(data: str) -> bool:
    """True if a control character appears before any lowercase letter."""
    for ch in data:
        if ord(ch) < 32:
            return True
        if "a" <= ch <= "z":
            return False
    return False


def _needs_a(ch: str) -> bool:
    return ord(ch) < 32


def _set_for_char(ch: str) -> str:
    """Which of A/B can encode this single character."""
    o = ord(ch)
    if o < 32:
        return "A"
    return "B"


# ---------------------------------------------------------------------------
# Encoder
# ---------------------------------------------------------------------------
def encode_code128(data: str,
                   start_set: str | None = None,      # 'A' | 'B' | 'C' | None(auto)
                   fnc1_first: bool = False,          # GS1-128 mode
                   lat1: bool = True) -> Encoding:
    """Encode text to Code 128 codewords.

    Code-set selection follows the conventional heuristic:
      * Start C when the string opens with an even run of >= 4 digits,
        otherwise Start A if a control character precedes any lowercase,
        otherwise Start B.
      * While in A or B, a run of >= 4 digits triggers a switch to C
        (Set C saves one symbol per two digits but costs one to enter, so
        shorter runs are not worth switching for).
      * A control character in Set B causes a switch to A; a lowercase
        character (or ASCII 96-127) in Set A causes a switch to B.
    """
    enc = Encoding(data=data)
    cws: list[Codeword] = []

    def emit(value: int, kind: str, code_set: str, label: str = "") -> None:
        cws.append(Codeword(value=value, kind=kind, code_set=code_set,
                            pattern=PATTERNS[value], label=label))

    # ---- Latin-1 handling: values above 127 need FNC4 ---------------------
    work = data
    extended: list[bool] = [False] * len(data)
    if lat1 and any(ord(c) > 127 for c in data):
        work_parts, ext = [], []
        for ch in data:
            o = ord(ch)
            if o > 255:
                raise ValueError(
                    f"Character {ch!r} (U+{o:04X}) is outside ISO/IEC 8859-1; "
                    "Code 128 can only reach byte values 0–255 via FNC4")
            if o > 127:
                work_parts.append(chr(o - 128))
                ext.append(True)
            else:
                work_parts.append(ch)
                ext.append(False)
        work = "".join(work_parts)
        extended = ext
        enc.notes.append("Latin-1 characters encoded via FNC4 (+128 shift)")

    n = len(work)

    # ---- choose the start character --------------------------------------
    if start_set not in (None, "A", "B", "C"):
        raise ValueError("start_set must be A, B, C or None")
    if start_set is None:
        run = _digit_run(work, 0)
        if run >= 4 and run % 2 == 0 and run > 0:
            chosen = "C"
        elif _has_control_before_lower(work):
            chosen = "A"
        else:
            chosen = "B"
    else:
        chosen = start_set

    start_value = {"A": START_A, "B": START_B, "C": START_C}[chosen]
    emit(start_value, "start", chosen, f"START {chosen}")
    enc.start_set = chosen
    cur = chosen

    # ---- GS1: FNC1 must follow the start immediately ----------------------
    if fnc1_first:
        emit(FNC1, "fnc", cur, "FNC1 (GS1)")
        enc.is_gs1 = True

    # ---- main encoding loop ----------------------------------------------
    i = 0
    while i < n:
        ch = work[i]
        ext = extended[i] if i < len(extended) else False

        # FNC4 prefix for an extended character
        if ext:
            if cur == "C":
                emit(CODE_B_FROM_C, "switch", "C", "CODE B")
                cur = "B"
                continue
            emit(FNC4_B if cur == "B" else FNC4_A, "fnc", cur, "FNC4")
            # fall through: encode the (shifted) character in the same set

        if cur == "C":
            # Set C: consume digit pairs
            if i + 1 < n and work[i].isdigit() and work[i + 1].isdigit() \
                    and not (extended[i] or extended[i + 1]):
                emit(int(work[i:i + 2]), "data", "C", work[i:i + 2])
                i += 2
                continue
            # cannot continue in C — pick the better of A / B for what follows
            rest = work[i:]
            target = "A" if (rest and _needs_a(rest[0])
                             and not _has_lower(rest)) else "B"
            emit(CODE_B_FROM_C if target == "B" else CODE_A_FROM_C,
                 "switch", "C", f"CODE {target}")
            cur = target
            continue

        # ---- in Set A or B ------------------------------------------------
        if not ext:
            run = _digit_run(work, i)
            if run >= 4 and run % 2 == 0:
                emit(CODE_C, "switch", cur, "CODE C")
                cur = "C"
                continue
            if run >= 5 and run % 2 == 1:
                # odd run: encode the first digit, then C for the pairs
                v = value_in_set(ch, cur)
                if v is None:
                    target = _set_for_char(ch)
                    emit(CODE_B_FROM_A if target == "B" else CODE_A_FROM_B,
                         "switch", cur, f"CODE {target}")
                    cur = target
                    continue
                emit(v, "data", cur, ch)
                i += 1
                continue

        # Regular character
        v = value_in_set(ch, cur)
        if v is None:
            # need the other set — prefer a one-character SHIFT when the
            # mismatch is isolated, otherwise a full code switch
            other = _set_for_char(ch)
            if cur == "B" and other == "A":
                # shift is cheaper if the next character returns to B
                nxt = work[i + 1] if i + 1 < n else ""
                use_shift = bool(nxt) and ord(nxt) >= 32 and not extended[i + 1] \
                    if i + 1 < n else False
                if use_shift:
                    emit(SHIFT, "shift", cur, "SHIFT")
                    v2 = value_in_set(ch, "A")
                    emit(v2, "data", "A", ch)
                    i += 1
                    continue
                emit(CODE_A_FROM_B, "switch", cur, "CODE A")
                cur = "A"
                continue
            if cur == "A" and other == "B":
                emit(CODE_B_FROM_A, "switch", cur, "CODE B")
                cur = "B"
                continue
            raise ValueError(f"Character {ch!r} cannot be encoded in set {cur}")

        emit(v, "data", cur, ch)
        i += 1

    # ---- check character: weighted modulo 103 ----------------------------
    trace: list[tuple[int, int, int]] = []
    total = cws[0].value  # start character, weight 1
    trace.append((1, cws[0].value, 1, cws[0].value))
    weight = 0
    for cw in cws[1:]:
        weight += 1
        total += cw.value * weight
        trace.append((weight, cw.value, weight, cw.value * weight))
    check_value = total % 103
    check_set = cur
    emit(check_value, "check", check_set, f"CHECK {check_value}")
    enc.check_value = check_value
    enc.check_char = char_for_value(check_value, "B")
    enc.check_trace = trace
    enc._total_for_check = total  # type: ignore[attr-defined]

    emit(STOP, "stop", check_set, "STOP")

    enc.codewords = cws
    # sets actually used, in order of first appearance
    seen: list[str] = []
    for cw in cws:
        if cw.code_set not in seen:
            seen.append(cw.code_set)
    enc.sets_used = seen

    if enc.is_gs1:
        enc.notes.append("GS1-128: FNC1 follows the start character "
                         "(reserved pattern identifying the GS1 system)")
    return enc


def _has_lower(s: str) -> bool:
    return any("a" <= c <= "z" for c in s)


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------
def render_symbol(enc: Encoding,
                  module_px: int = 3,
                  bar_height_px: int = 120,
                  total_height_mm: float | None = None,
                  dpi: int = 300,
                  show_hri: bool = False,
                  show_check: bool = False,
                  transparent: bool = False) -> "Image":
    """Draw the symbol. Quiet zones are included (10 modules each side).

    transparent=True leaves the background clear (alpha 0) so the symbol can
    be dropped onto coloured card stock. Bars stay opaque black; scanners
    need the bars dark and, ideally, the quiet zone clear — a transparent
    quiet zone inherits whatever the card already has there.
    """
    from PIL import Image, ImageDraw, ImageFont

    if module_px < 1:
        raise ValueError("module_px must be >= 1")

    if total_height_mm is not None:
        bar_height_px = max(10, int(total_height_mm / 25.4 * dpi))

    text_px = 0
    if show_hri:
        text_px = 22

    width_px = enc.width_modules_incl_quiet * module_px
    height_px = bar_height_px + text_px + 16
    if transparent:
        img = Image.new("RGBA", (width_px, height_px), (0, 0, 0, 0))
    else:
        img = Image.new("RGB", (width_px, height_px), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    x = QUIET_ZONE_MODULES * module_px
    for cw in enc.codewords:
        for idx, w in enumerate(cw.pattern):
            wpx = int(w) * module_px
            if idx % 2 == 0:  # bar first
                draw.rectangle([x, 8, x + wpx - 1, 8 + bar_height_px - 1],
                               fill=(0, 0, 0))
            x += wpx

    if show_hri:
        font = _fonts.load(18)
        label = display_hri(enc)
        if show_check:
            label += f"   [check {enc.check_value:02d}]"
        bbox = draw.textbbox((0, 0), label, font=font)
        tw = bbox[2] - bbox[0]
        draw.text(((width_px - tw) / 2, 8 + bar_height_px + 2), label,
                  fill=(0, 0, 0), font=font)
    return img


def gs1_hri_from_enc(enc: Encoding) -> str:
    return enc.data


def display_hri(enc: Encoding) -> str:
    """A printable human-readable line.

    Control characters are rendered as their GS1/AIM mnemonics so the text
    layer stays renderable: FNC1 separators become <GS>, and any other
    non-printing byte becomes a bracketed hex token.
    """
    s = enc.data
    if enc.is_gs1 or "\x1d" in s:
        # Prefer the bracketed AI form when we can parse it
        try:
            parsed = parse_gs1(s)
            if parsed["ok"] and parsed["elements"]:
                return "".join(f"({e['ai']}){e['value']}"
                               for e in parsed["elements"])
        except Exception:
            pass
        s = s.replace("\x1d", "<GS>")

    out = []
    for ch in s:
        o = ord(ch)
        if o < 32 or o == 127:
            mnemonics = {29: "<GS>", 30: "<RS>", 13: "<CR>", 10: "<LF>",
                         9: "<TAB>", 4: "<EOT>"}
            out.append(mnemonics.get(o, f"<{o:02X}>"))
        else:
            out.append(ch)
    return "".join(out)


# ---------------------------------------------------------------------------
# Geometry & conformance
# ---------------------------------------------------------------------------
def geometry(enc: Encoding, x_mm: float = 0.33,
             card_max_mm: float = 80.0) -> dict:
    """Physical dimensions and conformance notes at a given X-dimension."""
    width_mm = enc.width_mm(x_mm)
    bars_mm = enc.width_mm_bars_only(x_mm)
    # ISO/IEC 15417 height rule: >= 5 mm or 15% of length, whichever is greater
    min_height_mm = max(5.0, 0.15 * bars_mm)
    notes = []
    if x_mm < DEFAULT_MIN_X_MM:
        notes.append(f"X-dimension {x_mm} mm is below the AIM minimum "
                     f"of {DEFAULT_MIN_X_MM} mm")
    if width_mm > card_max_mm:
        notes.append(f"Symbol is {width_mm:.1f} mm wide — wider than the "
                     f"{card_max_mm} mm card body")
    return {
        "x_mm": x_mm,
        "symbol_chars": enc.symbol_chars,
        "total_modules": enc.total_modules,
        "width_mm_incl_quiet": round(width_mm, 1),
        "width_mm_bars_only": round(bars_mm, 1),
        "quiet_zone_mm_each_side": round(QUIET_ZONE_MODULES * x_mm, 2),
        "min_height_mm": round(min_height_mm, 1),
        "gs1_min_height_mm": GS1_MIN_HEIGHT_MM,
        "fits_card": width_mm <= card_max_mm,
        "dots_at_203dpi": round(x_mm / 25.4 * 203, 2),
        "dots_at_300dpi": round(x_mm / 25.4 * 300, 2),
        "notes": notes,
    }


def self_test() -> list[str]:
    """Structural checks on the pattern table. Returns a list of failures."""
    failures = []
    if len(PATTERNS) != 107:
        failures.append(f"pattern table has {len(PATTERNS)} entries, expected 107")
    for v, p in enumerate(PATTERNS):
        if v < STOP:
            if len(p) != 6:
                failures.append(f"value {v}: {len(p)} elements, expected 6")
            total = sum(int(c) for c in p)
            bars = sum(int(p[i]) for i in range(0, 6, 2))
            spaces = sum(int(p[i]) for i in range(1, 6, 2))
            if total != 11:
                failures.append(f"value {v}: {total} modules, expected 11")
            if bars % 2 != 0:
                failures.append(f"value {v}: bar modules {bars} not even")
            if spaces % 2 != 1:
                failures.append(f"value {v}: space modules {spaces} not odd")
            if any(int(c) < 1 or int(c) > 4 for c in p):
                failures.append(f"value {v}: element outside 1–4 modules")
        else:  # stop
            if len(p) != 7:
                failures.append(f"stop: {len(p)} elements, expected 7")
            if sum(int(c) for c in p) != 13:
                failures.append("stop: total modules != 13")
    return failures


def check_character_summary(enc: Encoding) -> dict:
    """The full modulo-103 working, for display."""
    total = sum(t[3] for t in enc.check_trace) - enc.check_trace[0][3] \
        + enc.codewords[0].value
    total = enc.codewords[0].value
    for pos, value, weight, product in enc.check_trace[1:]:
        total += product
    return {
        "start_value": enc.codewords[0].value,
        "weighted_sum": total,
        "mod_103": enc.check_value,
        "check_char": enc.check_char,
        "terms": enc.check_trace,
        "formula": "check = (start_value + Σ(valueᵢ × positionᵢ)) mod 103",
    }


# ---------------------------------------------------------------------------
# GS1-128
# ---------------------------------------------------------------------------
# AIs this tool understands. length=None means variable length.
AIS = {
    "00": {"name": "SSCC", "len": 18, "numeric": True},
    "01": {"name": "GTIN", "len": 14, "numeric": True},
    "02": {"name": "CONTENT", "len": 14, "numeric": True},
    "10": {"name": "BATCH/LOT", "len": None, "max": 20, "numeric": False},
    "11": {"name": "PROD DATE", "len": 6, "numeric": True},
    "13": {"name": "PACK DATE", "len": 6, "numeric": True},
    "15": {"name": "BEST BEFORE", "len": 6, "numeric": True},
    "17": {"name": "EXPIRY", "len": 6, "numeric": True},
    "20": {"name": "VARIANT", "len": 2, "numeric": True},
    "21": {"name": "SERIAL", "len": None, "max": 20, "numeric": False},
    "30": {"name": "VAR COUNT", "len": None, "max": 8, "numeric": True},
    "37": {"name": "COUNT", "len": None, "max": 8, "numeric": True},
    "240": {"name": "ADDITIONAL ID", "len": None, "max": 30, "numeric": False},
    "400": {"name": "ORDER NUMBER", "len": None, "max": 30, "numeric": False},
    "420": {"name": "POSTAL CODE", "len": None, "max": 20, "numeric": False},
}


def gtin_check_digit(gtin13_or_14: str) -> int:
    """GS1 modulo-10 check digit for a 13- or 14-digit GTIN body."""
    digits = [int(c) for c in gtin13_or_14]
    total = 0
    # weights 3,1,3,1... applied from the right of the body
    for idx, d in enumerate(reversed(digits)):
        total += d * (3 if idx % 2 == 0 else 1)
    return (10 - total % 10) % 10


def validate_gtin(gtin: str) -> tuple[bool, str]:
    if not gtin.isdigit():
        return False, "GTIN must be numeric"
    if len(gtin) not in (13, 14):
        return False, "GTIN must be 13 or 14 digits"
    body, given = gtin[:-1], int(gtin[-1])
    calc = gtin_check_digit(body)
    if calc != given:
        return False, f"GTIN check digit is {given}, calculated {calc}"
    return True, "GTIN check digit valid"


def _validate_ai_value(ai: str, value: str) -> tuple[bool, str]:
    spec = AIS[ai]
    if spec["numeric"] and not value.isdigit():
        return False, f"AI ({ai}) must be numeric"
    if spec["len"] is not None and len(value) != spec["len"]:
        return False, f"AI ({ai}) must be exactly {spec['len']} digits"
    if spec["len"] is None and len(value) > spec["max"]:
        return False, f"AI ({ai}) accepts at most {spec['max']} characters"
    if ai in ("01", "02"):
        return validate_gtin(value)
    if ai in ("11", "13", "15", "17"):
        # YYMMDD; DD == 00 means "last day of the month"
        try:
            yy, mm, dd = int(value[0:2]), int(value[2:4]), int(value[4:6])
        except ValueError:
            return False, f"AI ({ai}) must be 6 digits YYMMDD"
        if not 1 <= mm <= 12:
            return False, f"AI ({ai}) month {mm} out of range"
        if dd != 0 and not 1 <= dd <= 31:
            return False, f"AI ({ai}) day {dd} out of range"
    return True, "ok"


def build_gs1(elements: list[dict]) -> dict:
    """Build a GS1-128 element string.

    elements: [{'ai': '01', 'value': '09501101530003'}, ...]
    Returns the encodable string with GS (0x1D) separators after
    variable-length fields, plus the bracketed human-readable form.
    """
    errors, warnings = [], []
    parts: list[str] = []
    hri_parts: list[str] = []

    for idx, el in enumerate(elements):
        ai = str(el.get("ai", "")).strip()
        val = str(el.get("value", "")).strip()
        if not ai or not val:
            continue
        if ai not in AIS:
            errors.append(f"AI ({ai}) is not in this tool's supported list")
            continue
        ok, msg = _validate_ai_value(ai, val)
        if not ok:
            errors.append(msg)
            continue
        parts.append(ai + val)
        hri_parts.append(f"({ai}){val}")
        # variable-length field followed by another → needs FNC1 separator
        if AIS[ai]["len"] is None and idx != len(elements) - 1:
            parts.append("\x1d")

    if errors:
        return {"ok": False, "errors": errors, "warnings": warnings}

    raw = "".join(parts)
    return {
        "ok": True,
        "errors": [],
        "warnings": warnings,
        "data": raw,
        "hri": "".join(hri_parts),
        "element_count": len(hri_parts),
    }


def parse_gs1(raw: str) -> dict:
    """Parse a decoded GS1-128 string.

    Accepts both representations seen in the wild:
      * raw form  — AIs and data concatenated, variable-length fields ended
                    by GS (0x1D), e.g. '01095011015300031727123110L2609\\x1d21A7K29Q'
      * HRI form  — AIs in brackets, which is what many decoders (including
                    zxing when it detects the ]C1 symbology identifier) emit,
                    e.g. '(01)09501101530003(17)271231(10)L2609(21)A7K29Q'
    """
    if "(" in raw and ")" in raw:
        return _parse_gs1_hri(raw)

    out, i, errors = [], 0, []
    s = raw
    while i < len(s):
        if s[i] == "\x1d":
            i += 1
            continue
        matched = None
        for ln in (4, 3, 2):
            cand = s[i:i + ln]
            if cand in AIS:
                matched = cand
                break
        if not matched:
            errors.append(f"Unknown AI at position {i}: {s[i:i+4]!r}")
            break
        i += len(matched)
        spec = AIS[matched]
        if spec["len"] is not None:
            val = s[i:i + spec["len"]]
            i += spec["len"]
        else:
            j = i
            while j < len(s) and s[j] != "\x1d":
                j += 1
            val = s[i:j]
            i = j
        out.append({"ai": matched, "name": spec["name"], "value": val})
    return {"ok": bool(out), "elements": out, "errors": errors,
            "form": "raw"}


def _parse_gs1_hri(raw: str) -> dict:
    """Parse the bracketed human-readable form: (01)…(17)…(10)…"""
    import re

    out, errors = [], []
    # split into (ai)(value) chunks; each AI group starts with '(' digits ')'
    tokens = re.findall(r"\((\d{2,4})\)([^()]*)", raw)
    if not tokens:
        return {"ok": False, "elements": [], "form": "hri",
                "errors": ["No (AI)value pairs found in the string"]}
    for ai, val in tokens:
        val = val.strip()
        if ai not in AIS:
            errors.append(f"AI ({ai}) is not in this tool's supported list")
            out.append({"ai": ai, "name": "unsupported", "value": val})
            continue
        spec = AIS[ai]
        ok, msg = _validate_ai_value(ai, val)
        if not ok:
            errors.append(msg)
        out.append({"ai": ai, "name": spec["name"], "value": val,
                    "valid": ok})
    return {"ok": bool(out) and not errors, "elements": out,
            "errors": errors, "form": "hri"}
