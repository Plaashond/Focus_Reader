import tkinter as tk
import os
from tkinter import PhotoImage
from tkinter import ttk  # Import ttk explicitly for theming
from ui.app import RSVPReaderApp

if __name__ == "__main__":
    # 1. Initialize the Root Window FIRST
    root = tk.Tk()

    # 2. Setup the Icon (Now that root exists, this will work)
    icon_path = os.path.join(os.path.dirname(__file__), "assets", "logo.png")
    if os.path.exists(icon_path):
        try:
            icon = PhotoImage(file=icon_path)
            root.iconphoto(False, icon)
        except Exception as e:
            print(f"Warning: Could not load icon. {e}")

    # 3. Optional: Set theme
    try:
        style = ttk.Style()
        style.theme_use("clam")
    except:
        pass

    # 4. Initialize the App
    app = RSVPReaderApp(root)

    # 5. Bindings and Protocols
    root.bind("<space>", lambda e: app.toggle_play())
    root.protocol("WM_DELETE_WINDOW", app.on_close)

    # 6. Start the Loop
    root.mainloop()
