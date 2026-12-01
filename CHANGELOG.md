# Changelog

## [0.3.0-alpha.2] — 2026-12-01

### Corretto
- Il download della chiave falliva con "No module named 'inflate64'": l'app non includeva `inflate64` (archivi Deflate64 di Pioneer) né `certifi`. Ora sono inclusi, la build si rifiuta di partire se mancano e il self-test dell'app li importa.

## [0.3.0-alpha.1] — 2026-11-30

### Aggiunto
- **App desktop** "RX3 Library Manager" (Windows `.exe`, macOS `.dmg`, Linux): scheda Console (playlist della scheda LIBRARY con anteprima, firmware, installazione/rimozione del mod con modulo ARM precompilato e download della chiave con consenso) e scheda rekordbox (scelte della console, ricerca automatica dell'XML, controllo, conflitti, applicazione con istruzioni).
- `packaging/rx3lm.spec`, icona, workflow GitHub Actions `desktop-app.yml` (build per tutte le piattaforme, release sui tag `v*`).
- Test end to end dell'app (sorgenti e app impacchettata) con Chromium.

## [0.2.0.dev0] — 2026-11-29

Classificazione: **sperimentale**. Modulo console compilato e testato su host, **non eseguito su hardware**.

### Aggiunto
- `native/libmgr`: motore console in C freestanding (nessuna allocazione, solo la libc esportata da `rbp`): lettura read-only di `export.pdb`, riconoscimento della traccia caricata dal percorso, stato virtuale delle destinazioni rapide, tap/MOVE/UNDO scritti in `RX3LM/console.jsonl`.
- `toolkit/library-manager`: modulo Tratosca/rx3-toolkit con la scheda LIBRARY (pannello nativo), notifiche, opzioni Utility `LIBRARY TAP` e `LIBRARY BUTTONS`, artwork delle schede derivata dalle schede native.
- `toolkit/core-library-tab.patch`: estensione minima del core (5 immagini di scheda) con i relativi test del toolkit.
- `tools/build_toolkit.sh`, `tools/make_tab_art.py`, `tools/preview_library.py`.
- `rx3lm console`, `rx3lm quick`; `sync --apply` applica prima le modifiche fatte sulla console.
- Test: motore C contro Python (anche su 5 export reali), modulo compilato su host con servizi simulati.

## [0.1.0.dev0] — 2026-11-28

Classificazione: **sperimentale / testato in simulazione**. Nulla è validato su hardware o su rekordbox desktop.

### Aggiunto
- Phase 0: rapporto di fattibilità, analisi di fonti, hardware, firmware, formati, architettura, UX, protocollo di sync, sicurezza, piano di test.
- `rx3lm.pdb`: lettore DeviceSQL, editor chirurgico (append, cancellazione via bit di presenza, patch in place), builder di database vuoti, validatore strutturale e referenziale, controllo di lineage.
- `rx3lm.library`: add, move, remove, create, rename, delete, riordino, spostamento di playlist/cartelle, show containing playlists, ricerca; inverso registrato per ogni operazione.
- `rx3lm.storage`: WAL di pagina, journal JSONL, baseline, 5 backup rotanti, lock, recovery dopo interruzione, read-only, dry-run, undo persistente.
- `rx3lm.sync`: snapshot e diff di stato, merge a tre vie, matching tracce, planner con conflitti espliciti, adapter in memoria, Route A (master.db via pyrekordbox, non testata su DB reale), Route B (XML ufficiale), Route D (Tag List nativa → playlist esistente).
- CLI `rx3lm`.
- Simulatore del flusso UI (`simulator/index.html`).
- 89 test (oracoli inclusi), benchmark host.
