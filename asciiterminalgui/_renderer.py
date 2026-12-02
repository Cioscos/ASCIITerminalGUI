"""ANSI/ASCII renderer for the terminal menu UI — centred and flicker-free."""
from __future__ import annotations

import os
import shutil
import sys

from ._models import MenuTheme, PageModel


class BoxChars:
    """Unicode box-drawing character constants."""
    TOP_LEFT     = "╔"
    TOP_RIGHT    = "╗"
    BOTTOM_LEFT  = "╚"
    BOTTOM_RIGHT = "╝"
    HORIZONTAL   = "═"
    VERTICAL     = "║"
    T_DOWN       = "╦"
    T_UP         = "╩"
    T_RIGHT      = "╠"
    T_LEFT       = "╣"
    CROSS        = "╬"


class Styles:
    """ANSI text-style escape codes."""
    RESET = "\033[0m"
    BOLD  = "\033[1m"
    DIM   = "\033[2m"


class MenuRenderer:
    """Renders a :class:`.models.PageModel` to the terminal.

    The menu is always centred both horizontally and vertically within
    the current terminal window.  A single buffered write per frame is
    used to minimise flicker, and the *scrollback* buffer is cleared on
    every frame so previous menu states are never visible when scrolling
    upward.

    Args:
        theme: A :class:`.models.MenuTheme` instance controlling colours.

    Example::

        renderer = MenuRenderer(theme=MenuTheme())
        renderer.render(page)
    """

    # ANSI sequences
    _CLEAR_SCROLLBACK = "\033[3J"  # erase scrollback (iTerm2, Windows Terminal)
    _CLEAR_SCREEN     = "\033[2J"  # erase visible display
    _CURSOR_HOME      = "\033[H"   # move cursor to (1, 1)
    _HIDE_CURSOR      = "\033[?25l"
    _SHOW_CURSOR      = "\033[?25h"
    _MOVE_CURSOR      = "\033[{row};{col}H"  # template — formatted at runtime

    def __init__(self, theme: MenuTheme) -> None:
        self.theme = theme

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def render(self, page: PageModel) -> None:
        """Render *page* centred in the current terminal window.

        The scrollback buffer is erased on every call so no previous menu
        state is visible when the user scrolls upward.

        Args:
            page: The :class:`.models.PageModel` to render.

        Returns:
            None
        """
        term_w, term_h = self._terminal_size()
        content_w = min(term_w - 4, 70)
        content_h = min(term_h - 6, len(page.entries) + 8)

        frame_lines = self._build_frame(page, content_w, content_h)

        # Centre the frame: compute top-left origin.
        frame_h = len(frame_lines)
        frame_w = content_w + 4  # 2 border chars + 2 padding spaces each side

        start_row = max(1, (term_h - frame_h) // 2 + 1)
        start_col = max(1, (term_w - frame_w) // 2 + 1)

        # The cursor is hidden before anything else is drawn (no flicker),
        # and the clear travels in the same write as the frame.
        prefix = self._HIDE_CURSOR
        if sys.stdout.isatty():
            prefix += self._CLEAR_SCROLLBACK + self._CLEAR_SCREEN + self._CURSOR_HOME
        else:
            # Non-TTY outputs (e.g. IDE consoles): fall back to the OS call.
            os.system("cls" if sys.platform == "win32" else "clear")

        sys.stdout.write(prefix + "".join(
            self._MOVE_CURSOR.format(row=start_row + idx, col=start_col) + line
            for idx, line in enumerate(frame_lines)
        ))
        sys.stdout.flush()

    def restore_cursor(self) -> None:
        """Make the terminal cursor visible again.

        Returns:
            None
        """
        sys.stdout.write(self._SHOW_CURSOR)
        sys.stdout.flush()

    # ------------------------------------------------------------------
    # Frame construction
    # ------------------------------------------------------------------

    def _build_frame(
        self,
        page: PageModel,
        width: int,
        height: int,
    ) -> list[str]:
        """Compose the full menu frame as a list of ANSI-escaped strings.

        Each element represents one rendered terminal line (no newline
        characters are included — the caller positions the cursor).

        Args:
            page:   The page to render.
            width:  Inner content width in characters.
            height: Total frame height in lines.

        Returns:
            A list of strings, one per terminal line.
        """
        t = self.theme
        h_line = BoxChars.HORIZONTAL * (width + 2)
        side = f"{t.theme_color}{BoxChars.VERTICAL}{Styles.RESET}"

        def rule(left: str, right: str) -> str:
            return f"{t.theme_color}{left}{h_line}{right}{Styles.RESET}"

        lines: list[str] = [
            rule(BoxChars.TOP_LEFT, BoxChars.TOP_RIGHT),
            f"{side} {Styles.BOLD}{page.title.center(width)}{Styles.RESET} {side}",
            rule(BoxChars.T_RIGHT, BoxChars.T_LEFT),
        ]

        # Entry rows
        for idx, entry in enumerate(page.entries):
            label = entry.label[:width].ljust(width)
            if idx == page.selected_index:
                body = f"{t.selected_bg}{t.selected_fg} {label} {Styles.RESET}"
            else:
                dim_prefix = "" if entry.enabled else Styles.DIM
                body = f" {dim_prefix}{label}{Styles.RESET} "
            lines.append(f"{side}{body}{side}")

        # Padding rows to reach desired height
        padding_rows = max(0, height - len(page.entries) - 5)
        lines.extend([f"{side} {' ' * width} {side}"] * padding_rows)

        lines.append(rule(BoxChars.BOTTOM_LEFT, BoxChars.BOTTOM_RIGHT))

        # Navigation hint (centred beneath the box)
        hint = "↑↓ Navigate  Enter Select  Esc Back"
        lines.append(f"{Styles.DIM}{hint.center(width + 4)}{Styles.RESET}")

        return lines

    # ------------------------------------------------------------------
    # Terminal helpers
    # ------------------------------------------------------------------

    def _terminal_size(self) -> tuple[int, int]:
        """Return (width, height) of the terminal, applying theme minimums.

        Returns:
            A tuple ``(width, height)`` both at least as large as the
            theme's ``min_width`` / ``min_height``.
        """
        size = shutil.get_terminal_size((80, 24))
        return (
            max(size.columns, self.theme.min_width),
            max(size.lines, self.theme.min_height),
        )
