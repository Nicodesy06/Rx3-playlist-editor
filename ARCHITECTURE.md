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

## 3. Modulo console (v1 implementata, non provata su hardware)

Costruito nel framework moduli di Tratosca/rx3-toolkit (API core v23, commit fissato `692c757`) da `tools/build_toolkit.sh`.

```
toolkit/library-manager/
  manifest.json                 requires core · conflicts stems · opzioni Utility mode/buttons
  module.sh                     link /tmp/rx3-libmgr → chiavetta, export opzioni, artwork slot 11–15
  rx3_library_manager_module.c  riga del pannello, job sul loader, notifiche, impostazioni
  assets/*.rgb565               schede LIBRARY (derivate dalle schede native, + conversione LIGHT)
toolkit/core-library-tab.patch  5 ID immagine 0x160b–0x160f + selezione in performance_tab_image()
native/libmgr/lm.c, lm.h        motore condiviso con i test host
```

### Thread

| Attività | Thread | Regole rispettate |
|---|---|---|
| `fire()` (tocco) | input di `rbp` | accoda un job, nessun I/O |
| `caption` / `is_on` / `kind` | render | legge solo atomici pubblicati |
| `track_did_load()` | caricamento nativo | copia il percorso (seqlock), accoda un job |
| `tick()` ogni 50 ms | watcher del core | lettura impostazione MOVE (1 s), ricarica se manca la libreria (2 s), controllo modifiche dell'export (5 s) |
| lettura export, journal, tap, undo | **loader worker del core** (seriale, fuori dai thread del player) | unico proprietario di `lib` e dei file |

### Strategia di scrittura: S3 (solo journal)

La console non scrive mai `export.pdb`: lo legge read-only e aggiunge righe a `RX3LM/console.jsonl` (append + fsync). Lo stato virtuale (export + tocchi) è ciò che la scheda mostra. Il computer applica il journal con lo storage crash-safe (WAL) e poi sincronizza la Collection. S1 (motore nativo di `rbp`) e S2 (scrittura ai punti sicuri) restano gli sviluppi successivi: servono perché anche il browser nativo mostri subito le modifiche.

### Memoria

Statica, nessuna allocazione: ~1 MiB per la tabella delle tracce (65 536 slot), ~370 KiB per l'albero (4 096 nodi), 16 KiB di bitset per ciascuna delle fino a 6 destinazioni. Limiti: 32 768 tracce, track id < 131 072.

## 4. Formato condiviso Python ↔ C

Il modulo C dovrà produrre byte identici al motore Python per le stesse operazioni. Strategia di test: lo stesso set di casi (`tests/`) eseguito contro una build host del codice C, confrontando le immagini risultanti pagina per pagina.

## 5. Licenze

Il repository è MPL-2.0 per poter contribuire il modulo upstream a Tratosca/rx3-toolkit (MPL-2.0). Il motore è scritto da zero seguendo la documentazione di formato di rekordbox-pdb (MIT, attribuita); rekordcrate (MPL-2.0) e rekordbox-pdb sono usati solo come oracoli nei test, non inclusi.
