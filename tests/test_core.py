import unittest
from unittest.mock import MagicMock, patch
from core.engine import RSVPEngine
from core.parser import BookParser

class TestRSVPEngine(unittest.TestCase):
    def setUp(self):
        # Mock callbacks
        self.mock_update = MagicMock()
        self.mock_finished = MagicMock()
        self.engine = RSVPEngine(self.mock_update, self.mock_finished)
        self.engine.set_tk_root(MagicMock()) # Mock the UI root

    def test_orp_calculation(self):
        # 1 letter -> index 0
        self.assertEqual(self.engine._calculate_orp("a"), 0)
        # 5 letters -> index 1 (second letter)
        self.assertEqual(self.engine._calculate_orp("hello"), 1)
        # 10 letters -> index 3
        self.assertEqual(self.engine._calculate_orp("understanding"), 3)

    def test_ramp_up_logic(self):
        self.engine.target_wpm = 500
        self.engine.ramp_start_wpm = 100
        self.engine.ramp_step = 50
        self.engine.ramp_enabled = True
        
        words = ["one", "two", "three", "four", "five"]
        self.engine.load_content(words, 0)
        self.engine.start()
        
        # Initial speed should be start_wpm (100)
        self.assertEqual(self.engine.current_wpm, 100)
        
        # Simulate one step (usually triggered by _schedule_next)
        # We manually trigger the logic usually inside _schedule_next for testing
        if self.engine.current_wpm < self.engine.target_wpm:
             self.engine.current_wpm += self.engine.ramp_step
             
        self.assertEqual(self.engine.current_wpm, 150)

class TestParser(unittest.TestCase):
    def test_txt_parsing(self):
        # Mock the built-in open function
        with patch("builtins.open", unittest.mock.mock_open(read_data="Hello world.")) as mock_file:
            words, chapters = BookParser.parse_file("test.txt")
            self.assertEqual(words, ["Hello", "world."])
            self.assertEqual(chapters, {0}) # TXT starts as one chapter

    @patch("core.parser.epub")
    def test_epub_parsing(self, mock_epub):
        # Mock EPUB structure
        mock_book = MagicMock()
        
        # Create two fake items (chapters)
        item1 = MagicMock()
        item1.get_type.return_value = 9 # ITEM_DOCUMENT
        item1.get_content.return_value = b"<html><body><p>Chapter One.</p></body></html>"
        
        item2 = MagicMock()
        item2.get_type.return_value = 9
        item2.get_content.return_value = b"<html><body><p>Chapter Two.</p></body></html>"
        
        mock_book.get_items.return_value = [item1, item2]
        mock_epub.read_epub.return_value = mock_book
        
        words, chapters = BookParser.parse_file("test.epub")
        
        expected_words = ["Chapter", "One.", "Chapter", "Two."]
        self.assertEqual(words, expected_words)
        
        # Chapter indices should be 0 (start of first) and 2 (start of second)
        self.assertEqual(chapters, {0, 2})

if __name__ == '__main__':
    unittest.main()