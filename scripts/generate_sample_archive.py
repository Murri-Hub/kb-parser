"""Generate the ``sample_archive`` folder used to demo and test kb-parser.

No document text is written in this script: titles, sentences, names, companies,
numbers and dates all come from Faker (Italian locale).  The words are real
Italian words in random order, so the documents look right but mean nothing.
The only fixed strings are file names and format syntax (``Titolo:``, ``#``...).

The problem files are normal documents damaged on purpose (a quote left open,
rows cut short, a different encoding, invisible characters...).

Usage, from the repository root::

    pip install faker
    python scripts/generate_sample_archive.py

The result depends on the seed *and on the Faker version*: the archive already
in the repository is the reference one, so regenerating it is optional.
"""

import csv
import io
import sys
import unicodedata
from datetime import date
from pathlib import Path

try:
    from faker import Faker
except ImportError:
    sys.exit("This script needs Faker. Install it with:  pip install faker")

ROOT = Path(__file__).resolve().parent.parent / "sample_archive"
SEED = 2024
FIRST_DAY, LAST_DAY = date(2023, 1, 1), date(2024, 12, 31)
MONTHS = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
          "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"]

ZERO_WIDTH_SPACE = "​"
SOFT_HYPHEN = "­"
NO_BREAK_SPACE = " "
BELL = "\x07"
BOM = "﻿"
SYMBOLS = "“ ” ’ – — … € £ © ™ ° 🚀 ✅ 📄 Борщ αβγ 日本語のメモ"
PNG_START = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
PDF_START = b"%PDF-1.4\n"

fake = Faker("it_IT")


# --- small helpers: every piece of text comes from Faker -------------------------

def sentence(words=8):
    return fake.sentence(nb_words=words, variable_nb_words=False)


def paragraph(sentences=3):
    return " ".join(sentence(fake.random_int(6, 12)) for _ in range(sentences))


def heading():
    return " ".join(fake.words(3)).capitalize()


def person():
    return f"{fake.first_name()} {fake.last_name()}"


def random_day():
    return fake.date_between(FIRST_DAY, LAST_DAY)


def slash_date(day):
    return day.strftime("%d/%m/%Y")


def long_date(day):
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def accented_word():
    word = fake.word()
    while word.isascii():
        word = fake.word()
    return word


# --- text documents ---------------------------------------------------------------

def text_document(date_text, sections=4, paragraphs=1, sentences=3):
    """A ``.txt`` document: Titolo / Data / Autore lines, then numbered sections."""
    lines = [f"Titolo: {fake.catch_phrase()}", f"Data: {date_text}", f"Autore: {person()}", ""]
    for number in range(1, sections + 1):
        lines.append(f"{number}. {heading()}")
        for _ in range(paragraphs):
            lines += [paragraph(sentences), ""]
    return "\n".join(lines) + "\n"


def printer_sheet(date_text):
    """A text document ending with symbols that exist in Windows-1252 but not in ASCII."""
    lines = [f"{heading()}: {fake.random_int(1, 2000)} {unit}" for unit in ("€", "°C", "×", "—")]
    return text_document(date_text) + "\n".join(lines) + "\n"


def weird_characters_document(day):
    """A text document full of invisible and unusual characters."""
    accented = accented_word()
    body = paragraph(3)
    body = body.replace("a", "a" + ZERO_WIDTH_SPACE, 1)     # invisible character inside a word
    body = body.replace("e", "e" + SOFT_HYPHEN, 1)          # soft hyphen inside a word
    body = body.replace(" ", NO_BREAK_SPACE, 3)             # non-breaking spaces
    body += f" {BELL}"                                      # control character
    spaced = f"{fake.word()}\t{fake.word()}    {fake.word()}"
    text = "\n".join([f"Titolo: {fake.catch_phrase()}{ZERO_WIDTH_SPACE}", f"Data: {day.isoformat()}", "",
                      body, "", "", "", "", SYMBOLS, spaced, f"{accented} {sentence(4)}"])
    return unicodedata.normalize("NFD", text)               # accents as letter + combining mark


# --- Markdown documents -------------------------------------------------------------

def bullets(mark="-"):
    return [f"{mark} {sentence(6)}" for _ in range(3)]


def numbered_list():
    return [f"{number}. {sentence(6)}" for number in (1, 2, 3)]


def quote():
    return [f"> {sentence(8)}"]


def table():
    rows = [f"| {' | '.join(fake.words(3))} |" for _ in range(4)]
    return [rows[0], "|---|---|---|"] + rows[1:]


def code_block():
    return ["```bash", f"./{fake.word()} --{fake.word()} {fake.random_int(1, 9)}", "```"]


def formatted_line():
    w = fake.words(4)
    return [f"**{w[0]}** *{w[1]}* `{w[2]}` [{w[3]}](https://intranet.example.com/{fake.slug()})."]


def markdown_document(blocks, front_matter_day=None, closed=True, with_title=True):
    """A ``.md`` document: optional front matter and title, then one ``##`` section per block."""
    title = fake.catch_phrase()
    lines = []
    if front_matter_day:
        lines += ["---", f'title: "{title}"', f"date: {front_matter_day.isoformat()}", f"author: {person()}"]
        if closed:
            lines.append("---")
        lines.append("")
    if with_title:
        lines += [f"# {title}", ""]
    lines.append(paragraph(2))
    for block in blocks:
        if with_title:
            lines += ["", f"## {heading()}"]
        lines += [""] + block
    return "\n".join(lines) + "\n"


# --- CSV documents --------------------------------------------------------------------

def csv_text(header, rows, delimiter=","):
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=delimiter, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return buffer.getvalue()


def header_words(count, date_column=None):
    """Random column names; the date column is called ``data_<word>`` so the parser spots it."""
    names = [fake.word() for _ in range(count)]
    if date_column is not None:
        names[date_column] = "data_" + names[date_column]
    return names


def csv_day():
    return random_day().isoformat()


def price():
    return f"{fake.random_int(40, 3000)}.{fake.random_int(0, 99):02d}"


def tricky_cell(number):
    """The first rows need CSV quoting: a comma, a line break, double quotes."""
    first, second = sentence(3), sentence(3)
    if number == 0:
        return f"{first}, {second}"
    if number == 1:
        return f"{first}\n{second}"
    if number == 2:
        return f'{first} "{fake.word()}" {second}'
    return first


def inventory():
    rows = [[f"INV-{n:03d}", fake.word(), fake.company(), fake.word(), csv_day(), fake.word()]
            for n in range(1, 11)]
    return csv_text(header_words(6, date_column=4), rows)


def suppliers():
    rows = [[fake.company(), person(), f"0{fake.random_int(2, 99)} 555{fake.random_int(0, 9999):04d}",
             f"{fake.user_name()}@{fake.domain_word()}.example", fake.word(), sentence(4)]
            for _ in range(8)]
    return csv_text(header_words(6), rows, delimiter=";")


def interventions():
    rows = [[csv_day(), person(), fake.word(), tricky_cell(n), fake.random_int(5, 120)] for n in range(8)]
    return csv_text(header_words(5, date_column=0), rows)


def irregular_orders():
    rows = [[f"ORD-{n:03d}", fake.company(), price(), csv_day(), fake.word()] for n in range(1, 9)]
    rows[1] = rows[1][:-1]                      # one field missing
    rows[2] = rows[2] + [fake.word(), "extra"]  # two fields too many
    rows[3] = rows[3][:2]                       # only two fields
    rows.insert(5, [])                          # a blank line
    return csv_text(header_words(5, date_column=3), rows)


def unclosed_quote_csv():
    rows = [[f"ID-{n:03d}", fake.word(), price()] for n in range(1, 5)]
    # The last row opens a quote and never closes it.
    return csv_text(header_words(3), rows) + f'ID-005,"{fake.word()}, {fake.word()}\n'


# --- the archive ---------------------------------------------------------------------------

def generate(root=ROOT, seed=SEED):
    """Write the whole sample archive into ``root``."""
    fake.seed_instance(seed)
    root = Path(root)

    def save(name, content, encoding="utf-8", newline="\n"):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, str):
            content = content.replace("\n", newline).encode(encoding)
        path.write_bytes(content)

    # 15 valid documents
    save("procedure/backup_server.txt", text_document(slash_date(random_day())))
    save("procedure/accesso_vpn_faq.md", markdown_document(
        [formatted_line(), bullets(), numbered_list(), quote(), ["---"]]))
    save("procedure/linee_guida_sicurezza.md", markdown_document(
        [bullets("*"), table(), formatted_line()], front_matter_day=random_day()))
    save("verbali/verbale_riunione_2024-05-20.txt", text_document(long_date(random_day()), sections=5),
         newline="\r\n")
    save("verbali/nota_ferie_estive.txt", text_document(long_date(random_day()), sections=2))
    save("verbali/note_release_2024-07-02.md", markdown_document([bullets(), code_block(), formatted_line()]))
    save("verbali/appunti_senza_titolo.md", markdown_document([bullets()], with_title=False))
    save("verbali/bozza_policy_smart_working.md", markdown_document(
        [bullets()], front_matter_day=random_day(), closed=False))
    save("schede_tecniche/scheda_stampante_reparto.txt", printer_sheet(slash_date(random_day())),
         encoding="cp1252")
    save("schede_tecniche/inventario_hardware.csv", inventory())
    save("schede_tecniche/contatti_fornitori.csv", suppliers())
    save("dati/registro_interventi.csv", interventions())
    save("dati/ordini_irregolari.csv", irregular_orders())
    save("varie/caratteri_strani.txt", BOM + weird_characters_document(random_day()), newline="\r\n")
    save("varie/manuale_operativo_lungo.txt",
         text_document(slash_date(random_day()), sections=12, paragraphs=45, sentences=10))

    # 8 problem files
    save("varie/vuoto.txt", b"")
    save("varie/solo_spazi.txt", "   \n\n \t \n   \n")
    save("varie/dump_corrotto.txt", PNG_START + fake.binary(2000))
    save("dati/solo_intestazione.csv", csv_text(header_words(3), []))
    save("dati/export_corrotto.csv", unclosed_quote_csv())
    save("varie/scheda_prodotto.pdf", PDF_START + fake.binary(200))
    save("varie/backup_vecchio.xyz", paragraph(2))
    save("varie/promemoria_senza_estensione", paragraph(2))


if __name__ == "__main__":
    generate()
    print(f"Archive written to {ROOT}")
