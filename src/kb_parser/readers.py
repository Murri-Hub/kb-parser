"""Format readers: one class per file format.

How it works
------------
:class:`BaseReader` implements everything that is common to all formats
(size check, reading bytes, decoding, normalization, building the
:class:`~kb_parser.document.Document`).  A concrete reader only implements
:meth:`BaseReader.parse`, a small translation from raw text to
``(title, date, body, metadata)``.

Readers register themselves automatically when the class is defined, so
**adding a new format means writing one new class** and nothing else: the
index and the command line pick it up through the registry.

Example::

    class LogReader(BaseReader):
        format_name = "log"
        extensions = (".log",)

        def parse(self, text, path):
            return ParsedContent(body=text)
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Type

from .document import Document
from .exceptions import (
    CorruptedDocumentError,
    EmptyDocumentError,
    FileTooLargeError,
    KnowledgeBaseError,
    UnreadableFileError,
    UnsupportedFormatError,
)
from .text_utils import fold_text, parse_date

DEFAULT_MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MiB
MAX_CONTROL_CHAR_RATIO = 0.05
TITLE_LABELS = ("titolo", "title", "oggetto", "subject")
DATE_LABELS = ("data", "date")
MAX_TITLE_LINE = 100
LABEL_SEARCH_LINES = 20


@dataclass
class ParsedContent:
    """What a reader's :meth:`~BaseReader.parse` returns.

    Attributes:
        title: Title found in the file, or ``None`` to fall back on the file name.
        date: ISO date found in the file, or ``None``.
        body: Plain-text content (not yet normalized).
        metadata: Extra format-specific information to store with the document.
    """

    title: Optional[str] = None
    date: Optional[str] = None
    body: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def decode_bytes(raw: bytes) -> Tuple[str, str]:
    """Decode file bytes to text and report which encoding worked.

    UTF-8 (with or without BOM) is tried first, then UTF-16 when a BOM is
    present, then Windows-1252 as a fallback for old Western-European files.

    Returns:
        A ``(text, encoding_name)`` pair.

    Raises:
        CorruptedDocumentError: for binary data or undecodable bytes.
    """
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16"), "utf-16"
        except UnicodeDecodeError as exc:
            raise CorruptedDocumentError(f"Invalid UTF-16 data: {exc.reason}") from exc
    if b"\x00" in raw:
        raise CorruptedDocumentError("File contains NUL bytes: it looks like binary data")
    try:
        text, encoding = raw.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        try:
            text, encoding = raw.decode("cp1252"), "cp1252"
        except UnicodeDecodeError as exc:
            raise CorruptedDocumentError(
                "Bytes are not valid text in UTF-8 or Windows-1252"
            ) from exc
    if text:
        bad = sum(
            1
            for ch in text
            if unicodedata.category(ch) == "Cc" and ch not in "\n\r\t\x0b\x0c"
        )
        if bad / len(text) > MAX_CONTROL_CHAR_RATIO:
            raise CorruptedDocumentError(
                "Too many control characters: it does not look like text"
            )
    return text, encoding


def title_from_filename(path: Path) -> str:
    """Build a readable title from a file name (``my_notes-v2.txt`` -> ``My notes v2``)."""
    words = re.sub(r"[_\-\s]+", " ", path.stem).strip()
    return (words[:1].upper() + words[1:]) if words else path.name


_LABELLED_LINE = re.compile(r"^([^\W\d_]+)\s*:\s*(.*)$")


def _labelled_lines(text: str) -> List[Tuple[str, str]]:
    """Return ``(folded_label, value)`` for each ``Label: value`` line near the top.

    Leading Markdown decoration (``**``, ``>``, ``-``) is ignored, so
    ``**Data:** 3/5/2024`` is read like ``Data: 3/5/2024``.
    """
    found = []
    for line in text.split("\n")[:LABEL_SEARCH_LINES]:
        match = _LABELLED_LINE.match(line.strip().lstrip("*_>#- \t"))
        if match:
            found.append((fold_text(match.group(1)), match.group(2).strip("*_ \t")))
    return found


def find_labelled_value(text: str, labels: Tuple[str, ...]) -> Optional[str]:
    """Return the value of the first non-empty line labelled with one of ``labels``."""
    wanted = {fold_text(label) for label in labels}
    for label, value in _labelled_lines(text):
        if label in wanted and value:
            return value
    return None


def find_labelled_date(text: str) -> Optional[str]:
    """Return the first valid date found in a ``Date:`` / ``Data:`` line."""
    wanted = {fold_text(label) for label in DATE_LABELS}
    for label, value in _labelled_lines(text):
        if label in wanted:
            iso = parse_date(value)
            if iso:
                return iso
    return None


# ---------------------------------------------------------------------------
# Base class and registry
# ---------------------------------------------------------------------------


class BaseReader(ABC):
    """Abstract base class of every format reader.

    Subclasses must define the class attributes ``format_name`` and
    ``extensions`` and implement :meth:`parse`.  They are registered
    automatically by extension when the class statement runs.
    """

    format_name: str = ""
    extensions: Tuple[str, ...] = ()
    max_file_size: int = DEFAULT_MAX_FILE_SIZE

    _registry: Dict[str, Type["BaseReader"]] = {}

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """Register the subclass for each extension it declares itself."""
        super().__init_subclass__(**kwargs)
        own_extensions = cls.__dict__.get("extensions")
        if not own_extensions:
            return  # intermediate abstract class: nothing to register
        if not cls.__dict__.get("format_name"):
            raise TypeError(f"{cls.__name__} must define 'format_name'")
        for extension in own_extensions:
            key = extension.lower()
            if not key.startswith(".") or len(key) < 2:
                raise ValueError(f"Invalid extension {extension!r} in {cls.__name__}")
            existing = BaseReader._registry.get(key)
            # Re-running a class cell in a notebook (or reloading a module)
            # defines "the same" class again: let it replace the old one.
            redefined = existing is not None and (
                existing.__module__, existing.__qualname__
            ) == (cls.__module__, cls.__qualname__)
            if existing is not None and existing is not cls and not redefined:
                raise ValueError(
                    f"Extension {key!r} is already handled by {existing.__name__}"
                )
            BaseReader._registry[key] = cls

    # -- registry API --------------------------------------------------------

    @classmethod
    def for_path(cls, path: Path) -> "BaseReader":
        """Return a reader instance able to read ``path``.

        Raises:
            UnsupportedFormatError: if the extension is missing or unknown.
        """
        suffix = Path(path).suffix.lower()
        if not suffix:
            raise UnsupportedFormatError("File has no extension, cannot detect its format")
        reader_class = cls._registry.get(suffix)
        if reader_class is None:
            supported = ", ".join(cls.supported_extensions())
            raise UnsupportedFormatError(
                f"Unsupported file extension '{suffix}' (supported: {supported})"
            )
        return reader_class()

    @classmethod
    def supported_extensions(cls) -> List[str]:
        """Return the sorted list of registered extensions."""
        return sorted(cls._registry)

    @classmethod
    def unregister(cls, reader_class: Type["BaseReader"]) -> None:
        """Remove a reader class from the registry (mainly useful in tests)."""
        for key in [k for k, v in cls._registry.items() if v is reader_class]:
            del cls._registry[key]

    # -- reading -------------------------------------------------------------

    def read(self, path: Path, root: Optional[Path] = None) -> Document:
        """Read ``path`` and return it as a normalized :class:`Document`.

        Args:
            path: File to read.
            root: Archive root; the document path is stored relative to it.

        Raises:
            KnowledgeBaseError: (a subclass) if the file cannot be turned
                into a valid document.  The caller decides what to do.
        """
        path = Path(path)
        raw = self._load_bytes(path)
        text, encoding = decode_bytes(raw)
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        try:
            parsed = self.parse(text, path)
        except KnowledgeBaseError:
            raise
        except Exception as exc:  # a reader must never crash the whole run
            raise CorruptedDocumentError(
                f"Could not parse {self.format_name} content: {exc}"
            ) from exc

        metadata: Dict[str, Any] = {"encoding": encoding, "size_bytes": len(raw)}
        metadata.update(parsed.metadata)
        if encoding != "utf-8":
            metadata.setdefault("warnings", []).append(
                f"decoded as {encoding} because the file is not valid UTF-8"
            )

        doc_date = parsed.date
        if doc_date:
            metadata["date_source"] = "content"
        else:
            doc_date = parse_date(path.stem)
            if doc_date:
                metadata["date_source"] = "filename"

        return Document.create(
            path=self._relative_path(path, root),
            title=parsed.title or title_from_filename(path),
            source_format=self.format_name,
            content=parsed.body,
            date=doc_date,
            metadata=metadata,
        )

    @abstractmethod
    def parse(self, text: str, path: Path) -> ParsedContent:
        """Translate decoded ``text`` into a :class:`ParsedContent`.

        This is the only method a new format has to implement.  It receives
        text with ``\\n`` line breaks and may raise
        :class:`~kb_parser.exceptions.CorruptedDocumentError` or
        :class:`~kb_parser.exceptions.EmptyDocumentError`.
        """

    # -- internals -----------------------------------------------------------

    def _load_bytes(self, path: Path) -> bytes:
        """Read the raw bytes, translating OS errors into our own exceptions."""
        try:
            size = path.stat().st_size
        except OSError as exc:
            raise UnreadableFileError(f"Cannot access file: {exc.strerror or exc}") from exc
        if size > self.max_file_size:
            raise FileTooLargeError(
                f"File is {size / 1024 / 1024:.1f} MiB, "
                f"the limit is {self.max_file_size / 1024 / 1024:.0f} MiB"
            )
        try:
            return path.read_bytes()
        except OSError as exc:
            raise UnreadableFileError(f"Cannot read file: {exc.strerror or exc}") from exc

    @staticmethod
    def _relative_path(path: Path, root: Optional[Path]) -> str:
        """Return ``path`` relative to ``root`` with ``/`` separators."""
        if root is not None:
            try:
                return path.relative_to(root).as_posix()
            except ValueError:
                pass
        return path.as_posix()


# ---------------------------------------------------------------------------
# Concrete readers
# ---------------------------------------------------------------------------


class TextReader(BaseReader):
    """Plain text files (``.txt``).

    The title is a ``Titolo:`` / ``Title:`` / ``Oggetto:`` line if present,
    otherwise the first line when it is short enough to be a heading.  The
    date comes from a ``Data:`` / ``Date:`` line near the top.
    """

    format_name = "txt"
    extensions = (".txt",)

    def parse(self, text: str, path: Path) -> ParsedContent:
        """Extract title and date from the header of a plain-text file."""
        title = find_labelled_value(text, TITLE_LABELS)
        if not title:
            first = next((ln.strip() for ln in text.split("\n") if ln.strip()), "")
            looks_like_date_line = re.match(r"(?i)^(data|date)\s*:", first)
            if (
                first
                and len(first) <= MAX_TITLE_LINE
                and any(ch.isalnum() for ch in first)
                and not looks_like_date_line
            ):
                title = first
        return ParsedContent(title=title, date=find_labelled_date(text), body=text)


class MarkdownReader(BaseReader):
    """Markdown files (``.md``, ``.markdown``).

    Reads an optional ``---`` front matter block (``title:``, ``date:``),
    falls back to the first ``#`` heading for the title, and strips Markdown
    syntax so the content is plain text.
    """

    format_name = "md"
    extensions = (".md", ".markdown")

    _FRONT_MATTER_LINE = re.compile(r"^(?:[\w-]+\s*:.*|\s+\S.*|-\s.*|#.*)$")
    _KEY_VALUE = re.compile(r"^([\w-]+)\s*:\s*(.*)$")

    def parse(self, text: str, path: Path) -> ParsedContent:
        """Split front matter, find title and date, convert the body to text."""
        front, body, warnings = self._split_front_matter(text)
        title = front.get("title") or None
        if not title:
            heading = re.search(r"(?m)^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", body)
            if heading:
                title = _strip_inline(heading.group(1)).strip()
        doc_date = None
        for key in ("date", "data"):
            if front.get(key):
                doc_date = parse_date(front[key])
                if doc_date:
                    break
        if not doc_date:
            doc_date = find_labelled_date(body)
        metadata: Dict[str, Any] = {}
        if front:
            metadata["front_matter_keys"] = sorted(front)
        if warnings:
            metadata["warnings"] = warnings
        return ParsedContent(
            title=title, date=doc_date, body=_markdown_to_text(body), metadata=metadata
        )

    def _split_front_matter(self, text: str) -> Tuple[Dict[str, str], str, List[str]]:
        """Return ``(front_matter_dict, body, warnings)``.

        A block that opens with ``---`` but never closes is *not* an error:
        the file is kept as regular content and a warning is recorded.
        """
        lines = text.split("\n")
        if not lines or lines[0].strip() != "---":
            return {}, text, []
        closing = next(
            (i for i in range(1, len(lines)) if lines[i].strip() in ("---", "...")), None
        )
        if closing is None:
            return {}, text, ["front matter opened with '---' but never closed; kept as content"]
        block = [ln for ln in lines[1:closing] if ln.strip()]
        pairs = [self._KEY_VALUE.match(ln) for ln in block]
        if not any(pairs) or not all(self._FRONT_MATTER_LINE.match(ln) for ln in block):
            return {}, text, []  # just a horizontal rule, not front matter
        front = {
            m.group(1).lower(): m.group(2).strip().strip("'\"")
            for m in pairs
            if m is not None
        }
        return front, "\n".join(lines[closing + 1:]), []


class CsvReader(BaseReader):
    """CSV files (``.csv``) with automatic delimiter detection.

    The first row is the header.  Each following row becomes a line of
    ``column: value`` pairs, which keeps the content searchable.  Rows with
    the wrong number of fields are kept (never dropped silently) and
    counted in the metadata.  A file with only a header, or with unbalanced
    quotes, is rejected.
    """

    format_name = "csv"
    extensions = (".csv",)

    _DELIMITERS = ",;\t|"
    _DATE_HEADER_WORDS = {"data", "date", "datetime", "timestamp"}

    def parse(self, text: str, path: Path) -> ParsedContent:
        """Turn tabular rows into searchable ``column: value`` lines."""
        delimiter = self._detect_delimiter(text)
        try:
            reader = csv.reader(
                io.StringIO(text, newline=""),
                delimiter=delimiter,
                skipinitialspace=True,
                strict=True,
            )
            rows = [[cell.strip() for cell in row] for row in reader]
        except csv.Error as exc:
            raise CorruptedDocumentError(f"Malformed CSV: {exc}") from exc
        rows = [row for row in rows if any(row)]
        if not rows:
            raise EmptyDocumentError("CSV file contains no rows")
        if len(rows) == 1:
            raise EmptyDocumentError("CSV file contains a header but no data rows")

        header = [name or f"column_{i}" for i, name in enumerate(rows[0], start=1)]
        date_columns = [i for i, name in enumerate(header) if self._is_date_header(name)]
        lines: List[str] = []
        dates: List[str] = []
        irregular = 0
        for row in rows[1:]:
            if len(row) != len(header):
                irregular += 1
            cells = []
            for i, value in enumerate(row):
                if value:
                    label = header[i] if i < len(header) else f"column_{i + 1}"
                    cells.append(f"{label}: {value}")
            lines.append(" | ".join(cells))
            for i in date_columns:
                if i < len(row):
                    iso = parse_date(row[i])
                    if iso:
                        dates.append(iso)

        metadata: Dict[str, Any] = {
            "delimiter": delimiter,
            "columns": len(header),
            "rows": len(rows) - 1,
        }
        if irregular:
            metadata["irregular_rows"] = irregular
            metadata["warnings"] = [f"{irregular} row(s) with an unexpected number of fields"]
        body = "Columns: " + ", ".join(header) + "\n" + "\n".join(lines)
        return ParsedContent(
            title=None, date=max(dates) if dates else None, body=body, metadata=metadata
        )

    def _detect_delimiter(self, text: str) -> str:
        """Pick the delimiter that splits the first lines most consistently."""
        sample = [ln for ln in text.split("\n") if ln.strip()][:20]
        best, best_score = ",", (0, 0)
        for delimiter in self._DELIMITERS:
            counts = []
            for line in sample:
                try:
                    counts.append(len(next(csv.reader([line], delimiter=delimiter))))
                except (csv.Error, StopIteration):
                    counts.append(0)
            if not counts:
                continue
            width, frequency = Counter(counts).most_common(1)[0]
            score = (frequency, width) if width > 1 else (0, 0)
            if score > best_score:
                best, best_score = delimiter, score
        return best

    def _is_date_header(self, name: str) -> bool:
        """True if a column name looks like a date column (``data_acquisto``)."""
        words = re.split(r"[^a-z0-9]+", fold_text(name))
        return any(word in self._DATE_HEADER_WORDS for word in words)


# ---------------------------------------------------------------------------
# Markdown helpers
# ---------------------------------------------------------------------------

_HORIZONTAL_RULE = re.compile(r"(?:-\s*){3,}|(?:\*\s*){3,}|(?:_\s*){3,}|=+")
_TABLE_SEPARATOR = re.compile(r"\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?")


def _strip_inline(line: str) -> str:
    """Remove inline Markdown syntax (links, emphasis, code, HTML tags)."""
    line = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", line)
    line = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line)
    line = re.sub(r"`([^`]*)`", r"\1", line)
    line = re.sub(r"(\*\*|__)(.+?)\1", r"\2", line)
    line = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", line)
    line = re.sub(r"(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)", r"\1", line)
    line = re.sub(r"~~(.+?)~~", r"\1", line)
    line = re.sub(r"</?[A-Za-z][^>\n]*>", "", line)
    return line


def _markdown_to_text(markdown: str) -> str:
    """Convert Markdown to plain text, keeping the words and dropping the syntax."""
    markdown = re.sub(r"<!--.*?-->", "", markdown, flags=re.DOTALL)
    output: List[str] = []
    in_fence = False
    for line in markdown.split("\n"):
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if in_fence:
            output.append(line)
            continue
        if _HORIZONTAL_RULE.fullmatch(stripped) or _TABLE_SEPARATOR.fullmatch(stripped):
            continue
        line = re.sub(r"^\s{0,3}#{1,6}\s+", "", line)
        line = re.sub(r"\s+#+\s*$", "", line)
        line = re.sub(r"^\s{0,3}>\s?", "", line)
        line = re.sub(r"^\s*[-*+]\s+", "", line)
        output.append(_strip_inline(line))
    return "\n".join(output)
