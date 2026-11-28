# Protocollo di sincronizzazione

## 1. Livelli

| Livello | Definizione | Come si ottiene |
|---|---|---|
| **Device-level** | le modifiche sono in `export.pdb`; rekordbox le mostra sotto *Devices → Device Library* | automatico: è il file che la console usa |
| **Collection-level** | le playlist originali della Collection del computer riflettono le modifiche | **Desktop Sync Bridge** (`rx3lm sync`) |

Il primo livello non basta: *Import Playlist* di rekordbox crea una nuova playlist invece di aggiornare quella originale (SOURCE-SUPPORTED), e una successiva esportazione dalla Collection sovrascriverebbe la chiavetta.

## 2. Funzioni ufficiali di rekordbox

| Funzione | Cosa fa | Limite |
|---|---|---|
| Devices → Import Playlist / Import Folder | importa playlist del dispositivo nella Collection | crea nuove playlist; MyTag/Matching non recuperati; segnalazioni di tracce duplicate |
| Update Collection | aggiorna metadati delle tracce | per le playlist: UNKNOWN (presunto no) — da testare in Phase 2 |
| rekordbox xml (Imported Library) | mostra un XML esterno e ne importa le playlist | solo aggiunta; nessuna cancellazione/rinomina |
| Sync Manager | sincronizza cartelle/iTunes | non pertinente alle playlist del dispositivo (INFERRED) |
| Export (Device Library / OneLibrary) | rigenera la chiavetta | sovrascrive le modifiche non sincronizzate |

## 3. Il bridge

### 3.1 Stati confrontati (merge a tre vie)

- **base** = la *baseline*: copia intatta di `export.pdb` presa alla prima modifica dopo ogni export (`RX3LM/baseline/`), quindi lo stato della Collection al momento dell'export;
- **ours** = `export.pdb` attuale sulla chiavetta;
- **theirs** = Collection attuale sul computer.

### 3.2 Identità

| Oggetto | Chiave sulla chiavetta | Abbinamento al computer |
|---|---|---|
| Traccia | `file_path` USB | 1) nome file + dimensione esatta; 2) titolo + artista + durata (±1 s). Ambigui o non trovati: riportati, mai indovinati |
| Playlist | id della baseline (stabile finché non c'è un re-export) | percorso completo nella gerarchia + tipo (cartella/playlist) alla baseline; mapping salvato in `RX3LM/sync/mapping.json` dopo il primo sync |

### 3.3 Regole di merge (per playlist)

- aggiunte di entrambi i lati: tutte mantenute;
- rimozioni di entrambi i lati: tutte applicate;
- ordine: se è cambiato da un solo lato, vince quel lato; se da entrambi in modo diverso → **conflitto**;
- rinomina/spostamento: applicati se il computer ha ancora il valore della baseline; valori diversi su entrambi i lati → conflitto;
- cancellazione sulla console di una playlist modificata sul computer → conflitto; cancellazione di una cartella che sul computer contiene altro → conflitto;
- playlist nuova sulla console con lo stesso percorso di una esistente sul computer → conflitto (scelte: unire o saltare);
- playlist nuova sulla console (anche `TAG LIST xxx` nativa) → creata, oppure versata in una playlist esistente (`into:<id>`, Route D).

I conflitti bloccano l'applicazione finché non vengono risolti con `--resolve USB_ID=console|desktop|skip|into:<id>`.

### 3.4 Idempotenza

- ogni operazione del journal ha un `op_id` UUID; dopo l'applicazione viene marcata `synced`;
- dopo un sync riuscito la baseline viene **ribasata** sullo stato sincronizzato (la vecchia va in `RX3LM/sync/history/`), quindi un secondo sync non trova nulla da fare (test `test_console_move_reaches_collection`, `test_section_18_acceptance`);
- il merge è basato sugli stati: riapplicarlo produce lo stesso risultato.

### 3.5 Re-export prima del sync

Il controllo di lineage rileva che `export.pdb` non discende più dalla baseline. Il tool prende una nuova baseline, archivia nel journal le operazioni non sincronizzate e il CLI avvisa ("N modifiche della console sono state sovrascritte"). Il recupero automatico di queste modifiche dal journal archiviato è **lavoro futuro**.

**Regola d'uso**: sincronizzare *prima* di esportare di nuovo.

## 4. Route

| Route | Lettura Collection | Scrittura | Copertura | Stato |
|---|---|---|---|---|
| **A** – master.db | pyrekordbox (rekordbox chiuso) | pyrekordbox, un solo commit, backup prima | completa (create, set_tracks, rename, move, delete) | implementata, **non testata su un master.db reale** |
| **B** – XML ufficiale | "Export Collection in xml format" | XML da importare + elenco passi manuali | solo creazione/aggiornamento come nuove playlist | implementata e testata in simulazione |
| **D** – Tag List | come A o B | come A o B | playlist native versate nelle destinazioni | implementata e testata in simulazione |

Route A rispetta: nessuna scrittura con rekordbox aperto; backup di `master.db` (+ `-wal`, `-shm`, `masterPlaylists6.xml`); nessuna creazione o modifica di tracce; solo le azioni pianificate.

## 5. Formato del journal (condiviso con il futuro modulo C)

`RX3LM/journal.jsonl`, una riga JSON per record, append + fsync.

```json
{"op_id":"…uuid…","device_id":"…stick uuid…","session_id":"…","ts":1764370000.1,
 "type":"move","params":{"src":5,"dst":6,"tracks":[1,2,3],"already_in_destination":[]},
 "inverse":{"remove_entries":[…],"restore_entries":[…]},"undo_of":null,
 "db_seq_before":12,"db_seq_after":13,"sha_before":"…","sha_after":"…","status":"prepared"}
{"op_id":"…uuid…","status":"committed","note":"","ts":1764370000.2}
```

Tipi: `add`, `remove`, `move`, `create`, `rename`, `delete`, `reorder`, `move_node`, `undo`. Stati: `prepared` → `committed` | `aborted` | `failed`; record speciali `{"archive":true}` e `{"synced":true}`.
