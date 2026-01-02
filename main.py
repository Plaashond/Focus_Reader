import tkinter as tk
import os
from tkinter import PhotoImage

# Inside your main setup

from ui.app import RSVPReaderApp
icon_path = os.path.join(os.path.dirname(__file__), 'assets', 'logo.png')
if os.path.exists(icon_path):
    icon = PhotoImage(file=icon_path)
    root.iconphoto(False, icon)
    
if __name__ == "__main__":
    root = tk.Tk()
    
    # Optional: Set theme if available
    try:
        style = tk.ttk.Style()
        style.theme_use('clam') 
    except:
        pass

    app = RSVPReaderApp(root)
    
    # Bind spacebar to pause/play
    root.bind('<space>', lambda e: app.toggle_play())
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    
    root.mainloop()