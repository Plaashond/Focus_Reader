import tkinter as tk

class RSVPDisplay(tk.Canvas):
    def __init__(self, parent, font_family="Arial", font_size=40, 
                 bg="#1e1e1e", fg="#e0e0e0"):
        super().__init__(parent, bg=bg, highlightthickness=0)
        self.font_family = font_family
        self.font_size = font_size
        self.fg_color = fg
        self.font_std = (self.font_family, self.font_size)
        self.font_bold = (self.font_family, self.font_size, 'bold')
        
        # Guides
        self.bind("<Configure>", self._draw_guides)

    def _draw_guides(self, event=None):
        self.delete("guide")
        w = self.winfo_width()
        h = self.winfo_height()
        cx, cy = w / 2, h / 2
        
        # Dark mode guides (subtle grey)
        self.create_line(cx, 0, cx, 15, fill="#404040", width=2, tags="guide")
        self.create_line(cx, h, cx, h-15, fill="#404040", width=2, tags="guide")

    def render_word(self, word, orp_index):
        self.delete("text")
        
        w = self.winfo_width()
        h = self.winfo_height()
        cx, cy = w / 2, h / 2

        left_part = word[:orp_index]
        center_char = word[orp_index]
        right_part = word[orp_index+1:]

        # 1. Draw Center Char (Red - keeps focus in dark mode)
        self.create_text(cx, cy, text=center_char, font=self.font_bold, fill="#ff4444", tags="text", anchor="center")
        
        item_id = self.find_all()[-1]
        bbox = self.bbox(item_id)
        half_char_width = (bbox[2] - bbox[0]) / 2

        # 2. Draw Left Part (White/Light Grey)
        if left_part:
            self.create_text(cx - half_char_width, cy, text=left_part, font=self.font_std, fill=self.fg_color, tags="text", anchor="e")

        # 3. Draw Right Part (White/Light Grey)
        if right_part:
            self.create_text(cx + half_char_width, cy, text=right_part, font=self.font_std, fill=self.fg_color, tags="text", anchor="w")