# Note di rilascio gestionale 4.2

Questa versione introduce l'**esportazione in CSV** dei report e corregge alcuni
errori nel calcolo dei totali.

## Novità

- Esportazione dei report in formato CSV con separatore configurabile.
- Nuovo filtro per intervallo di date nella schermata degli ordini.
- Ricerca rapida dei clienti con `Ctrl+K`.

## Correzioni

- Corretto l'arrotondamento dell'IVA nelle fatture con più aliquote.
- Risolto un blocco all'apertura dei report con più di 10000 righe.

## Aggiornamento

```bash
./gestionale-upgrade --from 4.1 --to 4.2
```

Prima di aggiornare esegui un backup completo (vedi la procedura di backup).
