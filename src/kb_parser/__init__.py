"""kb-parser: turn a folder of mixed documents into a searchable knowledge base.

Typical use::

    from pathlib import Path
    from kb_parser import KnowledgeBase

    kb = KnowledgeBase()
    report = kb.ingest_directory(Path("sample_archive"))
    print(report.format_summary())
    kb.save(Path("kb_index.json"))
    hits = kb.search("backup")
"""

__version__ = "1.0.0"

from .document import Document
from .exceptions import (
    CorruptedDocumentError,
    DocumentNotFoundError,
    EmptyDocumentError,
    FileTooLargeError,
    IndexFileError,
    IndexFormatError,
    KnowledgeBaseError,
    UnreadableFileError,
    UnsupportedFormatError,
)
from .index import IngestionReport, KnowledgeBase, SearchHit, SkippedFile
from .readers import BaseReader, CsvReader, MarkdownReader, ParsedContent, TextReader

__all__ = [
    "BaseReader",
    "CorruptedDocumentError",
    "CsvReader",
    "Document",
    "DocumentNotFoundError",
    "EmptyDocumentError",
    "FileTooLargeError",
    "IndexFileError",
    "IndexFormatError",
    "IngestionReport",
    "KnowledgeBase",
    "KnowledgeBaseError",
    "MarkdownReader",
    "ParsedContent",
    "SearchHit",
    "SkippedFile",
    "TextReader",
    "UnreadableFileError",
    "UnsupportedFormatError",
    "__version__",
]
