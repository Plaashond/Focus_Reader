import time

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

    def load_content(self, words, chapter_indices=None, start_index=0):
        self.words = words
        self.chapter_indices = chapter_indices if chapter_indices else set()
        self.current_index = max(0, min(start_index, len(self.words) - 1))

    def set_tk_root(self, root):
        self._tk_root = root

    def toggle_pause(self):
        if self.is_running:
            self.stop()
        else:
            self.start()
        return self.is_running

    def start(self):
        if not self.words or self.current_index >= len(self.words):
            return
        self.is_running = True
        self._trigger_ramp()
        self._schedule_next()

    def stop(self):
        self.is_running = False

    def step(self, offset):
        """Manually move forward or backward by offset."""
        if self.is_running:
            self.stop() # Pause if user manually navigates
        
        new_index = self.current_index + offset
        
        # Boundary checks
        if 0 <= new_index < len(self.words):
            self.current_index = new_index
            self._update_display_only()

    def _trigger_ramp(self):
        if self.ramp_enabled:
            self.current_wpm = self.ramp_start_wpm
        else:
            self.current_wpm = self.target_wpm

    def _calculate_orp(self, word):
        length = len(word)
        if length == 1: return 0
        if length <= 5: return 1
        if length <= 9: return 2
        return 3

    def _update_display_only(self):
        """Updates the UI without scheduling the next word (for manual nav)."""
        word = self.words[self.current_index]
        orp_index = self._calculate_orp(word)
        self.cb_update(word, orp_index, self.current_index, len(self.words), self.current_wpm)

    def _schedule_next(self):
        if not self.is_running:
            return

        if self.current_index >= len(self.words):
            self.is_running = False
            self.cb_finished()
            return

        if self.current_index > 0 and self.current_index in self.chapter_indices:
            self._trigger_ramp()

        word = self.words[self.current_index]
        orp_index = self._calculate_orp(word)
        
        self.cb_update(word, orp_index, self.current_index, len(self.words), self.current_wpm)

        delay_ms = int(60000 / self.current_wpm)
        if word.endswith('.') or word.endswith('?'):
            delay_ms = int(delay_ms * 1.8)
        elif word.endswith(','):
            delay_ms = int(delay_ms * 1.3)

        if self.ramp_enabled and self.current_wpm < self.target_wpm:
            self.current_wpm += self.ramp_step
            if self.current_wpm > self.target_wpm:
                self.current_wpm = self.target_wpm

        self.current_index += 1
        self._tk_root.after(delay_ms, self._schedule_next)