# Formati del database USB

## 1. Cosa c'è su una chiavetta rekordbox

| Percorso | Formato | Chi lo legge | Toccato da RX3 Library Manager |
|---|---|---|---|
| `PIONEER/rekordbox/export.pdb` | DeviceSQL a pagine ("Device Library") | **XDJ-RX3** (SOURCE-SUPPORTED), CDJ/XDJ fino al 2022, rekordbox (Devices) | **Sì — solo tabelle 7 e 8** |
| `PIONEER/rekordbox/exportExt.pdb` | DeviceSQL, My Tag | lettori Device Library recenti | No |
| `PIONEER/rekordbox/exportLibrary.db` | OneLibrary (ex Device Library Plus), SQLite cifrato | CDJ-3000X, OPUS-QUAD, ecc.; **non** la RX3 | No |
| `PIONEER/USBANLZ/…/ANLZ0000.DAT/.EXT/.2EX` | analisi: beatgrid, waveform, cue | tutti | No |
| `PIONEER/Artwork/…` | copertine | tutti | No |
| `Contents/…` | file audio | tutti | **Mai** |
| `PIONEER/*SETTING.DAT` | impostazioni | lettori | No |
| `RX3LM/` | stato di questo progetto (journal, WAL, baseline, backup) | solo noi | Sì |

Più rappresentazioni sulla stessa chiavetta: rekordbox ≥ 7.2.11 scrive sia Device Library sia OneLibrary (SOURCE-SUPPORTED). Dopo una modifica fatta sulla RX3 le due divergono: in rekordbox, sotto *Devices*, la Device Library mostra le modifiche, la OneLibrary no. Non modifichiamo OneLibrary: la RX3 non la legge e la successiva esportazione la rigenera.

## 2. `export.pdb` — essenziale

Dettaglio byte-level: [fragmede/rekordbox-pdb FORMAT.md](https://github.com/fragmede/rekordbox-pdb/blob/main/FORMAT.md). Qui solo ciò che il progetto usa o verifica.

- **Header (pagina 0)**: dimensione pagina (4096), numero tabelle (20), prossima pagina libera, numero di sequenza (+1 per salvataggio), directory tabelle `(tipo, empty_candidate, first_page, last_page)`.
- **Pagina**: header 0x28 byte; heap che cresce dall'alto; directory delle righe che cresce dal fondo in gruppi da 16 (offset u16, maschera di presenza, maschera "scritta in questo salvataggio"); conteggio slot a 9 bit (max 511).
- **Prima pagina di ogni tabella**: pagina indice (flag 0x64), lasciata intatta.
- **Stringhe**: ASCII corta (≤126), ASCII lunga (0x40), UTF-16LE (0x90) per qualunque carattere non ASCII.

### Tabelle rilevanti

| Tipo | Contenuto | Uso |
|---|---|---|
| 0 | tracce (id, percorso, BPM, tonalità, durata, id artista/album…) | sola lettura |
| 2 | artisti | sola lettura |
| 6 | colori | sola lettura |
| **7** | albero playlist: `parent_id, 0, sort_order, id, is_folder, nome` | lettura/scrittura |
| **8** | voci playlist: `entry_index (1-based), track_id, playlist_id` | lettura/scrittura |
| 11, 12, 19 | History (scritte dalla console) | mai toccate |
| 16, 17, 18 | nomi colonne e configurazione menu di navigazione | mai toccate |

### Come mappiamo le operazioni

| Operazione | Byte modificati |
|---|---|
| Add to playlist | append di righe tabella 8 (`entry_index = max+1`) |
| Remove from playlist | bit di presenza azzerato sulle righe tabella 8 (heap intatto, come rekordbox) |
| Move | Add + Remove nella **stessa transazione** (un solo commit WAL) |
| Create playlist / cartella | append riga tabella 7, `sort_order = max fratelli + 1` |
| Rename | delete + append della riga tabella 7 con **stesso id** |
| Delete playlist | delete riga tabella 7 + delete delle sue righe tabella 8 |
| Riordino tracce | patch in place dei soli `entry_index` (rinumerati 1..n) |
| Sposta playlist/cartella | patch in place di `parent_id` e `sort_order` |

Le tracce, le cue, i beatgrid (che vivono negli ANLZ) e gli altri metadati non vengono mai scritti: il test `non_playlist_pages_unchanged` verifica che **ogni pagina al di fuori delle tabelle 7 e 8 e dell'header resti identica byte per byte**.

### Identificativi

- `track_id`: stabile per un dato export; noi non lo cambiamo mai.
- `playlist id`: **riassegnato da rekordbox ad ogni re-export** (SOURCE-SUPPORTED). Per questo:
  - il bridge identifica le playlist tramite la *baseline* (export originale conservato) e i percorsi completi nella gerarchia, mai solo tramite il nome;
  - un controllo di **lineage** (`rx3lm.pdb.lineage`) rileva un re-export: se le righe della baseline non si trovano più allo stesso (pagina, slot) con lo stesso id, il file è stato ricostruito e la baseline viene rinnovata.
- I nuovi id che creiamo sono `max(id vivi e cancellati) + 1`: un id cancellato non viene mai riusato sulla stessa chiavetta.

## 3. Cosa scrive la console stessa

| Dato | Scritto dalla RX3 | Classe |
|---|---|---|
| Playlist da Tag List (`TAG LIST xxx`) | sì, in `export.pdb` | SOURCE-SUPPORTED (famiglia XDJ, USB Export Guide) |
| History | sì, nella Device Library | SOURCE-SUPPORTED |
| Hot cue / memory cue dalla console | da verificare | UNKNOWN |
| My Tag | non modificabile dalla console | INFERRED |

Il bridge rileva le playlist create nativamente perché confronta gli **stati** (baseline vs attuale), non solo il nostro journal.

## 4. Verifiche eseguite

| Verifica | Esito |
|---|---|
| Il nostro builder crea un `export.pdb` vuoto valido da zero | VERIFIED, letto da rekordbox-pdb e rekordcrate |
| Tabelle multi-pagina, pagine con > 255 slot | VERIFIED |
| Stringhe Unicode (UTF-16), nomi lunghi | VERIFIED |
| Modifica di 5 export reali generati da rekordbox (vuoto, 1 traccia, 12 tracce, demo, num_rows) con tutte le operazioni | VERIFIED: validi e riletti identici da entrambi gli oracoli; pagine non-playlist invariate |
| Lettura dei file modificati da rekordbox desktop | **BLOCKED** (Phase 2, serve rekordbox) |
| Lettura dei file modificati da una RX3 | **BLOCKED** (Phase 6) |
