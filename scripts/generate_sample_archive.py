"""Generate the ``sample_archive`` folder used to demo and test kb-parser.

This script contains no document text: not a title, not a sentence.  It contains
a *table of specifications* (``SPECS``: one row per file, saying which format,
where the date goes, which defect to apply) and a few *renderers* that turn
generated blocks into the syntax of each format (``Titolo:`` / ``Data:`` lines
for text, ``#`` ``**`` ``|`` for Markdown, columns for CSV).  Every word, name,
number and date comes from `Faker <https://faker.readthedocs.io>`_ in Italian.

The only strings that are not generated are the file names (they identify the
test cases, e.g. ``vuoto.txt``) and syntax constants: format labels, invisible
characters, a specimen of Unicode symbols.

Problem files are valid documents that are damaged on purpose (a closing quote
removed, the end of a front matter block dropped, rows cut short, text
re-encoded, invisible characters injected...); the ``damage`` column of the table
says which.  :func:`generate` returns a manifest that records what every file
is expected to be, so the tests can check the parser against it.

Run from the repository root::

    pip install faker                     # only needed to regenerate
    python scripts/generate_sample_archive.py
    python scripts/generate_sample_archive.py --output /tmp/other_archive --seed 7

The generators are seeded: with the same seed *and the same Faker version* the
files are identical, with a different Faker version the words may change.  The
archive committed in the repository is the reference one; regenerating it is
optional.  Files with the same names are overwritten, others are left alone.
"""

from __future__ import annotations

import argparse
import csv
import io
import random
import sys
import unicodedata
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import List, NamedTuple, Optional, Sequence, Set, Tuple, Union

try:
    from faker import Faker
except ImportError:  # pragma: no cover - friendly message instead of a traceback
    sys.exit("This script needs Faker. Install it with:  pip install faker")

DEFAULT_ROOT = Path(__file__).resolve().parent.parent / "sample_archive"
DEFAULT_SEED = 2024
DATE_RANGE = (date(2023, 1, 1), date(2024, 12, 31))

# --- syntax constants (not prose) -------------------------------------------
MONTHS_IT = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
             "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"]
DATE_STYLES = ("slash", "long", "iso", "front_matter", "filename")
DATE_HEADER_WORDS = {"data", "date", "datetime", "timestamp"}   # how the CSV reader spots a date column
ZERO_WIDTH, SOFT_HYPHEN, NBSP, BELL, BOM = "​", "­", " ", "\x07", "﻿"
UNICODE_SPECIMENS = "“ ” ’ – — … € £ © ™ ° 🚀 ✅ 📄 Борщ αβγ 日本語のメモ"
UNITS = ("€", "°C", "×", "—")                 # all exist in Windows-1252 but not in ASCII
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x01\x00"
PDF_SIGNATURE = b"%PDF-1.4\n"
CATEGORY_BY_DAMAGE = {"empty": "empty_content", "blank": "empty_content", "header_only": "empty_content",
                      "binary": "corrupted_content", "unclosed_quote": "corrupted_content",
                      "pdf": "unsupported_format", "unsupported": "unsupported_format"}


@dataclass(frozen=True)
class Spec:
    """One row of the table: what a file is, not what it says."""

    path: str                          # relative path; ``{iso}`` is replaced by the document date
    fmt: str = "txt"                   # renderer: "txt", "md" or "csv"
    date_in: Optional[str] = None      # one of DATE_STYLES, "column" (CSV) or None (no date)
    title: bool = True                 # False: no title line / heading
    blocks: Tuple[str, ...] = ()       # Markdown blocks, or "units" for text
    columns: Tuple[str, ...] = ()      # CSV column types (see ``ArchiveBuilder.cell``)
    delimiter: str = ","
    rows: int = 8                      # CSV data rows
    sections: int = 4                  # text sections
    paragraphs: int = 1                # paragraphs per text section
    sentences: int = 3                 # sentences per paragraph
    encoding: str = "utf-8"
    newline: str = "\n"
    bom: bool = False
    damage: Optional[str] = None       # None, or the defect to apply


SPECS = [
    # --- 15 healthy documents ---
    Spec("procedure/backup_server.txt", date_in="slash"),
    Spec("procedure/accesso_vpn_faq.md", "md", blocks=("inline", "bullets", "numbered", "quote", "rule")),
    Spec("procedure/linee_guida_sicurezza.md", "md", "front_matter", blocks=("bullets_star", "table", "inline")),
    Spec("verbali/verbale_riunione_{iso}.txt", date_in="long", sections=5, newline="\r\n"),
    Spec("verbali/nota_ferie_estive.txt", date_in="long", sections=2),
    Spec("verbali/note_release_{iso}.md", "md", "filename", blocks=("bullets", "fence", "inline")),
    Spec("verbali/appunti_senza_titolo.md", "md", title=False, blocks=("bullets",)),
    Spec("verbali/bozza_policy_smart_working.md", "md", "front_matter", blocks=("bullets",),
         damage="unclosed_front_matter"),
    Spec("schede_tecniche/scheda_stampante_reparto.txt", date_in="slash", blocks=("units",), encoding="cp1252"),
    Spec("schede_tecniche/inventario_hardware.csv", "csv", "column", rows=10,
         columns=("id", "word", "company", "word", "date", "word")),
    Spec("schede_tecniche/contatti_fornitori.csv", "csv", delimiter=";",
         columns=("company", "name", "phone", "email", "word", "sentence")),
    Spec("dati/registro_interventi.csv", "csv", "column", columns=("date", "name", "word", "tricky", "int")),
    Spec("dati/ordini_irregolari.csv", "csv", "column", columns=("id", "company", "money", "date", "word"),
         damage="irregular_rows"),
    Spec("varie/caratteri_strani.txt", date_in="iso", newline="\r\n", bom=True, damage="weird"),
    Spec("varie/manuale_operativo_lungo.txt", date_in="slash", sections=12, paragraphs=45, sentences=10),
    # --- 8 problem files ---
    Spec("varie/vuoto.txt", damage="empty"),
    Spec("varie/solo_spazi.txt", damage="blank"),
    Spec("varie/dump_corrotto.txt", damage="binary"),
    Spec("dati/solo_intestazione.csv", "csv", columns=("word", "word", "word"), damage="header_only"),
    Spec("dati/export_corrotto.csv", "csv", rows=5, columns=("id", "word", "money"), damage="unclosed_quote"),
    Spec("varie/scheda_prodotto.pdf", damage="pdf"),
    Spec("varie/backup_vecchio.xyz", title=False, sections=1, damage="unsupported"),
    Spec("varie/promemoria_senza_estensione", title=False, sections=1, damage="unsupported"),
]


class Rendered(NamedTuple):
    """What a renderer returns: the file content and what the parser should find in it."""

    content: Union[str, bytes]
    title: Optional[str]
    date: Optional[str]
    date_source: Optional[str]


@dataclass(frozen=True)
class GeneratedFile:
    """Manifest entry: one generated file and what is expected of it.

    ``category`` is the reason the file must be skipped (``None`` if it must be
    indexed); title, date and date source are what the parser must read.
    """

    path: str
    category: Optional[str]
    title: Optional[str]
    date: Optional[str]
    date_source: Optional[str]


def slugify(text: str) -> str:
    """Lower-case ASCII letters and digits only."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "".join(ch for ch in ascii_text.lower() if ch.isalnum())


def format_date(day: date, style: str) -> str:
    """Write a date as ``12/03/2024`` (slash), ``12 marzo 2024`` (long) or ISO."""
    if style == "slash":
        return day.strftime("%d/%m/%Y")
    if style == "long":
        return f"{day.day} {MONTHS_IT[day.month - 1]} {day.year}"
    return day.isoformat()


def csv_text(rows: Sequence[Sequence[str]], delimiter: str = ",") -> str:
    """Serialize rows with the standard ``csv`` module (quoting is always valid)."""
    buffer = io.StringIO()
    csv.writer(buffer, delimiter=delimiter, lineterminator="\n").writerows(rows)
    return buffer.getvalue()


class ArchiveBuilder:
    """Renders every spec of :data:`SPECS` with Faker data and writes the files."""

    def __init__(self, root: Path, seed: int = DEFAULT_SEED) -> None:
        """Create a builder writing into ``root``; all randomness is derived from ``seed``."""
        self.root = Path(root)
        self.rng = random.Random(seed)
        self.fake = Faker("it_IT")
        self.fake.seed_instance(seed)

    # -- generated pieces ---------------------------------------------------

    def sentence(self, words: int = 9) -> str:
        """A Faker sentence of exactly ``words`` words."""
        return self.fake.sentence(nb_words=words, variable_nb_words=False)

    def paragraph(self, sentences: int = 3) -> str:
        """Faker sentences of 6 to 12 words, joined."""
        return " ".join(self.sentence(self.rng.randint(6, 12)) for _ in range(sentences))

    def heading(self) -> str:
        """Three random words, capitalized."""
        return " ".join(self.fake.words(3)).capitalize()

    def person(self) -> str:
        """First name and surname."""
        return f"{self.fake.first_name()} {self.fake.last_name()}"

    def accented_word(self) -> str:
        """A random Italian word that contains at least one accented letter."""
        while True:
            word = self.fake.word()
            if any(ord(ch) > 127 for ch in word):
                return word

    def unique_word(self, used: Set[str]) -> str:
        """A random alphabetic word not in ``used`` (and not a date keyword); marks it used."""
        while True:
            word = self.fake.word()
            if word.isalpha() and word not in used and word.lower() not in DATE_HEADER_WORDS:
                used.add(word)
                return word

    def write(self, relative: str, content: Union[str, bytes], encoding: str, newline: str) -> None:
        """Write text (or bytes) with exactly the encoding and line endings requested."""
        target = self.root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        data = content if isinstance(content, bytes) else content.replace("\n", newline).encode(encoding)
        target.write_bytes(data)

    # -- renderers ------------------------------------------------------------

    def render(self, spec: Spec, day: date) -> Rendered:
        """Produce the content of one file according to its spec."""
        simple = {"empty": b"", "blank": "   \n\n \t \n   \n",
                  "binary": PNG_SIGNATURE + self.rng.randbytes(2000),
                  "pdf": PDF_SIGNATURE + self.rng.randbytes(200)}
        if spec.damage in simple:
            return Rendered(simple[spec.damage], None, None, None)
        if spec.fmt == "csv":
            return self.render_csv(spec)
        if spec.damage == "weird":
            return self.render_weird(day)
        return self.render_markdown(spec, day) if spec.fmt == "md" else self.render_text(spec, day)

    @staticmethod
    def _expected_date(spec: Spec, day: date) -> Tuple[Optional[str], Optional[str]]:
        """The ISO date the parser must find, and where (content or file name)."""
        if spec.date_in not in DATE_STYLES:
            return None, None
        return day.isoformat(), "filename" if spec.date_in == "filename" else "content"

    def render_text(self, spec: Spec, day: date) -> Rendered:
        """Plain text: ``Titolo:`` / ``Data:`` / ``Autore:`` header, then numbered sections."""
        title = self.fake.catch_phrase() if spec.title else None
        lines = [f"Titolo: {title}"] if title else []
        if spec.date_in in DATE_STYLES and spec.date_in != "filename":
            lines.append(f"Data: {format_date(day, spec.date_in)}")
        if title:
            lines.append(f"Autore: {self.person()}")
        lines.append("")
        for number in range(1, spec.sections + 1):
            lines.append(f"{number}. {self.heading()}")
            for _ in range(spec.paragraphs):
                lines += [self.paragraph(spec.sentences), ""]
        if "units" in spec.blocks:
            lines += [f"{self.heading()}: {self.rng.randint(1, 2000)} {unit}" for unit in UNITS]
        return Rendered("\n".join(lines) + "\n", title, *self._expected_date(spec, day))

    def render_markdown(self, spec: Spec, day: date) -> Rendered:
        """Markdown: optional front matter, ``#`` title, then one ``##`` section per block."""
        title = self.fake.catch_phrase() if spec.title else None
        lines: List[str] = []
        if spec.date_in == "front_matter":
            lines += ["---", f'title: "{title}"', f"date: {day.isoformat()}", f"author: {self.person()}",
                      f"tags: {', '.join(self.fake.words(2))}", "---", ""]
        if title:
            lines += [f"# {title}", ""]
        lines.append(self.paragraph(2))
        for block in spec.blocks:
            if title:
                lines += ["", f"## {self.heading()}"]
            lines += ["", *self.markdown_block(block)]
        if spec.damage == "unclosed_front_matter":
            del lines[lines.index("---", 1)]          # drop the closing marker
        return Rendered("\n".join(lines) + "\n", title, *self._expected_date(spec, day))

    def markdown_block(self, kind: str) -> List[str]:
        """Lines of one Markdown construct, filled with generated words."""
        if kind == "inline":
            words = self.sentence(10).rstrip(".").split()
            marks = (lambda w: f"**{w}**", lambda w: f"*{w}*", lambda w: f"`{w}`",
                     lambda w: f"[{w}](https://intranet.example.com/{slugify(w)})")
            for index, mark in zip(self.rng.sample(range(len(words)), len(marks)), marks):
                words[index] = mark(words[index])
            return [" ".join(words) + "."]
        if kind in ("bullets", "bullets_star"):
            bullet = "-" if kind == "bullets" else "*"
            return [f"{bullet} {self.sentence(6)}" for _ in range(3)]
        if kind == "numbered":
            return [f"{number}. {self.sentence(6)}" for number in (1, 2, 3)]
        if kind == "quote":
            return [f"> {self.sentence(8)}"]
        if kind == "rule":
            return ["---"]
        if kind == "table":
            rows = [f"| {' | '.join(self.fake.words(3))} |" for _ in range(4)]
            return [rows[0], "|---|---|---|", *rows[1:]]
        if kind == "fence":
            return ["```bash", f"./{self.fake.word()} --{self.fake.word()} {self.rng.randint(1, 9)}", "```"]
        raise ValueError(f"unknown Markdown block: {kind}")

    def cell(self, kind: str, row: int, prefix: str) -> str:
        """One generated CSV cell of the given column type."""
        fake, rng = self.fake, self.rng
        if kind == "id":
            return f"{prefix}-{row + 1:03d}"
        if kind == "name":
            return self.person()
        if kind == "company":
            return fake.company()
        if kind == "email":
            return f"{slugify(fake.first_name())}.{slugify(fake.last_name())}@{slugify(fake.word()) or 'x'}.example"
        if kind == "phone":
            return f"0{rng.randint(2, 99)} 555{rng.randint(0, 9999):04d}"    # "555" exchange: not real
        if kind == "date":
            return fake.date_between(*DATE_RANGE).isoformat()
        if kind == "money":
            return f"{rng.uniform(40, 3000):.2f}"
        if kind == "int":
            return str(rng.randint(5, 120))
        if kind == "sentence":
            return self.sentence(4)
        if kind == "tricky":      # rows 0-2 need CSV quoting: a comma, a line break, double quotes
            first, second = self.sentence(3), self.sentence(3)
            return {0: f"{first}, {second}", 1: f"{first}\n{second}",
                    2: f'{first} "{fake.word()}" {second}'}.get(row, first)
        return fake.word()

    def render_csv(self, spec: Spec) -> Rendered:
        """A CSV with generated headers and rows; the ``damage`` of the spec is applied last."""
        used: Set[str] = set()
        header = [f"data_{self.unique_word(used)}" if kind == "date" else self.unique_word(used)
                  for kind in spec.columns]
        rows = [header]
        prefixes = {i: (slugify(self.fake.word())[:3] or "id").upper() for i in range(len(header))}
        if spec.damage != "header_only":
            rows += [[self.cell(kind, n, prefixes[i]) for i, kind in enumerate(spec.columns)]
                     for n in range(spec.rows)]
        if spec.damage == "irregular_rows":
            rows[2] = rows[2][:-1]                                    # one field missing
            rows[3] = rows[3] + [self.fake.word(), self.sentence(3)]  # two extra fields
            rows[4] = rows[4][:2]                                     # only two fields
            rows.insert(6, [])                                        # a blank line
        if spec.damage == "unclosed_quote":
            rows[3][1] = f"{self.fake.word()}, {self.fake.word()}"    # the only field that needs quotes...
            quoted = f'"{rows[3][1]}"{spec.delimiter}'
            text = csv_text(rows, spec.delimiter).replace(quoted, quoted[:-2] + spec.delimiter, 1)  # ...loses its closing quote
            try:
                list(csv.reader(io.StringIO(text, newline=""), strict=True))
            except csv.Error:
                return Rendered(text, None, None, None)
            raise AssertionError("the damaged CSV was expected to be malformed")
        date_column = spec.columns.index("date") if "date" in spec.columns else None
        dates = [row[date_column] for row in rows[1:] if date_column is not None and len(row) > date_column]
        latest = max(dates) if dates else None
        return Rendered(csv_text(rows, spec.delimiter), None, latest, "content" if latest else None)

    def render_weird(self, day: date) -> Rendered:
        """Normal generated text, with unusual characters injected on purpose.

        Injected: zero-width spaces and soft hyphens inside words, non-breaking
        spaces, a bell character, tabs and repeated spaces, long runs of blank
        lines, a specimen of symbols and alphabets, and finally every accent is
        decomposed (letter + combining mark).  The last line starts with a plain
        accented word, so an accent-insensitive search must find this document.
        """
        title = self.fake.catch_phrase()
        accented = self.accented_word()
        words = self.paragraph(3).split() + [accented]
        for index in self.rng.sample(range(len(words)), 4):
            word = words[index]
            if len(word) > 4:
                cut = self.rng.randint(2, len(word) - 2)
                words[index] = word[:cut] + self.rng.choice((ZERO_WIDTH, SOFT_HYPHEN)) + word[cut:]
        words[self.rng.randrange(len(words))] += f" {BELL}"
        body = " ".join(words).replace(" ", NBSP, 3)
        tabbed = f"{self.fake.word()}\t{self.fake.word()}    {self.fake.word()}      {self.fake.word()}"
        text = "\n".join([f"{title}{ZERO_WIDTH}", f"Data: {day.isoformat()}", "", body, "", "", "", "",
                          UNICODE_SPECIMENS, tabbed, f"{accented} {self.sentence(4)}"])
        return Rendered(unicodedata.normalize("NFD", text), unicodedata.normalize("NFC", title),
                        day.isoformat(), "content")

    # -- everything ---------------------------------------------------------------

    def build(self) -> List[GeneratedFile]:
        """Write every file of :data:`SPECS` and return the manifest."""
        manifest = []
        for spec in SPECS:
            day = self.fake.date_between(*DATE_RANGE)
            path = spec.path.format(iso=day.isoformat())
            rendered = self.render(spec, day)
            content = BOM + rendered.content if spec.bom else rendered.content
            self.write(path, content, spec.encoding, spec.newline)
            category = CATEGORY_BY_DAMAGE.get(spec.damage or "")
            if category:
                manifest.append(GeneratedFile(path, category, None, None, None))
            else:
                manifest.append(GeneratedFile(path, None, rendered.title, rendered.date, rendered.date_source))
        return manifest


def generate(root: Path = DEFAULT_ROOT, seed: int = DEFAULT_SEED) -> List[GeneratedFile]:
    """Create the sample archive in ``root`` and return its manifest."""
    return ArchiveBuilder(Path(root), seed).build()


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Command-line entry point: create the archive and print a one-line summary."""
    parser = argparse.ArgumentParser(description="Generate the kb-parser sample archive.")
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_ROOT,
                        help=f"folder to write into (default: {DEFAULT_ROOT})")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED,
                        help=f"random seed (default: {DEFAULT_SEED})")
    args = parser.parse_args(argv)
    manifest = generate(args.output, args.seed)
    print(f"Created {len(manifest)} files in {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
