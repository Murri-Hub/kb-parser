# kb-parser

Parser di documenti e indice per una knowledge base interna.

Data una cartella di file in formati diversi (`.txt`, `.md`, `.csv`), il programma ne estrae
contenuto e metadati, li **normalizza in un'unica rappresentazione** e costruisce un indice in cui
si può cercare, filtrare e fare statistiche. L'indice si salva in JSON e si ricarica senza rifare il
parsing. I file problematici (vuoti, corrotti, di formato non gestito) vengono **segnalati e saltati**
senza fermare gli altri, e alla fine si ottiene un riepilogo con le motivazioni.

Nessuna dipendenza esterna: solo libreria standard di Python (≥ 3.9).

## Installazione

```bash
git clone https://github.com/Murri-Hub/kb-parser.git
cd kb-parser

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -e .                   # installa il pacchetto e il comando `kb-parser`
pip install -r requirements.txt    # solo per i test (pytest) e per rigenerare l'archivio (faker)
```

## Uso rapido

```bash
# 1. Costruisce l'indice dall'archivio di prova e lo salva in kb_index.json
kb-parser build sample_archive

# 2. Interroga l'indice (senza rifare il parsing)
kb-parser list --sort words --reverse
kb-parser search persistente                  # in titolo e contenuto
kb-parser search persistente --scope title    # solo nel titolo
kb-parser search "certo lingua"               # più parole: devono esserci tutte
kb-parser search universita                   # senza accento trova "università"
kb-parser filter csv                          # solo un formato
kb-parser stats
kb-parser skipped                             # file scartati e motivazioni
kb-parser show procedure/backup_server.txt    # un documento nel dettaglio
```

L'archivio di prova è generato (vedi più sotto): le parole usate qui negli esempi sono quelle che
contiene, e cambiano se lo rigeneri con un altro seme. Per cercare altro, guarda i titoli con
`kb-parser list`.

Equivalente senza installare il comando: `python -m kb_parser build sample_archive`.
`kb-parser --help` e `kb-parser COMANDO --help` mostrano tutte le opzioni. L'indice predefinito è
`kb_index.json` nella cartella corrente; si cambia con `-o` (build) e `-i` (gli altri comandi).

### Esempio di output

```text
$ kb-parser build sample_archive
[SKIP] Skipped varie/vuoto.txt: File is empty or contains only whitespace
...
Ingestion summary
-----------------
Files found        : 23
Documents processed: 15
Documents skipped  : 8

Skipped by reason:
  empty_content        3
  unsupported_format   3
  corrupted_content    2

Skipped files:
  - dati/export_corrotto.csv: Malformed CSV: unexpected end of data
  - dati/solo_intestazione.csv: CSV file contains a header but no data rows
  - varie/backup_vecchio.xyz: Unsupported file extension '.xyz' (supported: .csv, .markdown, .md, .txt)
  - varie/dump_corrotto.txt: File contains NUL bytes: it looks like binary data
  - varie/promemoria_senza_estensione: File has no extension, cannot detect its format
  - varie/scheda_prodotto.pdf: Unsupported file extension '.pdf' (supported: .csv, .markdown, .md, .txt)
  - varie/solo_spazi.txt: File is empty or contains only whitespace
  - varie/vuoto.txt: File is empty or contains only whitespace
```

```text
$ kb-parser search universita
[ 41] varie/manuale_operativo_lungo.txt  (txt)
      Modello proattiva statica
      ...ligioso nave perché apparire soluzione. Università soffrire vento padrone bambin...
[  3] varie/caratteri_strani.txt  (txt)
      Help-desk sincronizzata esecutiva
      ...esentare operazione accanto sacrificio. università “ ” ’ – — … € £ © ™ ° 🚀 ✅ 📄...

2 result(s) for 'universita'
```

La ricerca ignora maiuscole e accenti (`universita` trova `Università` e `università`).

## Uso come libreria

```python
from pathlib import Path
from kb_parser import KnowledgeBase

kb = KnowledgeBase()
report = kb.ingest_directory(Path("sample_archive"))
print(report.format_summary())

hits = kb.search("persistente", scope="title")   # lista di SearchHit
docs = kb.filter_by_format("csv")                # lista di Document
stats = kb.statistics(top=3)                     # dizionario

kb.save(Path("kb_index.json"))
kb2 = KnowledgeBase.load(Path("kb_index.json"))  # nessun parsing
assert kb2.documents == kb.documents
```

## Come è fatto

```
src/kb_parser/
├── exceptions.py   eccezioni proprie, una per ogni caso problematico
├── text_utils.py   funzioni pure su stringhe: normalizzazione, conteggio parole, date
├── document.py     il modello: la classe Document
├── readers.py      BaseReader + un lettore per formato (TextReader, MarkdownReader, CsvReader)
├── index.py        KnowledgeBase: ingestione, ricerca, filtri, statistiche, salvataggio JSON
└── cli.py          interfaccia a riga di comando (importa tutto, nessuno importa lei)
```

Le dipendenze vanno in una sola direzione: `cli → index → readers → document → text_utils`
(più `exceptions`, usate da tutti).

### Il documento normalizzato

Ogni file, qualunque sia il formato di origine, diventa un `Document` con gli stessi campi:

| Campo           | Significato                                                              |
|-----------------|--------------------------------------------------------------------------|
| `path`          | percorso relativo alla cartella dell'archivio (identifica il documento)  |
| `title`         | titolo su una sola riga                                                  |
| `source_format` | formato di origine: `txt`, `md`, `csv`                                   |
| `date`          | data `YYYY-MM-DD` oppure `None`                                          |
| `word_count`    | numero di parole del contenuto                                           |
| `excerpt`       | breve estratto (circa 200 caratteri)                                     |
| `content`       | contenuto normalizzato in testo semplice                                 |
| `metadata`      | extra: codifica, dimensione, avvisi, forma del CSV, origine della data   |

`Document.create(...)` è l'unico punto in cui si calcolano `word_count` ed `excerpt`, così i
documenti sono coerenti per costruzione. Il resto del programma non sa più come era scritto
il file originale.

**Normalizzazione**: Unicode in forma NFC, a capo uniformati, rimossi caratteri di controllo e
invisibili (zero-width space, soft hyphen, BOM), spazi e tabulazioni ridotti, righe vuote
consecutive compresse.

**Titolo e data**, in ordine di priorità:

| Formato | Titolo                                                                    | Data                                                          |
|---------|---------------------------------------------------------------------------|---------------------------------------------------------------|
| `.txt`  | riga `Titolo:`/`Oggetto:`, altrimenti prima riga breve, altrimenti nome file | riga `Data:` nelle prime 20 righe, altrimenti data nel nome file |
| `.md`   | `title:` del front matter, altrimenti primo `#`, altrimenti nome file     | `date:` del front matter, riga `Data:`, nome file             |
| `.csv`  | nome file                                                                 | la più recente nelle colonne `data*`/`date*`, altrimenti nome file |

Date riconosciute: `2024-03-12`, `12/03/2024`, `12 marzo 2024`, `12 March 2024`.
Le date impossibili (`31/02/2024`) vengono ignorate.

### Gestione degli errori

Ogni problema ha una sua eccezione (tutte derivano da `KnowledgeBaseError`) e una `category`
usata nel riepilogo. L'indice cattura le eccezioni **per file**: un errore scarta quel file e il
parsing continua. Come ultima rete di sicurezza, anche un errore imprevisto in un lettore viene
contenuto e registrato come `unexpected_error`.

| Situazione                                              | Eccezione                | Categoria            |
|---------------------------------------------------------|--------------------------|----------------------|
| estensione non gestita o assente                        | `UnsupportedFormatError` | `unsupported_format` |
| file non apribile, permessi, cartella non leggibile     | `UnreadableFileError`    | `unreadable_file`    |
| file oltre 20 MiB                                       | `FileTooLargeError`      | `file_too_large`     |
| dati binari (byte NUL), codifica illeggibile, CSV con virgolette non chiuse | `CorruptedDocumentError` | `corrupted_content`  |
| file vuoto, solo spazi, CSV con sola intestazione       | `EmptyDocumentError`     | `empty_content`      |

Non sono errori, ma vengono segnalati in `metadata["warnings"]` e nel conteggio *With warnings*
di `stats`: file non UTF-8 letti come Windows-1252, righe CSV con numero di campi irregolare
(conservate, non scartate), front matter Markdown aperto ma mai chiuso (trattato come contenuto).
I file e le cartelle nascosti (nome che inizia con `.`) vengono ignorati.

### Aggiungere un formato

Basta **una classe nuova**: indice, modello e CLI non si toccano. La classe si registra da sola
per estensione. Esempio per i file `.log`:

```python
from kb_parser import BaseReader, ParsedContent

class LogReader(BaseReader):
    format_name = "log"
    extensions = (".log",)

    def parse(self, text, path):
        return ParsedContent(title="Registro " + path.stem, body=text)
```

Dopo la definizione, `kb.ingest_directory(...)` legge anche i `.log`. Se la nuova classe dichiara
un'estensione già gestita da un'altra, viene sollevato un `ValueError`: niente sorprese silenziose.
Un esempio completo (un lettore `.json`) è nel notebook.

### Formato dell'indice JSON

```json
{
  "format_version": 1,
  "created_at": "2026-10-23T19:20:00+00:00",
  "root": "sample_archive",
  "documents": [
    {
      "path": "procedure/backup_server.txt",
      "title": "Software fondamentale esplicita",
      "source_format": "txt",
      "date": "2023-12-10",
      "word_count": 129,
      "excerpt": "Titolo: Software fondamentale esplicita Data: 10/12/2023 Aut...",
      "content": "...",
      "metadata": {"encoding": "utf-8", "size_bytes": 1041, "date_source": "content"}
    }
  ],
  "skipped": [
    {"path": "varie/vuoto.txt", "category": "empty_content", "reason": "File is empty or contains only whitespace"}
  ]
}
```

Il file è UTF-8 leggibile (`ensure_ascii=False`), viene scritto prima in un file temporaneo e poi
spostato al suo posto (niente indici a metà in caso di interruzione), e `KnowledgeBase.load`
ne valida struttura e versione sollevando `IndexFormatError` se qualcosa non torna. L'elenco dei
file scartati viene salvato e ricaricato insieme ai documenti.

## L'archivio di prova

`sample_archive/` contiene 23 file generati: **15 documenti validi** (6 `.txt`,
5 `.md`, 4 `.csv`) e **8 casi problematici**, scelti per mettere alla prova il parser.

| File                                        | Caso limite                                                    | Esito                  |
|---------------------------------------------|----------------------------------------------------------------|------------------------|
| `varie/vuoto.txt`                           | 0 byte                                                         | scartato (vuoto)       |
| `varie/solo_spazi.txt`                      | solo spazi e a capo                                            | scartato (vuoto)       |
| `varie/dump_corrotto.txt`                   | dati binari con estensione `.txt`                              | scartato (corrotto)    |
| `dati/export_corrotto.csv`                  | virgolette non chiuse                                          | scartato (corrotto)    |
| `dati/solo_intestazione.csv`                | solo intestazione, nessun dato                                 | scartato (vuoto)       |
| `varie/scheda_prodotto.pdf`                 | estensione non prevista                                        | scartato (formato)     |
| `varie/backup_vecchio.xyz`                  | estensione non prevista                                        | scartato (formato)     |
| `varie/promemoria_senza_estensione`         | nessuna estensione                                             | scartato (formato)     |
| `varie/caratteri_strani.txt`                | BOM, zero-width, NBSP, emoji, CJK, accento scomposto, CRLF     | letto e normalizzato   |
| `varie/manuale_operativo_lungo.txt`         | ~49.000 parole (380 KB)                                        | letto, ricercabile     |
| `schede_tecniche/scheda_stampante_reparto.txt` | codifica Windows-1252, non UTF-8                            | letto, con avviso      |
| `dati/ordini_irregolari.csv`                | righe troppo corte/lunghe, riga vuota                          | letto, con avviso      |
| `dati/registro_interventi.csv`              | virgolette doppie e a capo dentro un campo                     | letto                  |
| `schede_tecniche/contatti_fornitori.csv`    | separatore `;` e accenti                                       | letto                  |
| `verbali/bozza_policy_smart_working.md`     | front matter aperto e mai chiuso                               | letto, con avviso      |
| `verbali/note_release_<data>.md`            | data solo nel nome del file                                    | letto                  |

Gli altri documenti sono casi "normali" (front matter, titolo da `#`, titolo dal nome del file, data
in formati diversi, file con a capo Windows).

### Come viene generato

Nessun file dell'archivio è scritto a mano, nemmeno una frase: li produce
`scripts/generate_sample_archive.py`, che non contiene testo di documenti.

* **Una tabella di specifiche (`SPECS`).** Ogni riga descrive un file, non il suo contenuto: percorso,
  formato, dove va la data (intestazione, front matter, nome del file, colonna di un CSV), codifica,
  a capo ed eventuale difetto da applicare.
* **Il contenuto è generato.** Titoli, paragrafi, elenchi, tabelle, nomi, aziende, numeri e date
  vengono da [Faker](https://faker.readthedocs.io) in italiano. Per ogni formato un piccolo
  *renderer* li scrive con la sintassi giusta: righe `Titolo:` e `Data:` per il testo, `#`, `**` e `|`
  per Markdown, colonne e virgolette (con il modulo `csv`) per il CSV. Le parole sono italiane ma in
  ordine casuale: la struttura dei documenti è realistica, il senso no. Gli indirizzi email usano il
  dominio `.example`, riservato agli esempi: non puntano a siti reali.
* **I casi problematici nascono rovinando un documento valido.** Si toglie la virgoletta di chiusura
  a un CSV (virgolette non chiuse), si elimina il secondo `---` del front matter (blocco mai chiuso),
  si salva un testo in Windows-1252, si accorciano o allungano alcune righe di un CSV (righe
  irregolari), si inseriscono caratteri invisibili in un testo normale. Per questo restano
  problematici con qualsiasi seme casuale.
* **Un manifest.** `generate()` restituisce, per ogni file, cosa deve trovare il parser (titolo, data
  e da dove viene) oppure perché il file va scartato. I test confrontano il parser con quel manifest
  su più semi, senza nominare nessuna parola dei documenti.
* **Cosa non è generato:** i nomi dei file (identificano i casi di prova, per esempio `vuoto.txt`) e
  alcune costanti di sintassi, cioè le etichette `Titolo:` e `Data:`, i caratteri invisibili e un
  campione di simboli e alfabeti.
* **Rigenerare** è facoltativo: l'archivio nella repository è già pronto.

  ```bash
  pip install -r requirements.txt                              # installa anche Faker
  python scripts/generate_sample_archive.py                    # riscrive sample_archive/
  python scripts/generate_sample_archive.py -o altra_cartella --seed 7
  ```

  Il seme (`--seed`, predefinito 2024) rende il risultato ripetibile: con lo stesso seme **e la
  stessa versione di Faker** i file sono identici. Con un'altra versione di Faker le parole possono
  cambiare, quindi il riferimento è l'archivio già presente. Due nomi di file contengono la data
  generata (`verbale_riunione_<data>.txt`, `note_release_<data>.md`) e cambiano con il seme: se
  rigeneri in una cartella già popolata, cancellala prima per non lasciare i file vecchi.

## Test

```bash
pytest
```

83 test: funzioni di testo, modello, lettori (compreso il test "un quarto formato = una classe"),
indice (ricerca, filtri, statistiche, salvataggio e ricarico), CLI, un controllo end-to-end
sull'archivio di prova (15 elaborati, 8 scartati, motivazioni attese) e il generatore dell'archivio
(ripetibilità e confronto del parser con il manifest su quattro semi). Questi ultimi 20 richiedono
Faker: senza, vengono saltati e ne restano 63.

## Notebook Colab

Il notebook `notebooks/kb_parser_demo.ipynb` clona questa repository, installa il pacchetto ed
esegue l'intero flusso: costruzione dell'indice, ricerche, filtri, statistiche, salvataggio e
ricarico, errori, aggiunta di un formato.

Link pubblico: **INSERIRE QUI IL LINK DEL NOTEBOOK COLAB**

## Limiti noti

* La ricerca è per sottostringa su titolo e contenuto, senza stemming né sinonimi
  (`backup` trova anche `backups`, ma non `copia di sicurezza`).
* L'indice sta interamente in memoria e nel JSON: adatto a centinaia o migliaia di documenti,
  non a milioni.
* I lettori leggono solo testo: PDF, DOCX e immagini sono volutamente fuori perimetro
  (basterebbe una classe in più per ciascuno, con la libreria adatta).
