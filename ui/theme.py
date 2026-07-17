"""Single source of truth for palette, type scale and ttk styling."""

from tkinter import ttk

THEME = {
    # Surfaces, from furthest back to closest.
    "bg": "#16171a",
    "surface": "#111214",
    "raised": "#212328",
    "raised_hover": "#2c2f36",
    # Content.
    "text": "#ecedee",
    "text_muted": "#8a8f98",
    "focus": "#f05a5a",       # ORP letter
    "accent": "#5b8def",
    "accent_dim": "#3a5c9e",
    "guide": "#3a3d44",
    "border": "#2a2d33",
}

UI_FONT = "Segoe UI"          # Falls back automatically on Linux/macOS.
READING_FONTS = ("Georgia", "Charter", "Iowan Old Style", "Palatino",
                 "Times New Roman", "Arial", "Helvetica")

FONT_SIZES = {
    "label": 10,
    "small": 9,
    "button": 10,
    "mono": 10,
}


def available_reading_fonts(root):
    """Reading fonts actually installed on this machine, best first."""
    from tkinter import font as tkfont

    installed = {f.lower() for f in tkfont.families(root)}
    found = [f for f in READING_FONTS if f.lower() in installed]
    return found or ["TkDefaultFont"]


def apply_theme(root):
    """Configure ttk styles for the dark palette. Call once, after Tk() init."""
    root.configure(bg=THEME["bg"])

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass  # 'clam' is bundled everywhere we support, but never hard-fail on chrome.

    style.configure("TFrame", background=THEME["bg"])
    style.configure("Surface.TFrame", background=THEME["surface"])

    style.configure("TLabel", background=THEME["bg"], foreground=THEME["text"],
                    font=(UI_FONT, FONT_SIZES["label"]))
    style.configure("Muted.TLabel", background=THEME["bg"],
                    foreground=THEME["text_muted"],
                    font=(UI_FONT, FONT_SIZES["small"]))
    style.configure("Status.TLabel", background=THEME["bg"],
                    foreground=THEME["text_muted"],
                    font=(UI_FONT, FONT_SIZES["small"]))

    style.configure("TButton", background=THEME["raised"],
                    foreground=THEME["text"], borderwidth=0, focusthickness=0,
                    padding=(14, 7), font=(UI_FONT, FONT_SIZES["button"]))
    style.map("TButton",
              background=[("pressed", THEME["accent_dim"]),
                          ("active", THEME["raised_hover"])],
              foreground=[("disabled", THEME["text_muted"])])

    # Primary action (Play/Pause).
    style.configure("Accent.TButton", background=THEME["accent"],
                    foreground="#ffffff", borderwidth=0,
                    padding=(20, 7),
                    font=(UI_FONT, FONT_SIZES["button"], "bold"))
    style.map("Accent.TButton",
              background=[("pressed", THEME["accent_dim"]),
                          ("active", "#6f9bf2")],
              foreground=[("disabled", THEME["text_muted"])])

    # Compact preset buttons.
    style.configure("Preset.TButton", background=THEME["raised"],
                    foreground=THEME["text_muted"], borderwidth=0,
                    padding=(10, 4), font=(UI_FONT, FONT_SIZES["small"]))
    style.map("Preset.TButton",
              background=[("active", THEME["raised_hover"])],
              foreground=[("active", THEME["text"])])

    style.configure("TScale", background=THEME["bg"])
    style.configure("Horizontal.TScale", background=THEME["bg"],
                    troughcolor=THEME["raised"], borderwidth=0,
                    lightcolor=THEME["accent"], darkcolor=THEME["accent"])

    style.configure("Horizontal.TProgressbar", background=THEME["accent"],
                    troughcolor=THEME["raised"], borderwidth=0,
                    thickness=3, lightcolor=THEME["accent"],
                    darkcolor=THEME["accent"])

    style.configure("TCheckbutton", background=THEME["bg"],
                    foreground=THEME["text_muted"],
                    font=(UI_FONT, FONT_SIZES["small"]))
    style.map("TCheckbutton",
              background=[("active", THEME["bg"])],
              foreground=[("active", THEME["text"])])

    style.configure("TSeparator", background=THEME["border"])

    # Combobox needs both ttk styling and Tk option-database entries: the
    # dropdown list is a classic Tk listbox that ttk styles do not reach.
    style.configure("Chapter.TCombobox",
                    fieldbackground=THEME["raised"],
                    background=THEME["raised"],
                    foreground=THEME["text"],
                    arrowcolor=THEME["text_muted"],
                    borderwidth=0, relief="flat", padding=(8, 5))
    style.map("Chapter.TCombobox",
              fieldbackground=[("readonly", THEME["raised"]),
                               ("disabled", THEME["bg"])],
              foreground=[("disabled", THEME["text_muted"])],
              arrowcolor=[("active", THEME["text"])],
              # Suppress the pale selection highlight on the closed widget.
              selectbackground=[("readonly", THEME["raised"])],
              selectforeground=[("readonly", THEME["text"])])

    root.option_add("*TCombobox*Listbox.background", THEME["raised"])
    root.option_add("*TCombobox*Listbox.foreground", THEME["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", THEME["accent"])
    root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
    root.option_add("*TCombobox*Listbox.font", (UI_FONT, FONT_SIZES["label"]))
    root.option_add("*TCombobox*Listbox.borderWidth", 0)
    root.option_add("*TCombobox*Listbox.highlightThickness", 0)

    return style
