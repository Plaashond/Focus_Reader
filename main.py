import tkinter as tk
from ui.app import RSVPReaderApp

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