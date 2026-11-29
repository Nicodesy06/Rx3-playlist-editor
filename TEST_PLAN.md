# Piano di test

Tre livelli, tenuti rigorosamente separati:

| Livello | Dove | Cosa dimostra |
|---|---|---|
| **L1 – laboratorio** | `pytest` su host, dati sintetici + export reali pubblici | correttezza del motore, recovery, merge |
| **L2 – compatibilità rekordbox** | computer con rekordbox, chiavetta di prova | che rekordbox legge e importa i file modificati |
| **L3 – hardware** | XDJ-RX3, chiavetta dedicata, **solo con autorizzazione** | stabilità, audio, browser, interruzioni reali |

## L1 – Laboratorio (automatico)

`pytest` (oracoli opzionali: `eval "$(tools/fetch_oracles.sh)"`).

| Area | File | Copertura |
|---|---|---|
| Formato | `test_pdb_format.py` | codec stringhe (ASCII/UTF-16/lunghe), DB vuoto, bookkeeping append/delete, >255 slot/pagina, idempotenza finalize, validatore |
| Operazioni | `test_library_ops.py` | add (no duplicati), move (preserva altre appartenenze), remove (solo playlist scelta), create/rename/delete, cartelle, riordino, spostamento nodi, **inverso di ogni operazione**, nomi non validi, pagine non-playlist invariate |
| Storage | `test_storage.py` | commit+journal, dry-run, interruzione a 0/1/2 pagine scritte, WAL troncato, interruzione dopo la scrittura, pagine con dati spazzatura, modifica concorrente, lock vivo/orfano, DB corrotto → read-only, immagine non valida mai scritta, catena di undo, rotazione backup, re-export |
| Lineage | `test_lineage.py` | modifiche chirurgiche vs re-export |
| Sync | `test_sync.py` | merge (tutti i casi), matching tracce, propagazione move, modifica desktop concorrente preservata, conflitti (delete vs modifica, collisione nome), rename + cartelle nuove + mapping persistente, Tag List nativa rilevata, Route D, Route B XML |
| Accettazione | `test_acceptance.py` | scenario §18 completo + 3000 tracce / 20 crate / 7 livelli di cartelle |
| Fuzzing | `test_model_fuzz.py` | 6×60 operazioni casuali vs modello, 25% con interruzione |
| Oracoli | `test_oracles.py` | rilettura da rekordbox-pdb e rekordcrate; modifica di 5 export reali |
| CLI | `test_cli.py` | flusso operatore |
| Prestazioni | `tools/bench.py` | tempi host, pagine scritte per operazione |

## L2 – Compatibilità rekordbox (manuale, Phase 2)

Prerequisiti: rekordbox (annotare versione), chiavetta **di prova** FAT32, libreria di prova (vedi §18: INBOX 100, WARM UP 30, PEAK TIME 30, MAYBE 10; nomi Unicode; titoli identici).

| # | Passo | Atteso | Esito |
|---|---|---|---|
| P2.1 | Esporta la libreria di prova sulla chiavetta. Copia di sicurezza della cartella `PIONEER/`. | — | |
| P2.2 | `rx3lm <usb> validate` | OK | |
| P2.3 | `rx3lm <usb> move INBOX "WARM UP" 1-10`, `add`, `remove`, `create`, `rename`, `reorder`, `delete --yes` (come §18) | ogni comando "committed" | |
| P2.4 | Collega a rekordbox → Devices → Device Library | playlist e contenuti modificati visibili, nessun errore, nessuna traccia mancante | |
| P2.5 | Riproduci/analizza in rekordbox 3 tracce mosse | cue, beatgrid, waveform invariati | |
| P2.6 | Devices → *Import Playlist* su una playlist modificata (opzione *Do not Copy*) | nuova playlist nella Collection; annotare se le tracce si duplicano | |
| P2.7 | *Update Collection* | annotare se le playlist cambiano (atteso: no) | |
| P2.8 | File → Export Collection in xml → `rx3lm <usb> sync --collection-xml coll.xml` | piano coerente, nessun conflitto | |
| P2.9 | `sync --apply --out import.xml` → import XML in rekordbox | playlist importate corrette | |
| P2.10 | (opz., con backup) `sync --masterdb --apply` a rekordbox **chiuso** | playlist originali aggiornate; nessuna traccia duplicata | |
| P2.11 | Nuovo export sulla stessa chiavetta | modifiche presenti; `sync` successivo: 0 azioni | |
| P2.12 | Ripristino: copia baseline su `export.pdb` | rekordbox mostra lo stato originale | |

## L3 – Hardware (manuale, Phase 6, **richiede autorizzazione esplicita**)

Regole: chiavetta dedicata, libreria di prova, firmware annotato, nessuna installazione permanente, un clean boot senza chiavetta prima e dopo.

| # | Prova | Misura / atteso |
|---|---|---|
| H1 | Chiavetta modificata in L2, **senza modulo**: la RX3 la legge | browser corretto, playlist modificate presenti, riproduzione normale |
| H2 | Tag List nativa → CREATE PLAYLIST, poi `rx3lm validate` e `sync` | playlist `TAG LIST xxx` rilevata, DB valido |
| H3 | Modulo in sola lettura (Show containing playlists) | nessun dropout; CPU/memoria registrate |
| H4 | Operazioni di scrittura durante la riproduzione su entrambi i deck (scenario §18) | nessun dropout udibile o registrato in MASTER REC; tempo di commit; tempo di refresh browser |
| H5 | Spegnimento dopo salvataggio; riaccensione | modifiche persistenti, `rx3lm validate` OK |
| H6 | Estrazione della chiavetta durante un commit (×20) | recovery: stato "prima" o "dopo", mai corrotto |
| H7 | Due chiavette (USB1/USB2) | modifiche solo sulla chiavetta scelta |
| H8 | 5000 tracce, playlist annidate | tempi di apertura e commit accettabili |
| H9 | Beat Sync, Quantize, Hot Cue, Loop, Beat FX, Color FX, Touch Preview, MASTER REC durante le operazioni | nessuna regressione |

| H10 | Scheda LIBRARY: appare `KEY \| LIBRARY` (DARK e LIGHT), tocchi, MOVE da Utility, UNDO, notifiche | stato corretto, nessun dropout, `console.jsonl` coerente |
| H11 | Tocchi durante la riproduzione su entrambi i deck, ripetuti (×50) | nessun dropout; tempo tra tocco e accensione del pulsante |
| H12 | Estrazione della chiavetta subito dopo un tocco | al massimo l'ultima riga del journal è troncata e ignorata |
| H13 | `rx3lm sync --apply` a casa, poi chiavetta di nuovo nella console | browser nativo e scheda mostrano lo stesso stato |

Una funzione che fallisce H4, H9 o H11 non entra nella release.
