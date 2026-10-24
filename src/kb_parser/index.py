"""The knowledge base index.

:class:`KnowledgeBase` keeps normalized documents in a dictionary keyed by
path and offers listing, keyword search, format filtering and statistics.
It also remembers every file that had to be skipped, with the reason, and
can save and reload everything as readable JSON without re-parsing.

This module depends on the document model and on the reader registry, but
knows nothing about the command line.
"""

from __future__ import annotations

import json
import logging
import os
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from .document import Document
from .exceptions import (
    DocumentNotFoundError,
    IndexFileError,
    IndexFormatError,
    KnowledgeBaseError,
    UnreadableFileError,
)
from .readers import BaseReader
from .text_utils import fold_text, make_snippet

logger = logging.getLogger(__name__)

SEARCH_SCOPES = ("all", "title", "content")
SORT_KEYS = ("path", "title", "date", "words", "format")
TITLE_MATCH_WEIGHT = 5


@dataclass
class SkippedFile:
    """A file that was not added to the index, and why.

    Attributes:
        path: Path relative to the archive root.
        category: Short label of the problem (``"empty_content"``, ...).
        reason: Human-readable explanation.
    """

    path: str
    category: str
    reason: str

    def to_dict(self) -> Dict[str, str]:
        """Return a JSON-serializable dictionary."""
        return {"path": self.path, "category": self.category, "reason": self.reason}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SkippedFile":
        """Rebuild from :meth:`to_dict` output, validating the fields."""
        if not isinstance(data, dict) or not all(
            isinstance(data.get(k), str) for k in ("path", "category", "reason")
        ):
            raise IndexFormatError("Each skipped-file entry needs text fields path, category, reason")
        return cls(data["path"], data["category"], data["reason"])


@dataclass
class SearchHit:
    """One search result.

    Attributes:
        document: The matching document.
        score: Relevance; title occurrences weigh more than content ones.
        title_matches: Occurrences of the search terms in the title.
        content_matches: Occurrences of the search terms in the content.
        snippet: A short piece of content around the first match.
    """

    document: Document
    score: int
    title_matches: int
    content_matches: int
    snippet: str = ""


@dataclass
class IngestionReport:
    """Outcome of an ingestion: how many files worked and why the others did not."""

    processed: int
    skipped: List[SkippedFile] = field(default_factory=list)

    @property
    def skipped_count(self) -> int:
        """Number of skipped files."""
        return len(self.skipped)

    @property
    def total_files(self) -> int:
        """Processed plus skipped files."""
        return self.processed + self.skipped_count

    def skipped_by_category(self) -> Dict[str, int]:
        """Count skipped files per problem category, most frequent first."""
        counts = Counter(item.category for item in self.skipped)
        return dict(counts.most_common())

    def format_summary(self) -> str:
        """Return the final human-readable summary."""
        lines = [
            "Ingestion summary",
            "-----------------",
            f"Files found        : {self.total_files}",
            f"Documents processed: {self.processed}",
            f"Documents skipped  : {self.skipped_count}",
        ]
        if self.skipped:
            lines.append("")
            lines.append("Skipped by reason:")
            for category, count in self.skipped_by_category().items():
                lines.append(f"  {category:<20} {count}")
            lines.append("")
            lines.append("Skipped files:")
            for item in self.skipped:
                lines.append(f"  - {item.path}: {item.reason}")
        return "\n".join(lines)


class KnowledgeBase:
    """An in-memory index of normalized documents.

    Documents live in a dictionary keyed by their relative path, so lookups
    are direct and insertion order is preserved.  Everything that can be
    saved is plain lists and dictionaries.
    """

    FORMAT_VERSION = 1

    def __init__(self, root: Optional[str] = None) -> None:
        """Create an empty knowledge base; ``root`` is the archive directory, if any."""
        self.root = root
        self._documents: Dict[str, Document] = {}
        self._skipped: Dict[str, SkippedFile] = {}
        self._folded_cache: Dict[str, tuple] = {}

    # -- container protocol --------------------------------------------------

    def __len__(self) -> int:
        """Number of documents in the index."""
        return len(self._documents)

    def __iter__(self) -> Iterator[Document]:
        """Iterate over documents in insertion order."""
        return iter(self._documents.values())

    def __contains__(self, path: object) -> bool:
        """True if a document with this path is indexed."""
        return path in self._documents

    @property
    def documents(self) -> List[Document]:
        """All documents, in insertion order."""
        return list(self._documents.values())

    @property
    def skipped(self) -> List[SkippedFile]:
        """All skipped files recorded so far."""
        return list(self._skipped.values())

    # -- building ------------------------------------------------------------

    def add_document(self, document: Document) -> None:
        """Add a document, replacing any existing one with the same path."""
        self._documents[document.path] = document
        self._folded_cache.pop(document.path, None)
        self._skipped.pop(document.path, None)

    def ingest_directory(self, directory: Path, recursive: bool = True) -> IngestionReport:
        """Read every file under ``directory`` and index what can be read.

        Hidden files and folders (names starting with ``.``) are ignored.
        A file that cannot be turned into a document is recorded in
        :attr:`skipped` and logged as a warning, and processing continues.

        Args:
            directory: The archive folder.
            recursive: Whether to descend into subfolders.

        Returns:
            A report covering this ingestion run.

        Raises:
            UnreadableFileError: if ``directory`` is not a readable folder.
        """
        directory = Path(directory)
        if not directory.is_dir():
            raise UnreadableFileError(f"'{directory}' is not a directory")
        self.root = str(directory)

        processed = 0
        run_skipped: List[SkippedFile] = []

        def record_skip(relative: str, category: str, reason: str) -> None:
            item = SkippedFile(relative, category, reason)
            self._skipped[relative] = item
            run_skipped.append(item)
            logger.warning("Skipped %s: %s", relative, reason)

        def on_walk_error(error: OSError) -> None:
            name = getattr(error, "filename", None) or str(directory)
            record_skip(
                _relative(Path(name), directory),
                UnreadableFileError.category,
                f"Cannot list folder: {error.strerror or error}",
            )

        for path in self._iter_files(directory, recursive, on_walk_error):
            relative = _relative(path, directory)
            try:
                reader = BaseReader.for_path(path)
                document = reader.read(path, root=directory)
            except KnowledgeBaseError as exc:
                record_skip(relative, exc.category, str(exc))
            except Exception as exc:  # last line of defence: never stop the run
                logger.exception("Unexpected error while reading %s", relative)
                record_skip(relative, "unexpected_error", f"{type(exc).__name__}: {exc}")
            else:
                self.add_document(document)
                processed += 1
        return IngestionReport(processed=processed, skipped=run_skipped)

    @staticmethod
    def _iter_files(directory: Path, recursive: bool, on_error: Any) -> Iterator[Path]:
        """Yield visible files in a stable order, surviving unreadable folders."""
        for current, dirnames, filenames in os.walk(directory, onerror=on_error):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
            if not recursive:
                dirnames[:] = []
            for name in sorted(filenames):
                if not name.startswith("."):
                    yield Path(current) / name

    def ingestion_report(self) -> IngestionReport:
        """Build a report from the current state (works after reloading from JSON)."""
        return IngestionReport(processed=len(self), skipped=self.skipped)

    # -- querying ------------------------------------------------------------

    def get(self, path: str) -> Document:
        """Return the document with this path.

        Raises:
            DocumentNotFoundError: if there is no such document.
        """
        try:
            return self._documents[path]
        except KeyError:
            raise DocumentNotFoundError(f"No document with path '{path}'") from None

    def formats(self) -> List[str]:
        """Return the sorted list of source formats present in the index."""
        return sorted({doc.source_format for doc in self})

    def list_documents(self, sort_by: str = "path", reverse: bool = False) -> List[Document]:
        """Return all documents sorted by ``path``, ``title``, ``date``, ``words`` or ``format``.

        Documents without a date are always placed last when sorting by date.

        Raises:
            ValueError: if ``sort_by`` is not a known key.
        """
        if sort_by not in SORT_KEYS:
            raise ValueError(f"sort_by must be one of {', '.join(SORT_KEYS)}")
        docs = self.documents
        if sort_by == "date":
            dated = sorted((d for d in docs if d.date), key=lambda d: (d.date, d.path), reverse=reverse)
            return dated + sorted((d for d in docs if not d.date), key=lambda d: d.path)
        keys = {
            "path": lambda d: d.path,
            "title": lambda d: (fold_text(d.title), d.path),
            "words": lambda d: (d.word_count, d.path),
            "format": lambda d: (d.source_format, d.path),
        }
        return sorted(docs, key=keys[sort_by], reverse=reverse)

    def filter_by_format(self, source_format: str) -> List[Document]:
        """Return the documents whose source format is ``source_format`` (case-insensitive)."""
        wanted = source_format.lower().lstrip(".")
        return [doc for doc in self.list_documents() if doc.source_format == wanted]

    def search(
        self,
        query: str,
        scope: str = "all",
        source_format: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[SearchHit]:
        """Search documents by keyword.

        The match ignores case and accents (``perche`` finds ``perché``) and
        works on substrings.  With several words, *all* of them must be
        found in the searched fields.  Results are ranked by relevance.

        Args:
            query: One or more keywords.
            scope: ``"title"``, ``"content"`` or ``"all"`` (title and content).
            source_format: Restrict the search to one format.
            limit: Maximum number of results.

        Raises:
            ValueError: for an empty query or an unknown scope.
        """
        terms = fold_text(query).split()
        if not terms:
            raise ValueError("Search query is empty")
        if scope not in SEARCH_SCOPES:
            raise ValueError(f"scope must be one of {', '.join(SEARCH_SCOPES)}")
        use_title = scope in ("all", "title")
        use_content = scope in ("all", "content")

        hits: List[SearchHit] = []
        for doc in self.list_documents():
            if source_format and doc.source_format != source_format.lower().lstrip("."):
                continue
            folded_title, folded_content = self._folded(doc)
            per_term_title = [folded_title.count(t) if use_title else 0 for t in terms]
            per_term_content = [folded_content.count(t) if use_content else 0 for t in terms]
            if not all(t + c > 0 for t, c in zip(per_term_title, per_term_content)):
                continue
            title_matches, content_matches = sum(per_term_title), sum(per_term_content)
            snippet = ""
            if content_matches:
                first = min(folded_content.find(t) for t, c in zip(terms, per_term_content) if c)
                snippet = make_snippet(doc.content, first)
            hits.append(
                SearchHit(
                    document=doc,
                    score=title_matches * TITLE_MATCH_WEIGHT + content_matches,
                    title_matches=title_matches,
                    content_matches=content_matches,
                    snippet=snippet or doc.excerpt,
                )
            )
        hits.sort(key=lambda h: (-h.score, h.document.path))
        return hits[:limit] if limit is not None else hits

    def _folded(self, document: Document) -> tuple:
        """Return (and cache) the accent-less lower-case title and content."""
        cached = self._folded_cache.get(document.path)
        if cached is None:
            cached = (fold_text(document.title), fold_text(document.content))
            self._folded_cache[document.path] = cached
        return cached

    def statistics(self, top: int = 5) -> Dict[str, Any]:
        """Return summary statistics about the archive.

        Args:
            top: How many longest/shortest documents to list.
        """
        docs = self.documents
        total_words = sum(d.word_count for d in docs)
        by_format = Counter(d.source_format for d in docs)
        words_by_format: Dict[str, int] = {}
        for doc in docs:
            words_by_format[doc.source_format] = words_by_format.get(doc.source_format, 0) + doc.word_count
        by_length = sorted(docs, key=lambda d: (-d.word_count, d.path))
        dates = sorted(d.date for d in docs if d.date)
        skipped = self.ingestion_report().skipped_by_category()

        def brief(doc: Document) -> Dict[str, Any]:
            return {"path": doc.path, "title": doc.title, "word_count": doc.word_count}

        return {
            "total_documents": len(docs),
            "total_words": total_words,
            "average_words": round(total_words / len(docs), 1) if docs else 0,
            "documents_by_format": dict(by_format.most_common()),
            "words_by_format": words_by_format,
            "longest_documents": [brief(d) for d in by_length[:top]],
            "shortest_documents": [brief(d) for d in reversed(by_length[-top:])] if docs else [],
            "documents_with_date": len(dates),
            "date_range": [dates[0], dates[-1]] if dates else None,
            "documents_with_warnings": sum(1 for d in docs if d.metadata.get("warnings")),
            "skipped_files": len(self._skipped),
            "skipped_by_category": skipped,
        }

    # -- persistence ---------------------------------------------------------

    def to_dict(self) -> Dict[str, Any]:
        """Return the whole index as a JSON-serializable dictionary."""
        return {
            "format_version": self.FORMAT_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "root": self.root,
            "documents": [doc.to_dict() for doc in self],
            "skipped": [item.to_dict() for item in self.skipped],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "KnowledgeBase":
        """Rebuild an index from :meth:`to_dict` output.

        Raises:
            IndexFormatError: if the structure or version is not valid.
        """
        if not isinstance(data, dict):
            raise IndexFormatError("The index file must contain a JSON object")
        if data.get("format_version") != cls.FORMAT_VERSION:
            raise IndexFormatError(
                f"Unsupported index version {data.get('format_version')!r} "
                f"(expected {cls.FORMAT_VERSION})"
            )
        documents, skipped = data.get("documents"), data.get("skipped", [])
        if not isinstance(documents, list) or not isinstance(skipped, list):
            raise IndexFormatError("'documents' and 'skipped' must be lists")
        root = data.get("root")
        if root is not None and not isinstance(root, str):
            raise IndexFormatError("'root' must be text or null")
        kb = cls(root=root)
        for entry in documents:
            kb.add_document(Document.from_dict(entry))
        for entry in skipped:
            item = SkippedFile.from_dict(entry)
            kb._skipped[item.path] = item
        return kb

    def save(self, path: Path) -> None:
        """Write the index to ``path`` as readable UTF-8 JSON.

        The file is written to a temporary name and then moved into place,
        so a crash never leaves a half-written index behind.

        Raises:
            IndexFileError: if the file cannot be written.
        """
        path = Path(path)
        temp = path.with_name(path.name + ".tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with temp.open("w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
            os.replace(temp, path)
        except OSError as exc:
            raise IndexFileError(f"Cannot write index to '{path}': {exc.strerror or exc}") from exc

    @classmethod
    def load(cls, path: Path) -> "KnowledgeBase":
        """Load an index saved with :meth:`save`, without re-parsing any source file.

        Raises:
            IndexFileError: if the file cannot be read.
            IndexFormatError: if its content is not a valid index.
        """
        path = Path(path)
        try:
            with path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except OSError as exc:
            raise IndexFileError(f"Cannot read index '{path}': {exc.strerror or exc}") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise IndexFormatError(f"Index file '{path}' is not valid JSON: {exc}") from exc
        return cls.from_dict(data)


def _relative(path: Path, directory: Path) -> str:
    """Return ``path`` relative to ``directory`` with ``/`` separators."""
    try:
        return path.relative_to(directory).as_posix()
    except ValueError:
        return path.as_posix()
