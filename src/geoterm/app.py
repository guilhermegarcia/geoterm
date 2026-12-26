"""Textual TUI: level menu, game rounds on the gridded map, level summary."""

from __future__ import annotations

import time
from dataclasses import dataclass

from rich.text import Text
from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen, Screen
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from . import AUTHOR, NAME, WEBSITE, __version__
from .footer import KeyFooter
from .grid import COLS, FREE_SECONDS, ROUND_SECONDS, ROWS, Cell, distance_km, parse, partial, score, speed_factor
from .mapview import MapView, fit
from .palette import BLUE, FG_GUTTER, GREEN, ORANGE, RED, YELLOW
from .store import ROUNDS, Level, Place, Progress, levels

THEME = "tokyo-night"
CHORD_TIMEOUT = 0.8  # seconds allowed between the two g of gg
MAX_TYPED = 3  # 'a23' / '23a'
# Terminals using the kitty keyboard protocol (Ghostty, kitty, WezTerm) report a
# modifier pressed on its own, e.g. the Shift before G, $ or :.
MODIFIER_KEYS = {f"{side}_{mod}" for side in ("left", "right")
                 for mod in ("shift", "control", "alt", "super", "hyper", "meta")}
MODIFIER_KEYS |= {"caps_lock", "num_lock", "iso_level3_shift", "iso_level5_shift"}
START = Cell(ROWS // 2, COLS // 2)  # the cursor starts each round mid-map

HELP = f"""\
[b $accent]{NAME}[/] [dim]{__version__}[/dim]
the geography guessing game, in the terminal
[dim]by {AUTHOR} • [link="https://{WEBSITE}"]{WEBSITE}[/link][/dim]

A country or a city appears. Move the cursor to the cell where it is
(rows [b]A–Z[/b], columns [b]1–{COLS}[/b]) and press [b]Enter[/b]. For a country, aim for its [i]capital[/i].

Your guess counts from the centre of its cell. A perfect guess scores 1000;
the score falls with distance, down to 0 at 5000 km. You have
{ROUND_SECONDS:.0f} seconds per round: no speed penalty for the first {FREE_SECONDS:.0f},
then up to −20 % at the buzzer. Clear a level's pass mark (average over
{ROUNDS} rounds) to unlock the next one.

[b]In the menu[/b]
[b]j  k  [/b] move          [b]gg  G[/b] first / last level
[b]Enter [/b] play          [b]?    [/b] this page
[b]q     [/b] quit (Ctrl-q: without asking)

[b]In a round[/b] (an uppercase letter is a row; lowercase keys are vim
motions, and a count repeats them: [b]5l[/b])
[b]H25  25H[/b] go to cell H25
[b]h j k l[/b] left down up right   [b]w  b    [/b] 5 columns right / left
[b]^d  ^u [/b] 5 rows down / up      [b]0  $    [/b] first / last column
[b]gg     [/b] top row               [b]12|    [/b] column 12
[b]:c24   [/b] go to cell C24 too        [b]Enter   [/b] guess / next round
[b]q  Esc [/b] leave the level (asks first)

[dim]Same levels and places as the Geo Guesser on {WEBSITE}.
Built with Claude Code[/dim]
"""


@dataclass
class Result:
    place: Place
    guess: Cell | None  # None: time ran out
    km: float | None
    seconds: float
    points: int


def avg(results: list[Result]) -> float:
    return sum(r.points for r in results) / len(results) if results else 0.0


def km_text(km: float) -> str:
    return f"{km:,.0f} km".replace(",", " ")


# ------------------------------------------------------------------ dialogs
class Confirm(ModalScreen[bool]):
    """y / Enter answers yes; n / Esc answers no."""

    BINDINGS = [
        Binding("y,enter", "answer(True)", "Yes"),
        Binding("n,escape", "answer(False)", "No"),
    ]

    also = ""  # extra yes keys, shown in the question

    def __init__(self, question: str):
        super().__init__()
        self.question = question

    def compose(self) -> ComposeResult:
        yield Static(f"{self.question}\n\n[b]y[/b]{self.also} / [b]Enter[/b] yes · [b]n[/b] / [b]Esc[/b] no",
                     classes="dialog")

    def action_answer(self, yes: bool) -> None:
        self.dismiss(yes)


class QuitConfirm(Confirm):
    """Asked by q; q again quits, as in Conjugo."""

    BINDINGS = [Binding("q", "answer(True)", "Yes", show=False)]
    also = " / [b]q[/b]"

    def __init__(self):
        super().__init__(f"Quit {NAME}?")


class HelpScreen(ModalScreen[None]):
    BINDINGS = [Binding("escape,question_mark,q,enter", "close", "Close")]

    def compose(self) -> ComposeResult:
        yield Static(HELP, classes="dialog", id="help")

    def action_close(self) -> None:
        self.dismiss(None)


# ------------------------------------------------------------------ menu
class MenuScreen(Screen):
    BINDINGS = [
        Binding("j", "move(1)", "Move", key_display="j/k"),
        Binding("k", "move(-1)", "Up", show=False),
        Binding("g", "top", "Top", show=False),
        Binding("G", "bottom", "Bottom", show=False),
        Binding("enter", "play", "Play", key_display="⏎"),
        Binding("question_mark", "help", "Help", key_display="?"),
        Binding("q", "ask_quit", "Quit"),
    ]

    def __init__(self, progress: Progress):
        super().__init__()
        self.progress = progress
        self._chord = 0.0

    def compose(self) -> ComposeResult:
        with Vertical(id="menu"):
            yield Static(f"[b $accent]{NAME}[/]  [dim]find the place on the grid · Enter to play · ? for the rules[/dim]",
                         id="brand")
            yield OptionList(id="levels")
        yield KeyFooter(compact=True, show_command_palette=False)

    def on_mount(self) -> None:
        self.refresh_levels()

    def on_screen_resume(self) -> None:
        self.refresh_levels()

    def refresh_levels(self) -> None:
        box = self.query_one("#levels", OptionList)
        keep = box.highlighted
        box.clear_options()
        first_open_unbeaten = None
        for lv in levels():
            open_ = self.progress.unlocked(lv.number)
            best = self.progress.best.get(lv.number)
            t = Text()
            t.append(f"{lv.number:>2}  ", style="bold" if open_ else "dim")
            t.append(f"{lv.title:<38}", style="bold" if open_ else "dim")
            if best is None:
                t.append(f"pass {lv.pass_avg}", style="dim")
            else:
                passed = best >= lv.pass_avg
                t.append(f"best {best:4.0f}", style=GREEN if passed else YELLOW)
                t.append(f" / {lv.pass_avg}", style="dim")
            if not open_:
                t.append("  locked", style="dim italic")
            t.append(f"\n    {lv.description}", style="dim")
            box.add_option(Option(t, id=str(lv.number), disabled=not open_))
            if open_ and first_open_unbeaten is None and (best or 0) < lv.pass_avg:
                first_open_unbeaten = lv.number - 1
        box.highlighted = keep if keep is not None else (first_open_unbeaten or 0)
        box.focus()

    def action_move(self, delta: int) -> None:
        box = self.query_one("#levels", OptionList)
        (box.action_cursor_down if delta > 0 else box.action_cursor_up)()

    def action_top(self) -> None:
        now = time.monotonic()
        if now - self._chord < CHORD_TIMEOUT:
            self.query_one("#levels", OptionList).action_first()
            self._chord = 0.0
        else:
            self._chord = now

    def action_bottom(self) -> None:
        self.query_one("#levels", OptionList).action_last()

    def action_play(self) -> None:
        box = self.query_one("#levels", OptionList)
        if box.highlighted is not None:
            self.start(box.get_option_at_index(box.highlighted).id)

    @on(OptionList.OptionSelected, "#levels")
    def _selected(self, event: OptionList.OptionSelected) -> None:
        self.start(event.option.id)

    def start(self, level_id: str | None) -> None:
        lv = next(lv for lv in levels() if str(lv.number) == level_id)
        if self.progress.unlocked(lv.number):
            self.app.push_screen(GameScreen(lv, self.progress))

    def action_help(self) -> None:
        self.app.push_screen(HelpScreen())

    def action_ask_quit(self) -> None:
        self.app.push_screen(QuitConfirm(), lambda yes: self.app.exit() if yes else None)


# ------------------------------------------------------------------ game
class GameScreen(Screen):
    # Every key of a round goes through on_key (counts, gg, the : line); these
    # entries only label the footer.
    BINDINGS = [
        Binding("h", "noop('move')", "Move", key_display="hjkl"),
        Binding("H", "noop('goto')", "Go to", key_display="H25"),
        Binding("enter", "noop('guess')", "Guess / next", key_display="⏎"),
        Binding("q", "noop('leave')", "Leave level"),
    ]

    def __init__(self, level: Level, progress: Progress):
        super().__init__()
        self.level = level
        self.progress = progress
        self.targets = level.draw()
        self.index = 0
        self.results: list[Result] = []
        self.cursor = START
        self.count = ""  # vim count prefix, e.g. the 5 of 5l
        self.pending_g = False  # first g of gg
        self.col_digits: str | None = None  # digits typed after a row letter (the 25 of H25)
        self.cmdline: str | None = None  # text after ':' while the command line is open
        self.revealed = False
        self.started = 0.0
        self.paused_at: float | None = None

    def compose(self) -> ComposeResult:
        with Vertical(id="game"):
            yield Static(id="status")
            yield Static(id="banner")
            yield Static(id="clock")
            yield MapView(id="map")
            yield Static(id="entry")
        yield KeyFooter(compact=True, show_command_palette=False)

    def on_mount(self) -> None:
        self.set_interval(0.1, self.tick)
        self.query_one(MapView).set_scale(fit(self.size.width, self.size.height))
        self.new_round()

    def on_resize(self, event) -> None:
        """Bigger window or smaller font: bigger cells, finer map."""
        self.query_one(MapView).set_scale(fit(event.size.width, event.size.height))

    @property
    def target(self) -> Place:
        return self.targets[self.index]

    def elapsed(self) -> float:
        now = self.paused_at or time.monotonic()
        return now - self.started

    # ---------------------------------------------------------- drawing
    def new_round(self) -> None:
        self.cursor = START
        self.count, self.pending_g, self.cmdline, self.col_digits = "", False, None, None
        self.revealed = False
        self.started = time.monotonic()
        self.draw_status()
        self.draw_banner()
        self.draw_entry()  # also draws the map with the cursor
        self.tick()

    def draw_status(self) -> None:
        lv = self.level
        t = Text()
        t.append(f" {NAME} ", style="bold reverse")
        t.append(f"  Level {lv.number} · {lv.title}", style="bold")
        t.append(f"   round {min(self.index + 1, len(self.targets))}/{len(self.targets)}")
        if self.results:
            a = avg(self.results)
            t.append(f"   average {a:.0f}", style=GREEN if a >= lv.pass_avg else YELLOW)
        t.append(f"   pass {lv.pass_avg}", style="dim")
        self.query_one("#status", Static).update(t)

    def draw_banner(self) -> None:
        p = self.target
        t = Text()
        if self.level.kind == "country":
            t.append("FIND THIS COUNTRY", style="dim bold")
            t.append("  · aim for its capital\n", style="dim")
            t.append(p.name, style=f"bold {YELLOW}")
            if p.flag:
                t.append(f"  {p.flag}")
            if self.revealed:
                t.append(f"   capital: {p.subtitle}", style="italic")
        else:
            t.append("FIND THIS CITY\n", style="dim bold")
            t.append(p.name, style=f"bold {YELLOW}")
            t.append(f"   {p.subtitle}", style="italic")
        self.query_one("#banner", Static).update(t)

    def draw_entry(self) -> None:
        t = Text(" › ", style=f"bold {ORANGE}")
        if not self.revealed:
            if self.cmdline is not None:
                t = Text(":", style=f"bold {ORANGE}")
                t.append(self.cmdline.upper(), style="bold")
                t.append("▏")
                cell = parse(self.cmdline)
                t.append(f"   Enter: go to {cell.label}" if cell else "   row A–Z and column 1–50, e.g. c24 · Esc cancels",
                         style="dim")
                row, col = partial(self.cmdline)
                self.query_one(MapView).show(row, col)
            else:
                t.append(self.cursor.label, style="bold")
                if self.count:
                    t.append(f"  {self.count}", style=f"bold {YELLOW}")
                if self.pending_g:
                    t.append("  g", style=f"bold {YELLOW}")
                t.append("   H25 go to · hjkl move · w b 5 columns · ^d ^u 5 rows · Enter guess",
                         style="dim")
                self.query_one(MapView).show(self.cursor.row, self.cursor.col)
        else:
            r = self.results[-1]
            answer = Cell.of(*r.place.coord).label
            if r.guess is None:
                t.append("time's up", style=f"bold {RED}")
                t.append(f"   answer {answer}", style="bold")
                t.append("   0 pts", style=RED)
            else:
                hit = r.guess.label == answer
                t.append(r.guess.label, style=f"bold {BLUE}")
                t.append(f" → answer {answer}" if not hit else "  right cell!",
                         style="bold" if not hit else f"bold {GREEN}")
                t.append(f"   {km_text(r.km)}")
                t.append(f"   {r.points} pts", style=f"bold {GREEN}" if r.points >= self.level.pass_avg else f"bold {YELLOW}")
                f = speed_factor(r.seconds)
                if f < 1:
                    t.append(f" (speed ×{f:.2f})", style="dim")
            last = self.index + 1 >= len(self.targets)
            t.append(f"   ·  Enter: {'results' if last else 'next round'}", style="dim")
        self.query_one("#entry", Static).update(t)

    def tick(self) -> None:
        if self.revealed or self.paused_at is not None:
            return
        spent = self.elapsed()
        left = max(0.0, ROUND_SECONDS - spent)
        if left <= 0:
            self.finish(None)
            return
        width = 50
        full = round(width * left / ROUND_SECONDS)
        colour = GREEN if spent <= FREE_SECONDS else (YELLOW if left > 4 else RED)
        t = Text(" ")
        t.append("━" * full, style=colour)
        t.append("━" * (width - full), style=FG_GUTTER)
        t.append(f"  {left:4.1f}s", style="bold " + colour)
        t.append(f"  ×{speed_factor(spent):.2f}", style="dim")
        self.query_one("#clock", Static).update(t)

    # ---------------------------------------------------------- input
    def action_noop(self, _label: str) -> None:
        """Footer labels only; on_key does the work."""

    def on_key(self, event) -> None:
        event.stop()
        event.prevent_default()
        key, ch = event.key, event.character
        if key in MODIFIER_KEYS:
            return  # Shift alone (kitty keyboard protocol) must not cancel a count or g
        if key == "ctrl+q":
            self.app.exit()
        elif self.revealed:
            if key in ("enter", "space"):
                self.next_round()
            elif key in ("escape", "q"):
                self.leave()
        elif self.cmdline is not None:
            self.command_key(key, ch)
        else:
            self.motion_key(key, ch)
        if not self.revealed:
            self.draw_entry()

    def command_key(self, key: str, ch: str | None) -> None:
        """The : line: type a grid reference, Enter jumps there, Esc closes."""
        if key == "escape":
            self.cmdline = None
        elif key == "backspace":
            if self.cmdline:
                self.cmdline = self.cmdline[:-1]
            else:
                self.cmdline = None  # as in vim, backspace past ':' closes the line
        elif key == "enter":
            cell = parse(self.cmdline)
            if cell is None:
                self.notify("row A–Z and column 1–50, e.g. c24", severity="warning", timeout=2)
                return
            self.cursor, self.cmdline = cell, None
        elif ch and ch.isascii() and ch.isalnum() and len(self.cmdline) < MAX_TYPED:
            self.cmdline += ch.lower()

    def motion_key(self, key: str, ch: str | None) -> None:
        """Vim motions on the grid. A count repeats a move; with | it is the target.

        Uppercase letters are rows: H25 and 25H both go to cell H25.
        """
        if ch and ch.isdigit() and self.col_digits is not None and (self.col_digits or ch != "0"):
            digits = self.col_digits + ch
            if not 1 <= int(digits) <= COLS:
                digits = ch  # H25 then 3: start a new column number
            self.col_digits = digits
            if 1 <= int(digits) <= COLS:
                self.goto(col=int(digits) - 1)
            return
        self.col_digits = None
        if ch and len(ch) == 1 and "A" <= ch <= "Z":
            n = int(self.count) if self.count else None
            self.count, self.pending_g = "", False
            self.goto(row=ord(ch) - ord("A"), col=n - 1 if n and n <= COLS else None)
            if n is None:
                self.col_digits = ""  # the column number may follow
            return
        if ch and ch.isdigit() and (self.count or ch != "0"):
            self.count += ch
            return
        n = int(self.count) if self.count else None
        self.count = ""
        if self.pending_g:
            self.pending_g = False
            if ch == "g":  # gg: top row
                self.goto(row=0)
            return
        r, c = self.cursor.row, self.cursor.col
        step = n or 1
        if key in ("h", "left"):
            self.goto(col=c - step)
        elif key in ("l", "right"):
            self.goto(col=c + step)
        elif key in ("k", "up"):
            self.goto(row=r - step)
        elif key in ("j", "down"):
            self.goto(row=r + step)
        elif ch == "w":
            self.goto(col=c + 5 * step)
        elif ch == "b":
            self.goto(col=c - 5 * step)
        elif key == "ctrl+d":
            self.goto(row=r + 5 * step)
        elif key == "ctrl+u":
            self.goto(row=r - 5 * step)
        elif ch in ("0", "^"):
            self.goto(col=0)
        elif ch == "$":
            self.goto(col=COLS - 1)
        elif ch == "|":
            self.goto(col=(n or 1) - 1)
        elif ch == "g":
            self.pending_g = True
        elif ch == ":":
            self.cmdline = ""
        elif key in ("enter", "space"):
            self.finish(self.cursor)
        elif key == "escape" or ch == "q":
            self.leave()

    def goto(self, row: int | None = None, col: int | None = None) -> None:
        """Rows stop at the poles; columns wrap round the globe."""
        r = self.cursor.row if row is None else min(max(row, 0), ROWS - 1)
        c = self.cursor.col if col is None else col % COLS
        self.cursor = Cell(r, c)

    def finish(self, cell: Cell | None) -> None:
        spent = min(self.elapsed(), ROUND_SECONDS)
        if cell is None:
            result = Result(self.target, None, None, spent, 0)
        else:
            km = distance_km(cell.centre, self.target.coord)
            result = Result(self.target, cell, km, spent, score(km, spent))
        self.results.append(result)
        self.revealed = True
        self.query_one(MapView).show(guess=cell, target=self.target.coord)
        self.draw_status()
        self.draw_banner()
        self.draw_entry()

    def next_round(self) -> None:
        self.index += 1
        if self.index >= len(self.targets):
            prev_best = self.progress.best.get(self.level.number)
            self.progress.record(self.level.number, avg(self.results), [
                {"place": r.place.name, "subtitle": r.place.subtitle,
                 "guess": r.guess.label if r.guess else None,
                 "answer": Cell.of(*r.place.coord).label,
                 "km": round(r.km) if r.km is not None else None,
                 "seconds": round(r.seconds, 1), "points": r.points}
                for r in self.results], passed=avg(self.results) >= self.level.pass_avg)
            self.app.switch_screen(SummaryScreen(self.level, self.progress, self.results, prev_best))
            return
        self.new_round()

    def leave(self) -> None:
        self.paused_at = time.monotonic()

        def answered(yes: bool) -> None:
            if yes:
                self.app.pop_screen()
                return
            self.started += time.monotonic() - self.paused_at  # the dialog doesn't eat the clock
            self.paused_at = None

        self.app.push_screen(Confirm("Leave this level? This attempt won't count."), answered)


# ------------------------------------------------------------------ summary
class SummaryScreen(Screen):
    BINDINGS = [
        Binding("enter", "go", "Next / retry", key_display="⏎"),
        Binding("r", "retry", "Retry"),
        Binding("escape,m", "menu", "Menu", key_display="Esc"),
        Binding("q", "ask_quit", "Quit"),
    ]

    def __init__(self, level: Level, progress: Progress, results: list[Result],
                 prev_best: float | None = None):
        super().__init__()
        self.level, self.progress, self.results = level, progress, results
        self.prev_best = prev_best
        self.average = avg(results)
        self.passed = self.average >= level.pass_avg
        self.next = next((lv for lv in levels() if lv.number == level.number + 1), None)

    def banner(self) -> Text:
        lv = self.level
        t = Text(justify="center")
        if self.passed:
            t.append(f"★  LEVEL {lv.number} CLEARED  ★\n\n", style=f"bold {GREEN}")
        else:
            t.append(f"LEVEL {lv.number} NOT CLEARED YET\n\n", style=f"bold {YELLOW}")
        t.append(f"average {self.average:.0f}", style="bold")
        t.append(f"  ·  pass mark {lv.pass_avg}", style="dim")
        if self.prev_best is None or self.average > self.prev_best:
            t.append("  ·  new best!" if self.prev_best is not None else "  ·  first try", style=f"bold {ORANGE}")
        else:
            t.append(f"  ·  best {self.prev_best:.0f}", style="dim")
        t.append("\n\n")
        if self.passed and self.next:
            t.append("Press Enter for level ", style="bold")
            t.append(f"{self.next.number} · {self.next.title}", style=f"bold {BLUE}")
        elif self.passed:
            t.append("That was the last level: the whole world is yours.\nPress Enter for the menu.",
                     style="bold")
        else:
            t.append(f"{lv.pass_avg - self.average:.0f} points short. ", style=YELLOW)
            t.append("Press Enter to try again.", style="bold")
        return t

    def compose(self) -> ComposeResult:
        lv = self.level
        t = Text()
        t.append(f"Level {lv.number} · {lv.title}\n\n", style="bold")
        t.append(f"{'':2}{'place':<34}{'guess':>6}{'answer':>8}{'distance':>11}{'points':>8}\n", style="dim")
        for i, r in enumerate(self.results, 1):
            answer = Cell.of(*r.place.coord).label
            name = r.place.name if lv.kind == "country" else f"{r.place.name}, {r.place.subtitle}"
            t.append(f"{i:>2} {name[:33]:<33}")
            t.append(f"{r.guess.label if r.guess else '—':>6}", style=BLUE)
            t.append(f"{answer:>8}")
            t.append(f"{km_text(r.km) if r.km is not None else 'time up':>11}", style="dim")
            t.append(f"{r.points:>8}\n", style="bold")
        with Vertical(id="summary"):
            yield Static(self.banner(), id="verdict", classes="passed" if self.passed else "failed")
            yield Static(t, id="rounds")
        yield KeyFooter(compact=True, show_command_palette=False)

    def action_go(self) -> None:
        if self.passed and self.next:
            self.app.switch_screen(GameScreen(self.next, self.progress))
        elif self.passed:
            self.action_menu()
        else:
            self.action_retry()

    def action_retry(self) -> None:
        self.app.switch_screen(GameScreen(self.level, self.progress))

    def action_menu(self) -> None:
        self.app.pop_screen()

    def action_ask_quit(self) -> None:
        self.app.push_screen(QuitConfirm(), lambda yes: self.app.exit() if yes else None)


# ------------------------------------------------------------------ app
class GeoTermApp(App):
    TITLE = NAME
    CSS_PATH = "app.tcss"
    BINDINGS = [Binding("ctrl+q", "quit", "Quit", show=False, priority=True)]

    def __init__(self, progress: Progress):
        super().__init__()
        self.progress = progress

    def on_mount(self) -> None:
        self.theme = THEME
        if self._driver is not None and not self.is_headless:
            self._driver.write(f"\x1b]2;{NAME}\x07")  # name the terminal window (OSC 2)
        self.push_screen(MenuScreen(self.progress))
        if self.size.width < 106 or self.size.height < 36:
            self.notify(f"The map needs a terminal of at least 106×36 (this one is "
                        f"{self.size.width}×{self.size.height}).", severity="warning", timeout=6)


__all__ = ["GeoTermApp", "ROWS"]
