# Installazione

> Stato: esiste solo il **laboratorio** (computer). Non c'è ancora nulla da installare sulla console.

## 1. Laboratorio e Desktop Sync Bridge (Windows, macOS, Linux)

Requisiti: Python ≥ 3.10.

```sh
git clone <questo repository> rx3-library-manager
cd rx3-library-manager
python -m pip install -e ".[test]"          # nessuna dipendenza a runtime
python -m pytest -q                          # 82 passed, 3 skipped
```

Opzionale, per i test di compatibilità contro parser indipendenti (richiede `git` e `cargo`):

```sh
eval "$(tools/fetch_oracles.sh .oracles)"
python -m pytest -q                          # 89 passed
```

Opzionale, per la Route A (scrittura diretta in `master.db`, **sperimentale**):

```sh
python -m pip install -e ".[desktop]"        # installa pyrekordbox
```

## 2. Uso su una COPIA di una chiavetta

Lavorare sempre su una copia finché la Phase 2 non è chiusa.

```sh
rx3lm /Volumes/USB tree
rx3lm /Volumes/USB show "SETS/INBOX"
rx3lm /Volumes/USB move INBOX "WARM UP" 12,15-18 --dry-run
rx3lm /Volumes/USB move INBOX "WARM UP" 12,15-18
rx3lm /Volumes/USB contains 12
rx3lm /Volumes/USB undo
rx3lm /Volumes/USB log
rx3lm /Volumes/USB validate
```

Le playlist si indicano col nome, col percorso (`SETS/INBOX`) o con l'id numerico mostrato da `tree` (es. `5`). Le tracce con gli id di `show`.

## 3. Sincronizzazione con rekordbox

Sempre **prima** di un nuovo export.

Route B (solo funzioni ufficiali):
1. rekordbox → File → *Export Collection in xml format* → `collection.xml`
2. `rx3lm /Volumes/USB sync --collection-xml collection.xml` (piano)
3. `rx3lm /Volumes/USB sync --collection-xml collection.xml --apply --out import.xml`
4. rekordbox → Preferenze → Avanzate → rekordbox xml → seleziona `import.xml`; nella vista *rekordbox xml* importa le playlist; esegui i passi manuali elencati.

Route A (sperimentale, rekordbox chiuso, backup automatico):
```sh
rx3lm /Volumes/USB sync --masterdb --apply --backup-dir ~/rx3lm-backups
```

Conflitti: `--resolve <id USB>=console|desktop|skip|into:<id playlist desktop>`.

## 4. Console

Non disponibile. Il percorso previsto (Phase 5) è un modulo per Tratosca/rx3-toolkit caricato da `autoexec.bin` sulla chiavetta: nessun flash, rimozione = togliere la chiavetta e riavviare. Prerequisiti che dovrai procurarti tu, legalmente: firmware supportato, chiave di manutenzione ricavata dai sorgenti GPL pubblicati da Pioneer (procedura del toolkit). Nessuna installazione sull'hardware avverrà senza la tua autorizzazione esplicita.

## 5. Disinstallazione

Cancellare la cartella `RX3LM/` dalla chiavetta (dopo aver sincronizzato) e il repository dal computer.
