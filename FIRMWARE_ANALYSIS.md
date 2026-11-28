# Analisi firmware

**Stato: nessun firmware o binario del costruttore è stato analizzato in questa sessione** (BLOCKED: serve una copia ottenuta legittimamente dal proprietario). Questo documento riassume ciò che è noto dalle fonti e definisce il piano di analisi della Phase 3.

## 1. Struttura nota

| Elemento | Descrizione | Classe |
|---|---|---|
| Pacchetto di aggiornamento | contiene `images/pdj.tar.gz` con `pdj/rbp` (il toolkit identifica le versioni col SHA-1 di `rbp`) | SOURCE-SUPPORTED (`mod/compatibility.sh`) |
| Sorgenti GPL | due ZIP (Deflate64) → `tar.bz2` diviso → albero con `initramfs.tar.gz` (root filesystem) e `make_rootfs` | SOURCE-SUPPORTED (`docs/extract-initramfs.md`) |
| Applicazione | `/root/pdj/rbp`, copiata in RAM ad ogni avvio | SOURCE-SUPPORTED |
| Integrità | nessun controllo d'integrità di `rbp` a runtime noto; il percorso di manutenzione accetta solo immagini cifrate con la chiave del costruttore | SOURCE-SUPPORTED |
| Recovery | togliere la chiavetta e riavviare = stato originale (nulla scritto in flash); kernel A/B in flash | SOURCE-SUPPORTED |
| Versioni `rbp` registrate | 1.19 `cf309238…`, 1.20 `3513d34b…` (differiscono di 3 byte) + 3 checksum storici non etichettati | SOURCE-SUPPORTED |

## 2. Componenti rilevanti per la gestione libreria (dai simboli citati dal toolkit)

| Simbolo / indirizzo (fw 1.19) | Ruolo | Fonte |
|---|---|---|
| `DBMCtrl_PageManagerOpen` | apertura del gestore pagine DeviceSQL | ADR-0002 |
| `DBSMain_OnHistoryCmd` | comando History del server DB → **percorso di scrittura** | ADR-0002 |
| `DBSMain_ListBufGetContents`, `DBSMain_ListBufRec2CommCmd` | consegna delle righe al browser (osservati dal core) | REFERENCES "BROWSE" |
| `djeplGetNewSearchResult_Content` | ricerca | ADR-0002 |
| `BrowseUiIf::InputKey` (0x000cfc58), `BrowseKeyProcessing` (0x001210bc), `ChangeBrowseMode` (0x0010167c), `uiBrowse` (0x0326f8b8) | input e modalità del browser | `rx3_core_emulator_keys.h` |
| `UiBrowseComm_SetPlayTitleLine`, `UiBrowseComm_ConvInfoListToDeckList` | cache dei metadati dei deck | REFERENCES Key Shift |
| `ui::CautionManager` | notifiche a schermo native | REFERENCES §4 |
| `exception_initialize` / `signal_handler` | guardia SIGSEGV attorno a 11 chiamate DeviceSQL; un fault in un altro thread durante una chiamata guardata produce un loop infinito | ADR-0002 |
| messaggi `connect` / `mount` su canali procfs USB | annuncio della chiavetta a `rbp` dopo un riavvio | REFERENCES §runtime |

Implicazione: chiamare il motore DeviceSQL di `rbp` da un nostro thread va fatto **sul thread server DB** (come già fa il core per i metadati), mai concorrendo con una chiamata guardata.

## 3. Piano di analisi Phase 3 (statica, offline, nessuna modifica alla console)

Prerequisiti: `rbp` estratto localmente dal proprietario, in una cartella esclusa da git (`local/`); Ghidra o radare2; il toolkit come base per indirizzi e convenzioni.

1. **Identità**: SHA-1 di `rbp` = uno dei checksum supportati.
2. **Tag List**: partire dalle stringhe `TAG LIST` / dal tasto browse 6, risalire al gestore del menu "CREATE PLAYLIST", identificare le funzioni DeviceSQL chiamate (creazione riga playlist tree, inserimento entry, commit).
3. **API di scrittura**: censire le funzioni `DBM*`/`DBS*`/`djepl*` di insert/delete/update sulle tabelle 7 e 8; verificare se esiste una cancellazione di entry (necessaria per Move/Remove).
4. **Transazioni e cache**: come `rbp` apre il file (flag, buffering), quando fa `fsync`, se ricarica le pagine dopo una scrittura esterna.
5. **Refresh del browser**: funzione che invalida/ricarica la lista corrente dopo la conversione della Tag List.
6. **Tastiera virtuale**: presenza di un widget tastiera riutilizzabile (Search ha un input di testo).
7. **Thread**: su quale task gira ciascuna funzione; vincoli di rientranza.
8. Output: `firmware/rbp-1.19-map.md` (solo nomi di simboli, indirizzi e prototipi dedotti; **nessun codice del costruttore**), con prologhi di 8 byte per le guardie, come fa il toolkit.

## 4. Vincoli legali osservati

- Nessuna redistribuzione di firmware, chiavi, binari o font.
- Analisi limitata all'interoperabilità (Dir. 2009/24/CE artt. 5(3) e 6), sulla copia del proprietario.
- La documentazione prodotta contiene solo fatti (indirizzi, prototipi), non codice del costruttore.
