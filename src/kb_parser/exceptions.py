"""Custom exceptions for the knowledge base parser.

Every problem the program can anticipate has its own exception class, all
deriving from :class:`KnowledgeBaseError`.  Each class carries a short
``category`` label that is used to group skipped files in the final report.

The design rule is simple: *a failing file must never stop the other files*.
Readers raise these exceptions, and the index catches them, records the
reason and moves on.
"""

from __future__ import annotations


class KnowledgeBaseError(Exception):
    """Base class for every error raised on purpose by this package."""

    category = "knowledge_base_error"


class UnsupportedFormatError(KnowledgeBaseError):
    """The file extension is missing or no reader is registered for it."""

    category = "unsupported_format"


class UnreadableFileError(KnowledgeBaseError):
    """The file exists but cannot be opened or read (permissions, I/O, ...)."""

    category = "unreadable_file"


class FileTooLargeError(KnowledgeBaseError):
    """The file exceeds the maximum size a reader accepts."""

    category = "file_too_large"


class CorruptedDocumentError(KnowledgeBaseError):
    """The content is binary, badly encoded or structurally malformed."""

    category = "corrupted_content"


class EmptyDocumentError(KnowledgeBaseError):
    """The file has no usable content once it has been normalized."""

    category = "empty_content"


class DocumentNotFoundError(KnowledgeBaseError):
    """A document was requested from the index but is not in it."""

    category = "document_not_found"


class IndexFileError(KnowledgeBaseError):
    """The index file could not be written or read from disk."""

    category = "index_file_error"


class IndexFormatError(KnowledgeBaseError):
    """The index file was read, but its JSON structure is not valid."""

    category = "index_format_error"
