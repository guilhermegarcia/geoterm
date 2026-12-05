"""Levels, places and saved progress."""

from __future__ import annotations

import json
import os
import random
import zlib
from dataclasses import dataclass
from datetime import datetime
from functools import cache
from importlib.resources import files
from pathlib import Path

ROUNDS = 10


@dataclass(frozen=True)
class Place:
    name: str
    subtitle: str  # the capital (country levels) or the country (city levels)
    lat: float
    lon: float
    flag: str = ""

    @property
    def coord(self) -> tuple[float, float]:
        return (self.lat, self.lon)


@dataclass(frozen=True)
class Level:
    number: int
    title: str
    description: str
    pass_avg: int
    kind: str  # "country" or "city"
    places: tuple[Place, ...]

    def draw(self, n: int = ROUNDS) -> list[Place]:
        return random.sample(self.places, min(n, len(self.places)))


@cache
def levels() -> tuple[Level, ...]:
    raw = json.loads(files("geoterm.data").joinpath("places.json").read_text(encoding="utf-8"))
    return tuple(
        Level(lv["level"], lv["title"], lv["description"], lv["pass_avg"], lv["kind"],
              tuple(Place(p["name"], p["subtitle"], p["lat"], p["lon"], p.get("flag", ""))
                    for p in lv["places"]))
        for lv in raw
    )


@cache
def land() -> tuple[int, int, tuple[int, ...]]:
    """The land mask: width, height, and each row as an int (bit i = column i)."""
    raw = zlib.decompress(files("geoterm.data").joinpath("land.bin").read_bytes())
    w, h = int.from_bytes(raw[0:2], "little"), int.from_bytes(raw[2:4], "little")
    step = w // 8
    return w, h, tuple(int.from_bytes(raw[4 + y * step:4 + (y + 1) * step], "little") for y in range(h))


@cache
def islands() -> tuple[tuple[float, float], ...]:
    """Capitals of small island nations, each forced to show as a land dot."""
    raw = json.loads(files("geoterm.data").joinpath("islands.json").read_text(encoding="utf-8"))
    return tuple((lat, lon) for lat, lon in raw)


def _progress_path() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
    return Path(base) / "geoterm" / "progress.json"


class Progress:
    """Best average per level and which levels are open. Level 1 is always open."""

    def __init__(self, path: Path | None = None, unlock_all: bool = False):
        self.path = path or _progress_path()
        self.unlock_all = unlock_all
        try:
            saved = json.loads(self.path.read_text())
        except (OSError, ValueError):
            saved = {}
        self.best: dict[int, float] = {int(k): v for k, v in saved.get("best", {}).items()}
        self.history: list[dict] = saved.get("history", [])  # every finished attempt, oldest first

    def unlocked(self, level: int) -> bool:
        if self.unlock_all or level == 1:
            return True
        prev = next((lv for lv in levels() if lv.number == level - 1), None)
        return prev is not None and self.best.get(prev.number, 0) >= prev.pass_avg

    def record(self, level: int, avg: float, rounds: list[dict] | None = None, passed: bool = False) -> None:
        self.best[level] = max(self.best.get(level, 0.0), avg)
        self.history.append({"date": datetime.now().isoformat(timespec="seconds"), "level": level,
                             "average": round(avg, 1), "passed": passed, "rounds": rounds or []})
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"best": self.best, "history": self.history},
                                  ensure_ascii=False, indent=1))
        tmp.replace(self.path)  # a crash mid-write can't wipe the scores
