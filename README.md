# FocusReader

FocusReader is a Rapid Serial Visual Presentation (RSVP) speed reader. It shows one word at a
time at a configurable speed, holding each word's focus letter in a fixed position so your eyes
never have to move across the page.

Supports EPUB, HTML and plain text.

## Features

* **RSVP engine** — word-by-word presentation with natural pauses at sentence and clause breaks.
* **ORP highlighting** — the Optimal Recognition Point letter is highlighted and pinned to a
  fixed column, so every word lands in the same spot.
* **Ease-in ramping** — speed starts low and climbs to your target when you begin, resume, or
  enter a new chapter, so you are never dropped straight into 500 WPM.
* **Per-book bookmarks** — your exact position in every book is remembered automatically.
* **Chapter select** — jump to any chapter from a menu, with titles taken from the book's own
  contents page.
* **Skips what isn't prose** — tables of contents and back-of-book indexes are detected and left
  out of the word stream, and a new book opens at the first real chapter rather than the
  copyright page.

## Installation

### Linux (recommended)

```bash
git clone https://github.com/yourusername/focus_reader.git
cd focus_reader
./install.sh
```

This installs to `~/.local/share/focus-reader`, creates its own virtual environment, and adds
FocusReader to your applications menu. Uninstall instructions are printed at the end.

The installer slims the result from ~28MB to ~13MB, then verifies the tree imports and parses
correctly before installing the launcher — a failed check aborts the install rather than leaving
you with a broken app.

Slimming is deliberately conservative, and only removes things that are safe by construction
rather than by inspection: whole packages nothing imports at runtime (pip and setuptools, over
half the footprint), and files that cannot be imported at all (C headers, Cython sources, type
stubs). Dependencies themselves are left exactly as installed.

Two further cuts were measured and rejected, because stability is worth more than the megabytes:
deleting unused parts of lxml would save ~3.4MB but depends on which submodules EbookLib happens
to import, and would fail on a reader's book rather than at install time; compiling with `-OO`
would save ~0.2MB but disables `assert` statements throughout lxml and bs4, which can turn a
loud failure into a silently wrong one.

Set `FOCUSREADER_NO_SLIM=1` to install without slimming at all.

### From source

```bash
git clone https://github.com/yourusername/focus_reader.git
cd focus_reader
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

FocusReader requires Python 3.9+ and Tk. Tk ships with Python on Windows and macOS; on Linux
install it with `sudo apt install python3-tk` (Debian/Ubuntu) or `sudo dnf install
python3-tkinter` (Fedora).

## Usage

Open a book with **Open Book** or `Ctrl+O`, then press **Space** to start reading.

| Key | Action |
| --- | --- |
| `Space`, `Numpad 0` | Play / pause |
| `←` `→` | Previous / next word |
| `Shift` + `←` `→` | Jump 10 words |
| `Ctrl` + `←` `→` | Previous / next chapter |
| `↑` `↓` | Speed ±25 WPM |
| `Home` / `End` | Start / end of book |
| `Ctrl+O` | Open book |

Speed can be set with the slider, the preset buttons, or by typing a value into the WPM box.
Click anywhere on the progress bar to jump to that point. **Ease in** toggles speed ramping.
The **Chapter** menu jumps straight to any chapter and follows along as you read.

### How chapters are found

EPUB metadata is unreliable in practice, so chapters are resolved in descending order of
trust: the book's own contents page (mined for titles, then excluded from reading), then
per-document headings, then one entry per document. The embedded NCX is used only as a
fallback — real books frequently ship one that is flat, mistitled, or points at the endnotes.

Contents pages and indexes are both link-dense, so they are told apart by what they link to: a
contents page fans out across many documents with titles for link text, while an index links by
page number and endnotes point repeatedly back into a handful of documents.

## Configuration

Settings and bookmarks are stored in `~/.config/focus-reader/settings.json` (or
`$XDG_CONFIG_HOME/focus-reader/`). Settings from pre-1.0 versions are imported automatically on
first run.

Set `FOCUSREADER_DEBUG=1` for verbose logging.

## Development

```bash
pip install -e ".[dev]"
python -m unittest discover -s tests -t .   # or: pytest
ruff check .
```

The engine (`core/engine.py`) is deliberately free of Tk widget code — it talks to a scheduler
object exposing `after()` / `after_cancel()`, which the test suite replaces with a fake clock to
drive the timing loop deterministically.

```
core/     engine (timing, ramping, ORP) and parser (EPUB/HTML/TXT → words)
ui/       app window, RSVP canvas, theme
config/   settings and bookmark persistence
```

## License

MIT
