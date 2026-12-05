# GeoTerm

The Geo Guesser game from [gdgarcia.ca](https://gdgarcia.ca/games/geo-guesser),
in the terminal. A country or a city appears; move the cursor to its cell on a
gridded world map and press Enter. The closer the cell, the more points.

By **Guilherme D. Garcia**. Built with [Claude Code](https://claude.com/claude-code)
(see [How it was made](#how-it-was-made)).

![GeoTerm after a guess: South Korea, the guess L42, the answer I43 and the line between them, 2 075 km, 573 points](docs/screenshot.png)

```
geo-guesser          # play
geo-guesser --all    # open every level, passed or not
geo-guesser --braille  # braille dots, for fonts without octant blocks
```

## Install

```
uv tool install git+https://github.com/guilhermegarcia/geoterm
```

This installs the `geo-guesser` command (and `geoterm`, the same program).
The map needs a terminal of at least 106 × 36; it grows with the window.

## How to play

The map has rows **A–Z** (north to south) and columns **1–50** (west to east).
Each round names a place; for a country, aim for its capital. Move the cursor
to the cell and press **Enter**: the game shows your cell, the right one and
the line between them.

- **Score:** 1000 points for a guess on the spot, falling with distance to 0
  at 5000 km. A guess counts from the centre of its cell.
- **Clock:** 20 seconds per round; no speed penalty for the first 8, then up
  to −20 % at the buzzer.
- **Levels:** ten levels of ten rounds, the same as the web game: five of
  countries, from the best known to the long tail, then five of cities.
  Reach a level's pass mark (its average, from 500 to 680) to open the next.

## Keys

Lowercase keys are vim motions, and a count repeats them (`5l`). Uppercase
letters are rows.

| Keys | |
|---|---|
| `h` `j` `k` `l` | move one cell |
| `w` `b` | 5 columns right / left |
| `Ctrl-d` `Ctrl-u` | 5 rows down / up |
| `0` `$` | first / last column |
| `gg` | top row |
| `12\|` | column 12 |
| `H25` or `25H` | cell H25 (`:h25` too) |
| `Enter` | guess, then next round |
| `q` / `Esc` | leave the level (asks first) |

In the menu: `j` `k` to choose a level, `Enter` to play, `?` for the rules,
`q` to quit. `Ctrl-q` quits from anywhere.

## Scores

Progress is saved in `~/.local/share/geoterm/progress.json` (or under
`$XDG_DATA_HOME`): the best average for each level, which decides which levels
are open, and every finished attempt with its rounds (place, guess, answer,
distance, time, points).

## The map

The land is drawn with Unicode octant blocks (2 × 4 dots per character).
Ghostty, kitty and WezTerm draw these themselves; with another terminal, if
the map shows empty boxes, use `--braille`. A bigger window or a smaller font
gives bigger cells and a finer map. Columns are banded gray and black from
their top number to their bottom one, so the eye can follow a column.

## How it was made

GeoTerm was built with [Claude Code](https://claude.com/claude-code),
Anthropic's coding agent. Guilherme D. Garcia designed the game, first for
the web and then this terminal version (the grid of letters and numbers, the
vim motions, the banded columns), and reviewed it by playing it. Claude Code
wrote most of the code, the extraction script, the tests and the
documentation. Commits made with it carry a `Co-Authored-By: Claude` line.

## Credits

- Places: [GeoNames](https://www.geonames.org) (CC BY 4.0) and
  [mledoze/countries](https://github.com/mledoze/countries) (ODbL).
- Map: [Natural Earth](https://www.naturalearthdata.com) via
  [world-atlas](https://github.com/topojson/world-atlas).
- Interface: [Textual](https://textual.textualize.io).

## License

The code is MIT (`LICENSE`), © 2026 Guilherme D. Garcia. The game data has its
own licenses (`DATA_LICENSE.md`).
