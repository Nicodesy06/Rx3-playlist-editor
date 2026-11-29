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

## 4. Console: scheda LIBRARY (sperimentale, non ancora provata su hardware)

Tutto vive sulla chiavetta. **Reversibile**: spegni, togli la chiavetta, riaccendi e la console è originale. Nulla viene scritto nella memoria interna.

Prerequisiti, che solo tu puoi procurarti legalmente: firmware RX3 **1.19 o 1.20**; la chiave del percorso di manutenzione, ricavata dai sorgenti GPL pubblicati da Pioneer con la procedura del toolkit (*Getting a root filesystem*); Linux o macOS con `clang`, `lld`, `python3`, `git`.

```sh
tools/build_toolkit.sh                     # toolkit fissato + modulo + core patch → build/toolkit/build/librx3_core.so
cd build/toolkit
make autoexec KEY=/percorso/fuori/dal/repo/chiave MODULES="library-manager"
# copia build/autoexec.bin nella radice della chiavetta con l'export rekordbox
```

Sulla console: accendi **senza** chiavetta, attendi l'interfaccia, inserisci la chiavetta. Lo schermo si blocca per qualche secondo (il toolkit riavvia `rbp`) e poi compare la scheda `KEY | LIBRARY`.

Sul computer, una volta per chiavetta: `rx3lm /Volumes/USB quick "INBOX" "WARM UP" "PEAK TIME"`.

Avvertenze: STEMS e LIBRARY sono alternativi. Espelli la chiavetta dalla console prima di toglierla. Sul firmware 1.20 il toolkit ha un problema aperto (riproduzione ferma dopo il riavvio di `rbp`, issue #41): prova a casa prima di usarlo in un set. **Nessuna installazione sulla tua console avverrà da parte mia senza la tua autorizzazione esplicita.**

## 5. Disinstallazione

Cancellare la cartella `RX3LM/` dalla chiavetta (dopo aver sincronizzato) e il repository dal computer.
