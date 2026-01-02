import ebooklib
from ebooklib import epub
from bs4 import BeautifulSoup
import os

class BookParser:
    """Handles parsing of EPUB and HTML files into a list of words."""

    @staticmethod
    def parse_file(file_path):
        """
        Returns:
            words (list): List of strings.
            chapter_starts (set): Set of indices where new chapters begin.
        """
        _, ext = os.path.splitext(file_path)
        ext = ext.lower()

        if ext == '.epub':
            return BookParser._parse_epub(file_path)
        elif ext in ['.html', '.htm']:
            return BookParser._parse_html(file_path)
        elif ext == '.txt':
            return BookParser._parse_txt(file_path)
        else:
            raise ValueError(f"Unsupported file format: {ext}")

    @staticmethod
    def _parse_epub(file_path):
        book = epub.read_epub(file_path)
        all_words = []
        chapter_starts = set()

        for item in book.get_items():
            if item.get_type() == ebooklib.ITEM_DOCUMENT:
                # Mark the start of this document as a new chapter
                if len(all_words) > 0:
                    chapter_starts.add(len(all_words))
                else:
                    chapter_starts.add(0)

                soup = BeautifulSoup(item.get_content(), 'html.parser')
                text = soup.get_text(separator=' ')
                words = text.split()
                all_words.extend(words)

        return all_words, chapter_starts

    @staticmethod
    def _parse_html(file_path):
        # HTML is treated as a single chapter usually
        with open(file_path, 'r', encoding='utf-8') as f:
            soup = BeautifulSoup(f, 'html.parser')
            text = soup.get_text(separator=' ')
        
        words = text.split()
        return words, {0}
    
    @staticmethod
    def _parse_txt(file_path):
        with open(file_path, 'r', encoding='utf-8') as f:
            words = f.read().split()
        return words, {0}