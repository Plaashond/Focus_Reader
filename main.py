"""FocusReader entry point."""

import logging
import os
import sys
import tkinter as tk
from tkinter import PhotoImage

from ui.app import RSVPReaderApp

log = logging.getLogger(__name__)


def _setup_logging():
    level = logging.DEBUG if os.environ.get("FOCUSREADER_DEBUG") else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def _set_icon(root):
    icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "assets", "logo.png")
    if not os.path.exists(icon_path):
        return
    try:
        # Held on the root so Tk does not garbage-collect the image.
        root._icon = PhotoImage(file=icon_path)
        root.iconphoto(True, root._icon)
    except Exception as e:
        log.warning("Could not load window icon: %s", e)


def main():
    _setup_logging()

    try:
        root = tk.Tk()
    except tk.TclError as e:
        print(f"FocusReader needs a graphical display to run.\n{e}",
              file=sys.stderr)
        return 1

    _set_icon(root)
    RSVPReaderApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
