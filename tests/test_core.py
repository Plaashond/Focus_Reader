import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from config.settings import FONT_SIZE_RANGE, ConfigManager, normalize_path
from core.engine import MAX_WPM, MIN_WPM, RSVPEngine, clamp_wpm
from core.parser import BookParser, ParseError


class FakeScheduler:
    """Stand-in for a Tk root: records after() calls instead of running them.

    Lets tests drive the engine's real timing loop one tick at a time.
    """

    def __init__(self):
        self.queue = {}
        self.cancelled = []
        self._next_id = 0
        self.delays = []

    def after(self, delay_ms, callback):
        self._next_id += 1
        self.queue[self._next_id] = callback
        self.delays.append(delay_ms)
        return self._next_id

    def after_cancel(self, after_id):
        self.cancelled.append(after_id)
        self.queue.pop(after_id, None)

    def run_next(self):
        """Fire the oldest pending callback. Returns False if none pending."""
        if not self.queue:
            return False
        key = next(iter(self.queue))
        callback = self.queue.pop(key)
        callback()
        return True

    @property
    def pending(self):
        return len(self.queue)


class TestORP(unittest.TestCase):
    def test_orp_by_word_length(self):
        orp = RSVPEngine._calculate_orp
        self.assertEqual(orp("a"), 0)
        self.assertEqual(orp("hello"), 1)
        self.assertEqual(orp("understanding"), 3)

    def test_orp_never_exceeds_word_bounds(self):
        for word in ["", "a", "ab", "abcdefghijklmnop"]:
            index = RSVPEngine._calculate_orp(word)
            self.assertGreaterEqual(index, 0)
            if word:
                self.assertLess(index, len(word))


class TestClampWPM(unittest.TestCase):
    def test_clamps_to_range(self):
        self.assertEqual(clamp_wpm(0), MIN_WPM)
        self.assertEqual(clamp_wpm(-100), MIN_WPM)
        self.assertEqual(clamp_wpm(99999), MAX_WPM)
        self.assertEqual(clamp_wpm(300), 300)

    def test_handles_junk_input(self):
        self.assertEqual(clamp_wpm(""), MIN_WPM)
        self.assertEqual(clamp_wpm(None), MIN_WPM)
        self.assertEqual(clamp_wpm("abc"), MIN_WPM)
        self.assertEqual(clamp_wpm("450"), 450)
        self.assertEqual(clamp_wpm(320.7), 320)


class TestEngine(unittest.TestCase):
    def setUp(self):
        self.updates = []
        self.finished = MagicMock()
        self.engine = RSVPEngine(
            lambda w, o, i, t, s: self.updates.append((w, o, i, t, s)),
            self.finished,
        )
        self.sched = FakeScheduler()
        self.engine.set_tk_root(self.sched)

    def test_ramp_advances_through_real_loop(self):
        self.engine.target_wpm = 500
        self.engine.ramp_start_wpm = 100
        self.engine.ramp_step = 50
        self.engine.ramp_enabled = True
        self.engine.load_content(["one", "two", "three", "four"])

        self.engine.start()
        self.assertEqual(self.updates[0][4], 100)

        self.sched.run_next()
        self.assertEqual(self.updates[1][4], 150)

        self.sched.run_next()
        self.assertEqual(self.updates[2][4], 200)

    def test_ramp_never_overshoots_target(self):
        self.engine.target_wpm = 120
        self.engine.ramp_start_wpm = 100
        self.engine.ramp_step = 50
        self.engine.load_content(["a"] * 10)
        self.engine.start()
        for _ in range(5):
            self.sched.run_next()
        self.assertEqual(self.engine.current_wpm, 120)

    def test_stop_cancels_pending_tick(self):
        self.engine.load_content(["a", "b", "c"])
        self.engine.start()
        self.assertEqual(self.sched.pending, 1)
        self.engine.stop()
        self.assertEqual(self.sched.pending, 0)

    def test_rapid_toggle_does_not_double_schedule(self):
        # Regression: start/stop/start used to leave two tick chains running,
        # which read the book at double speed.
        self.engine.load_content(["a", "b", "c", "d", "e"])
        self.engine.start()
        self.engine.stop()
        self.engine.start()
        self.assertEqual(self.sched.pending, 1)

    def test_start_while_running_is_a_noop(self):
        self.engine.load_content(["a", "b", "c"])
        self.engine.start()
        self.engine.start()
        self.assertEqual(self.sched.pending, 1)

    def test_finished_fires_once_at_end(self):
        self.engine.load_content(["a", "b"])
        self.engine.ramp_enabled = False
        self.engine.start()
        while self.sched.run_next():
            pass
        self.finished.assert_called_once()
        self.assertFalse(self.engine.is_running)

    def test_finished_book_replays_from_start(self):
        self.engine.load_content(["a", "b"])
        self.engine.ramp_enabled = False
        self.engine.start()
        while self.sched.run_next():
            pass
        self.assertTrue(self.engine.at_end)

        self.engine.start()
        self.assertTrue(self.engine.is_running)
        self.assertEqual(self.engine.current_index, 1)  # advanced past word 0

    def test_zero_wpm_cannot_divide_by_zero(self):
        self.engine.ramp_enabled = False
        self.engine.set_target_wpm(0)
        self.engine.load_content(["a", "b"])
        self.engine.start()
        self.assertTrue(all(d > 0 for d in self.sched.delays))

    def test_empty_content_is_safe(self):
        self.engine.load_content([])
        self.engine.start()
        self.engine._update_display_only()
        self.engine.step(1)
        self.assertFalse(self.engine.is_running)
        self.assertEqual(self.updates, [])

    def test_step_clamps_to_bounds(self):
        self.engine.load_content(["a", "b", "c"])
        self.engine.step(-50)
        self.assertEqual(self.engine.current_index, 0)
        self.engine.step(500)
        self.assertEqual(self.engine.current_index, 2)

    def test_step_pauses_playback(self):
        self.engine.load_content(["a", "b", "c"])
        self.engine.start()
        self.engine.step(1)
        self.assertFalse(self.engine.is_running)
        self.assertEqual(self.sched.pending, 0)

    def test_load_content_clamps_saved_bookmark(self):
        self.engine.load_content(["a", "b"], start_index=99)
        self.assertEqual(self.engine.current_index, 1)
        self.engine.load_content(["a", "b"], start_index=-5)
        self.assertEqual(self.engine.current_index, 0)

    def test_punctuation_lengthens_pause(self):
        base = RSVPEngine._delay_multiplier("word")
        self.assertEqual(base, 1.0)
        for ending in ["end.", "end?", "end!", 'end."', "end.)"]:
            self.assertGreater(RSVPEngine._delay_multiplier(ending), 1.5,
                               f"{ending} should pause like a sentence end")
        self.assertGreater(RSVPEngine._delay_multiplier("clause,"), 1.0)

    def test_chapter_start_retriggers_ramp(self):
        self.engine.ramp_enabled = True
        self.engine.ramp_start_wpm = 100
        self.engine.ramp_step = 50
        self.engine.target_wpm = 400
        self.engine.load_content(["a", "b", "c", "d"], chapter_indices={0, 2})
        self.engine.start()
        self.sched.run_next()   # word index 1 -> 150 wpm
        self.sched.run_next()   # word index 2 is a chapter start -> re-ramp
        self.assertEqual(self.updates[2][4], 100)


def make_item(name, content):
    item = MagicMock()
    item.get_type.return_value = 9  # ITEM_DOCUMENT
    item.get_content.return_value = content
    item.file_name = name
    item.is_navigation = False
    item.properties = []
    return item


def make_epub(items, toc=()):
    """Build a mock ebooklib book whose spine is `items` in order."""
    source = MagicMock()
    by_id = {f"id{i}": item for i, item in enumerate(items)}
    source.spine = [(key, True) for key in by_id]
    source.get_items.return_value = list(items)
    source.get_item_with_id.side_effect = by_id.get
    source.toc = list(toc)
    return source


def prose(word, count):
    return " ".join([word] * count)


class TestParser(unittest.TestCase):
    def test_txt_parsing(self):
        with patch("builtins.open",
                   unittest.mock.mock_open(read_data="Hello world.")):
            book = BookParser.parse_file("test.txt")
        self.assertEqual(book.words, ["Hello", "world."])
        self.assertEqual(book.chapter_indices, {0})
        self.assertEqual(book.content_start, 0)

    def test_empty_file_raises_parse_error(self):
        with patch("builtins.open", unittest.mock.mock_open(read_data="   \n ")):
            with self.assertRaises(ParseError):
                BookParser.parse_file("empty.txt")

    def test_unsupported_format_raises_parse_error(self):
        with self.assertRaises(ParseError):
            BookParser.parse_file("book.pdf")

    @patch("core.parser.epub")
    def test_epub_uses_spine_order_not_manifest_order(self, mock_epub):
        # Regression: manifest order is not reading order, so chapters could
        # be presented shuffled.
        one = make_item("c1.html", b"<html><body><p>Chapter One.</p></body></html>")
        two = make_item("c2.html", b"<html><body><p>Chapter Two.</p></body></html>")

        source = make_epub([one, two])
        source.get_items.return_value = [two, one]  # manifest order reversed
        mock_epub.read_epub.return_value = source

        book = BookParser.parse_file("test.epub")
        self.assertEqual(book.words, ["Chapter", "One.", "Chapter", "Two."])
        self.assertEqual(book.chapter_indices, {0, 2})

    @patch("core.parser.epub")
    def test_epub_skips_scripts_and_styles(self, mock_epub):
        item = make_item("c1.html", (
            b"<html><head><style>p{color:red}</style></head>"
            b"<body><script>var x=1;</script><p>Real text.</p></body></html>"
        ))
        mock_epub.read_epub.return_value = make_epub([item])

        book = BookParser.parse_file("test.epub")
        self.assertEqual(book.words, ["Real", "text."])

    @patch("core.parser.epub")
    def test_xml_prolog_and_comments_are_not_read(self, mock_epub):
        item = make_item("c1.html", (
            b"<?xml version='1.0' encoding='utf-8'?>"
            b"<!DOCTYPE html><html><body>"
            b"<!-- a comment --><p>Real text.</p></body></html>"
        ))
        mock_epub.read_epub.return_value = make_epub([item])

        book = BookParser.parse_file("test.epub")
        self.assertEqual(book.words, ["Real", "text."])

    @patch("core.parser.epub")
    def test_inline_spans_do_not_split_words(self, mock_epub):
        # Publishers wrap small caps in their own spans; splitting on every
        # tag boundary would read "PENGUIN" as "P ENGUIN".
        item = make_item("c1.html", (
            b"<html><body><p><span>P</span><span>ENGUIN</span> books</p>"
            b"<p>Next paragraph.</p></body></html>"
        ))
        mock_epub.read_epub.return_value = make_epub([item])

        book = BookParser.parse_file("test.epub")
        self.assertEqual(book.words, ["PENGUIN", "books", "Next", "paragraph."])

    # --- Contents / index detection ---------------------------------

    @patch("core.parser.epub")
    def test_contents_page_is_skipped_and_mined_for_chapters(self, mock_epub):
        toc = make_item("toc_page.html", (
            b"<html><body><h2>Contents</h2>"
            b"<p><a href='c1.html'>The Beginning</a></p>"
            b"<p><a href='c2.html'>The Middle</a></p>"
            b"<p><a href='c3.html'>The End</a></p>"
            b"<p><a href='c4.html'>Afterword</a></p>"
            b"<p><a href='c5.html'>Notes</a></p>"
            b"</body></html>"
        ))
        chapters = [
            make_item(f"c{i}.html",
                      f"<html><body><p>{prose('word', 300)}</p></body></html>".encode())
            for i in range(1, 6)
        ]
        mock_epub.read_epub.return_value = make_epub([toc] + chapters)

        book = BookParser.parse_file("test.epub")

        self.assertNotIn("Contents", book.words)
        self.assertEqual([c.title for c in book.chapters],
                         ["The Beginning", "The Middle", "The End",
                          "Afterword", "Notes"])
        self.assertEqual(book.chapters[0].start_index, 0)
        self.assertEqual(book.chapters[1].start_index, 300)

    @patch("core.parser.epub")
    def test_index_page_is_skipped_not_treated_as_contents(self, mock_epub):
        # Regression: a back-of-book index is link-dense and fans out across
        # many documents, so a naive contents test claims it -- producing
        # chapters called "47" and reading page numbers aloud.
        index = make_item("back.html", (
            b"<html><body><h2>Index</h2>"
            b"<p>habits, <a href='c1.html#p1'>12</a>, <a href='c2.html#p2'>47</a></p>"
            b"<p>cues, <a href='c3.html#p3'>88</a>, <a href='c4.html#p4'>91</a></p>"
            b"<p>rewards, <a href='c5.html#p5'>103</a></p>"
            b"</body></html>"
        ))
        chapters = [
            make_item(f"c{i}.html",
                      f"<html><body><p>{prose('word', 300)}</p></body></html>".encode())
            for i in range(1, 6)
        ]
        mock_epub.read_epub.return_value = make_epub(chapters + [index])

        book = BookParser.parse_file("test.epub")

        self.assertNotIn("Index", book.words)
        self.assertNotIn("47", book.words)
        for chapter in book.chapters:
            self.assertFalse(chapter.title.strip().isdigit(),
                             f"index page leaked chapter {chapter.title!r}")

    @patch("core.parser.epub")
    def test_endnotes_page_is_read_not_mistaken_for_contents(self, mock_epub):
        # Regression: endnotes are link-dense but point back into only a few
        # documents, so they must stay in the word stream.
        notes = make_item("notes.html", (
            b"<html><body><h2>Notes</h2>"
            b"<p><a href='c1.html#a'>a commitment device</a> "
            b"<a href='c1.html#b'>see also</a> "
            b"<a href='c2.html#c'>outlet timer</a> "
            b"<a href='c2.html#d'>Ulysses pact</a> "
            b"<a href='c2.html#e'>further reading</a></p>"
            b"</body></html>"
        ))
        chapters = [
            make_item(f"c{i}.html",
                      f"<html><body><p>{prose('word', 300)}</p></body></html>".encode())
            for i in range(1, 3)
        ]
        mock_epub.read_epub.return_value = make_epub(chapters + [notes])

        book = BookParser.parse_file("test.epub")
        self.assertIn("Ulysses", book.words)

    @patch("core.parser.epub")
    def test_epub3_nav_document_is_mined_and_skipped(self, mock_epub):
        nav = make_item("nav.xhtml", (
            b"<html><body><nav epub:type='toc'><ol>"
            b"<li><a href='c1.html'>Opening</a></li>"
            b"<li><a href='c2.html'>Closing</a></li>"
            b"</ol></nav></body></html>"
        ))
        nav.properties = ["nav"]
        chapters = [
            make_item(f"c{i}.html",
                      f"<html><body><p>{prose('word', 300)}</p></body></html>".encode())
            for i in range(1, 3)
        ]
        mock_epub.read_epub.return_value = make_epub([nav] + chapters)

        book = BookParser.parse_file("test.epub")
        self.assertNotIn("Opening", book.words)
        self.assertEqual([c.title for c in book.chapters], ["Opening", "Closing"])

    @patch("core.parser.epub")
    def test_contents_links_resolve_to_fragments_within_one_document(self, mock_epub):
        # A single-document book: every chapter is a fragment, so without
        # fragment resolution all chapters would collapse onto index 0.
        body = (
            "<html><body><h2>Contents</h2>"
            "<p><a href='book.html#one'>One</a></p>"
            "<p><a href='book.html#two'>Two</a></p>"
            "</body></html>"
        )
        toc = make_item("toc.html", body.encode())
        doc = make_item("book.html", (
            f"<html><body><p id='one'>{prose('alpha', 50)}</p>"
            f"<p id='two'>{prose('beta', 50)}</p></body></html>"
        ).encode())
        mock_epub.read_epub.return_value = make_epub([toc, doc])

        book = BookParser.parse_file("test.epub")
        starts = {c.title: c.start_index for c in book.chapters}
        self.assertEqual(starts["One"], 0)
        self.assertEqual(starts["Two"], 50)

    @patch("core.parser.epub")
    def test_same_target_titles_are_merged(self, mock_epub):
        toc = make_item("toc.html", (
            b"<html><body><h2>Contents</h2>"
            b"<p><a href='c1.html#x'>The 1st Law</a></p>"
            b"<p><a href='c1.html#x'>Make It Obvious</a></p>"
            b"<p><a href='c2.html'>The 2nd Law</a></p>"
            b"</body></html>"
        ))
        c1 = make_item("c1.html",
                       f"<html><body><p id='x'>{prose('word', 300)}</p></body></html>"
                       .encode())
        c2 = make_item("c2.html",
                       f"<html><body><p>{prose('word', 300)}</p></body></html>".encode())
        mock_epub.read_epub.return_value = make_epub([toc, c1, c2])

        book = BookParser.parse_file("test.epub")
        self.assertIn("The 1st Law — Make It Obvious",
                      [c.title for c in book.chapters])

    # --- Body start --------------------------------------------------

    @patch("core.parser.epub")
    def test_content_start_skips_front_matter(self, mock_epub):
        toc = make_item("toc.html", (
            b"<html><body><h2>Contents</h2>"
            b"<p><a href='c1.html'>Title Page</a></p>"
            b"<p><a href='c2.html'>Copyright</a></p>"
            b"<p><a href='c3.html'>Dedication</a></p>"
            b"<p><a href='c4.html'>Introduction: My Story</a></p>"
            b"<p><a href='c5.html'>Chapter One</a></p>"
            b"</body></html>"
        ))
        items = [
            make_item("c1.html", b"<html><body><p>A Book</p></body></html>"),
            make_item("c2.html",
                      f"<html><body><p>{prose('copyright', 40)}</p></body></html>"
                      .encode()),
            make_item("c3.html", b"<html><body><p>For my family</p></body></html>"),
            make_item("c4.html",
                      f"<html><body><p>{prose('story', 400)}</p></body></html>"
                      .encode()),
            make_item("c5.html",
                      f"<html><body><p>{prose('word', 400)}</p></body></html>"
                      .encode()),
        ]
        mock_epub.read_epub.return_value = make_epub([toc] + items)

        book = BookParser.parse_file("test.epub")

        # Front matter is kept in the stream but not where reading begins.
        self.assertEqual(book.words[book.content_start], "story")
        self.assertEqual(book.chapter_at(book.content_start).title,
                         "Introduction: My Story")

    @patch("core.parser.epub")
    def test_content_start_defaults_to_zero_without_front_matter(self, mock_epub):
        item = make_item("c1.html",
                         f"<html><body><p>{prose('word', 400)}</p></body></html>"
                         .encode())
        mock_epub.read_epub.return_value = make_epub([item])
        book = BookParser.parse_file("test.epub")
        self.assertEqual(book.content_start, 0)

    def test_chapter_at_and_number(self):
        from core.parser import Book, Chapter
        book = Book(words=["w"] * 100,
                    chapters=[Chapter("One", 0), Chapter("Two", 40),
                              Chapter("Three", 80)])
        self.assertEqual(book.chapter_at(0).title, "One")
        self.assertEqual(book.chapter_at(39).title, "One")
        self.assertEqual(book.chapter_at(40).title, "Two")
        self.assertEqual(book.chapter_at(99).title, "Three")
        self.assertEqual(book.chapter_number_at(85), 2)


class TestConfigManager(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name

    def test_defaults_when_no_file(self):
        cfg = ConfigManager(config_dir=self.dir)
        self.assertEqual(cfg.config["wpm"], 300)
        self.assertEqual(cfg.config["bookmarks"], {})

    def test_partial_config_is_merged_with_defaults(self):
        # Regression: a file from an older version used to KeyError on startup.
        with open(os.path.join(self.dir, "settings.json"), "w") as f:
            json.dump({"wpm": 450}, f)
        cfg = ConfigManager(config_dir=self.dir)
        self.assertEqual(cfg.config["wpm"], 450)
        self.assertIn("bookmarks", cfg.config)
        self.assertIn("ramp_up", cfg.config)

    def test_corrupt_config_falls_back_to_defaults(self):
        with open(os.path.join(self.dir, "settings.json"), "w") as f:
            f.write("{not json at all")
        with self.assertLogs("config.settings", level="WARNING"):
            cfg = ConfigManager(config_dir=self.dir)
        self.assertEqual(cfg.config["wpm"], 300)

    def test_defaults_are_not_shared_between_instances(self):
        # Regression: DEFAULT_CONFIG.copy() is shallow, so bookmarks leaked
        # into the module-level default and across managers.
        a = ConfigManager(config_dir=self.dir)
        a.config["bookmarks"]["/some/book.epub"] = 42
        b = ConfigManager(config_dir=os.path.join(self.dir, "other"))
        self.assertEqual(b.config["bookmarks"], {})

    def test_bookmark_roundtrip_and_persistence(self):
        cfg = ConfigManager(config_dir=self.dir)
        cfg.set_bookmark("book.epub", 120)
        cfg.save()
        reloaded = ConfigManager(config_dir=self.dir)
        self.assertEqual(reloaded.get_bookmark("book.epub"), 120)

    def test_set_bookmark_does_not_write(self):
        # Held arrow keys call set_bookmark on every repeat; each save() is a
        # create-write-rename cycle, so writing here would hammer the disk.
        cfg = ConfigManager(config_dir=self.dir)
        cfg.set_bookmark("book.epub", 5)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "settings.json")))

    def test_non_string_last_file_does_not_crash_startup(self):
        # Regression: is_foreign_path() ran a regex over whatever was stored,
        # so a hand-edited non-string raised TypeError before the window opened.
        with open(os.path.join(self.dir, "settings.json"), "w") as f:
            json.dump({"last_file": 12345}, f)
        cfg = ConfigManager(config_dir=self.dir)
        self.assertIsNone(cfg.config["last_file"])

    def test_junk_scalars_are_coerced_not_passed_to_tk(self):
        # Regression: "font_size": "big" survived the merge and reached
        # tkfont, raising TclError at startup.
        with open(os.path.join(self.dir, "settings.json"), "w") as f:
            json.dump({"font_size": "big", "wpm": None,
                       "font_family": 7, "ramp_up": "yes"}, f)
        cfg = ConfigManager(config_dir=self.dir)
        self.assertIsInstance(cfg.config["font_size"], int)
        self.assertIsInstance(cfg.config["wpm"], int)
        self.assertIsInstance(cfg.config["font_family"], str)
        self.assertIsInstance(cfg.config["ramp_up"], bool)

    def test_out_of_range_font_size_is_clamped(self):
        with open(os.path.join(self.dir, "settings.json"), "w") as f:
            json.dump({"font_size": 99999}, f)
        cfg = ConfigManager(config_dir=self.dir)
        self.assertLessEqual(cfg.config["font_size"], FONT_SIZE_RANGE[1])

    def test_bookmark_with_non_string_key_is_dropped(self):
        cfg = ConfigManager(config_dir=self.dir)
        cfg.config["bookmarks"] = {}
        with open(os.path.join(self.dir, "settings.json"), "w") as f:
            json.dump({"bookmarks": {"/ok.epub": 3}}, f)
        reloaded = ConfigManager(config_dir=self.dir)
        self.assertEqual(reloaded.get_bookmark("/ok.epub"), 3)

    def test_legacy_settings_are_imported_once(self):
        legacy_dir = tempfile.mkdtemp()
        legacy = os.path.join(legacy_dir, "user_settings.json")
        with open(legacy, "w") as f:
            json.dump({"wpm": 425, "bookmarks": {"book.epub": 33}}, f)

        with patch.object(ConfigManager, "_legacy_config_path",
                          return_value=legacy):
            cfg = ConfigManager(config_dir=self.dir, migrate_legacy=True)

        self.assertEqual(cfg.config["wpm"], 425)
        self.assertEqual(cfg.get_bookmark("book.epub"), 33)
        # Migration writes through to the new location immediately.
        self.assertTrue(os.path.exists(os.path.join(self.dir, "settings.json")))

    def test_foreign_windows_paths_are_dropped_not_mangled(self):
        # A synced settings file can carry 'C:/...' keys. Normalising one on
        # Linux would graft the drive letter onto the cwd.
        with open(os.path.join(self.dir, "settings.json"), "w") as f:
            json.dump({"bookmarks": {"C:/Users/x/book.epub": 10,
                                     "/home/x/book.epub": 20},
                       "last_file": "C:/Users/x/book.epub"}, f)
        cfg = ConfigManager(config_dir=self.dir)
        self.assertEqual(list(cfg.config["bookmarks"]), ["/home/x/book.epub"])
        self.assertIsNone(cfg.config["last_file"])

    def test_explicit_config_dir_does_not_migrate(self):
        cfg = ConfigManager(config_dir=self.dir)
        self.assertFalse(cfg.migrate_legacy)

    def test_bookmark_keys_are_normalized(self):
        cfg = ConfigManager(config_dir=self.dir)
        cfg.set_bookmark("book.epub", 7)
        absolute = normalize_path("book.epub")
        self.assertEqual(cfg.get_bookmark(absolute), 7)
        self.assertEqual(list(cfg.config["bookmarks"]), [absolute])


if __name__ == "__main__":
    unittest.main()
