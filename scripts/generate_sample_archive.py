"""Generate the ``sample_archive`` folder used to demo and test kb-parser.

Nothing in the archive is written by hand.  Every file is produced from a
*template* (the fixed skeleton of a document type: headings, sections, table
layout) filled with data from `Faker <https://faker.readthedocs.io>`_ in
Italian: company and person names, dates, numbers, sentences.  The result
describes a fictional company and is deliberately messy: besides 15 healthy
documents it contains empty files, binary garbage, a wrong encoding, an
irregular CSV, strange characters, a very long file and unsupported
extensions.

The problem files are not written separately either: they are obtained by
*damaging* a valid document on purpose (removing a closing quote, dropping the
end of a front matter block, re-encoding the text, injecting invisible
characters...).  The code says which damage produces which problem.

Run from the repository root::

    pip install faker                     # only needed to regenerate
    python scripts/generate_sample_archive.py
    python scripts/generate_sample_archive.py --output /tmp/other_archive --seed 7

The random generators are seeded, so with the same seed *and the same Faker
version* the files are identical.  A different Faker version may produce
different words.  The archive committed in the repository is the reference one:
re-generating it is optional.

Dates that the tests rely on (the ones used to check where a date is found:
header line, front matter, file name) are fixed constants; every other date is
random.  Existing files with the same names are overwritten; other files in
the output folder are left alone.
"""

from __future__ import annotations

import argparse
import csv
import io
import random
import sys
import unicodedata
from datetime import date
from pathlib import Path
from typing import List, Optional, Sequence, Union

try:
    from faker import Faker
except ImportError:  # pragma: no cover - friendly message instead of a traceback
    sys.exit("This script needs Faker. Install it with:  pip install faker")

DEFAULT_ROOT = Path(__file__).resolve().parent.parent / "sample_archive"
DEFAULT_SEED = 2024

MONTHS_IT = [
    "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
    "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre",
]
DEPARTMENTS = ["Amministrazione", "Vendite", "Magazzino", "Sala server", "Acquisti"]

# Fixed dates: the tests check that each one is found where it is written.
DATE_BACKUP = date(2024, 3, 12)        # "Data:" line, day/month/year
DATE_SECURITY = date(2024, 1, 15)      # front matter, ISO
DATE_MINUTES = date(2024, 5, 20)       # "Data:" line, month spelled out
DATE_HOLIDAY_NOTE = date(2024, 6, 3)   # "Data:" line, month spelled out
DATE_DRAFT = date(2024, 6, 1)          # front matter, ISO (block never closed)
DATE_PRINTER = date(2024, 2, 8)        # "Data:" line, day/month/year
DATE_MANUAL = date(2024, 9, 2)         # "Data:" line, day/month/year
DATE_WEIRD = date(2024, 9, 11)         # "Data:" line, ISO

HARDWARE = {
    "portatile": [("Lenovo", "ThinkPad E14"), ("Dell", "Latitude 5420"), ("HP", "ProBook 450")],
    "desktop": [("HP", "EliteDesk 800"), ("Lenovo", "ThinkCentre M70")],
    "monitor": [("Dell", "P2422H"), ("LG", "24MP60G")],
    "nas": [("Synology", "DS923+")],
    "switch": [("Netgear", "GS724T")],
}
CODE_PREFIX = {"portatile": "PC", "desktop": "PC", "monitor": "MON",
               "stampante": "STP", "nas": "NAS", "switch": "SW"}

SYSTEMS = ["file server", "database gestionale", "posta elettronica",
           "server di stampa", "controller di dominio", "server web interno"]
SUPPLIER_CATEGORIES = ["cancelleria", "informatica", "ristorazione", "manutenzione", "pulizie"]
SUPPLIER_NOTES = ["consegna in 48 ore", "sconto del 10% sopra 5.000 €", "fornitura mensile di caffè",
                  "intervento urgente h24", "contratto annuale, più rinnovi"]
ORDER_STATES = ["evaso", "in lavorazione", "annullato"]
WORKSHOP_TOPICS = ["riuso dei documenti", "archiviazione digitale", "gestione dei verbali",
                   "nomenclatura dei file", "passaggio al cloud"]
IDEAS = ["creare un indice unico per tutti i documenti interni",
         "usare nomi di file coerenti (data, argomento, versione)",
         "archiviare i verbali in una cartella per anno",
         "affidare a una persona la cura dell'archivio",
         "eliminare le copie duplicate dei moduli",
         "scrivere una guida breve per i nuovi assunti"]
PLAIN_INTERVENTIONS = ["Configurazione nuova casella di posta", "Sostituzione cavo di rete",
                       "Installazione aggiornamenti di sicurezza", "Verifica del gruppo di continuità",
                       "Sostituzione monitor", "Pulizia dell'archivio temporaneo"]
# Descriptions that exercise CSV quoting: a comma, a line break, doubled quotes.
TRICKY_INTERVENTIONS = ["Sostituzione toner, pulizia testine",
                        "Cablaggio nuova postazione\ncon presa a muro e patch panel",
                        'Aggiornamento sistema operativo, riavvio "forzato"']
PRODUCTS = ["Adattatore USB-C", "Hub USB", "Cavo HDMI", "Mouse ottico", "Tastiera compatta"]

# Fragments the long manual is assembled from (see ``long_manual``).
MANUAL_SUBJECTS = ["L'operatore", "Il tecnico di turno", "Il responsabile di reparto",
                   "Il sistema di controllo", "La squadra di manutenzione", "Il capoturno"]
MANUAL_ACTIONS = ["verifica lo stato dei sensori", "registra i valori nel quaderno di bordo",
                  "controlla la pressione dell'impianto", "esegue la pulizia dei filtri",
                  "segnala eventuali anomalie al responsabile", "sostituisce i componenti usurati",
                  "esegue il test di funzionamento", "aggiorna il registro delle manutenzioni",
                  "ispeziona le guarnizioni e i raccordi", "calibra gli strumenti di misura"]
MANUAL_CONDITIONS = ["all'inizio di ogni turno", "ogni settimana", "dopo ogni intervento",
                     "prima dell'avvio dell'impianto", "in presenza di vibrazioni anomale",
                     "in caso di allarme", "al termine del ciclo di produzione", "una volta al mese"]
MANUAL_OUTCOMES = ["In caso di esito negativo l'impianto va fermato.",
                   "I risultati devono essere confrontati con i valori di riferimento.",
                   "Le operazioni vanno documentate sul registro apposito.",
                   "Se necessario si richiede il supporto del fornitore.",
                   "Nessuna ulteriore azione è richiesta se i valori rientrano nei limiti."]

# Minimal PDF-looking bytes: the extension is not supported, content never read.
FAKE_PDF = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"
PNG_HEADER = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x01\x00"


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def slugify(text: str) -> str:
    """Lower-case ASCII letters and digits only (``Società Ünï`` -> ``societaunii``)."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "".join(ch for ch in ascii_text.lower() if ch.isalnum())


def slash_date(day: date) -> str:
    """Format a date as ``12/03/2024``."""
    return day.strftime("%d/%m/%Y")


def long_date(day: date) -> str:
    """Format a date as ``20 maggio 2024`` (Italian month name)."""
    return f"{day.day} {MONTHS_IT[day.month - 1]} {day.year}"


def csv_text(rows: Sequence[Sequence[str]], delimiter: str = ",") -> str:
    """Serialize rows with the standard ``csv`` module (so quoting is always valid)."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=delimiter, lineterminator="\n")
    writer.writerows(rows)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# The generator
# ---------------------------------------------------------------------------


class ArchiveBuilder:
    """Builds every file of the sample archive from templates and Faker data.

    Each ``*_text`` / ``*_rows`` method returns the content of one file;
    :meth:`build` writes them all.  The builder owns the random generators, so
    two builders created with the same seed produce the same files.
    """

    def __init__(self, root: Path, seed: int = DEFAULT_SEED) -> None:
        """Create a builder writing into ``root``, with all randomness seeded by ``seed``."""
        self.root = Path(root)
        self.seed = seed
        self.rng = random.Random(seed)
        self.fake = Faker("it_IT")
        self.fake.seed_instance(seed)

        self.brand = self.fake.last_name()
        self.company = f"{self.brand} Servizi S.r.l."
        self.domain = f"{slugify(self.brand)}.example"  # ".example" is reserved: never a real site
        self.staff = self._unique_surnames(6)
        self.printer_model = f"{self.brand} MF-{self.rng.randint(1000, 9999)}"
        self.written: List[Path] = []

    # -- generic helpers -----------------------------------------------------

    def _unique_surnames(self, count: int) -> List[str]:
        """Return ``count`` different surnames, none equal to the brand name."""
        names: List[str] = []
        while len(names) < count:
            name = self.fake.last_name()
            if name != self.brand and name not in names:
                names.append(name)
        return names

    def sentence(self, words: int = 9) -> str:
        """One Faker sentence of exactly ``words`` words."""
        return self.fake.sentence(nb_words=words, variable_nb_words=False)

    def paragraph(self, sentences: int = 3) -> str:
        """A short paragraph of Faker sentences of varying length."""
        return " ".join(self.sentence(self.rng.randint(6, 12)) for _ in range(sentences))

    def random_date(self, start: date, end: date) -> date:
        """A random date between ``start`` and ``end`` (inclusive)."""
        return self.fake.date_between(start_date=start, end_date=end)

    def phone(self) -> str:
        """A fictional phone number (``555`` exchange: not assigned to real users)."""
        return f"0{self.rng.choice([2, 6, 11, 45, 51])} 555{self.rng.randint(0, 9999):04d}"

    def write(self, relative: str, content: Union[str, bytes],
              encoding: str = "utf-8", newline: str = "\n") -> None:
        """Write text (or raw bytes) into the archive, creating folders as needed.

        Text is written as bytes so that encoding and line endings are exactly
        the ones requested, whatever the operating system.
        """
        target = self.root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_bytes(content.replace("\n", newline).encode(encoding))
        self.written.append(target)

    # -- healthy text documents -----------------------------------------------

    def backup_server_text(self) -> str:
        """Plain-text procedure with a ``Titolo:`` / ``Data:`` header (day/month/year)."""
        r = self.rng
        systems = ", ".join(r.sample(SYSTEMS, 3))
        weekday = r.choice(["domenica", "sabato"])
        full_time = f"{r.randint(0, 4):02d}:00"
        incremental_time = f"{r.randint(21, 23)}:{r.choice([0, 15, 30, 45]):02d}"
        days, months, hours = r.choice([14, 30, 60]), r.choice([6, 12, 24]), r.choice([1, 2, 4])
        owner = r.choice(self.staff)
        return f"""\
Titolo: Procedura di backup dei server aziendali
Data: {slash_date(DATE_BACKUP)}
Autore: Reparto IT - {self.company}

1. Scopo
Questa procedura descrive come vengono eseguiti, verificati e ripristinati i backup
dei server di produzione ({systems}).

2. Pianificazione
Il backup completo viene eseguito ogni {weekday} alle {full_time}. I backup incrementali
vengono eseguiti ogni notte, dal lunedì al sabato, alle {incremental_time}. Le copie sono
conservate per {days} giorni sul NAS interno e per {months} mesi nel servizio di archiviazione
cloud, cifrate con una chiave custodita da {owner}.

3. Verifica
Ogni lunedì mattina il tecnico di turno controlla il rapporto automatico inviato
dal sistema di backup. In caso di errore deve aprire un ticket con priorità alta
e avvisare il responsabile entro {hours} ore.

4. Ripristino
Il ripristino di un singolo file può essere richiesto tramite ticket. Il ripristino
completo di un server richiede l'autorizzazione scritta della direzione.
{self.paragraph(2)}

5. Contatti
Per urgenze fuori orario scrivere a {slugify(owner)}@{self.domain}.
"""

    def minutes_text(self) -> str:
        """Meeting minutes: month spelled out in the date, written with CRLF line endings."""
        r = self.rng
        a, b, c, d = r.sample(self.staff, 4)
        migrated, remaining = r.randint(20, 60), r.randint(40, 120)
        saving = r.randint(8, 18)
        return f"""\
Verbale della riunione di coordinamento
Data: {long_date(DATE_MINUTES)}
Presenti: {a} (direzione), {b} (IT), {c} (amministrazione), {d} (acquisti)

Ordine del giorno
1. Stato del progetto di migrazione della posta elettronica
2. Rinnovo delle licenze software
3. Piano ferie estive

Punto 1 - Migrazione posta elettronica
{b} riferisce che la migrazione delle prime {migrated} caselle è stata completata senza
interruzioni. Le restanti {remaining} caselle saranno migrate entro il 14 giugno. {self.sentence()}

Punto 2 - Licenze software
{d} presenta tre offerte per il rinnovo. Si sceglie l'offerta con pagamento annuale,
che consente un risparmio del {saving}% rispetto al canone mensile.

Punto 3 - Ferie estive
{c} ricorda che le richieste vanno inviate entro il 15 giugno. {self.sentence()}

Azioni
- {b}: calendario definitivo della migrazione entro il 24 maggio.
- {d}: ordine delle licenze entro il 31 maggio.
- {c}: raccolta delle richieste di ferie.

La riunione termina alle {r.randint(10, 12)}:{r.choice([15, 30, 45])}.
"""

    def holiday_note_text(self) -> str:
        """Short internal note whose date has the month spelled out."""
        r = self.rng
        return f"""\
Nota interna sulle ferie estive

Data: {long_date(DATE_HOLIDAY_NOTE)}

A tutto il personale,

le richieste di ferie per il periodo estivo devono essere presentate entro il
15 giugno tramite il modulo disponibile sul portale. Per garantire la continuità
del servizio, nelle settimane centrali di agosto dovranno restare in servizio
almeno {r.choice(['due', 'tre'])} persone per reparto.

{self.paragraph(2)}

Grazie per la collaborazione.
"""

    def printer_sheet_text(self) -> str:
        """Technical sheet with accents, ×, —, ° and €: saved as Windows-1252, not UTF-8."""
        r = self.rng
        speed = r.choice([25, 30, 35, 40])
        low, high = r.choice([5, 10]), r.choice([30, 32, 35])
        price = f"{r.randint(900, 1800):,}".replace(",", ".")
        return f"""\
Scheda tecnica - Stampante multifunzione di reparto
Data: {slash_date(DATE_PRINTER)}

Modello: {self.printer_model} (fittizio)
Tipo: laser a colori, A4/A3
Velocità: {speed} pagine al minuto
Risoluzione: 1200 × 1200 dpi — fronte/retro automatico
Consumo: 0,{r.randint(6, 9)} kWh in stampa, 1,{r.randint(0, 9)} W in stand-by
Prezzo di listino: {price} € + IVA

Note di installazione
La stampante va collocata in un ambiente con temperatura tra {low} °C e {high} °C.
{self.paragraph(2)}
"""

    def long_manual(self) -> str:
        """A ~45,000-word manual built by combining sentence fragments at random.

        It has its own random generator (``seed + 1``) so it does not change
        when other documents are edited.  One sentence about "valvola di
        sfiato" is placed in chapter 10: the tests search for it deep inside
        the file.
        """
        rng = random.Random(self.seed + 1)
        lines = [
            "Titolo: Manuale operativo dell'impianto di confezionamento",
            f"Data: {slash_date(DATE_MANUAL)}",
            "",
            "Questo manuale descrive le operazioni di conduzione e manutenzione dell'impianto.",
            "",
        ]
        for chapter in range(1, 13):
            lines += [f"CAPITOLO {chapter}", ""]
            for _ in range(45):
                sentences = [
                    f"{rng.choice(MANUAL_SUBJECTS)} {rng.choice(MANUAL_ACTIONS)} "
                    f"{rng.choice(MANUAL_CONDITIONS)}. {rng.choice(MANUAL_OUTCOMES)}"
                    for _ in range(rng.randint(3, 5))
                ]
                lines += [" ".join(sentences), ""]
            if chapter == 10:
                lines += ["Attenzione: la valvola di sfiato secondaria deve restare chiusa "
                          "durante il lavaggio.", ""]
        return "\n".join(lines)

    # -- healthy Markdown documents ------------------------------------------

    def vpn_faq_text(self) -> str:
        """Markdown with H1/H2, bold, italics, link, lists, quote, rule; no date anywhere."""
        r = self.rng
        days = r.choice(["due", "tre"])
        systems = r.sample(["Windows 10 o superiore", "macOS 13 o superiore", "Ubuntu 22.04 LTS",
                            "Android 13 o superiore"], 3)
        bullets = "\n".join(f"- {item}" for item in systems)
        return f"""\
# Domande frequenti sulla VPN aziendale

Questa pagina raccoglie le risposte alle domande **più comuni** sull'accesso da
remoto. Per i dettagli tecnici consulta la [guida completa](https://intranet.example.com/vpn).

## Come richiedo l'accesso?

Apri un ticket al reparto IT indicando nome, reparto e motivo della richiesta.
L'accesso viene attivato entro *{days} giorni lavorativi* dopo l'approvazione del
tuo responsabile. {self.sentence()}

## Quale software devo installare?

Il client ufficiale è disponibile sul portale interno. {self.sentence()}

{bullets}

## La connessione cade spesso, cosa faccio?

1. Verifica la tua connessione a Internet.
2. Riavvia il client VPN.
3. Se il problema persiste apri un ticket allegando il file di log (`vpn_client.log`).

> Ricorda: la VPN va usata solo per attività di lavoro.

---

Ultimo aggiornamento a cura del reparto IT.
"""

    def security_guidelines_text(self) -> str:
        """Markdown with a complete front matter block, a table and bullets using ``*``."""
        r = self.rng
        length = r.choice([12, 14, 16])
        minutes = r.choice([3, 5, 10])
        hours = r.choice([12, 24, 48])
        return f"""\
---
title: "Linee guida di sicurezza informatica"
date: {DATE_SECURITY.isoformat()}
author: Reparto IT
tags: sicurezza, policy
---

# Linee guida di sicurezza informatica

Queste linee guida si applicano a tutti i dipendenti e collaboratori di
{self.company}

## Password

* Usa password di almeno **{length} caratteri**.
* Non riutilizzare la stessa password su servizi diversi.
* Abilita sempre l'autenticazione a due fattori dove disponibile.

## Posta elettronica

Diffida dei messaggi che chiedono credenziali o pagamenti urgenti. In caso di
dubbio inoltra il messaggio a `sicurezza@{self.domain}` senza aprire gli allegati.

## Dispositivi

| Dispositivo | Regola |
|-------------|--------|
| Portatile   | Disco cifrato e blocco schermo dopo {minutes} minuti |
| Smartphone  | PIN o biometria, aggiornamenti automatici |
| Chiavette USB | Vietate senza autorizzazione |

## Segnalazione incidenti

Ogni incidente di sicurezza va segnalato entro {hours} ore al reparto IT.
"""

    def release_notes_text(self) -> str:
        """Markdown with a fenced code block; its date lives only in the file name."""
        r = self.rng
        version = f"{r.randint(2, 4)}.{r.randint(0, 9)}"
        previous = f"{version.split('.')[0]}.{max(int(version.split('.')[1]) - 1, 0)}"
        rows = r.choice([5000, 10000, 20000])
        return f"""\
# Note di rilascio gestionale {version}

Questa versione introduce l'**esportazione in CSV** dei report e corregge alcuni
errori nel calcolo dei totali.

## Novità

- Esportazione dei report in formato CSV con separatore configurabile.
- Nuovo filtro per intervallo di date nella schermata degli ordini.
- Ricerca rapida dei clienti con `Ctrl+K`.

## Correzioni

- Corretto l'arrotondamento dell'IVA nelle fatture con più aliquote.
- Risolto un blocco all'apertura dei report con più di {rows} righe.

## Aggiornamento

```bash
./gestionale-upgrade --from {previous} --to {version}
```

Prima di aggiornare esegui un backup completo (vedi la procedura di backup).
"""

    def untitled_notes_text(self) -> str:
        """Markdown with no front matter, no heading and no date: title comes from the file name."""
        r = self.rng
        ideas = "\n".join(f"- {idea}" for idea in r.sample(IDEAS, 3))
        return f"""\
Appunti presi durante il workshop sul {r.choice(WORKSHOP_TOPICS)}.

Idee emerse:
{ideas}

Da approfondire con l'ufficio acquisti: {self.sentence(10).lower()}
"""

    def draft_policy_lines(self) -> List[str]:
        """The draft policy as a *valid* Markdown document, one list item per line."""
        r = self.rng
        days = r.choice(["due", "tre"])
        return [
            "---",
            "title: Bozza policy smart working",
            f"date: {DATE_DRAFT.isoformat()}",
            "---",
            "",
            "# Bozza policy smart working",
            "",
            "Il presente documento è una **bozza** e non è ancora stato approvato.",
            "",
            f"Il lavoro da remoto è consentito fino a {days} giorni a settimana, previo accordo",
            f"con il proprio responsabile. {self.sentence()}",
            "",
            "Punti ancora da definire:",
            "- rimborso delle spese di connessione",
            "- orari di reperibilità",
            "",
        ]

    # -- healthy CSV documents ---------------------------------------------------

    def hardware_inventory_rows(self) -> List[List[str]]:
        """Inventory with a ``data_acquisto`` column (the document date is the latest one)."""
        r = self.rng
        kinds = ["portatile", "portatile", "desktop", "portatile", "portatile",
                 "monitor", "monitor", "stampante", "nas", "switch"]
        states = ["in uso"] * 5 + ["in riparazione", "in magazzino", "da sostituire"]
        counters: dict = {}
        rows = [["codice", "tipo", "marca", "modello", "reparto", "data_acquisto", "stato"]]
        for kind in kinds:
            prefix = CODE_PREFIX[kind]
            counters[prefix] = counters.get(prefix, 0) + 1
            if kind == "stampante":
                brand, model = self.brand, self.printer_model.split(" ", 1)[1]
            else:
                brand, model = r.choice(HARDWARE[kind])
            bought = self.random_date(date(2020, 1, 1), date(2024, 6, 30))
            rows.append([f"{prefix}-{counters[prefix]:03d}", kind, brand, model,
                         r.choice(DEPARTMENTS), bought.isoformat(), r.choice(states)])
        return rows

    def suppliers_rows(self) -> List[List[str]]:
        """Suppliers with ``;`` as delimiter, accented text and no date column."""
        r = self.rng
        rows = [["ragione_sociale", "referente", "telefono", "email", "categoria", "note"]]
        for _ in range(6):
            first, last = self.fake.first_name(), self.fake.last_name()
            company = self.fake.company()
            email = f"{slugify(first)}.{slugify(last)}@{slugify(self.fake.last_name())}.example"
            rows.append([company, f"{first} {last}", self.phone(), email,
                         r.choice(SUPPLIER_CATEGORIES), r.choice(SUPPLIER_NOTES)])
        return rows

    def interventions_rows(self) -> List[List[str]]:
        """Support log: some descriptions need CSV quoting (comma, line break, double quotes)."""
        r = self.rng
        descriptions = TRICKY_INTERVENTIONS + r.sample(PLAIN_INTERVENTIONS, 4)
        r.shuffle(descriptions)
        days = sorted(self.random_date(date(2024, 2, 1), date(2024, 6, 30)) for _ in descriptions)
        technicians = r.sample(self.staff, 2)
        rows = [["data_intervento", "tecnico", "reparto", "descrizione", "durata_minuti"]]
        for day, text in zip(days, descriptions):
            rows.append([day.isoformat(), r.choice(technicians), r.choice(DEPARTMENTS),
                         text, str(r.choice([15, 20, 25, 35, 40, 55, 90]))])
        return rows

    def irregular_orders_text(self) -> str:
        """Orders CSV whose rows have the wrong number of fields, plus one blank line.

        Starting from valid rows, one is cut short, one gets extra fields and one
        is reduced to two fields: exactly three irregular rows.
        """
        r = self.rng
        rows = [["ordine", "cliente", "importo", "data_ordine", "stato"]]
        for number in range(1001, 1009):
            rows.append([f"ORD-{number}", self.fake.company(), f"{r.uniform(40, 3000):.2f}",
                         self.random_date(date(2024, 1, 1), date(2024, 3, 31)).isoformat(),
                         r.choice(ORDER_STATES)])
        rows[2] = rows[2][:-1]                                        # one field missing
        rows[3] = rows[3] + ["priorità alta", self.sentence(3)]       # two extra fields
        rows[4] = rows[4][:2]                                         # only two fields
        rows.insert(6, [])                                            # a blank line
        return csv_text(rows)

    # -- problem files, obtained by damaging valid content ---------------------

    def draft_policy_unclosed(self) -> str:
        """Front matter that opens with ``---`` and never closes: drop the second ``---``."""
        lines = self.draft_policy_lines()
        del lines[3]
        return "\n".join(lines)

    def corrupt_csv(self) -> str:
        """A valid CSV with one quoted field, whose closing quote is then removed.

        The open quote swallows everything up to the end of the file, so the
        strict CSV parser reports "unexpected end of data".
        """
        r = self.rng
        rows = [["codice", "descrizione", "prezzo"]]
        for index in range(5):
            name = r.choice(PRODUCTS)
            if index == 2:
                name = f"Cavo di rete, {r.choice([2, 5, 10])} metri"   # the only field needing quotes
            rows.append([f"A-{100 + index}", name, f"{r.uniform(3, 40):.2f}"])
        valid = csv_text(rows)
        quoted = f'"{rows[3][1]}",'
        assert quoted in valid, "the quoted field is expected in the generated CSV"
        broken = valid.replace(quoted, quoted[:-2] + ",", 1)
        try:
            list(csv.reader(io.StringIO(broken, newline=""), strict=True))
        except csv.Error:
            return broken
        raise AssertionError("the damaged CSV was expected to be malformed")

    def header_only_csv(self) -> str:
        """A valid CSV from which every data row was removed."""
        return csv_text([["codice", "descrizione", "prezzo", "fornitore"]])

    def weird_characters_text(self) -> str:
        """A normal text into which unusual characters are injected on purpose.

        Injected: zero-width spaces and soft hyphens inside words, non-breaking
        spaces, a bell character, tabs and repeated spaces, long runs of blank
        lines, decomposed accents (``e`` + combining accent), typographic
        punctuation, emoji and other alphabets.  The last line is plain text so
        a search for "riunione" must succeed after normalization.
        """
        r = self.rng
        words = self.paragraph(3).split(" ")
        for index in r.sample(range(len(words)), 4):
            word = words[index]
            if len(word) > 4:
                cut = r.randint(2, len(word) - 2)
                words[index] = word[:cut] + r.choice(["​", "­"]) + word[cut:]
        words[r.randrange(len(words))] += " \x07"                       # bell character
        body = " ".join(words).replace(" ", " ", 3)                # a few non-breaking spaces
        title = "Qualità e perché: note su caratteri speciali"
        text = (
            f"{title}​\n"
            f"Data: {DATE_WEIRD.isoformat()}\n"
            "\n"
            f"{body}\n"
            "\n\n\n\n"
            "Virgolette “tipografiche” e apostrofi ’curvi’, trattini – e — lunghi, "
            "puntini… e simboli: € £ © ™ °.\n"
            "Emoji: \U0001F680 ✅ \U0001F4C4. "
            "Altri alfabeti: Борщ, αβγ, 日本語のメモ.\n"
            "Tabulazioni\tinterne\te    spazi      ripetuti.\n"
            "Fine del documento: la parola chiave più cercata è riunione."
        )
        return unicodedata.normalize("NFD", text)   # accents become letter + combining mark

    def binary_garbage(self) -> bytes:
        """A PNG header followed by random bytes: it contains NUL bytes, so it is not text."""
        return PNG_HEADER + self.rng.randbytes(2000)

    # -- put everything on disk ----------------------------------------------------

    def build(self) -> List[Path]:
        """Create every file of the archive and return their paths."""
        self.written = []
        # 15 healthy documents
        self.write("procedure/backup_server.txt", self.backup_server_text())
        self.write("procedure/accesso_vpn_faq.md", self.vpn_faq_text())
        self.write("procedure/linee_guida_sicurezza.md", self.security_guidelines_text())
        self.write("verbali/verbale_riunione_2024-05-20.txt", self.minutes_text(), newline="\r\n")
        self.write("verbali/nota_ferie_estive.txt", self.holiday_note_text())
        self.write("verbali/note_release_2024-07-02.md", self.release_notes_text())
        self.write("verbali/appunti_senza_titolo.md", self.untitled_notes_text())
        self.write("verbali/bozza_policy_smart_working.md", self.draft_policy_unclosed())
        self.write("schede_tecniche/scheda_stampante_reparto.txt", self.printer_sheet_text(),
                   encoding="cp1252")
        self.write("schede_tecniche/inventario_hardware.csv", csv_text(self.hardware_inventory_rows()))
        self.write("schede_tecniche/contatti_fornitori.csv",
                   csv_text(self.suppliers_rows(), delimiter=";"))
        self.write("dati/registro_interventi.csv", csv_text(self.interventions_rows()))
        self.write("dati/ordini_irregolari.csv", self.irregular_orders_text())
        self.write("varie/caratteri_strani.txt", "﻿" + self.weird_characters_text(),
                   newline="\r\n")
        self.write("varie/manuale_operativo_lungo.txt", self.long_manual())
        # 8 problem files
        self.write("varie/vuoto.txt", b"")
        self.write("varie/solo_spazi.txt", "   \n\n \t \n   \n")
        self.write("varie/dump_corrotto.txt", self.binary_garbage())
        self.write("dati/solo_intestazione.csv", self.header_only_csv())
        self.write("dati/export_corrotto.csv", self.corrupt_csv())
        self.write("varie/scheda_prodotto.pdf", FAKE_PDF)
        self.write("varie/backup_vecchio.xyz", self.sentence(8) + "\n")
        self.write("varie/promemoria_senza_estensione", self.sentence(8) + "\n")
        return self.written


def generate(root: Path = DEFAULT_ROOT, seed: int = DEFAULT_SEED) -> List[Path]:
    """Create the sample archive in ``root`` and return the paths of the files written."""
    return ArchiveBuilder(Path(root), seed).build()


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Command-line entry point: create the archive and print a one-line summary."""
    parser = argparse.ArgumentParser(description="Generate the kb-parser sample archive.")
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_ROOT,
                        help=f"folder to write into (default: {DEFAULT_ROOT})")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED,
                        help=f"random seed (default: {DEFAULT_SEED})")
    args = parser.parse_args(argv)
    files = generate(args.output, args.seed)
    print(f"Created {len(files)} files in {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
