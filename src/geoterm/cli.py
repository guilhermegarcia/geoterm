"""The `geoterm` command."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import NAME, lean


def main() -> None:
    parser = argparse.ArgumentParser(prog=Path(sys.argv[0]).name or "geo-guesser", description=f"{NAME}: find places on a gridded world map.")
    parser.add_argument("--all", action="store_true", help="open every level, passed or not")
    parser.add_argument("--braille", action="store_true",
                        help="draw the map with braille dots, for terminals or fonts without octant blocks")
    parser.add_argument("--version", action="store_true", help="show the version and exit")
    args = parser.parse_args()
    if args.version:
        from . import __version__  # not at the top: see __init__.py

        print(f"{NAME} {__version__}")
        return
    lean.relaunch()

    from . import mapview
    from .app import GeoTermApp

    if args.braille:
        mapview.glyphs = mapview.BRAILLE
    from .store import Progress

    GeoTermApp(Progress(unlock_all=args.all)).run()
