# Changelog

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
