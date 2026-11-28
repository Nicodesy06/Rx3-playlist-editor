# UX design

Obiettivo: classificare una traccia **senza interrompere il mix**: 1–2 tocchi per la destinazione abituale, nessun dialogo per le operazioni reversibili, conferma solo per quelle distruttive.

Il mockup interattivo è in [`simulator/index.html`](simulator/index.html). È un **simulatore del flusso**, non un'estensione del firmware.

## 1. Vincoli del display (da confermare su catture reali)

| Elemento | Valore | Classe |
|---|---|---|
| Risoluzione | 1280×800 | SOURCE-SUPPORTED (framebuffer dell'emulatore) |
| Carattere | Helvetica Neue LT W1G, cut condensato per il testo vivo; antialiasing a 16 livelli di grigio; cap height 16 px nelle etichette | SOURCE-SUPPORTED (toolkit) |
| Palette | fondo quasi nero, testo bianco/grigio, selezione evidenziata; colori esatti da misurare su catture | UNKNOWN |
| Disegno | tramite il renderer di `rbp` (immagini e font nativi), come i pannelli KEY/STEMS del toolkit | SOURCE-SUPPORTED |

Regole: righe ≥ 48 px di altezza per il tocco in situazione di live, massimo 8 destinazioni rapide visibili, testo mai sotto la dimensione delle righe del browser nativo, nessuna animazione oltre al lampeggio già usato dalla console.

## 2. Punti di ingresso (proposte, da validare contro conflitti)

| # | Ingresso | Contesto | Conflitti da verificare |
|---|---|---|---|
| E1 | Tasto **OPTIONS** aggiunto all'intestazione del browser (touch) | traccia evidenziata nel browser | spazio libero nell'intestazione |
| E2 | **Pressione lunga** su una riga traccia | browser | uso nativo della pressione lunga: UNKNOWN |
| E3 | Scheda **CLASSIFY** nell'area dei pannelli (come KEY/STEMS del toolkit) | deck caricato | condivisione dell'area con Beat FX / altri moduli |
| E4 | Opzionale: modalità pad CLASSIFY (8 pad = 8 destinazioni del deck) | mixing, mani sul deck | SLIP LOOP 7/8 già usati da Stems; disattivata di default |
| E5 | Riga **RX3 LIBRARY** in Utility (COPY/MOVE, destinazioni rapide, conferme) | impostazioni | limite di 25 righe del toolkit |

Il tasto fisico MENU/UTILITY ha già due gesti (breve ≠ lungo, SOURCE-SUPPORTED): non viene riassegnato.

## 3. TRACK OPTIONS

```
┌ TRACK OPTIONS ── Track 0042 · Señora Groove ─────────┐
│  Add to playlist…                                    │
│  Move to playlist…            (da: INBOX)            │
│  Remove from INBOX                                   │
│  Show containing playlists   (3)                     │
│  Create playlist…                                    │
│  Quick classify  ▸                                   │
│  Undo: "Moved to WARM UP"                            │
└──────────────────────────────────────────────────────┘
```

- **Move** e **Remove** compaiono solo se esiste una playlist d'origine univoca (la traccia è stata aperta da una playlist, o caricata sul deck da una playlist). Dalla Collection o da Search: solo *Add*, oppure *Move…* chiede quale appartenenza rimuovere tra quelle elencate da *Show containing playlists*.
- Rotary: scorre; push: conferma; BACK: chiude.

## 4. Selettore di destinazione

```
┌ ADD TO PLAYLIST ─────────────── [RECENT] [FAV] [ALL] [🔍] ┐
│ ★ WARM UP                                      ✓ già qui   │
│ ★ PEAK TIME                                                 │
│   MAYBE                                                     │
│ ▸ SETS /                                                    │
│ ▸ ARCHIVE /                                                 │
│ + New playlist here…                                        │
└─────────────────────────────────────────────────────────────┘
```

- **RECENT**: ultime destinazioni usate (persistite in `RX3LM/`), **FAV**: destinazioni rapide, **ALL**: gerarchia originale, **🔍**: filtro per nome (tastiera nativa se riutilizzabile — Phase 3; altrimenti salto alfabetico col rotary).
- **✓** marca le playlist che contengono già la traccia: l'aggiunta non crea duplicati (le salta e lo dice).
- Nessuna tassonomia imposta: qualunque playlist può essere preferita.

## 5. Quick Classify

```
┌ CLASSIFY ──────── DECK [1] 2 ──── MODE: [COPY] MOVE ── UNDO ┐
│  [ KEEP ]   [ MAYBE ]   [ WARM UP ]   [ PEAK TIME ]          │
│  [ OPENING] [ CLOSING]  [ PASS ]      [ + … ]                │
│  Track 0042 · Señora Groove · from INBOX                     │
└──────────────────────────────────────────────────────────────┘
```

- Un tocco = traccia del deck selezionato → destinazione. **COPY**: resta nella playlist d'origine. **MOVE**: rimossa dall'origine identificata (se non c'è un'origine univoca, MOVE si comporta come COPY e lo segnala).
- **PASS** è una playlist come le altre: non elimina mai file né tracce.
- Conferma visiva: notifica di 3 s sul deck ("→ WARM UP · MOVE da INBOX") + pulsante UNDO sempre presente.
- I nomi sono dell'utente; i pulsanti mostrano le prime 8 preferite, poi `+ …` apre il selettore.

## 6. Altre funzioni

| Funzione | Interazione | Conferma |
|---|---|---|
| Create playlist | nome via tastiera; scelta cartella nel selettore | no |
| Rename | dal selettore, voce "Rename" | no (undo) |
| Delete playlist | dal selettore | **sì**, esplicita: "Delete 'MAYBE' (8 tracks)? Tracks and files stay." |
| Riordino | in una playlist: SHIFT + rotary sposta la traccia evidenziata | no (undo) |
| Batch | modalità selezione multipla nel browser (tocco su icona di selezione), poi TRACK OPTIONS sull'insieme | no (undo come singola operazione) |
| Show containing playlists | elenco con percorso completo; push = apre la playlist | — |

## 7. Stati e messaggi

| Stato | Messaggio (≤ 95 caratteri, vincolo del servizio notice) |
|---|---|
| Salvato | "Added to WARM UP" / "Moved to PEAK TIME from INBOX" |
| In coda (S3, nessun punto sicuro) | "Saved in journal · written to USB when decks stop" |
| Read-only | "USB library read-only: export again from rekordbox" |
| Duplicato | "Already in WARM UP" |
| Errore | "Not saved: USB busy. Nothing changed." |

## 8. Cosa NON fa l'interfaccia

Nessuna interfaccia web esterna, nessuna funzione AI, nessun effetto audio, nessuna modifica a cue/beatgrid, nessuna eliminazione di file.
