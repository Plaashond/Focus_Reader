"""Parsing of EPUB, HTML and TXT files into a readable word stream.

Beyond extracting words this module answers three questions that matter for
reading:

* Which documents are navigation rather than prose? Tables of contents are
  detected and skipped instead of being read aloud word by word.
* What are the chapters called? The book's own contents page is the most
  reliable source, so it is mined for titles before being discarded.
* Where does the body actually start? Front matter is skipped by default so
  the reader does not open on a copyright page.
"""

import logging
import os
import re
from dataclasses import dataclass, field

import ebooklib
from bs4 import BeautifulSoup, NavigableString, Tag
from bs4.element import Comment, Declaration, Doctype, ProcessingInstruction
from ebooklib import epub

log = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = (".epub", ".html", ".htm", ".txt")

# Elements whose text is chrome rather than prose.
_NON_PROSE_TAGS = ("script", "style", "head", "title")

_HEADING_TAGS = ("h1", "h2", "h3", "h4", "h5", "h6")

# Tags that end a word. Everything else is inline and must join without a
# separator: publishers wrap drop caps and small caps in their own spans, so
# splitting on every tag boundary turns "ON THE FINAL day" into "O N THE FINAL
# day" and "PENGUIN RANDOM HOUSE" into "ENGUIN ANDOM OUSE P R H".
_BLOCK_TAGS = frozenset({
    "address", "article", "aside", "blockquote", "body", "br", "caption",
    "dd", "div", "dl", "dt", "figcaption", "figure", "footer", "h1", "h2",
    "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "nav", "ol", "p",
    "pre", "section", "table", "tbody", "td", "tfoot", "th", "thead", "tr",
    "ul",
})

# --- Table-of-contents detection --------------------------------------
# A contents page is mostly links, and those links fan out across many
# different documents. Endnote and index pages are also link-dense but point
# repeatedly back into a handful of documents, so distinct targets -- not raw
# link count -- is what separates them.
_TOC_MIN_DISTINCT_TARGETS = 5
_TOC_MIN_LINK_WORD_RATIO = 0.3

_TOC_HEADING_RE = re.compile(r"^\s*(table\s+of\s+)?contents\s*$", re.I)
# Deliberately does not look for 'index': Calibre names every document
# index_split_NNN.html, which would match the whole book.
_TOC_FILENAME_RE = re.compile(r"(?:^|[^a-z])(toc|contents)(?:[^a-z]|$)", re.I)

_INDEX_HEADING_RE = re.compile(r"^\s*index\s*$", re.I)
# An index links by page number ('47', '§12'); a contents page links by title.
_NUMERIC_TITLE_RE = re.compile(r"^[\W\d_]+$")
_INDEX_MIN_NUMERIC_RATIO = 0.5

# Document kinds.
PROSE = "prose"
CONTENTS = "contents"
INDEX = "index"

_NON_TEXT_STRINGS = (Comment, Declaration, Doctype, ProcessingInstruction)

# --- Body-matter detection --------------------------------------------
# Front matter is short and predictably titled; real chapters are neither.
_MIN_BODY_WORDS = 250

_FRONT_MATTER_RE = re.compile(
    r"^\s*("
    r"cover|title\s*page|half\s*title|copyright|contents|table\s+of\s+contents|"
    r"dedication|epigraph|also\s+by|praise\s+for|about\s+the\s+author|"
    r"acknowledge?ments?|colophon|frontispiece|imprint|permissions"
    r")\b",
    re.I,
)

_MAX_TITLE_LENGTH = 70
_TITLE_JOINER = " — "


class ParseError(Exception):
    """Raised when a file cannot be turned into readable words."""


@dataclass(frozen=True)
class Chapter:
    title: str
    start_index: int


@dataclass(frozen=True)
class Book:
    words: list = field(default_factory=list)
    chapters: list = field(default_factory=list)
    # Word index where the body begins, skipping front matter.
    content_start: int = 0

    @property
    def chapter_indices(self):
        return {c.start_index for c in self.chapters}

    def chapter_at(self, word_index):
        """The chapter containing `word_index`, or None."""
        found = None
        for chapter in self.chapters:
            if chapter.start_index <= word_index:
                found = chapter
            else:
                break
        return found

    def chapter_number_at(self, word_index):
        """Index into `chapters` of the chapter containing `word_index`."""
        found = 0
        for i, chapter in enumerate(self.chapters):
            if chapter.start_index <= word_index:
                found = i
            else:
                break
        return found


def _clean(text):
    return " ".join(text.split())


def _truncate(text, limit=_MAX_TITLE_LENGTH):
    text = _clean(text)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _split_href(href):
    """'ch1.xhtml#page_3' -> ('ch1.xhtml', 'page_3')"""
    target, _, fragment = href.partition("#")
    return os.path.basename(target), fragment


def _is_external(href):
    return "://" in href or href.startswith("mailto:")


class BookParser:
    """Turns a book file into a :class:`Book`."""

    @staticmethod
    def parse_file(file_path):
        """
        Returns:
            Book

        Raises:
            ParseError: unsupported format, unreadable file, or no text found.
        """
        _, ext = os.path.splitext(file_path)
        ext = ext.lower()

        if ext == ".epub":
            book = BookParser._parse_epub(file_path)
        elif ext in (".html", ".htm"):
            book = BookParser._parse_html(file_path)
        elif ext == ".txt":
            book = BookParser._parse_txt(file_path)
        else:
            raise ParseError(
                f"Unsupported file format: {ext or file_path}\n\n"
                f"Supported formats: {', '.join(SUPPORTED_EXTENSIONS)}"
            )

        if not book.words:
            raise ParseError("This file contains no readable text.")
        return book

    # ------------------------------------------------------------------
    # Soup helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _make_soup(html, strip_nav=True):
        """Parse HTML, dropping non-prose elements.

        `strip_nav` is False when mining a document for navigation links,
        since an EPUB 3 contents page keeps its entries inside <nav>.
        """
        soup = BeautifulSoup(html, "html.parser")
        tags = _NON_PROSE_TAGS + ("nav",) if strip_nav else _NON_PROSE_TAGS
        for tag in soup(tags):
            tag.decompose()
        return soup

    @staticmethod
    def _heading_title(soup):
        for heading in soup.find_all(_HEADING_TAGS):
            text = _clean(heading.get_text(separator=" "))
            if text:
                return _truncate(text)
        return None

    @staticmethod
    def _extract(soup, wanted_ids=frozenset()):
        """Return (words, {element_id: word_offset}) for a document.

        Text and offsets come from a single walk so they cannot disagree: a
        contents entry pointing at '#page_53' resolves to a real word position
        even when the whole book is one document.
        """
        chunks = []
        char_positions = {}
        length = 0

        def emit(text):
            nonlocal length
            chunks.append(text)
            length += len(text)

        def visit(node):
            if isinstance(node, NavigableString):
                # Comments, doctypes and the XML prolog are NavigableString
                # subclasses; they are markup, not words.
                if not isinstance(node, _NON_TEXT_STRINGS):
                    emit(str(node))
                return
            if not isinstance(node, Tag):
                return

            is_block = node.name in _BLOCK_TAGS
            if is_block:
                emit("\n")

            node_id = node.get("id")
            if node_id and node_id in wanted_ids and node_id not in char_positions:
                char_positions[node_id] = length

            for child in node.children:
                visit(child)

            if is_block:
                emit("\n")

        visit(soup)
        text = "".join(chunks)
        offsets = {
            node_id: len(text[:pos].split())
            for node_id, pos in char_positions.items()
        }
        return text.split(), offsets

    # ------------------------------------------------------------------
    # EPUB structure
    # ------------------------------------------------------------------

    @staticmethod
    def _spine_documents(source):
        """Document items in reading order.

        ``get_items()`` yields manifest order, which is not necessarily
        reading order, so chapters can come out shuffled. The spine is the
        authoritative sequence.
        """
        documents = []
        for idref, _linear in source.spine:
            item = source.get_item_with_id(idref)
            if item is None or item.get_type() != ebooklib.ITEM_DOCUMENT:
                continue
            documents.append(item)

        if not documents:
            log.warning("EPUB spine empty or unusable; falling back to manifest order.")
            documents = [
                item
                for item in source.get_items()
                if item.get_type() == ebooklib.ITEM_DOCUMENT
            ]
        return documents

    @staticmethod
    def _is_declared_nav(item):
        """EPUB 3 marks its contents document in the manifest."""
        if getattr(item, "is_navigation", False):
            return True
        return "nav" in (getattr(item, "properties", None) or [])

    @staticmethod
    def _classify(item, soup, spine_hrefs):
        """Sort a document into PROSE, CONTENTS or INDEX.

        CONTENTS is mined for chapter titles and skipped; INDEX is skipped
        outright (a back-of-book index read word by word is noise); PROSE is
        read.
        """
        if _TOC_FILENAME_RE.search(os.path.basename(item.file_name or "")):
            return CONTENTS

        heading = BookParser._heading_title(soup)
        if heading:
            if _TOC_HEADING_RE.match(heading):
                return CONTENTS
            if _INDEX_HEADING_RE.match(heading):
                return INDEX

        total_words = len(BookParser._extract(soup)[0])
        if not total_words:
            return PROSE

        targets = set()
        link_words = 0
        titles = []
        for anchor in soup.find_all("a", href=True):
            href = anchor["href"]
            if _is_external(href):
                continue
            target, _ = _split_href(href)
            if not target or target not in spine_hrefs:
                continue
            targets.add(target)
            title = _clean(anchor.get_text(separator=" "))
            titles.append(title)
            link_words += len(title.split())

        # Endnote pages are link-dense too, but point repeatedly back into a
        # handful of documents rather than fanning out across the book.
        if len(targets) < _TOC_MIN_DISTINCT_TARGETS:
            return PROSE
        if (link_words / total_words) < _TOC_MIN_LINK_WORD_RATIO:
            return PROSE

        numeric = sum(1 for t in titles if not t or _NUMERIC_TITLE_RE.match(t))
        if titles and (numeric / len(titles)) >= _INDEX_MIN_NUMERIC_RATIO:
            return INDEX
        return CONTENTS

    @staticmethod
    def _extract_toc_links(soup, spine_hrefs):
        """Ordered (title, target_file, fragment) triples from a contents page."""
        links = []
        for anchor in soup.find_all("a", href=True):
            href = anchor["href"]
            if _is_external(href):
                continue
            title = _clean(anchor.get_text(separator=" "))
            if not title:
                continue
            target, fragment = _split_href(href)
            if not target or target not in spine_hrefs:
                continue
            links.append((title, target, fragment))
        return links

    @staticmethod
    def _chapters_from_toc(toc_links, doc_starts, frag_offsets):
        """Resolve contents-page links into chapters at real word positions."""
        resolved = []
        for title, target, fragment in toc_links:
            if target not in doc_starts:
                continue  # points at a document we skipped
            index = doc_starts[target] + frag_offsets.get((target, fragment), 0)
            resolved.append((index, title))

        resolved.sort(key=lambda pair: pair[0])

        # A part title and its subtitle routinely point at the same spot
        # ('The 1st Law' / 'Make It Obvious'); fold them into one entry.
        chapters = []
        for index, title in resolved:
            if chapters and chapters[-1].start_index == index:
                merged = _truncate(chapters[-1].title + _TITLE_JOINER + title)
                chapters[-1] = Chapter(title=merged, start_index=index)
            else:
                chapters.append(Chapter(title=_truncate(title), start_index=index))
        return chapters

    @staticmethod
    def _find_content_start(words, chapters):
        """First chapter that looks like real body matter."""
        for i, chapter in enumerate(chapters):
            end = (chapters[i + 1].start_index
                   if i + 1 < len(chapters) else len(words))
            word_count = end - chapter.start_index
            if word_count < _MIN_BODY_WORDS:
                continue
            if chapter.title and _FRONT_MATTER_RE.match(chapter.title):
                continue
            return chapter.start_index
        return 0

    # ------------------------------------------------------------------
    # EPUB
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_epub(file_path):
        try:
            source = epub.read_epub(file_path)
        except Exception as e:
            raise ParseError(f"Could not read EPUB: {e}") from e

        documents = BookParser._spine_documents(source)
        spine_hrefs = {
            os.path.basename(item.file_name) for item in documents if item.file_name
        }

        # Pass 1: separate navigation from prose, mining the former for titles.
        reading = []          # (item, soup)
        toc_links = []
        skipped = {CONTENTS: 0, INDEX: 0}

        for item in documents:
            try:
                nav_soup = BookParser._make_soup(item.get_content(), strip_nav=False)
            except Exception as e:
                log.warning("Skipping unreadable EPUB section: %s", e)
                continue

            if BookParser._is_declared_nav(item):
                kind = CONTENTS
            else:
                kind = BookParser._classify(item, nav_soup, spine_hrefs)

            if kind == CONTENTS:
                toc_links.extend(BookParser._extract_toc_links(nav_soup, spine_hrefs))
                skipped[CONTENTS] += 1
                continue
            if kind == INDEX:
                skipped[INDEX] += 1
                continue

            reading.append((item, BookParser._make_soup(item.get_content())))

        # Pass 2: build the word stream and record where each document lands.
        wanted_by_doc = {}
        for _title, target, fragment in toc_links:
            if fragment:
                wanted_by_doc.setdefault(target, set()).add(fragment)

        words = []
        doc_starts = {}
        frag_offsets = {}
        heading_chapters = []
        doc_chapters = []

        for item, soup in reading:
            name = os.path.basename(item.file_name or "")
            section_words, offsets = BookParser._extract(
                soup, wanted_by_doc.get(name, frozenset()))
            if not section_words:
                continue

            start = len(words)
            doc_starts.setdefault(name, start)

            for frag, offset in offsets.items():
                frag_offsets[(name, frag)] = offset

            heading = BookParser._heading_title(soup)
            if heading:
                heading_chapters.append(Chapter(title=heading, start_index=start))
            doc_chapters.append(Chapter(
                title=heading or _truncate(" ".join(section_words[:8])),
                start_index=start))

            words.extend(section_words)

        # Pass 3: chapters, in descending order of trustworthiness -- the
        # book's own contents page, then its headings, then one per document.
        chapters = BookParser._chapters_from_toc(toc_links, doc_starts, frag_offsets)
        if len(chapters) < 2:
            chapters = heading_chapters
        if len(chapters) < 2:
            chapters = doc_chapters
        if not chapters and words:
            chapters = [Chapter(title="Beginning", start_index=0)]
        if chapters and chapters[0].start_index != 0:
            chapters.insert(0, Chapter(title="Beginning", start_index=0))

        log.info("Skipped %d contents and %d index document(s); "
                 "%d chapters found.",
                 skipped[CONTENTS], skipped[INDEX], len(chapters))

        return Book(words=words, chapters=chapters,
                    content_start=BookParser._find_content_start(words, chapters))

    # ------------------------------------------------------------------
    # HTML / TXT
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_html(file_path):
        try:
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                soup = BookParser._make_soup(f.read())
        except OSError as e:
            raise ParseError(f"Could not read file: {e}") from e

        words, _ = BookParser._extract(soup)
        title = (BookParser._heading_title(soup)
                 or os.path.splitext(os.path.basename(file_path))[0])
        return Book(words=words,
                    chapters=[Chapter(title=_truncate(title), start_index=0)],
                    content_start=0)

    @staticmethod
    def _parse_txt(file_path):
        try:
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                words = f.read().split()
        except OSError as e:
            raise ParseError(f"Could not read file: {e}") from e

        title = os.path.splitext(os.path.basename(file_path))[0]
        return Book(words=words,
                    chapters=[Chapter(title=_truncate(title), start_index=0)],
                    content_start=0)
