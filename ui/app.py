import tkinter as tk
from tkinter import filedialog, ttk
import os

from core.engine import RSVPEngine
from core.parser import BookParser
from config.settings import ConfigManager
from ui.widget import RSVPDisplay

# Dark Mode Colors
BG_COLOR = "#2b2b2b"
FG_COLOR = "#ffffff"
ACCENT_COLOR = "#3d3d3d"
HIGHLIGHT_COLOR = "#007acc"

class RSVPReaderApp:
    def __init__(self, root):
        self.root = root
        self.root.title("FocusReader")
        self.root.geometry("800x600")
        self.root.configure(bg=BG_COLOR) # Set root background
        
        self._setup_styles()

        self.config_mgr = ConfigManager()
        self.config = self.config_mgr.config
        self.current_file = None
        
        self.engine = RSVPEngine(self.on_word_update, self.on_reading_finished)
        self.engine.set_tk_root(self.root)
        self.engine.target_wpm = self.config["wpm"]
        self.engine.ramp_enabled = self.config["ramp_up"]

        self._setup_ui()
        self._bind_keys()
        
        if self.config["last_file"] and os.path.exists(self.config["last_file"]):
            self.load_book(self.config["last_file"], auto_start=False)

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')
        
        # Configure standard widgets for Dark Mode
        style.configure("TFrame", background=BG_COLOR)
        style.configure("TLabel", background=BG_COLOR, foreground=FG_COLOR, font=("Segoe UI", 10))
        style.configure("TButton", background=ACCENT_COLOR, foreground=FG_COLOR, borderwidth=1)
        style.map("TButton", background=[("active", HIGHLIGHT_COLOR)])
        
        style.configure("Horizontal.TScale", background=BG_COLOR, troughcolor=ACCENT_COLOR)
        style.configure("Horizontal.TProgressbar", background=HIGHLIGHT_COLOR, troughcolor=ACCENT_COLOR, borderwidth=0)

    def _bind_keys(self):
        self.root.bind('<space>', lambda e: self.toggle_play())
        self.root.bind('<Left>', lambda e: self.navigate_step(-1))
        self.root.bind('<Right>', lambda e: self.navigate_step(1))
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _setup_ui(self):
        # 1. Top Bar (File & Play)
        control_frame = ttk.Frame(self.root, padding=10)
        control_frame.pack(fill="x")

        ttk.Button(control_frame, text="Open Book", command=self.open_file_dialog).pack(side="left", padx=5)
        self.btn_play = ttk.Button(control_frame, text="Play", command=self.toggle_play)
        self.btn_play.pack(side="left", padx=5)

        # 2. Speed Controls Frame (Slider + Manual Input + Presets)
        speed_frame = ttk.Frame(self.root, padding=(10, 0, 10, 10))
        speed_frame.pack(fill="x")

        # Top row of speed frame: Label -> Slider -> Entry
        speed_top = ttk.Frame(speed_frame)
        speed_top.pack(fill="x", pady=5)

        ttk.Label(speed_top, text="WPM:").pack(side="left", padx=(5, 5))
        
        self.wpm_var = tk.IntVar(value=self.config["wpm"])
        
        # Slider
        wpm_scale = ttk.Scale(speed_top, from_=100, to=1000, variable=self.wpm_var, command=self.on_slider_change)
        wpm_scale.pack(side="left", fill="x", expand=True, padx=10)

        # Manual Input Entry
        vcmd = (self.root.register(self.validate_wpm_input), '%P')
        self.ent_wpm = tk.Entry(speed_top, textvariable=self.wpm_var, width=5, 
                                bg=ACCENT_COLOR, fg=FG_COLOR, insertbackground="white",
                                validate="key", validatecommand=vcmd)
        self.ent_wpm.pack(side="left", padx=5)
        self.ent_wpm.bind('<Return>', self.on_manual_wpm_submit)

        # Bottom row of speed frame: Presets
        speed_presets = ttk.Frame(speed_frame)
        speed_presets.pack(fill="x", pady=0)
        
        ttk.Label(speed_presets, text="Presets:", font=("Segoe UI", 8)).pack(side="left", padx=5)
        for preset in [300, 350, 400, 500]:
            btn = ttk.Button(speed_presets, text=str(preset), width=5,
                             command=lambda p=preset: self.set_wpm(p))
            btn.pack(side="left", padx=2)

        # 3. Main Display Area
        self.display = RSVPDisplay(self.root, 
                                   font_family=self.config["font_family"], 
                                   font_size=self.config["font_size"],
                                   bg="#1e1e1e", fg="#ffffff")
        self.display.pack(fill="both", expand=True, padx=20, pady=20)

        # 4. Bottom Bar (Progress)
        status_frame = ttk.Frame(self.root, padding=10)
        status_frame.pack(fill="x", side="bottom")

        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(status_frame, variable=self.progress_var, maximum=100)
        self.progress_bar.pack(fill="x", side="top", pady=(0, 5))
        
        self.lbl_status = ttk.Label(status_frame, text="Ready")
        self.lbl_status.pack(side="left")
        
        self.lbl_info = ttk.Label(status_frame, text="0 / 0 words")
        self.lbl_info.pack(side="right")

    def validate_wpm_input(self, new_val):
        """Allows only digits in the WPM entry box."""
        return new_val.isdigit() or new_val == ""

    def on_manual_wpm_submit(self, event):
        try:
            val = int(self.wpm_var.get())
            self.set_wpm(val)
        except ValueError:
            pass
        self.root.focus() # Remove focus from entry

    def on_slider_change(self, val):
        self.set_wpm(int(float(val)))

    def set_wpm(self, val):
        """Unified method to update WPM from any source (slider, entry, buttons)"""
        self.wpm_var.set(val)
        self.engine.target_wpm = val
        self.config["wpm"] = val
        
        # If we are manually setting speed, we might want to update current speed immediately
        # if not ramping, or let ramp handle it. 
        if not self.engine.is_running:
            # Visual feedback
            pass
        self.config_mgr.save()

    def navigate_step(self, offset):
        """Handle arrow key navigation"""
        if not self.engine.words: return
        self.engine.step(offset)
        self.btn_play.config(text="Play") # Ensure button says Play because step() pauses engine
        self.save_progress()

    def open_file_dialog(self):
        file_path = filedialog.askopenfilename(
            filetypes=[("eBooks", "*.epub *.html *.htm *.txt")]
        )
        if file_path:
            self.load_book(file_path)

    def load_book(self, file_path, auto_start=False):
        try:
            words, chapters = BookParser.parse_file(file_path)
            self.current_file = file_path
            
            saved_index = self.config_mgr.get_bookmark(file_path)
            
            self.engine.load_content(words, chapter_indices=chapters, start_index=saved_index)
            self.root.title(f"FocusReader - {os.path.basename(file_path)}")
            
            # Initial UI Update (Manual trigger to show first word)
            self.engine._update_display_only()
            
            if auto_start:
                self.toggle_play()
                
        except Exception as e:
            tk.messagebox.showerror("Error", f"Failed to load book:\n{e}")

    def toggle_play(self, event=None):
        if not self.engine.words: return
        
        is_running = self.engine.toggle_pause()
        self.btn_play.config(text="Pause" if is_running else "Play")
        
        if not is_running:
            self.save_progress()

    def on_word_update(self, word, orp, index, total, current_wpm):
        self.display.render_word(word, orp)
        
        pct = (index / total) * 100 if total > 0 else 0
        self.progress_var.set(pct)
        self.lbl_info.config(text=f"{index} / {total}")
        self.lbl_status.config(text=f"Speed: {current_wpm} WPM")

    def on_reading_finished(self):
        self.btn_play.config(text="Play")
        self.lbl_status.config(text="Finished")
        self.save_progress()

    def save_progress(self):
        if self.current_file:
            self.config_mgr.set_bookmark(self.current_file, self.engine.current_index)
            
    def on_close(self):
        self.save_progress()
        self.root.destroy()