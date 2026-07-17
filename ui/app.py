"""Main application window."""

import logging
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from config.settings import ConfigManager
from core.engine import MAX_WPM, MIN_WPM, RSVPEngine, clamp_wpm
from core.parser import SUPPORTED_EXTENSIONS, BookParser, ParseError
from ui.theme import THEME, UI_FONT, apply_theme, available_reading_fonts
from ui.widget import RSVPDisplay

log = logging.getLogger(__name__)

WPM_PRESETS = (250, 300, 400, 500, 650)
SAVE_DEBOUNCE_MS = 400

SHORTCUTS = [
    ("Space  ·  Numpad 0", "Play / pause"),
    ("← / →", "Previous / next word"),
    ("Shift + ← / →", "Jump 10 words"),
    ("Ctrl + ← / →", "Previous / next chapter"),
    ("↑ / ↓", "Speed ±25 WPM"),
    ("Ctrl + O", "Open book"),
    ("Home / End", "Start / end of book"),
    ("", ""),
    ("Chapter menu", "Jump to any chapter"),
    ("Click progress bar", "Seek anywhere"),
]


class RSVPReaderApp:
    def __init__(self, root):
        self.root = root
        self.root.title("FocusReader")
        self.root.geometry("980x680")
        self.root.minsize(620, 460)

        self.style = apply_theme(root)

        self.config_mgr = ConfigManager()
        self.config = self.config_mgr.config
        self.current_file = None
        self.book = None
        self._save_after_id = None
        self._syncing_wpm = False
        self._current_chapter = -1

        self.engine = RSVPEngine(self.on_word_update, self.on_reading_finished)
        self.engine.set_tk_root(self.root)
        self.engine.ramp_enabled = bool(self.config["ramp_up"])
        self.engine.set_target_wpm(self.config["wpm"])
        self.engine.current_wpm = self.engine.target_wpm

        self._setup_ui()
        self._bind_keys()
        self._restore_last_book()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _setup_ui(self):
        wpm = self.engine.target_wpm

        # --- Top bar -------------------------------------------------
        top = ttk.Frame(self.root, padding=(16, 14, 16, 10))
        top.pack(fill="x")

        ttk.Button(top, text="Open Book", command=self.open_file_dialog
                   ).pack(side="left")

        self.btn_play = ttk.Button(top, text="▶  Play", style="Accent.TButton",
                                   command=self.toggle_play, state="disabled")
        self.btn_play.pack(side="left", padx=8)

        self.lbl_book = ttk.Label(top, text="No book open", style="Muted.TLabel")
        self.lbl_book.pack(side="left", padx=12)

        ttk.Button(top, text="?", width=3, command=self.show_shortcuts
                   ).pack(side="right")

        self.ramp_var = tk.BooleanVar(value=bool(self.config["ramp_up"]))
        ttk.Checkbutton(top, text="Ease in", variable=self.ramp_var,
                        command=self.on_ramp_toggle).pack(side="right", padx=12)

        # --- Chapter bar ---------------------------------------------
        chapter_bar = ttk.Frame(self.root, padding=(16, 0, 16, 10))
        chapter_bar.pack(fill="x")

        ttk.Label(chapter_bar, text="Chapter", style="Muted.TLabel"
                  ).pack(side="left", padx=(0, 10))

        self.chapter_var = tk.StringVar()
        self.cmb_chapter = ttk.Combobox(chapter_bar, textvariable=self.chapter_var,
                                        state="disabled", style="Chapter.TCombobox")
        self.cmb_chapter.pack(side="left", fill="x", expand=True)
        self.cmb_chapter.bind("<<ComboboxSelected>>", self.on_chapter_selected)

        ttk.Separator(self.root, orient="horizontal").pack(fill="x")

        # --- Reading surface -----------------------------------------
        stage = tk.Frame(self.root, bg=THEME["surface"])
        stage.pack(fill="both", expand=True)

        font_family = self._resolve_reading_font()
        self.display = RSVPDisplay(stage,
                                   font_family=font_family,
                                   font_size=self.config["font_size"],
                                   bg=THEME["surface"], fg=THEME["text"])
        self.display.pack(fill="both", expand=True, padx=32, pady=32)

        self.lbl_hint = tk.Label(stage, text="Open a book to begin",
                                 bg=THEME["surface"], fg=THEME["text_muted"],
                                 font=(UI_FONT, 10))
        self.lbl_hint.place(relx=0.5, rely=0.62, anchor="center")

        ttk.Separator(self.root, orient="horizontal").pack(fill="x")

        # --- Speed controls ------------------------------------------
        speed = ttk.Frame(self.root, padding=(16, 12, 16, 4))
        speed.pack(fill="x")

        ttk.Label(speed, text="Speed", style="Muted.TLabel").pack(side="left")

        self.scale_var = tk.DoubleVar(value=wpm)
        self.wpm_scale = ttk.Scale(speed, from_=MIN_WPM, to=MAX_WPM,
                                   variable=self.scale_var,
                                   command=self.on_slider_change)
        self.wpm_scale.pack(side="left", fill="x", expand=True, padx=12)

        # A StringVar, not an IntVar: an emptied entry would make IntVar.get()
        # raise, and ttk.Scale writes floats into whatever var it is given.
        self.wpm_text = tk.StringVar(value=str(wpm))
        vcmd = (self.root.register(self.validate_wpm_input), "%P")
        self.ent_wpm = tk.Entry(speed, textvariable=self.wpm_text, width=5,
                                bg=THEME["raised"], fg=THEME["text"],
                                insertbackground=THEME["text"],
                                relief="flat", justify="center",
                                font=(UI_FONT, 10),
                                validate="key", validatecommand=vcmd)
        self.ent_wpm.pack(side="left", ipady=4)
        self.ent_wpm.bind("<Return>", self.on_manual_wpm_submit)
        self.ent_wpm.bind("<FocusOut>", self.on_manual_wpm_submit)
        self.ent_wpm.bind("<Escape>", lambda e: self.root.focus_set())

        ttk.Label(speed, text="WPM", style="Muted.TLabel").pack(side="left",
                                                                padx=(6, 0))

        presets = ttk.Frame(self.root, padding=(16, 0, 16, 10))
        presets.pack(fill="x")
        ttk.Label(presets, text="", width=4).pack(side="left")
        for preset in WPM_PRESETS:
            ttk.Button(presets, text=str(preset), style="Preset.TButton",
                       command=lambda p=preset: self.set_wpm(p)
                       ).pack(side="left", padx=(0, 6))

        # --- Status bar ----------------------------------------------
        status = ttk.Frame(self.root, padding=(16, 0, 16, 14))
        status.pack(fill="x", side="bottom")

        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(status, variable=self.progress_var,
                                            maximum=100)
        self.progress_bar.pack(fill="x", pady=(0, 8))
        self.progress_bar.bind("<Button-1>", self.on_progress_click)
        self.progress_bar.bind("<B1-Motion>", self.on_progress_click)

        self.lbl_status = ttk.Label(status, text="Ready", style="Status.TLabel")
        self.lbl_status.pack(side="left")

        self.lbl_info = ttk.Label(status, text="—", style="Status.TLabel")
        self.lbl_info.pack(side="right")

    def _resolve_reading_font(self):
        """Prefer the saved font, but only if it is actually installed."""
        available = available_reading_fonts(self.root)
        saved = self.config.get("font_family")
        return saved if saved in available else available[0]

    # ------------------------------------------------------------------
    # Key bindings
    # ------------------------------------------------------------------

    def _bind_keys(self):
        b = self.root.bind
        b("<space>", self._guard(self.toggle_play))
        b("<KP_0>", self._guard(self.toggle_play))
        b("<KP_Insert>", self._guard(self.toggle_play))

        b("<Left>", self._guard(lambda: self.navigate_step(-1)))
        b("<Right>", self._guard(lambda: self.navigate_step(1)))
        b("<Shift-Left>", self._guard(lambda: self.navigate_step(-10)))
        b("<Shift-Right>", self._guard(lambda: self.navigate_step(10)))
        b("<Control-Left>", self._guard(lambda: self.navigate_chapter(-1)))
        b("<Control-Right>", self._guard(lambda: self.navigate_chapter(1)))

        b("<Up>", self._guard(lambda: self.nudge_wpm(25)))
        b("<Down>", self._guard(lambda: self.nudge_wpm(-25)))

        b("<Home>", self._guard(lambda: self.seek_to(0.0)))
        b("<End>", self._guard(lambda: self.seek_to(1.0)))
        b("<Control-o>", self._guard(self.open_file_dialog))

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _guard(self, fn):
        """Wrap a shortcut so it cannot hijack a focused input widget.

        Covers any entry-like widget rather than just the WPM box: ttk.Combobox
        subclasses ttk.Entry, so the chapter menu is caught here too. Without
        it, arrowing through the chapter list also changes the reading speed.
        """
        def handler(event=None):
            if isinstance(self.root.focus_get(), (tk.Entry, ttk.Entry)):
                return None
            fn()
            return "break"
        return handler

    # ------------------------------------------------------------------
    # Speed
    # ------------------------------------------------------------------

    def validate_wpm_input(self, new_val):
        return new_val == "" or (new_val.isdigit() and len(new_val) <= 4)

    def on_slider_change(self, val):
        if self._syncing_wpm:
            return
        self.set_wpm(int(float(val)), from_slider=True)

    def on_manual_wpm_submit(self, event=None):
        raw = self.wpm_text.get().strip()
        if not raw:
            self.wpm_text.set(str(self.engine.target_wpm))
            return
        self.set_wpm(raw)
        self.root.focus_set()

    def nudge_wpm(self, delta):
        self.set_wpm(self.engine.target_wpm + delta)

    def set_wpm(self, value, from_slider=False):
        """Single funnel for every speed change: slider, entry, presets, keys."""
        wpm = clamp_wpm(value)
        self.engine.set_target_wpm(wpm)
        self.config["wpm"] = wpm

        self._syncing_wpm = True
        try:
            if not from_slider:
                self.scale_var.set(wpm)
            if self.wpm_text.get() != str(wpm):
                self.wpm_text.set(str(wpm))
        finally:
            self._syncing_wpm = False

        if not self.engine.is_running:
            self.lbl_status.config(text=f"{wpm} WPM")
        self._save_soon()

    def on_ramp_toggle(self):
        enabled = bool(self.ramp_var.get())
        self.engine.ramp_enabled = enabled
        self.config["ramp_up"] = enabled
        if not enabled:
            self.engine.current_wpm = self.engine.target_wpm
        self._save_soon()

    def _save_soon(self):
        """Coalesce writes: dragging the slider must not hammer the disk."""
        if self._save_after_id is not None:
            self.root.after_cancel(self._save_after_id)
        self._save_after_id = self.root.after(SAVE_DEBOUNCE_MS, self._save_now)

    def _save_now(self):
        self._save_after_id = None
        self.config_mgr.save()

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------

    def navigate_step(self, offset):
        if not self.engine.has_content:
            return
        self.engine.step(offset)
        self._reflect_paused()

    def navigate_chapter(self, direction):
        if not self.engine.has_content or not self.book:
            return
        starts = sorted(self.book.chapter_indices)
        if not starts:
            return
        current = self.engine.current_index
        if direction < 0:
            # Step back to this chapter's start first, as a music player does;
            # only a second press jumps to the previous chapter.
            earlier = [i for i in starts if i < current - 1]
            target = earlier[-1] if earlier else 0
        else:
            later = [i for i in starts if i > current]
            target = later[0] if later else len(self.engine.words) - 1
        self.engine.seek_index(target)
        self._reflect_paused()

    def on_chapter_selected(self, event=None):
        if not self.book or not self.book.chapters:
            return
        selection = self.cmb_chapter.current()
        if selection < 0:
            return
        self.engine.seek_index(self.book.chapters[selection].start_index)
        self._current_chapter = selection
        self._reflect_paused()
        self.root.focus_set()   # let Space resume reading immediately

    def _sync_chapter_display(self, word_index):
        """Keep the dropdown showing the chapter being read."""
        if not self.book or not self.book.chapters:
            return
        number = self.book.chapter_number_at(word_index)
        if number == self._current_chapter:
            return
        self._current_chapter = number
        self.cmb_chapter.current(number)

    def seek_to(self, fraction):
        if not self.engine.has_content:
            return
        self.engine.seek_fraction(fraction)
        self._reflect_paused()

    def on_progress_click(self, event):
        if not self.engine.has_content:
            return
        width = self.progress_bar.winfo_width()
        if width <= 0:
            return
        self.seek_to(max(0.0, min(1.0, event.x / width)))

    def _reflect_paused(self):
        self.btn_play.config(text="▶  Play")
        self.lbl_status.config(text="Paused")
        self.save_progress()

    # ------------------------------------------------------------------
    # Book loading
    # ------------------------------------------------------------------

    def open_file_dialog(self):
        patterns = " ".join(f"*{ext}" for ext in SUPPORTED_EXTENSIONS)
        initial = os.path.dirname(self.current_file) if self.current_file else None
        file_path = filedialog.askopenfilename(
            title="Open book",
            initialdir=initial,
            filetypes=[("eBooks", patterns), ("All files", "*.*")],
        )
        if file_path:
            self.load_book(file_path)

    def _restore_last_book(self):
        last = self.config.get("last_file")
        if last and os.path.exists(last):
            self.load_book(last, auto_start=False)

    def load_book(self, file_path, auto_start=False):
        # Reflect the stop in the button now: if the load fails we return
        # early, and the button must not still claim to be playing.
        self.engine.stop()
        self.btn_play.config(text="▶  Play")
        self.lbl_status.config(text="Loading…")
        self.root.update_idletasks()

        try:
            book = BookParser.parse_file(file_path)
        except ParseError as e:
            self.lbl_status.config(text="Ready")
            messagebox.showerror("Could not open book", str(e), parent=self.root)
            return
        except Exception as e:
            log.exception("Unexpected error loading %s", file_path)
            self.lbl_status.config(text="Ready")
            messagebox.showerror(
                "Could not open book",
                f"Something went wrong reading this file.\n\n{e}",
                parent=self.root)
            return

        self.current_file = file_path
        self.book = book

        # A fresh book opens at the first real chapter, not the copyright page.
        saved_index = self.config_mgr.get_bookmark(file_path)
        start_index = saved_index if saved_index > 0 else book.content_start

        self.engine.load_content(book.words, chapter_indices=book.chapter_indices,
                                 start_index=start_index)

        name = os.path.basename(file_path)
        self.root.title(f"{name} — FocusReader")
        self.lbl_book.config(text=name)
        self.lbl_hint.place_forget()
        self.btn_play.config(state="normal", text="▶  Play")

        titles = [c.title for c in book.chapters]
        self.cmb_chapter.config(values=titles,
                                state="readonly" if titles else "disabled")
        self._current_chapter = -1
        self._sync_chapter_display(self.engine.current_index)

        self.engine._update_display_only()
        self.lbl_status.config(text="Ready")
        self.save_progress()

        if auto_start:
            self.toggle_play()

    # ------------------------------------------------------------------
    # Playback
    # ------------------------------------------------------------------

    def toggle_play(self, event=None):
        if not self.engine.has_content:
            return
        is_running = self.engine.toggle_pause()
        self.btn_play.config(text="❚❚  Pause" if is_running else "▶  Play")
        if not is_running:
            self.lbl_status.config(text="Paused")
            self.save_progress()

    def on_word_update(self, word, orp, index, total, current_wpm):
        self.display.render_word(word, orp)
        self.progress_var.set((index / total) * 100 if total else 0)
        self.lbl_info.config(text=f"{index:,} / {total:,} words")
        self._sync_chapter_display(index)
        if self.engine.is_running:
            self.lbl_status.config(text=f"{current_wpm} WPM")

    def on_reading_finished(self):
        self.btn_play.config(text="▶  Play")
        self.lbl_status.config(text="Finished — press play to read again")
        self.progress_var.set(100)
        self.save_progress()

    def save_progress(self):
        """Record the reading position, coalescing the disk write.

        Held arrow keys call this on every repeat, so it must not write
        synchronously; on_close() flushes whatever is still pending.
        """
        if self.current_file:
            self.config_mgr.set_bookmark(self.current_file,
                                         self.engine.current_index)
            self._save_soon()

    # ------------------------------------------------------------------
    # Misc
    # ------------------------------------------------------------------

    def show_shortcuts(self):
        body = "\n".join(f"{keys:<22}{desc}" for keys, desc in SHORTCUTS)
        messagebox.showinfo("Keyboard shortcuts", body, parent=self.root)

    def on_close(self):
        self.engine.stop()
        if self._save_after_id is not None:
            self.root.after_cancel(self._save_after_id)
            self._save_after_id = None
        # Record and flush directly rather than via save_progress(), which
        # would schedule a timer on a root we are about to destroy.
        if self.current_file:
            self.config_mgr.set_bookmark(self.current_file,
                                         self.engine.current_index)
        self.config_mgr.save()
        self.root.destroy()
