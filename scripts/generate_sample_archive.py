"""Generate the ``sample_archive`` folder used to demo and test kb-parser.

The archive describes a fictional company ("Meridiana Servizi S.r.l.") and is
deliberately messy: besides 15 healthy documents it contains empty files,
binary garbage, a wrong encoding, an irregular CSV, strange characters, a
very long file and unsupported extensions.

Run from the repository root::

    python scripts/generate_sample_archive.py

The output is deterministic, so re-running it recreates identical files.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "sample_archive"


def write(relative: str, content, encoding: str = "utf-8", newline: str = "\n") -> None:
    """Write text (or raw bytes) into the archive, creating folders as needed."""
    target = ROOT / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        target.write_bytes(content)
    else:
        target.write_bytes(content.replace("\n", newline).encode(encoding))


# ---------------------------------------------------------------------------
# Healthy documents
# ---------------------------------------------------------------------------

BACKUP_SERVER = """\
Titolo: Procedura di backup dei server aziendali
Data: 12/03/2024
Autore: Reparto IT - Meridiana Servizi S.r.l.

1. Scopo
Questa procedura descrive come vengono eseguiti, verificati e ripristinati i backup
dei server di produzione (file server, database gestionale, posta elettronica).

2. Pianificazione
Il backup completo viene eseguito ogni domenica alle 02:00. I backup incrementali
vengono eseguiti ogni notte, dal lunedì al sabato, alle 23:30. Le copie sono
conservate per 30 giorni sul NAS interno e per 12 mesi nel servizio di archiviazione
cloud, cifrate con una chiave custodita dal responsabile IT.

3. Verifica
Ogni lunedì mattina il tecnico di turno controlla il rapporto automatico inviato
dal sistema di backup. In caso di errore deve aprire un ticket con priorità alta
e avvisare il responsabile entro un'ora.

4. Ripristino
Il ripristino di un singolo file può essere richiesto tramite ticket. Il ripristino
completo di un server richiede l'autorizzazione scritta della direzione.
Il test di ripristino viene eseguito ogni trimestre e registrato nel verbale
di verifica.

5. Contatti
Per urgenze fuori orario chiamare il numero di reperibilità IT indicato nella
rubrica interna.
"""

VPN_FAQ = """\
# Domande frequenti sulla VPN aziendale

Questa pagina raccoglie le risposte alle domande **più comuni** sull'accesso da
remoto. Per i dettagli tecnici consulta la [guida completa](https://intranet.example.com/vpn).

## Come richiedo l'accesso?

Apri un ticket al reparto IT indicando nome, reparto e motivo della richiesta.
L'accesso viene attivato entro *due giorni lavorativi* dopo l'approvazione del
tuo responsabile.

## Quale software devo installare?

Il client ufficiale è disponibile sul portale interno. Non usare client alternativi:
non sono supportati e possono compromettere la sicurezza.

- Windows 10 o superiore
- macOS 13 o superiore
- Ubuntu 22.04 LTS

## La connessione cade spesso, cosa faccio?

1. Verifica la tua connessione a Internet.
2. Riavvia il client VPN.
3. Se il problema persiste apri un ticket allegando il file di log (`vpn_client.log`).

> Ricorda: la VPN va usata solo per attività di lavoro.

---

Ultimo aggiornamento a cura del reparto IT.
"""

SECURITY_GUIDELINES = """\
---
title: "Linee guida di sicurezza informatica"
date: 2024-01-15
author: Reparto IT
tags: sicurezza, policy
---

# Linee guida di sicurezza informatica

Queste linee guida si applicano a tutti i dipendenti e collaboratori di
Meridiana Servizi S.r.l.

## Password

* Usa password di almeno **14 caratteri**.
* Non riutilizzare la stessa password su servizi diversi.
* Abilita sempre l'autenticazione a due fattori dove disponibile.

## Posta elettronica

Diffida dei messaggi che chiedono credenziali o pagamenti urgenti. In caso di
dubbio inoltra il messaggio a `sicurezza@meridiana.example` senza aprire gli allegati.

## Dispositivi

| Dispositivo | Regola |
|-------------|--------|
| Portatile   | Disco cifrato e blocco schermo dopo 5 minuti |
| Smartphone  | PIN o biometria, aggiornamenti automatici |
| Chiavette USB | Vietate senza autorizzazione |

## Segnalazione incidenti

Ogni incidente di sicurezza va segnalato entro 24 ore al reparto IT.
"""

MEETING_MINUTES = """\
Verbale della riunione di coordinamento
Data: 20 maggio 2024
Presenti: Rossi (direzione), Bianchi (IT), Verdi (amministrazione), Neri (acquisti)

Ordine del giorno
1. Stato del progetto di migrazione della posta elettronica
2. Rinnovo delle licenze software
3. Piano ferie estive

Punto 1 - Migrazione posta elettronica
Bianchi riferisce che la migrazione delle prime 40 caselle è stata completata senza
interruzioni. Le restanti 85 caselle saranno migrate entro il 14 giugno. Si decide di
mantenere il vecchio server in sola lettura per 60 giorni.

Punto 2 - Licenze software
Neri presenta tre offerte per il rinnovo. Si sceglie l'offerta con pagamento annuale,
che consente un risparmio del 12% rispetto al canone mensile.

Punto 3 - Ferie estive
Verdi ricorda che le richieste vanno inviate entro il 15 giugno. Si concorda che
almeno due persone per reparto restino in servizio ad agosto.

Azioni
- Bianchi: calendario definitivo della migrazione entro il 24 maggio.
- Neri: ordine delle licenze entro il 31 maggio.
- Verdi: raccolta delle richieste di ferie.

La riunione termina alle 11:45.
"""

HOLIDAY_NOTE = """\
Nota interna sulle ferie estive

Data: 3 giugno 2024

A tutto il personale,

le richieste di ferie per il periodo estivo devono essere presentate entro il
15 giugno tramite il modulo disponibile sul portale. Per garantire la continuità
del servizio, nelle settimane centrali di agosto dovranno restare in servizio
almeno due persone per reparto.

Le richieste verranno approvate in ordine di arrivo, tenendo conto delle esigenze
organizzative. Per dubbi rivolgersi all'amministrazione.

Grazie per la collaborazione.
"""

RELEASE_NOTES = """\
# Note di rilascio gestionale 2.3

Questa versione introduce l'**esportazione in CSV** dei report e corregge alcuni
errori nel calcolo dei totali.

## Novità

- Esportazione dei report in formato CSV con separatore configurabile.
- Nuovo filtro per intervallo di date nella schermata degli ordini.
- Ricerca rapida dei clienti con `Ctrl+K`.

## Correzioni

- Corretto l'arrotondamento dell'IVA nelle fatture con più aliquote.
- Risolto un blocco all'apertura dei report con più di 10.000 righe.

## Aggiornamento

```bash
./gestionale-upgrade --from 2.2 --to 2.3
```

Prima di aggiornare esegui un backup completo (vedi la procedura di backup).
"""

NOTES_NO_TITLE = """\
Appunti presi durante il workshop sul riuso dei documenti.

Idee emerse:
- creare un indice unico per tutti i documenti interni
- usare nomi di file coerenti (data, argomento, versione)
- archiviare i verbali in una cartella per anno

Da approfondire con l'ufficio acquisti: possibilità di un sistema di gestione
documentale condiviso.
"""

# Opens a front matter block that is never closed: must be kept, with a warning.
DRAFT_POLICY = """\
---
title: Bozza policy smart working
date: 2024-06-01

# Bozza policy smart working

Il presente documento è una **bozza** e non è ancora stato approvato.

Il lavoro da remoto è consentito fino a due giorni a settimana, previo accordo
con il proprio responsabile. Restano valide le linee guida di sicurezza
informatica e le regole di accesso tramite VPN.

Punti ancora da definire:
- rimborso delle spese di connessione
- orari di reperibilità
"""

PRINTER_SHEET = """\
Scheda tecnica - Stampante multifunzione di reparto
Data: 08/02/2024

Modello: Meridiana MF-4200 (fittizio)
Tipo: laser a colori, A4/A3
Velocità: 35 pagine al minuto
Risoluzione: 1200 × 1200 dpi — fronte/retro automatico
Consumo: 0,9 kWh in stampa, 1,2 W in stand-by
Prezzo di listino: 1.250 € + IVA

Note di installazione
La stampante va collocata in un ambiente con temperatura tra 10 °C e 32 °C.
Non è indicata per ambienti polverosi. Il toner originale è l'unico garantito;
è l'unica opzione supportata dal contratto di assistenza.
"""

HARDWARE_INVENTORY = """\
codice,tipo,marca,modello,reparto,data_acquisto,stato
PC-001,portatile,Lenovo,ThinkPad E14,Amministrazione,2022-03-14,in uso
PC-002,portatile,Lenovo,ThinkPad E14,Amministrazione,2022-03-14,in uso
PC-003,desktop,HP,EliteDesk 800,Magazzino,2021-09-02,in uso
PC-004,portatile,Dell,Latitude 5420,Vendite,2023-01-20,in uso
PC-005,portatile,Dell,Latitude 5420,Vendite,2023-01-20,in riparazione
MON-001,monitor,Dell,P2422H,Amministrazione,2022-03-14,in uso
MON-002,monitor,Dell,P2422H,Vendite,2023-01-20,in magazzino
STP-001,stampante,Meridiana,MF-4200,Amministrazione,2024-02-08,in uso
NAS-001,nas,Synology,DS923+,Sala server,2023-06-30,in uso
SW-001,switch,Netgear,GS724T,Sala server,2020-11-05,da sostituire
"""

SUPPLIERS = """\
ragione_sociale;referente;telefono;email;categoria;note
Alfa Forniture S.r.l.;Giulia Marchetti;02 5550101;g.marchetti@alfa.example;cancelleria;consegna in 48 ore
TecnoPiù S.p.A.;Davide Colombo;06 5550102;d.colombo@tecnopiu.example;informatica;sconto del 10% sopra 5.000 €
Café Rapido;Chiara Fontana;011 5550103;c.fontana@caferapido.example;ristorazione;fornitura mensile caffè
Elettra Impianti;Luca Gallo;051 5550104;l.gallo@elettra.example;manutenzione;intervento urgente h24
Società Ünïversale;Anna Riva;045 5550105;a.riva@universale.example;pulizie;contratto annuale
"""

INTERVENTIONS = '''\
data_intervento,tecnico,reparto,descrizione,durata_minuti
2024-02-05,Bianchi,Amministrazione,"Sostituzione toner, pulizia testine",25
2024-02-19,Bianchi,Vendite,"Reinstallazione client VPN, verifica certificato",40
2024-03-04,Conti,Magazzino,"Cablaggio nuova postazione
con presa a muro e patch panel",90
2024-03-18,Conti,Sala server,"Sostituzione ventola, pulizia filtri",55
2024-04-09,Bianchi,Amministrazione,"Aggiornamento sistema operativo, riavvio ""forzato""",35
2024-05-14,Conti,Vendite,Configurazione nuova casella di posta,20
'''

# Irregular rows: some too short, some too long. Must be kept, with a warning.
IRREGULAR_ORDERS = """\
ordine,cliente,importo,data_ordine,stato
ORD-1001,Rossi S.r.l.,1200.50,2024-01-10,evaso
ORD-1002,Bianchi & C.,340.00,2024-01-12
ORD-1003,Verdi S.p.A.,89.90,2024-01-15,evaso,priorità alta,nota extra
ORD-1004,Neri
ORD-1005,Gialli S.r.l.,2150.00,2024-02-02,in lavorazione

ORD-1006,Blu Servizi,76.20,2024-02-11,evaso
"""

WEIRD_CHARS = (
    "Qualità e perché: note su caratteri speciali​\n"
    "Data: 2024-09-11\n"
    "\n"
    "Questo file è un test per la normalizzazione. Contiene spazi non separabili, "
    "parole con zero-width space (ri​unione, pro​cedura), il soft­hyphen e un segno di campanello \x07 "
    "in mezzo al testo.\n"
    "\n\n\n\n"
    "Virgolette “tipografiche” e apostrofi ’curvi’, trattini – e — lunghi, "
    "puntini… e simboli: € £ © ™ °.\n"
    "Emoji: \U0001F680 ✅ \U0001F4C4. Altri alfabeti: Борщ, αβγ, 日本語のメモ.\n"
    "Tabulazioni\tinterne\te    spazi      ripetuti.\n"
    "Fine del documento: la parola chiave più cercata è riunione."
)


def build_long_manual() -> str:
    """Generate a ~50,000-word operating manual, deterministically."""
    rng = random.Random(2024)
    subjects = [
        "L'operatore", "Il tecnico di turno", "Il responsabile di reparto",
        "Il sistema di controllo", "La squadra di manutenzione", "Il capoturno",
    ]
    actions = [
        "verifica lo stato dei sensori", "registra i valori nel quaderno di bordo",
        "controlla la pressione dell'impianto", "esegue la pulizia dei filtri",
        "segnala eventuali anomalie al responsabile", "sostituisce i componenti usurati",
        "esegue il test di funzionamento", "aggiorna il registro delle manutenzioni",
        "ispeziona le guarnizioni e i raccordi", "calibra gli strumenti di misura",
    ]
    conditions = [
        "all'inizio di ogni turno", "ogni settimana", "dopo ogni intervento",
        "prima dell'avvio dell'impianto", "in presenza di vibrazioni anomale",
        "in caso di allarme", "al termine del ciclo di produzione", "una volta al mese",
    ]
    outcomes = [
        "In caso di esito negativo l'impianto va fermato.",
        "I risultati devono essere confrontati con i valori di riferimento.",
        "Le operazioni vanno documentate sul registro apposito.",
        "Se necessario si richiede il supporto del fornitore.",
        "Nessuna ulteriore azione è richiesta se i valori rientrano nei limiti.",
    ]
    lines = [
        "Titolo: Manuale operativo dell'impianto di confezionamento",
        "Data: 02/09/2024",
        "",
        "Questo manuale descrive le operazioni di conduzione e manutenzione dell'impianto.",
        "",
    ]
    for chapter in range(1, 13):
        lines.append(f"CAPITOLO {chapter}")
        lines.append("")
        for _ in range(45):
            sentences = []
            for _ in range(rng.randint(3, 5)):
                sentences.append(
                    f"{rng.choice(subjects)} {rng.choice(actions)} {rng.choice(conditions)}. "
                    f"{rng.choice(outcomes)}"
                )
            lines.append(" ".join(sentences))
            lines.append("")
        if chapter == 10:
            lines.append(
                "Attenzione: la valvola di sfiato secondaria deve restare chiusa durante il lavaggio."
            )
            lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Problem files
# ---------------------------------------------------------------------------

BINARY_GARBAGE = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x01\x00" + bytes(range(256)) * 12
)

CORRUPT_CSV = (
    'codice,descrizione,prezzo\n'
    'A-100,"Cavo di rete, 2 metri",4.50\n'
    'A-101,"Cavo di rete, 5 metri",7.80\n'
    'A-102,"Adattatore USB-C con descrizione mai chiusa,12.00\n'
    'A-103,Hub USB,19.90\n'
)

HEADER_ONLY_CSV = "codice,descrizione,prezzo,fornitore\n"

FAKE_PDF = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"


def main() -> int:
    """Create every file of the sample archive."""
    write("procedure/backup_server.txt", BACKUP_SERVER)
    write("procedure/accesso_vpn_faq.md", VPN_FAQ)
    write("procedure/linee_guida_sicurezza.md", SECURITY_GUIDELINES)
    write("verbali/verbale_riunione_2024-05-20.txt", MEETING_MINUTES, newline="\r\n")
    write("verbali/nota_ferie_estive.txt", HOLIDAY_NOTE)
    write("verbali/note_release_2024-07-02.md", RELEASE_NOTES)
    write("verbali/appunti_senza_titolo.md", NOTES_NO_TITLE)
    write("verbali/bozza_policy_smart_working.md", DRAFT_POLICY)
    write("schede_tecniche/scheda_stampante_reparto.txt", PRINTER_SHEET, encoding="cp1252")
    write("schede_tecniche/inventario_hardware.csv", HARDWARE_INVENTORY)
    write("schede_tecniche/contatti_fornitori.csv", SUPPLIERS)
    write("dati/registro_interventi.csv", INTERVENTIONS)
    write("dati/ordini_irregolari.csv", IRREGULAR_ORDERS)
    write("varie/caratteri_strani.txt", "﻿" + WEIRD_CHARS, newline="\r\n")
    write("varie/manuale_operativo_lungo.txt", build_long_manual())

    write("varie/vuoto.txt", b"")
    write("varie/solo_spazi.txt", "   \n\n \t \n   \n")
    write("varie/dump_corrotto.txt", BINARY_GARBAGE)
    write("dati/solo_intestazione.csv", HEADER_ONLY_CSV)
    write("dati/export_corrotto.csv", CORRUPT_CSV)
    write("varie/scheda_prodotto.pdf", FAKE_PDF)
    write("varie/backup_vecchio.xyz", "dati di un vecchio formato proprietario\n")
    write("varie/promemoria_senza_estensione", "Ricordarsi di rinnovare il certificato.\n")

    files = sorted(p for p in ROOT.rglob("*") if p.is_file())
    print(f"Created {len(files)} files in {ROOT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
