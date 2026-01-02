# FocusReader

    FocusReader is a specialized Rapid Serial Visual Presentation (RSVP) application designed for speed reading. It allows users to read EPUB, HTML, and TXT files word-by-word at configurable speeds (WPM). It features "Optimal Recognition Point" (ORP) highlighting, automatic speed ramping, and stateful progress tracking.

## Features

* **RSVP Engine**: Custom timing logic with punctuation pauses.
* **ORP Highlighting**: Centers the focus letter (red) for reduced eye movement.
* **Speed Ramping**: Automatically slows down and ramps up speed when starting, resuming, or entering a new chapter.
* **State Persistence**: Remembers your exact position and settings for every book.
* **Format Support**: EPUB, HTML, TXT.

## Installation

1.  **Clone the repository:**
    ```bash
    git clone [https://github.com/yourusername/focus_reader.git](https://github.com/yourusername/focus_reader.git)
    cd focus_reader
    ```

2.  **Create a virtual environment (Recommended):**
    ```bash
    python3 -m venv venv
    source venv/bin/activate  # On Windows: venv\Scripts\activate
    ```

3.  **Install dependencies:**
    ```bash
    pip install -r requirements.txt
    ```

## Usage

**Run the application:**
```bash
python main.py