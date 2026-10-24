"""The normalized document model.

Every file, whatever its original format, ends up as one :class:`Document`.
The rest of the program (index, search, statistics, JSON persistence) only
ever sees this structure and never needs to know how the file was written.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, Optional

from .exceptions import EmptyDocumentError, IndexFormatError
from .text_utils import count_words, make_excerpt, normalize_text

MAX_TITLE_CHARS = 150
EXCERPT_CHARS = 200


@dataclass
class Document:
    """A document in the common representation used by the knowledge base.

    Attributes:
        path: Location of the source file, relative to the archive root and
            written with ``/`` separators.  It identifies the document.
        title: Single-line human-readable title.
        source_format: Name of the original format (``"txt"``, ``"md"``, ...).
        content: Normalized plain-text content, never empty.
        word_count: Number of words in ``content``.
        excerpt: Short single-line preview of ``content``.
        date: Document date as ``YYYY-MM-DD``, or ``None`` if not found.
        metadata: Free-form extras (encoding, size, warnings, CSV shape...).
    """

    path: str
    title: str
    source_format: str
    content: str
    word_count: int
    excerpt: str
    date: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def create(
        cls,
        path: str,
        title: str,
        source_format: str,
        content: str,
        date: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> "Document":
        """Build a valid document from raw pieces.

        This is the only place where ``word_count`` and ``excerpt`` are
        computed, so every document is guaranteed to be consistent.

        Raises:
            EmptyDocumentError: if ``content`` is empty after normalization.
        """
        normalized = normalize_text(content)
        if not normalized:
            raise EmptyDocumentError("File is empty or contains only whitespace")
        clean_title = " ".join(normalize_text(title).split())[:MAX_TITLE_CHARS]
        if date is not None:
            try:
                date_value = _check_iso_date(date)
            except ValueError:
                date_value = None
        else:
            date_value = None
        return cls(
            path=path,
            title=clean_title or path,
            source_format=source_format,
            content=normalized,
            word_count=count_words(normalized),
            excerpt=make_excerpt(normalized, EXCERPT_CHARS),
            date=date_value,
            metadata=dict(metadata or {}),
        )

    @property
    def file_name(self) -> str:
        """The last component of :attr:`path`."""
        return self.path.rsplit("/", 1)[-1]

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable dictionary."""
        return {
            "path": self.path,
            "title": self.title,
            "source_format": self.source_format,
            "date": self.date,
            "word_count": self.word_count,
            "excerpt": self.excerpt,
            "content": self.content,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Document":
        """Rebuild a document from :meth:`to_dict` output.

        Raises:
            IndexFormatError: if a field is missing or has the wrong type.
        """
        if not isinstance(data, dict):
            raise IndexFormatError("Each document entry must be a JSON object")
        text_fields = ("path", "title", "source_format", "excerpt", "content")
        for name in text_fields:
            if not isinstance(data.get(name), str):
                raise IndexFormatError(f"Document field '{name}' is missing or not text")
        word_count = data.get("word_count")
        if not isinstance(word_count, int) or isinstance(word_count, bool):
            raise IndexFormatError("Document field 'word_count' is missing or not an integer")
        doc_date = data.get("date")
        if doc_date is not None:
            try:
                doc_date = _check_iso_date(doc_date)
            except ValueError:
                raise IndexFormatError(f"Document field 'date' is not an ISO date: {doc_date!r}")
        metadata = data.get("metadata", {})
        if not isinstance(metadata, dict):
            raise IndexFormatError("Document field 'metadata' must be an object")
        return cls(
            path=data["path"],
            title=data["title"],
            source_format=data["source_format"],
            content=data["content"],
            word_count=word_count,
            excerpt=data["excerpt"],
            date=doc_date,
            metadata=dict(metadata),
        )


def _check_iso_date(value: Any) -> str:
    """Return ``value`` if it is a valid ISO date string, else raise ValueError."""
    if not isinstance(value, str):
        raise ValueError("date must be a string")
    date.fromisoformat(value)
    return value
