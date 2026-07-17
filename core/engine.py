"""RSVP timing engine: owns word sequencing, pacing and speed ramping.

The engine is deliberately free of Tk widget code. It only needs a scheduler
object exposing ``after(ms, callback)`` / ``after_cancel(id)`` so it can be
driven by a real Tk root in the app and by a fake one in tests.
"""

MIN_WPM = 50
MAX_WPM = 1500

# Multipliers applied to the base word delay when a word ends in punctuation.
SENTENCE_END_PAUSE = 1.8
CLAUSE_END_PAUSE = 1.3

_SENTENCE_ENDINGS = ('.', '?', '!', ':', ';')
_CLAUSE_ENDINGS = (',', '—', '-')

# Trailing characters stripped before punctuation detection, so that
# `word."` and `word.)` still register as a sentence end.
_TRAILING_TRIM = '"\'”’)]}»'


def clamp_wpm(value):
    """Coerce any user-supplied speed into a safe, non-zero WPM."""
    try:
        value = int(float(value))
    except (TypeError, ValueError):
        return MIN_WPM
    return max(MIN_WPM, min(MAX_WPM, value))


class RSVPEngine:
    def __init__(self, callback_update_word, callback_finished):
        self.words = []
        self.chapter_indices = set()
        self.current_index = 0
        self.is_running = False
        self.target_wpm = 300
        self.current_wpm = 300

        self.cb_update = callback_update_word
        self.cb_finished = callback_finished

        self.ramp_enabled = True
        self.ramp_start_wpm = 150
        self.ramp_step = 20

        self._tk_root = None
        self._after_id = None

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------

    def set_tk_root(self, root):
        self._tk_root = root

    def load_content(self, words, chapter_indices=None, start_index=0):
        self.cancel_pending()
        self.is_running = False
        self.words = list(words)
        self.chapter_indices = set(chapter_indices) if chapter_indices else set()
        if self.words:
            self.current_index = max(0, min(start_index, len(self.words) - 1))
        else:
            self.current_index = 0

    @property
    def has_content(self):
        return bool(self.words)

    @property
    def at_end(self):
        return self.current_index >= len(self.words)

    # ------------------------------------------------------------------
    # Transport
    # ------------------------------------------------------------------

    def toggle_pause(self):
        if self.is_running:
            self.stop()
        else:
            self.start()
        return self.is_running

    def start(self):
        if not self.words:
            return
        if self.is_running:
            return
        # Finishing a book leaves the cursor past the last word; starting
        # again from there should replay rather than silently do nothing.
        if self.at_end:
            self.current_index = 0
        self.is_running = True
        self._trigger_ramp()
        self._tick()

    def stop(self):
        self.is_running = False
        self.cancel_pending()

    def cancel_pending(self):
        """Drop any queued tick so a restart cannot run two chains at once."""
        if self._after_id is not None and self._tk_root is not None:
            try:
                self._tk_root.after_cancel(self._after_id)
            except Exception:
                # Tk raises if the id already fired; nothing to cancel then.
                pass
        self._after_id = None

    def step(self, offset):
        """Manually move forward or backward by offset. Pauses playback."""
        if not self.words:
            return
        if self.is_running:
            self.stop()

        new_index = self.current_index + offset
        self.current_index = max(0, min(new_index, len(self.words) - 1))
        self._update_display_only()

    def seek_index(self, index):
        """Jump straight to a word index. Pauses playback."""
        if not self.words:
            return
        if self.is_running:
            self.stop()
        self.current_index = max(0, min(int(index), len(self.words) - 1))
        self._update_display_only()

    def seek_fraction(self, fraction):
        """Jump to a position expressed as 0.0-1.0 of the book."""
        if not self.words:
            return
        self.seek_index(round(fraction * (len(self.words) - 1)))

    # ------------------------------------------------------------------
    # Speed
    # ------------------------------------------------------------------

    def set_target_wpm(self, value):
        self.target_wpm = clamp_wpm(value)
        if not self.ramp_enabled:
            self.current_wpm = self.target_wpm
        elif self.current_wpm > self.target_wpm:
            # Never let a ramp overshoot a freshly lowered target.
            self.current_wpm = self.target_wpm
        return self.target_wpm

    def _trigger_ramp(self):
        if self.ramp_enabled:
            self.current_wpm = min(self.ramp_start_wpm, self.target_wpm)
        else:
            self.current_wpm = self.target_wpm

    def _advance_ramp(self):
        if self.ramp_enabled and self.current_wpm < self.target_wpm:
            self.current_wpm = min(self.current_wpm + self.ramp_step, self.target_wpm)

    # ------------------------------------------------------------------
    # Word presentation
    # ------------------------------------------------------------------

    @staticmethod
    def _calculate_orp(word):
        """Index of the Optimal Recognition Point letter within `word`."""
        length = len(word)
        if length <= 1:
            return 0
        if length <= 5:
            return 1
        if length <= 9:
            return 2
        return 3

    @staticmethod
    def _delay_multiplier(word):
        stripped = word.rstrip(_TRAILING_TRIM)
        if stripped.endswith(_SENTENCE_ENDINGS):
            return SENTENCE_END_PAUSE
        if stripped.endswith(_CLAUSE_ENDINGS):
            return CLAUSE_END_PAUSE
        return 1.0

    def _update_display_only(self):
        """Push the current word to the UI without scheduling the next one."""
        if not self.words:
            return
        index = min(self.current_index, len(self.words) - 1)
        word = self.words[index]
        self.cb_update(word, self._calculate_orp(word), index,
                       len(self.words), self.current_wpm)

    def _tick(self):
        self._after_id = None
        if not self.is_running:
            return

        if self.at_end:
            self.is_running = False
            self.cb_finished()
            return

        # Re-ramp when entering a new chapter, but not on the very first word
        # (start() has already ramped for us there).
        if self.current_index > 0 and self.current_index in self.chapter_indices:
            self._trigger_ramp()

        word = self.words[self.current_index]
        self.cb_update(word, self._calculate_orp(word), self.current_index,
                       len(self.words), self.current_wpm)

        wpm = max(MIN_WPM, self.current_wpm)
        delay_ms = max(1, int(60000 / wpm * self._delay_multiplier(word)))

        self._advance_ramp()
        self.current_index += 1
        self._after_id = self._tk_root.after(delay_ms, self._tick)
