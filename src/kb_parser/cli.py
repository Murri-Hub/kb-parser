"""Command-line interface.

This is the outermost layer: it imports the index and the model, and nothing
imports it.  Every command prints plain text and returns an exit code, so
:func:`main` can be called from tests and notebooks as well as from a shell.

Commands::

    kb-parser build ARCHIVE_DIR [-o INDEX]
    kb-parser list [-i INDEX] [--sort KEY]
    kb-parser search KEYWORD... [-i INDEX] [--scope SCOPE] [--format FMT]
    kb-parser filter FORMAT [-i INDEX]
    kb-parser stats [-i INDEX]
    kb-parser skipped [-i INDEX]
    kb-parser show PATH [-i INDEX]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import List, Optional, Sequence

from . import __version__
from .document import Document
from .exceptions import KnowledgeBaseError
from .index import SEARCH_SCOPES, SORT_KEYS, KnowledgeBase

DEFAULT_INDEX = "kb_index.json"


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser with all sub-commands."""
    parser = argparse.ArgumentParser(
        prog="kb-parser",
        description="Parse a folder of documents into a searchable knowledge base index.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def add_index_option(sub: argparse.ArgumentParser) -> None:
        sub.add_argument(
            "-i", "--index", default=DEFAULT_INDEX, metavar="FILE",
            help=f"index file to read (default: {DEFAULT_INDEX})",
        )

    build = commands.add_parser("build", help="parse a folder and save the index as JSON")
    build.add_argument("directory", help="folder containing the documents")
    build.add_argument("-o", "--output", default=DEFAULT_INDEX, metavar="FILE",
                       help=f"where to save the index (default: {DEFAULT_INDEX})")
    build.add_argument("--no-recursive", action="store_true", help="do not descend into subfolders")
    build.add_argument("-q", "--quiet", action="store_true",
                       help="do not print a warning for each skipped file")

    listing = commands.add_parser("list", help="list all documents")
    add_index_option(listing)
    listing.add_argument("--sort", choices=SORT_KEYS, default="path", help="sort key (default: path)")
    listing.add_argument("--reverse", action="store_true", help="reverse the order")

    search = commands.add_parser("search", help="search by keyword in title and/or content")
    search.add_argument("keywords", nargs="+", help="one or more words; all must match")
    add_index_option(search)
    search.add_argument("--scope", choices=SEARCH_SCOPES, default="all",
                        help="where to search (default: all)")
    search.add_argument("--format", dest="source_format", help="only search this format")
    search.add_argument("--limit", type=int, help="maximum number of results")

    filtering = commands.add_parser("filter", help="list the documents of one format")
    filtering.add_argument("format", help="format name, for example txt, md or csv")
    add_index_option(filtering)

    stats = commands.add_parser("stats", help="show summary statistics")
    add_index_option(stats)
    stats.add_argument("--top", type=int, default=5, help="how many longest documents to show")

    skipped = commands.add_parser("skipped", help="show the files that were skipped and why")
    add_index_option(skipped)

    show = commands.add_parser("show", help="show one document in detail")
    show.add_argument("path", help="document path as printed by 'list'")
    add_index_option(show)
    show.add_argument("--full", action="store_true", help="print the whole content")

    return parser


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------


def _shorten(text: str, width: int) -> str:
    """Cut ``text`` to ``width`` characters, adding ``...`` if needed."""
    return text if len(text) <= width else text[: width - 3] + "..."


def _print_table(headers: Sequence[str], rows: List[Sequence[str]]) -> None:
    """Print rows as a left-aligned text table."""
    widths = [max(len(str(c)) for c in col) for col in zip(headers, *rows)] if rows else [len(h) for h in headers]
    line = "  ".join(f"{{:<{w}}}" for w in widths)
    print(line.format(*headers))
    print(line.format(*("-" * w for w in widths)))
    for row in rows:
        print(line.format(*row))


def _print_documents(documents: List[Document]) -> None:
    """Print a document listing as a table."""
    if not documents:
        print("No documents.")
        return
    rows = [
        (d.path, d.source_format, d.date or "-", str(d.word_count), _shorten(d.title, 45))
        for d in documents
    ]
    _print_table(("PATH", "FORMAT", "DATE", "WORDS", "TITLE"), rows)
    print(f"\n{len(documents)} document(s)")


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def _cmd_build(args: argparse.Namespace) -> int:
    kb = KnowledgeBase()
    report = kb.ingest_directory(Path(args.directory), recursive=not args.no_recursive)
    kb.save(Path(args.output))
    print(report.format_summary())
    print(f"\nIndex saved to {args.output}")
    return 0


def _cmd_list(args: argparse.Namespace, kb: KnowledgeBase) -> int:
    _print_documents(kb.list_documents(sort_by=args.sort, reverse=args.reverse))
    return 0


def _cmd_search(args: argparse.Namespace, kb: KnowledgeBase) -> int:
    query = " ".join(args.keywords)
    hits = kb.search(query, scope=args.scope, source_format=args.source_format, limit=args.limit)
    if not hits:
        print(f"No documents match '{query}'.")
        return 0
    for hit in hits:
        doc = hit.document
        print(f"[{hit.score:>3}] {doc.path}  ({doc.source_format})")
        print(f"      {_shorten(doc.title, 80)}")
        print(f"      {_shorten(hit.snippet, 110)}")
    print(f"\n{len(hits)} result(s) for '{query}'")
    return 0


def _cmd_filter(args: argparse.Namespace, kb: KnowledgeBase) -> int:
    documents = kb.filter_by_format(args.format)
    if not documents:
        print(f"No documents with format '{args.format}'. Available: {', '.join(kb.formats()) or 'none'}")
        return 0
    _print_documents(documents)
    return 0


def _cmd_stats(args: argparse.Namespace, kb: KnowledgeBase) -> int:
    stats = kb.statistics(top=args.top)
    print("Knowledge base statistics")
    print("-------------------------")
    print(f"Documents        : {stats['total_documents']}")
    print(f"Total words      : {stats['total_words']}")
    print(f"Average words    : {stats['average_words']}")
    if stats["date_range"]:
        print(f"Dated documents  : {stats['documents_with_date']} "
              f"({stats['date_range'][0]} -> {stats['date_range'][1]})")
    else:
        print("Dated documents  : 0")
    print(f"With warnings    : {stats['documents_with_warnings']}")
    print(f"Skipped files    : {stats['skipped_files']}")
    print("\nDocuments by format:")
    for fmt, count in stats["documents_by_format"].items():
        print(f"  {fmt:<6} {count:>3} documents, {stats['words_by_format'][fmt]:>7} words")
    print(f"\nLongest {len(stats['longest_documents'])} documents:")
    for item in stats["longest_documents"]:
        print(f"  {item['word_count']:>7} words  {item['path']}")
    if stats["skipped_by_category"]:
        print("\nSkipped by reason:")
        for category, count in stats["skipped_by_category"].items():
            print(f"  {category:<20} {count}")
    return 0


def _cmd_skipped(args: argparse.Namespace, kb: KnowledgeBase) -> int:
    print(kb.ingestion_report().format_summary())
    return 0


def _cmd_show(args: argparse.Namespace, kb: KnowledgeBase) -> int:
    doc = kb.get(args.path)
    print(f"Path     : {doc.path}")
    print(f"Title    : {doc.title}")
    print(f"Format   : {doc.source_format}")
    print(f"Date     : {doc.date or '-'}")
    print(f"Words    : {doc.word_count}")
    for key, value in doc.metadata.items():
        print(f"{key:<9}: {value}")
    print(f"\nExcerpt  : {doc.excerpt}")
    content = doc.content if args.full else _shorten(doc.content, 600)
    print(f"\n--- content{'' if args.full else ' (first 600 characters, use --full for all)'} ---")
    print(content)
    return 0


_INDEX_COMMANDS = {
    "list": _cmd_list,
    "search": _cmd_search,
    "filter": _cmd_filter,
    "stats": _cmd_stats,
    "skipped": _cmd_skipped,
    "show": _cmd_show,
}


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the command line interface and return the process exit code.

    Returns ``0`` on success, ``1`` when a :class:`KnowledgeBaseError` or an
    invalid argument stops the command, and ``2`` for usage errors
    (reported by :mod:`argparse`).
    """
    for stream in (sys.stdout, sys.stderr):  # never crash on unusual characters
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("[SKIP] %(message)s"))
    package_logger = logging.getLogger("kb_parser")
    previous_level = package_logger.level
    package_logger.addHandler(handler)
    package_logger.setLevel(logging.ERROR if getattr(args, "quiet", False) else logging.WARNING)
    try:
        if args.command == "build":
            return _cmd_build(args)
        index_path = Path(args.index)
        if not index_path.exists():
            print(f"error: index file '{index_path}' not found. "
                  f"Create it first with: kb-parser build <directory>", file=sys.stderr)
            return 1
        kb = KnowledgeBase.load(index_path)
        return _INDEX_COMMANDS[args.command](args, kb)
    except (KnowledgeBaseError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:  # leave the logging configuration as we found it
        package_logger.removeHandler(handler)
        package_logger.setLevel(previous_level)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
