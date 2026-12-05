"""The world map as block text, with the A–Z / 1–50 grid around it.

A grid cell is a block of characters whose size follows the window (Scale); each
character draws 2×4 dots as an octant block (Unicode 16) or, with --braille, as a
braille pattern. Columns are banded: each keeps one shade, gray or black, from its
top label to its bottom one, so the eye can run down a column; rows alternate too,
more faintly.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from rich.style import Style
from rich.text import Text
from textual.widgets import Static

from .grid import COLS, DOTS_X, DOTS_Y, LAT_BOTTOM, LAT_TOP, ROWS, Cell
from .palette import BG, BG_DARK, BLUE, BLUE0, FG, GREEN, PURPLE, RED, YELLOW
from .store import islands, land

# tokyo-night colours (palette.py); the remaining hex codes are tints between its
# background shades, for the banded sea and the cursor. SEA is [col % 2][row % 2].
SEA = ((BG_DARK, "#1c1d29"), ("#2b2e40", "#323549"))
ROW_BAND = (BG_DARK, "#2b2e40")  # behind the row letters
LABEL_FG = FG
LABEL_LIT = YELLOW  # the row / column under the cursor
LAND = "#6f5a9a"  # PURPLE toned down: 65 % PURPLE, 35 % BG
LAND_LIT = PURPLE
CROSS = "#2a3a66"  # the cursor's row and column
AIM = BLUE0  # the cursor's cell
GUESS = BLUE
TARGET = RED
TARGET_CELL = "#4a2a35"
HIT = GREEN  # guess in the right cell
LINE = YELLOW
DARK = BG

# Glyph for each 2×4 dot pattern; dot (dx, dy) is bit 2·dy + dx.
OCTANTS = (
    " \U0001cea8\U0001ceab\U0001fb82\U0001cd00\u2598\U0001cd01\U0001cd02"
    "\U0001cd03\U0001cd04\u259d\U0001cd05\U0001cd06\U0001cd07\U0001cd08\u2580"
    "\U0001cd09\U0001cd0a\U0001cd0b\U0001cd0c\U0001fbe6\U0001cd0d\U0001cd0e\U0001cd0f"
    "\U0001cd10\U0001cd11\U0001cd12\U0001cd13\U0001cd14\U0001cd15\U0001cd16\U0001cd17"
    "\U0001cd18\U0001cd19\U0001cd1a\U0001cd1b\U0001cd1c\U0001cd1d\U0001cd1e\U0001cd1f"
    "\U0001fbe7\U0001cd20\U0001cd21\U0001cd22\U0001cd23\U0001cd24\U0001cd25\U0001cd26"
    "\U0001cd27\U0001cd28\U0001cd29\U0001cd2a\U0001cd2b\U0001cd2c\U0001cd2d\U0001cd2e"
    "\U0001cd2f\U0001cd30\U0001cd31\U0001cd32\U0001cd33\U0001cd34\U0001cd35\U0001fb85"
    "\U0001cea3\U0001cd36\U0001cd37\U0001cd38\U0001cd39\U0001cd3a\U0001cd3b\U0001cd3c"
    "\U0001cd3d\U0001cd3e\U0001cd3f\U0001cd40\U0001cd41\U0001cd42\U0001cd43\U0001cd44"
    "\u2596\U0001cd45\U0001cd46\U0001cd47\U0001cd48\u258c\U0001cd49\U0001cd4a"
    "\U0001cd4b\U0001cd4c\u259e\U0001cd4d\U0001cd4e\U0001cd4f\U0001cd50\u259b"
    "\U0001cd51\U0001cd52\U0001cd53\U0001cd54\U0001cd55\U0001cd56\U0001cd57\U0001cd58"
    "\U0001cd59\U0001cd5a\U0001cd5b\U0001cd5c\U0001cd5d\U0001cd5e\U0001cd5f\U0001cd60"
    "\U0001cd61\U0001cd62\U0001cd63\U0001cd64\U0001cd65\U0001cd66\U0001cd67\U0001cd68"
    "\U0001cd69\U0001cd6a\U0001cd6b\U0001cd6c\U0001cd6d\U0001cd6e\U0001cd6f\U0001cd70"
    "\U0001cea0\U0001cd71\U0001cd72\U0001cd73\U0001cd74\U0001cd75\U0001cd76\U0001cd77"
    "\U0001cd78\U0001cd79\U0001cd7a\U0001cd7b\U0001cd7c\U0001cd7d\U0001cd7e\U0001cd7f"
    "\U0001cd80\U0001cd81\U0001cd82\U0001cd83\U0001cd84\U0001cd85\U0001cd86\U0001cd87"
    "\U0001cd88\U0001cd89\U0001cd8a\U0001cd8b\U0001cd8c\U0001cd8d\U0001cd8e\U0001cd8f"
    "\u2597\U0001cd90\U0001cd91\U0001cd92\U0001cd93\u259a\U0001cd94\U0001cd95"
    "\U0001cd96\U0001cd97\u2590\U0001cd98\U0001cd99\U0001cd9a\U0001cd9b\u259c"
    "\U0001cd9c\U0001cd9d\U0001cd9e\U0001cd9f\U0001cda0\U0001cda1\U0001cda2\U0001cda3"
    "\U0001cda4\U0001cda5\U0001cda6\U0001cda7\U0001cda8\U0001cda9\U0001cdaa\U0001cdab"
    "\u2582\U0001cdac\U0001cdad\U0001cdae\U0001cdaf\U0001cdb0\U0001cdb1\U0001cdb2"
    "\U0001cdb3\U0001cdb4\U0001cdb5\U0001cdb6\U0001cdb7\U0001cdb8\U0001cdb9\U0001cdba"
    "\U0001cdbb\U0001cdbc\U0001cdbd\U0001cdbe\U0001cdbf\U0001cdc0\U0001cdc1\U0001cdc2"
    "\U0001cdc3\U0001cdc4\U0001cdc5\U0001cdc6\U0001cdc7\U0001cdc8\U0001cdc9\U0001cdca"
    "\U0001cdcb\U0001cdcc\U0001cdcd\U0001cdce\U0001cdcf\U0001cdd0\U0001cdd1\U0001cdd2"
    "\U0001cdd3\U0001cdd4\U0001cdd5\U0001cdd6\U0001cdd7\U0001cdd8\U0001cdd9\U0001cdda"
    "\u2584\U0001cddb\U0001cddc\U0001cddd\U0001cdde\u2599\U0001cddf\U0001cde0"
    "\U0001cde1\U0001cde2\u259f\U0001cde3\u2586\U0001cde4\U0001cde5\u2588"
)
_BRAILLE_BIT = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))  # [dy][dx]
BRAILLE = "".join(
    chr(0x2800 + sum(_BRAILLE_BIT[i // 2][i % 2] for i in range(8) if bits >> i & 1)) if bits else " "
    for bits in range(256)
)
GLYPHS = {"octant": OCTANTS, "braille": BRAILLE}
glyphs = OCTANTS  # set by the command line (--braille)

# Lines around the map in the game screen: status, banner, clock, labels, entry, footer.
CHROME_LINES = 12
LABEL_COLS = 8  # row letters on both sides, plus margins
ASPECT = 2.6  # cell width / height in characters for square-ish cells (7.2° × 5.5°, chars ≈ 1:2)


@dataclass(frozen=True)
class Scale:
    cw: int = 2  # characters per cell, across
    ch: int = 1  # lines per cell

    @property
    def dot_w(self) -> int:
        return COLS * self.cw * DOTS_X

    @property
    def dot_h(self) -> int:
        return ROWS * self.ch * DOTS_Y


def fit(width: int, height: int) -> Scale:
    """The largest cells that fit the screen and stay about square."""
    cw_fit = max(2, (width - LABEL_COLS) // COLS)
    ch_fit = max(1, (height - CHROME_LINES) // ROWS)
    ch = ch_fit
    cw = min(cw_fit, max(2, round(ASPECT * ch)))
    ch = min(ch, max(1, round(cw / ASPECT)))
    return Scale(cw, ch)


@lru_cache(maxsize=None)
def _style(fg: str | None, bg: str | None, bold: bool = False) -> Style:
    return Style(color=fg, bgcolor=bg, bold=bold)


@lru_cache(maxsize=8)
def char_bits(scale: Scale) -> tuple[tuple[int, ...], ...]:
    """Dot pattern of every map character at this scale.

    The stored mask is shrunk to the dot grid; a dot is land if at least half the
    pixels under it are. (Any land pixel was too generous: coasts grew by a dot and
    filled in the Adriatic, the Baltic and the Black Sea.) Small island nations,
    which would vanish, get a dot each.
    """
    w, h, rows = land()
    dw, dh = scale.dot_w, scale.dot_h
    spans = [(x * w // dw, max(x * w // dw + 1, (x + 1) * w // dw)) for x in range(dw)]
    dots = []
    for y in range(dh):
        y0 = y * h // dh
        block = rows[y0:max(y0 + 1, (y + 1) * h // dh)]
        line = 0
        for x, (x0, x1) in enumerate(spans):
            mask = (1 << (x1 - x0)) - 1
            if 2 * sum(((src >> x0) & mask).bit_count() for src in block) >= (x1 - x0) * len(block):
                line |= 1 << x
        dots.append(line)
    for lat, lon in islands():
        x, y = dot_of(scale, lat, lon)
        dots[y] |= 1 << x
    out = []
    for ly in range(ROWS * scale.ch):
        quad = dots[ly * DOTS_Y:(ly + 1) * DOTS_Y]
        out.append(tuple(sum(((d >> (2 * cx)) & 3) << (2 * dy) for dy, d in enumerate(quad))
                         for cx in range(COLS * scale.cw)))
    return tuple(out)


def dot_of(scale: Scale, lat: float, lon: float) -> tuple[int, int]:
    x = int((lon + 180.0) % 360.0 / 360.0 * scale.dot_w)
    y = int((LAT_TOP - lat) / (LAT_TOP - LAT_BOTTOM) * scale.dot_h)
    return min(max(x, 0), scale.dot_w - 1), min(max(y, 0), scale.dot_h - 1)


def line_dots(scale: Scale, a: tuple[float, float], b: tuple[float, float]) -> set[tuple[int, int]]:
    """Dots on the straight map line from a to b, the short way round (wrapping at ±180°)."""
    (x0, y0), (x1, y1) = dot_of(scale, *a), dot_of(scale, *b)
    w = scale.dot_w
    if x1 - x0 > w / 2:
        x1 -= w
    elif x0 - x1 > w / 2:
        x1 += w
    n = max(abs(x1 - x0), abs(y1 - y0), 1)
    return {(round(x0 + (x1 - x0) * i / n) % w, round(y0 + (y1 - y0) * i / n)) for i in range(n + 1)}


def render(scale: Scale, row: int | None = None, col: int | None = None,
           guess: Cell | None = None, target: tuple[float, float] | None = None) -> Text:
    """The map. row / col: the cursor. guess + target: the reveal."""
    base = char_bits(scale)
    cw, ch = scale.cw, scale.ch
    line: dict[tuple[int, int], int] = {}  # (line, char) -> dot bits of the guess line
    target_char = target_cell = None
    if target is not None:
        target_cell = Cell.of(*target)
        tx, ty = dot_of(scale, *target)
        target_char = (ty // DOTS_Y, tx // DOTS_X)
        if guess is not None:
            for x, y in line_dots(scale, guess.centre, target):
                key = (y // DOTS_Y, x // DOTS_X)
                line[key] = line.get(key, 0) | 1 << (2 * (y % DOTS_Y) + x % DOTS_X)

    out = Text(no_wrap=True, overflow="crop")

    def labels() -> None:
        out.append("   ")
        for c in range(COLS):
            lit = c == col
            num = f"{c + 1:>{cw}}" if cw == 2 else f"{c + 1:^{cw}}"
            out.append(num, _style(DARK if lit else LABEL_FG, LABEL_LIT if lit else SEA[c % 2][0], lit))
        out.append("\n")

    labels()
    for ly in range(ROWS * ch):
        r = ly // ch
        lit_row = r == row
        tag = _style(DARK if lit_row else LABEL_FG, LABEL_LIT if lit_row else ROW_BAND[r % 2], lit_row)
        letter = chr(ord("A") + r) if ly % ch == ch // 2 else " "
        out.append(f" {letter}", tag)
        out.append(" ")
        run: list[str] = []
        run_style = None
        bits_row = base[ly]
        for x in range(COLS * cw):
            c = x // cw
            bg = SEA[c % 2][r % 2]
            fg = LAND
            if r == row and c == col:
                bg, fg = AIM, LAND_LIT
            elif r == row or c == col:
                bg = CROSS
            if target_cell is not None:
                if guess is not None and (r, c) == (guess.row, guess.col):
                    bg, fg = (HIT if guess == target_cell else GUESS), DARK
                elif (r, c) == (target_cell.row, target_cell.col):
                    bg = TARGET_CELL
            bits = bits_row[x]
            bold = False
            if (ly, x) in line:
                bits, fg = bits | line[(ly, x)], LINE
            ch_ = glyphs[bits]
            if (ly, x) == target_char:
                ch_, fg, bold = "●", TARGET, True
            style = _style(fg, bg, bold)
            if style is not run_style and run:
                out.append("".join(run), run_style)
                run = []
            run.append(ch_)
            run_style = style
        out.append("".join(run), run_style)
        out.append(" ")
        out.append(f"{letter} ", tag)
        out.append("\n")
    labels()
    out.rstrip()
    return out


class MapView(Static):
    """Static that redraws the map from its state and scale."""

    scale = Scale()
    state: tuple = (None, None, None, None)

    def show(self, row: int | None = None, col: int | None = None,
             guess: Cell | None = None, target: tuple[float, float] | None = None) -> None:
        self.state = (row, col, guess, target)
        self.update(render(self.scale, *self.state))

    def set_scale(self, scale: Scale) -> None:
        if scale != self.scale:
            self.scale = scale
            self.update(render(self.scale, *self.state))
