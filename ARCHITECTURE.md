# Architettura

## 1. Visione d'insieme

```
            XDJ-RX3 (rbp in RAM, via autoexec.bin del toolkit)              Computer
 ┌───────────────────────────────────────────────────────────────┐   ┌──────────────────────────┐
 │ UI nativa ──► servizi core Tratosca (pannelli, notice, input) │   │ Desktop Sync Bridge       │
 │                     │ coda richieste (lock-free)              │   │  rx3lm sync               │
 │                     ▼                                         │   │   ├ snapshot baseline/USB  │
 │  modulo library-manager (librx3_libmgr.so, ARMv7, C)          │   │   ├ merge a 3 vie          │
 │   ├ Engine  ── S1: funzioni DeviceSQL di rbp (thread DB)      │   │   ├ Route A: master.db     │
 │   │         └─ S2: porting C di rx3lm.pdb + WAL (punto sicuro) │   │   │  (pyrekordbox, exp.)   │
 │   ├ Journal (RX3LM/journal.jsonl) ── S3: solo journal          │   │   └ Route B: XML ufficiale │
 │   └ Snapshot read-only per la UI (Show containing playlists)  │   └────────────▲─────────────┘
 └───────────────▲───────────────────────────────────────────────┘                │
                 │                    chiavetta USB (FAT32/exFAT)                  │
                 └────── PIONEER/rekordbox/export.pdb · RX3LM/ (journal, WAL, baseline, backup) ┘
```

Il codice di questo repository oggi implementa **la colonna di destra e il motore di riferimento** (Python): è il laboratorio delle Phase 1–2 e la specifica eseguibile del modulo C.

## 2. Moduli del repository

| Modulo | Responsabilità | Stato |
|---|---|---|
| `rx3lm.pdb.strings` | codec stringhe DeviceSQL | testato |
| `rx3lm.pdb.reader` | parsing pagine/righe, tipi `Track`, `PlaylistNode`, `PlaylistEntry`, `RowRef` | testato + oracoli |
| `rx3lm.pdb.editor` | primitive chirurgiche: `append_row`, `delete_row`, `patch_u32`, allocazione pagine, stamp di generazione e sequenza | testato + oracoli |
| `rx3lm.pdb.blank` / `tracks` | creazione di database di prova non proprietari | testato |
| `rx3lm.pdb.validate` | invarianti strutturali e referenziali; nessun commit senza `ok` | testato |
| `rx3lm.pdb.lineage` | rileva re-export (righe spostate) | testato |
| `rx3lm.library` | operazioni utente + dati d'inversione (undo) | testato |
| `rx3lm.storage` | `Stick`, `Session`: lock, baseline, backup, WAL di pagina, journal, recovery, read-only | testato con interruzioni simulate |
| `rx3lm.journal` | JSONL append-only, folding degli stati, archivio, marcatura sync | testato |
| `rx3lm.sync.*` | snapshot, diff, merge, matching tracce, planner, adapter | testato in simulazione; Route A non testata su master.db reale |
| `rx3lm.cli` | interfaccia operatore del laboratorio | testato |
| `simulator/` | simulatore del flusso UI | **solo simulazione** |

## 3. Modulo console (progetto, non implementato)

Basato sul framework moduli di Tratosca/rx3-toolkit (API core v23), per restare reversibile e non flashare nulla.

```
mod/modules/library-manager/<fw>/
  manifest.json        requires: core
  module.sh            prepare: verifica rbp sha1, spazio, presenza export.pdb
  rx3_libmgr_module.c  descriptor rx3_module {start, stop, tick, track_did_load}
  libmgr_engine.c      porting C di rx3lm.pdb (nessuna allocazione nel thread UI)
  libmgr_wal.c         stesso formato WAL/journal del Python (test incrociati)
  libmgr_ui.c          pannello TRACK OPTIONS, destination picker, quick classify
```

### Thread e priorità

| Attività | Thread | Regole |
|---|---|---|
| Input (pad, tasti, touch) | thread input di `rbp` (handler del core) | accodare e tornare subito; nessun I/O |
| Disegno pannelli | render thread | legge solo snapshot immutabili |
| `tick()` ogni 50 ms | watcher del core | controlla code/esiti, posta notice |
| Operazioni DB (S2/S3) | **worker nostro**, SCHED_OTHER, nice 19, ioprio idle, affinità CPU 0–2 | unico proprietario di file e WAL |
| Operazioni DB (S1) | **thread server DB di `rbp`** (come già fa il core per i metadati) | mai concorrente con chiamate DeviceSQL guardate |

### Strategie di scrittura e attivazione

```
             verificata S1 (Phase 3+5)?
                  │ sì                       │ no
     operazioni via motore nativo      journal subito (S3) ── pannello mostra stato virtuale
     + refresh browser nativo           │
                                        └─ punto sicuro? (nessun deck carica da questa USB,
                                           nessun caricamento in corso) ──► S2: commit WAL
                                           + rilettura DB (connect/mount) ──► browser aggiornato
```

Ogni funzionalità parte read-only (Show containing playlists usa solo letture) e passa alle scritture solo dopo la validazione hardware (Phase 6). Le metriche richieste (CPU, memoria, latenza I/O, dropout, tempo di commit, tempo di refresh) sono raccolte dal worker e scritte nel log di sessione solo se il modulo di logging è attivo.

## 4. Formato condiviso Python ↔ C

Il modulo C dovrà produrre byte identici al motore Python per le stesse operazioni. Strategia di test: lo stesso set di casi (`tests/`) eseguito contro una build host del codice C, confrontando le immagini risultanti pagina per pagina.

## 5. Licenze

Il repository è MPL-2.0 per poter contribuire il modulo upstream a Tratosca/rx3-toolkit (MPL-2.0). Il motore è scritto da zero seguendo la documentazione di formato di rekordbox-pdb (MIT, attribuita); rekordcrate (MPL-2.0) e rekordbox-pdb sono usati solo come oracoli nei test, non inclusi.
