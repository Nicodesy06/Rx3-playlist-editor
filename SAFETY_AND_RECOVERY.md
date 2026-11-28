# Sicurezza dei dati e recovery

Principio: la libreria dell'utente vale anni di lavoro. Ogni scrittura deve poter essere completata o annullata dopo un'interruzione in qualunque istante, e i file audio non vengono mai toccati.

## 1. Garanzie implementate (laboratorio)

| Misura | Implementazione | Test |
|---|---|---|
| Validazione prima della scrittura | `validate()` sull'immagine modificata; se fallisce non si scrive nulla | `test_invalid_post_image_never_written` |
| Database incompatibile | `Stick` apre in **read-only** se `export.pdb` non supera la validazione | `test_corrupt_database_is_read_only` |
| Backup | baseline intatta dalla prima modifica dopo ogni export + ultimi 5 stati (`RX3LM/backups/`) | `test_backups_rotate` |
| Scrittura transazionale | WAL di pagina (pre/post-image + SHA-256 dell'intero file prima/dopo), fsync, poi scrittura in place delle sole pagine toccate, fsync, verifica per rilettura | `test_commit_roundtrip_and_journal` |
| Recovery | all'apertura: WAL troncato → database intatto; hash = "dopo" → confermato; hash = "prima" → annullato; altrimenti redo dal WAL, poi undo, infine ripristino baseline + read-only | `test_power_loss_*`, `test_torn_wal_*`, `test_garbage_*` |
| Operazioni "prepared" orfane | riconciliate per hash dopo la recovery | `test_torn_wal_means_untouched` |
| Concorrenza | lock esclusivo (`O_EXCL`) con rilevamento lock orfani; rifiuto se `export.pdb` è cambiato da quando la sessione è iniziata | `test_concurrent_modification_refused`, `test_lock_*` |
| Spazio libero | rifiuto se manca spazio per backup + WAL + margine 1 MiB | codice `Session.commit` |
| Dry-run | `--dry-run`: valida e mostra le pagine toccate, non scrive | `test_dry_run_writes_nothing` |
| Undo | inverso esatto registrato per ogni operazione; cronologia persistente nel journal | `test_every_inverse_restores_state`, `test_undo_chain` |
| Re-export | rilevato via lineage; baseline rinnovata; modifiche non sincronizzate archiviate | `test_reexport_*`, `test_lineage` |
| Fuzzing con interruzioni | 6 sequenze × 60 operazioni casuali, 25% con interruzione: lo stato recuperato è sempre "prima" o "dopo", mai un terzo stato | `test_model_fuzz` |
| Nessuna cancellazione di audio | il codice non apre mai file fuori da `PIONEER/rekordbox/export.pdb` e `RX3LM/` | revisione del codice |

## 2. Perché un WAL e non "scrivi un file nuovo e rinominalo"

FAT/exFAT non garantiscono rename atomici né ordinamento delle scritture. Riscrivere l'intero `export.pdb` modifica la catena FAT e la directory; un'interruzione può lasciare un file troncato. Sovrascrivere 2–4 pagine già allocate non modifica i metadati del filesystem (salvo crescita del file) e il WAL, scritto e sincronizzato **prima**, contiene tutto il necessario per completare o annullare.

## 3. Limiti noti

- `fsync` su una chiavetta USB garantisce solo ciò che il controller della chiavetta garantisce; chiavette economiche possono mentire sul flush. Mitigazione: verifica per rilettura dopo ogni commit + baseline.
- La recovery su FAT è testata simulando interruzioni a livello di processo, **non** con interruzioni reali di alimentazione o estrazione fisica (Phase 6, chiavetta dedicata).
- Se `rbp` tiene aperto `export.pdb` con una propria cache, una scrittura esterna può essere invisibile o sovrascritta: per questo sulla console le scritture dirette sono permesse solo ai *punti sicuri* (S2) o tramite il motore nativo (S1). Vedi ARCHITECTURE.md.

## 4. Procedure manuali

| Situazione | Azione |
|---|---|
| Voglio tornare all'export originale | copiare `RX3LM/baseline/export.<sha>.pdb` su `PIONEER/rekordbox/export.pdb` (o rifare l'export da rekordbox) |
| Voglio tornare allo stato di N operazioni fa | `RX3LM/backups/export.seqNNNNNNNN.pdb` |
| Il tool segnala READ-ONLY | `rx3lm <usb> validate` per i dettagli; nessuna modifica è possibile finché il database non è valido |
| Togliere completamente il tool dalla chiavetta | cancellare la cartella `RX3LM/` (dopo aver sincronizzato) |

## 5. Regole per la console (Phase 5–6)

- Nessun firmware sperimentale sulla console principale senza autorizzazione esplicita, backup e recovery verificata.
- Solo percorso volatile (autoexec da chiavetta, nulla in flash): togliere la chiavetta e riavviare ripristina lo stato originale.
- Il modulo verifica il checksum di `rbp` e si disattiva su versioni non registrate.
- Una funzionalità che peggiora la riproduzione (dropout, ritardi di caricamento, UI) non viene abilitata nella release.
