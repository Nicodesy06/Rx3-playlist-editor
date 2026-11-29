# Risultati dei test

## Stato per livello

| Livello | Stato |
|---|---|
| L1 – laboratorio | **105/105 superati** (con oracoli e build del toolkit) |
| L1b – modulo console su host | superato: build ARM del toolkit con il modulo; nessun test del toolkit nuovo in errore |
| L2 – compatibilità rekordbox | **non eseguito** (serve rekordbox e un export dell'utente) |
| L3 – hardware XDJ-RX3 | **non eseguito** (nessun accesso; richiede autorizzazione) |

Niente di quanto segue è un risultato su hardware o su rekordbox desktop.

## L1 — esecuzione del 2026-11-28

Ambiente: Linux x86-64, Python 3.13.18, pytest 9; oracoli: fragmede/rekordbox-pdb @ee3bac2, rekordcrate @82a6077 (build release `--features cli`).

```
$ eval "$(tools/fetch_oracles.sh)"; pytest -q
89 passed in 8.73s
```

| Gruppo | Test | Esito |
|---|---|---|
| Formato | 17 | superati |
| Operazioni libreria | 23 | superati |
| Storage / recovery | 16 | superati |
| Lineage | 2 | superati |
| Sync | 15 | superati |
| Accettazione §18 + libreria grande | 2 | superati |
| Fuzzing con interruzioni | 6 (fino a 360 operazioni, ~25% con interruzione) | superati |
| Oracoli (incl. 5 export reali) | 7 | superati |
| CLI | 1 | superato |

Export reali modificati e riletti da entrambi gli oracoli: `fragmede one-song-export`, `fragmede bigger-export` (12 tracce), `rekordcrate empty`, `rekordcrate demo_tracks`, `rekordcrate num_rows`. In tutti i casi: validazione OK, alberi e voci identici tra il nostro reader e rekordbox-pdb, `rekordcrate list-playlists` e `dump-pdb` senza errori, **tutte le pagine fuori dalle tabelle 7/8 identiche byte per byte**.

### Scenario di accettazione §18 (laboratorio)

| Criterio | Esito in laboratorio | Su hardware/rekordbox |
|---|---|---|
| Nessun file audio perso | il codice non apre file audio | da verificare (L3) |
| Nessuna traccia duplicata nella Collection | numero tracce desktop invariato | da verificare con rekordbox (P2.6, P2.10) |
| Cue / beatgrid invariati | pagine tracce identiche; ANLZ mai aperti | da verificare (P2.5) |
| Appartenenze corrette | INBOX 85, WARM UP 44 (incl. modifica desktop), PEAK TIME 38, MAYBE→"MAYBE LATER" 8, AFTER HOURS 2 | — |
| Modifiche persistono dopo nuovo export | sì (export simulato con riassegnazione degli id) | da verificare (P2.11) |
| Riproduzione senza interruzioni | **non verificabile in laboratorio** | L3 H4 |
| Browser non mostra dati obsoleti | **non verificabile in laboratorio** | L3 |
| Rollback funziona | baseline e backup ripristinabili; undo esatto | — |

## Modulo console — 2026-11-29

| Verifica | Esito |
|---|---|
| `make -C native/libmgr arm`: compilazione ARMv7 freestanding con i flag del toolkit | OK; import: `open read lseek close write fsync memcpy memset memcmp __aeabi_uidiv` |
| `tools/build_toolkit.sh`: `make hook` del toolkit con il modulo | OK, `librx3_core.so` ELF 32-bit ARM EABI5 |
| Suite del toolkit (492 test) con modulo e core patch | 8 fallimenti, **identici a quelli del toolkit originale** sulla stessa macchina (mancano `pycdlib`, `hexdump` e la sorgente della chiave); 0 nuovi |
| `test_native.py` (8): motore C contro motore Python, lookup di percorsi Unicode, tap/MOVE/UNDO → journal → `apply_console`, idempotenza, re-export, chiavetta non scrivibile, 5 export reali | superati con ASan/UBSan |
| `test_toolkit_module.py` (4): modulo compilato su host con servizi finti (loader sincrono, pannello, notifiche, impostazioni) | superati con ASan/UBSan: registrazione della riga, didascalie, stati accesi per deck, COPY/MOVE dal menu Utility, UNDO, traccia di un'altra chiavetta, "NO LIBRARY", ricarica dopo una modifica dell'export |
| Disegno e tocco sul display reale | **non verificato** (L3 H10) |
| Effetto sull'audio | **non verificato** (L3 H11) |

## Prestazioni (host, non RX3)

`python tools/bench.py` — mediana di 10 operazioni "move 1 traccia" con commit WAL completo, su tmpfs.

| Tracce | `export.pdb` | Apertura | Operazione | Commit | Pagine scritte |
|---|---|---|---|---|---|
| 500 | 400 KiB | 6 ms | 8 ms | 14 ms | 3 |
| 2000 | 1.0 MiB | 21 ms | 24 ms | 37 ms | 3 |
| 5000 | 2.3 MiB | 53 ms | 61 ms | 85 ms | 3 |

Lettura: il volume scritto sulla chiavetta è costante (3 pagine = 12 KiB + WAL di 24 KiB) e non dipende dalla dimensione della libreria. I tempi crescono linearmente perché il motore Python ri-analizza il file; il porting C per la console userà indici incrementali. I tempi su i.MX6 e chiavetta USB 2.0 vanno misurati in L3.

## Problemi trovati e corretti durante la Phase 1

| Problema | Correzione |
|---|---|
| WAL troncato lasciava operazioni "prepared" nel journal | riconciliazione per hash all'apertura |
| Dopo un re-export (id riassegnati) il bridge confrontava con una baseline vecchia | controllo di lineage; nuova baseline automatica |
| Cancellazione di cartella sulla console poteva eliminare playlist create solo sul computer | conflitto esplicito se la cartella contiene contenuto desktop |
| Precedenza operatori nel calcolo dello spazio libero richiesto | corretta (`+ (1 << 20)`) |
