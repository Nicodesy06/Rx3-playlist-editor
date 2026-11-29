# UX design

Obiettivo: classificare una traccia **senza interrompere il mix**: un tocco per la destinazione, nessun dialogo, tutto reversibile, nello stile della console.

![Anteprima della scheda LIBRARY](docs/mockups/library-tab-preview.png)

L'immagine è prodotta dal renderer di anteprima di Tratosca/rx3-toolkit, con l'atlante di glifi e la geometria della riga nativi, e dalle schede LIBRARY di questo progetto (`tools/preview_library.py`). È un'immagine, non una foto della console.

## 1. La scelta: scheda LIBRARY sui deck (v1), tasto EDIT nel browser (v2)

| | v1 — scheda LIBRARY (**implementata**) | v2 — tasto EDIT nella barra del browser (**pianificata**) |
|---|---|---|
| Dove | area pannelli di ogni deck, al posto di STEMS: `KEY \| LIBRARY` | barra superiore del browser, quando si selezionano tracce |
| Su cosa agisce | la traccia **caricata** sul deck | le tracce **selezionate** nella lista |
| Stile | disegnata dal renderer nativo del core: font, colori, tocco, temi DARK/LIGHT della console | da realizzare con lo stesso renderer |
| Base tecnica | API pubblica del core (pannelli, notifiche, loader, impostazioni), già usata da KEY e STEMS | richiede di agganciare il disegno e il tocco della barra del browser e di leggere le righe selezionate: indirizzi di `rbp` ancora da mappare (Phase 3) |
| Rischio | basso: stesso percorso di codice dei pannelli esistenti | più alto: codice di `rbp` mai toccato finora |

**Perché questo compromesso.** Il tuo metodo è ascoltare la traccia nel mix e decidere lì. Il momento della decisione è quindi quando la traccia è **sul deck**, non quando è nella lista. La scheda LIBRARY copre esattamente questo momento con un solo tocco, e si costruisce solo con meccanismi del toolkit già verificati. Il tasto EDIT nel browser resta l'obiettivo per l'organizzazione a lista (più tracce, Remove, Create, Rename). Va costruito sopra la stessa base, dopo aver mappato la barra del browser in `rbp`.

## 2. Scheda LIBRARY (v1)

```
 KEY | LIBRARY                      ← scheda nativa (artwork derivata dalle schede KEY/STEMS)
 [ INBOX ] [ WARM UP ] [ PEAK TIME ] [ UNDO ]
```

| Gesto | Effetto | Conferma |
|---|---|---|
| tocco su una playlist spenta | la traccia del deck viene **aggiunta** | il pulsante si illumina; notifica "ADDED TO WARM UP" |
| tocco su una playlist accesa | la traccia viene **tolta** da quella playlist | si spegne; "REMOVED FROM WARM UP" |
| con **LIBRARY TAP = MOVE** (Utility) | aggiungendo, la traccia esce anche dalle altre playlist della scheda | si accende una, si spengono le altre |
| UNDO | annulla l'ultimo tocco (anche un MOVE intero) | "UNDONE" |

- **I pulsanti accesi dicono sempre dove sta già la traccia caricata**: è anche il "Show containing playlists" per le destinazioni rapide.
- **MOVE senza ambiguità**: l'origine di un MOVE sono le altre playlist della scheda, ad esempio INBOX. Non serve sapere da quale playlist è stata caricata la traccia, informazione che l'API non espone.
- **PASS è una playlist come le altre**: nessun file viene mai cancellato.
- **Destinazioni**: `rx3lm <usb> quick "INBOX" "WARM UP" "PEAK TIME"` sul computer; senza configurazione si usano le prime playlist della libreria.
- **Opzioni native in Utility** (righe del toolkit): `LIBRARY TAP` COPY/MOVE, che si applica entro 1 s; `LIBRARY BUTTONS` da 2 a 5, al prossimo inserimento.
- **Etichette**: maiuscole, solo i glifi dell'atlante nativo (`A–Z 0–9 # % ( ) * + - . / : < >`); accenti traslitterati, ad esempio "Après" diventa "APRES". Accorciate a quanto contiene la larghezza del pad, misurata con l'atlante reale: circa 9 lettere con 3 playlist, 7 con 4, 6 con 5. "PEAK TIME" sta intera con 3.
- **Stati**: `LOADING` mentre legge l'export; `NO LIBRARY` se la chiavetta non ha una Device Library; "LOAD A TRACK FROM THIS USB" se la traccia viene da un'altra chiavetta; "NOT SAVED: USB NOT WRITABLE" se la scrittura fallisce (in quel caso lo stato visivo viene ripristinato).

Limite: STEMS e LIBRARY condividono la posizione destra delle schede. Il core gestisce due schede per deck: per averle entrambe serve un'estensione della striscia delle schede, da proporre upstream.

## 3. Dove finiscono le modifiche

```
tocco ─► RX3LM/console.jsonl (append + fsync, ~300 byte)   ← sulla console
         │  la scheda mostra subito lo stato aggiornato
         ▼
rx3lm sync --apply   ─► export.pdb (WAL, crash-safe) ─► Collection rekordbox   ← sul computer
```

Il browser nativo della console mostra i nuovi contenuti delle playlist dopo la sincronizzazione. Sulla console il modulo **non scrive mai** `export.pdb`, perché `rbp` lo tiene aperto con la propria cache (vedi ARCHITECTURE.md, strategia S3).

## 4. v2 — tasto EDIT nel browser (progetto)

```
┌ PLAYLIST > SETS > INBOX ───────────────────────── [ EDIT ] ┐   ← nuovo tasto nella barra
│ ☑ Track 0042 — Señora Groove                     122.0  8A │
│ ☑ Track 0043 — Mira K                            124.0  9A │
└────────────────────────────────────────────────────────────┘
EDIT ▸ Add to… · Move to… · Remove from INBOX · Show playlists · New playlist…
```

Prerequisiti (Phase 3): funzione di disegno e zona di tocco della barra del browser; indice della riga selezionata (il core espone già `selection_index` nel contesto di disegno del testo) e il suo track id (il core osserva già `DBSMain_ListBufGetContents`); tastiera virtuale riutilizzabile per New/Rename. Il motore, il journal e la sincronizzazione sono già pronti e condivisi con la v1.

## 5. Cosa NON fa l'interfaccia

Nessuna interfaccia web esterna, nessuna funzione AI, nessun effetto audio, nessuna modifica a cue o beatgrid, nessuna eliminazione di file.
