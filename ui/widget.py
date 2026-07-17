"""The RSVP word display: one word at a time, pinned at its focus letter."""

import tkinter as tk
from tkinter import font as tkfont

from ui.theme import THEME


class RSVPDisplay(tk.Canvas):
    """Canvas that renders a single word with its ORP letter locked in place.

    The whole point of RSVP is that the eye never moves: the focus letter must
    land on the same pixel column for every word, regardless of word length.
    Positions are therefore derived from real font metrics rather than from the
    bounding box of whatever was drawn last.
    """

    def __init__(self, parent, font_family="Georgia", font_size=56,
                 bg=None, fg=None):
        super().__init__(parent, bg=bg or THEME["surface"], highlightthickness=0,
                         bd=0)
        self.fg_color = fg or THEME["text"]
        self._word = ""
        self._orp_index = 0

        self.font_std = tkfont.Font(family=font_family, size=font_size)
        self.font_bold = tkfont.Font(family=font_family, size=font_size,
                                     weight="bold")

        self.bind("<Configure>", self._on_resize)

    # ------------------------------------------------------------------
    # Geometry
    # ------------------------------------------------------------------

    @property
    def _focus_x(self):
        """Horizontal focal column.

        Sits slightly left of centre: words carry more mass to the right of
        the ORP, so a true centre makes the line drift rightward.
        """
        return self.winfo_width() * 0.45

    def set_font(self, family=None, size=None):
        if family:
            self.font_std.configure(family=family)
            self.font_bold.configure(family=family)
        if size:
            self.font_std.configure(size=size)
            self.font_bold.configure(size=size)
        self._redraw()

    def _on_resize(self, event=None):
        self._redraw()

    def _redraw(self):
        self._draw_guides()
        if self._word:
            self.render_word(self._word, self._orp_index)

    # ------------------------------------------------------------------
    # Painting
    # ------------------------------------------------------------------

    def _draw_guides(self):
        """Tick marks above and below the focal column."""
        self.delete("guide")
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 1 or h <= 1:
            return

        cx = self._focus_x
        cy = h / 2
        gap = self.font_std.metrics("linespace") * 0.75
        color = THEME["guide"]

        self.create_line(cx, cy - gap, cx, cy - gap - 18,
                         fill=color, width=2, tags="guide")
        self.create_line(cx, cy + gap, cx, cy + gap + 18,
                         fill=color, width=2, tags="guide")

    def render_word(self, word, orp_index):
        self.delete("text")
        self._word, self._orp_index = word, orp_index

        w, h = self.winfo_width(), self.winfo_height()
        if w <= 1 or h <= 1:
            return
        if not word:
            return

        # Defensive: a malformed ORP must never index out of the word.
        orp_index = max(0, min(orp_index, len(word) - 1))
        cx, cy = self._focus_x, h / 2

        left_part = word[:orp_index]
        center_char = word[orp_index]
        right_part = word[orp_index + 1:]

        half_center = self.font_bold.measure(center_char) / 2

        self.create_text(cx, cy, text=center_char, font=self.font_bold,
                         fill=THEME["focus"], tags="text", anchor="center")
        if left_part:
            self.create_text(cx - half_center, cy, text=left_part,
                             font=self.font_std, fill=self.fg_color,
                             tags="text", anchor="e")
        if right_part:
            self.create_text(cx + half_center, cy, text=right_part,
                             font=self.font_std, fill=self.fg_color,
                             tags="text", anchor="w")

    def clear(self):
        self._word, self._orp_index = "", 0
        self.delete("text")
