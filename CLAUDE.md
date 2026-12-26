# geoterm: notes for Claude

**GeoTerm** (command `geo-guesser`, also `geoterm`; package/repo `geoterm`), by
Guilherme D. Garcia: the Geo Guesser web game from gdgarcia.ca as a Textual TUI.
Display name and author live in `geoterm/__init__.py` (`NAME`, `AUTHOR`). Sister
projects Conjugo (`~/Repos/conj`) and Lexis (`~/Repos/lexis`): same repo style, theme
(tokyo-night), compact Footer, `q` asks before quitting, `Ctrl-q` quits at once.

## Data

- `tools/extract.py` reads the web game's built bundle
  (`~/Repos/quarto_website/games/geo-guesser/assets`) and writes
  `src/geoterm/data/{places.json,land.bin,islands.json}`. The web game is the source
  of truth for levels, places and pass marks; never hand-edit the data files, rerun
  the script. Sources and licenses: `DATA_LICENSE.md`.
- `land.bin`: 1200 × 624 bit mask (zlib). `mapview.char_bits` shrinks it to the
  window: a dot is land if at least half its pixels are (an any-pixel rule filled in
  the Adriatic, Baltic and Black Sea); island nations get a forced dot.

## Decisions (don't relitigate without reason)

- Grid A–Z × 1–50, equirectangular 84° N to 60° S. Scoring as the web game
  (1000 → 0 linearly at 5000 km, speed factor), but a longer clock (20 s, 8 s free),
  since reading a grid is slower than clicking. Constants in `grid.py`.
- Rounds use vim motions by default (`hjkl`, counts, `w`/`b`, `Ctrl-d`/`Ctrl-u`,
  `0`/`$`, `gg`, `N|`); uppercase letters are rows (`H25`, `25H`), so there is no
  `G` motion. `:h25` also jumps. All round keys go through `GameScreen.on_key`;
  the screen's BINDINGS only label the footer (`noop('…')`, one action each, or the
  Footer merges them).
- Modifier-only key events (kitty keyboard protocol: `left_shift`…) are ignored;
  otherwise the Shift before `H` or `$` cancels a pending count.
- Columns are banded gray/black from label to label (not a chessboard), rows more
  faintly: the user needs to follow a column by eye.
- Map glyphs: octant blocks by default (Ghostty draws them), `--braille` fallback.
  Cells scale with the window (`mapview.fit`), at least 2 × 1 characters.

## Footer

`footer.py` (`KeyFooter`) replaces Textual's `Footer`, which leaks its old keys; same file in all the sibling apps.

## Memory mode

`lean.py` (same file in all the sibling apps; user, 2026-12-25): the TUI starts itself
again, once, with `MallocSpaceEfficient=1`, which macOS's malloc reads only as a program starts. After some use
it takes 38 MB, not 46, for about 15 ms at start. Hence no heavy import at the top of `cli.py`, and a lazy
`__version__` (`__init__.py`); both tested. Measure with the physical footprint, not RSS.

## Screenshot

`docs/screenshot.png` (the only one, by the user's choice) is a CleanShot capture the
user takes of a real round in Ghostty, one tab, no tab bar. Ask for a new one after
visible UI changes; not Textual's SVG export.

## Commands

- `uv run pytest -q`: tests.
- `uv run tools/extract.py`: rebuild the data from the web game.
- The global `geo-guesser` is an editable install (`uv tool install -e .`), so code
  changes apply on the next run.

## Versions

The one source is `version` in `pyproject.toml`. Bump with `uv version --bump minor`
or `--bump patch`, commit, tag `vX.Y.Z`, `git push --tags`. Same scheme as conj.
