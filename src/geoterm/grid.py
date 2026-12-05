"""The coordinate grid, distances and scoring.

The map is equirectangular, from LAT_TOP down to LAT_BOTTOM (Antarctica is cut).
Rows A–Z run north to south, columns 1–50 west to east. A guess is the centre of
its cell. On screen a cell is a block of characters whose size follows the window
(at least 2 wide × 1 tall); each character holds 2×4 dots.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt

ROWS, COLS = 26, 50
LAT_TOP, LAT_BOTTOM = 84.0, -60.0
ROW_DEG = (LAT_TOP - LAT_BOTTOM) / ROWS  # ≈ 5.54° of latitude
COL_DEG = 360.0 / COLS  # 7.2° of longitude
DOTS_X, DOTS_Y = 2, 4  # dots per character (octant or braille)
# The stored land mask, shrunk to the window at run time. 24 pixels per row and per
# column: enough for cells 12 characters wide and 6 lines tall.
MASK_W, MASK_H = COLS * 24, ROWS * 24  # 1200 × 624

EARTH_KM = 6371.0
# Same scoring as the web game: 1000 points at 0 km, falling linearly to 0 at 5000 km,
# times a speed factor. The terminal clock is longer, because reading a grid
# reference takes longer than clicking.
MAX_POINTS = 1000
ZERO_KM = 5000.0
ROUND_SECONDS = 20.0
FREE_SECONDS = 8.0  # no speed penalty before this
MAX_SPEED_PENALTY = 0.2  # at the buzzer, a guess keeps 80 % of its points

_REF = re.compile(r"^([a-z])(\d{1,2})$|^(\d{1,2})([a-z])$")


@dataclass(frozen=True)
class Cell:
    row: int  # 0–25
    col: int  # 0–49

    @property
    def label(self) -> str:
        return f"{chr(ord('A') + self.row)}{self.col + 1}"

    @property
    def centre(self) -> tuple[float, float]:
        return (LAT_TOP - (self.row + 0.5) * ROW_DEG, -180.0 + (self.col + 0.5) * COL_DEG)

    @classmethod
    def of(cls, lat: float, lon: float) -> Cell:
        row = int((LAT_TOP - lat) // ROW_DEG)
        col = int(((lon + 180.0) % 360.0) // COL_DEG)
        return cls(min(max(row, 0), ROWS - 1), min(max(col, 0), COLS - 1))


def parse(text: str) -> Cell | None:
    """'a23', 'A23' or '23a' → Cell; None if incomplete or off the grid."""
    m = _REF.match(text.strip().lower())
    if not m:
        return None
    letter, number = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
    col = int(number)
    if not 1 <= col <= COLS:
        return None
    return Cell(ord(letter) - ord("a"), col - 1)


def partial(text: str) -> tuple[int | None, int | None]:
    """Row and column typed so far, for highlighting: 'c' → (2, None), 'c2' → (2, 1), '2' → (None, 1)."""
    t = text.strip().lower()
    letters = [ch for ch in t if ch.isalpha()]
    digits = "".join(ch for ch in t if ch.isdigit())
    row = ord(letters[0]) - ord("a") if letters and "a" <= letters[0] <= "z" else None
    col = int(digits) - 1 if digits and 1 <= int(digits) <= COLS else None
    return row, col


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle (haversine) distance."""
    (lat1, lon1), (lat2, lon2) = a, b
    dlat = radians(lat2 - lat1)
    dlon = radians((lon2 - lon1 + 540.0) % 360.0 - 180.0)
    h = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * EARTH_KM * asin(min(1.0, sqrt(h)))


def speed_factor(seconds: float) -> float:
    if seconds <= FREE_SECONDS:
        return 1.0
    late = min(1.0, (seconds - FREE_SECONDS) / (ROUND_SECONDS - FREE_SECONDS))
    return 1.0 - late * MAX_SPEED_PENALTY


def score(km: float, seconds: float) -> int:
    base = round(MAX_POINTS * max(0.0, 1.0 - km / ZERO_KM))
    return round(base * speed_factor(seconds))
