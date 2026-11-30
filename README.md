<h1 align="center">RX3 Library Manager</h1>

<p align="center">
  <b>Organizza le tue playlist rekordbox direttamente dalla Pioneer DJ XDJ-RX3, mentre mixi.</b><br>
  Un tocco per mettere la traccia che stai suonando nella playlist giusta. Tutto dalla chiavetta USB, niente flash.
</p>

<p align="center">
  <img alt="Stato: sperimentale" src="https://img.shields.io/badge/stato-sperimentale-orange?style=flat-square">
  <img alt="Firmware XDJ-RX3" src="https://img.shields.io/badge/XDJ--RX3%20firmware-1.19%20%7C%201.20-black?style=flat-square">
  <img alt="Licenza MPL-2.0" src="https://img.shields.io/badge/licenza-MPL--2.0-blue?style=flat-square">
  <img alt="Piattaforme" src="https://img.shields.io/badge/computer-macOS%20%7C%20Linux%20%7C%20Windows%20(WSL2)-lightgrey?style=flat-square">
</p>

<p align="center">
  <a href="GUIDA.md"><b>📖 Guida all'installazione e all'uso</b></a> •
  <a href="https://nicodesy06.github.io/Rx3-playlist-editor/docs/simulator/">🎛️ Simulatore</a> •
  <a href="#come-funziona">Come funziona</a> •
  <a href="#domande-frequenti">FAQ</a>
</p>

<p align="center">
  <img alt="La scheda LIBRARY sui due deck, temi scuro e chiaro" src="docs/mockups/library-tab-preview.png" width="900">
  <br><sub>Anteprima generata con il renderer del toolkit (font e colori della console). Non è una foto.</sub>
</p>

> [!WARNING]
> **Sperimentale: il mod non è ancora mai stato eseguito su una XDJ-RX3 reale.** Il codice compila per la console e supera i test sul computer. Provalo a casa con una chiavetta di prova prima di usarlo in un set, e tieni sempre in borsa una chiavetta rekordbox normale.

---

## Perché

Valutare una traccia funziona meglio dentro il mix, sull'impianto, che davanti al computer. Ma una volta deciso dove va, finora bisognava tornare a rekordbox per spostarla. RX3 Library Manager ti fa decidere **sulla console**, e porta le scelte nella tua libreria rekordbox quando torni a casa.

## Cosa fa

### 🎚️ Sulla console: la scheda LIBRARY

Accanto a KEY, su ogni deck:

| Gesto | Risultato |
|---|---|
| Tocchi una playlist | la traccia del deck viene **aggiunta**; il pulsante diventa blu |
| Tocchi una playlist blu | la traccia viene **tolta** da quella playlist |
| `LIBRARY TAP = MOVE` (menu Utility) | aggiungendo, la traccia **esce dalle altre** playlist della scheda (per esempio da INBOX) |
| **UNDO** | annulla l'ultimo tocco |

I pulsanti blu mostrano sempre dove si trova già la traccia caricata. Le playlist le scegli tu (da 2 a 5), con qualunque nome: nessuna tassonomia imposta.

### 💻 Sul computer: `rx3lm`

- **Sincronizza con rekordbox** le scelte fatte sulla console. Lo fa con un merge a tre vie, quindi conserva anche le modifiche fatte intanto sul computer.
- **Modifica le playlist della chiavetta senza rekordbox**: add, move, remove, create, rename, delete, riordino, undo.
- **Protegge i dati**: copia dell'export originale, backup, scrittura recuperabile anche se la chiavetta viene tolta a metà, nessun file audio toccato mai.

## Scarica l'app

<p align="center"><img alt="L'app RX3 Library Manager" src="docs/mockups/app-console.png" width="760"></p>

**[⬇️ Scarica da Releases](https://github.com/Nicodesy06/Rx3-playlist-editor/releases)**: Windows (`.exe`), macOS (`.dmg`, Apple Silicon e Intel), Linux. Non serve installare nient'altro.

1. Collega la chiavetta rekordbox e apri l'app.
2. **Console**: scegli le playlist e la versione firmware, poi premi **Installa sulla chiavetta**.
3. Alla console: tocca **LIBRARY**.
4. A casa, **rekordbox**: scegli l'XML esportato da rekordbox, premi **Controlla** e poi **Applica**.

Passaggi dettagliati e primo avvio su ogni sistema: [guida, sezione 0](GUIDA.md#0-il-modo-più-semplice-lapp).

## Avvio rapido da terminale

```sh
git clone https://github.com/Nicodesy06/Rx3-playlist-editor.git
cd Rx3-playlist-editor
python3 -m venv .venv && . .venv/bin/activate
python3 -m pip install -e . pillow pycdlib cryptography

rx3lm /Volumes/USB quick "INBOX" "WARM UP" "PEAK TIME"            # playlist della scheda
python3 tools/install_to_usb.py /Volumes/USB --firmware 1.19      # mette il mod sulla chiavetta
```

Poi accendi la RX3 **senza** chiavetta, inseriscila, e tocca **LIBRARY**. A casa:

```sh
rx3lm /Volumes/USB sync --collection-xml collection.xml --apply --out import.xml
```

Tutti i passaggi, con macOS, Linux e Windows, sono nella **[guida](GUIDA.md)**.

## Come funziona

```
  XDJ-RX3                         chiavetta USB                         computer
 ┌──────────────┐  tocco     ┌──────────────────────────┐   rx3lm sync   ┌───────────────────┐
 │ scheda       │──────────► │ RX3LM/console.jsonl      │ ─────────────► │ export.pdb        │
 │ LIBRARY      │            │ (le tue scelte)          │                │ Collection        │
 │ (modulo del  │◄────────── │ PIONEER/…/export.pdb     │ ◄───────────── │ rekordbox         │
 │  toolkit)    │  lettura   │ (libreria, sola lettura  │   export       └───────────────────┘
 └──────────────┘            │  sulla console)          │
                             └──────────────────────────┘
```

- La RX3 legge all'inserimento un file di manutenzione (`autoexec.bin`) dalla chiavetta. Il progetto [XDJ-RX3 Toolkit](https://github.com/Tratosca/rx3-toolkit) lo usa per caricare moduli nella memoria della console, senza scrivere nulla al suo interno. Library Manager è un modulo di quel toolkit.
- La scheda è disegnata dal renderer nativo della console: stessi font, colori e temi DARK/LIGHT.
- Sulla console il modulo **non modifica mai** il database rekordbox: lo legge, e registra le tue scelte in un file separato. Il computer le applica con una scrittura protetta, poi aggiorna rekordbox.

## Tornare all'originale

Spegni, togli la chiavetta, riaccendi: la console è quella di fabbrica. Per togliere il mod dalla chiavetta:

```sh
python3 tools/install_to_usb.py /Volumes/USB --remove
```

## Stato del progetto

| Parte | Stato |
|---|---|
| Motore del database USB, modifiche protette, undo | ✅ testato sul computer, anche contro due parser indipendenti e 5 export reali di rekordbox |
| Sincronizzazione con rekordbox via XML ufficiale | ✅ testata in simulazione · ⏳ da provare con rekordbox |
| Sincronizzazione diretta con il database di rekordbox | 🧪 sperimentale, non provata su un database reale |
| Scheda LIBRARY (modulo per la console) | ✅ compila per la console e supera i test sul computer · ⏳ **da provare su una XDJ-RX3** |
| Tasto EDIT nella barra del browser, per tracce selezionate | 📐 progettato (v2) |

Dettagli: [rapporto di fattibilità](FEASIBILITY_REPORT.md) · [risultati dei test](TEST_RESULTS.md) · [piano di test](TEST_PLAN.md).

## Domande frequenti

<details>
<summary><b>Può danneggiare la console?</b></summary>

Il mod non scrive nella memoria interna della RX3: vive nella RAM finché la console è accesa. Se qualcosa va storto, si spegne, si toglie la chiavetta e si riaccende. Resta software non ufficiale su una macchina che usi dal vivo: provalo prima a casa.
</details>

<details>
<summary><b>Può cancellare la mia musica o rovinare cue e beatgrid?</b></summary>

No. Il programma tocca solo le relazioni tra tracce e playlist; i file audio e le analisi (cue, beatgrid, waveform) non vengono mai aperti in scrittura. Prima della prima modifica conserva una copia dell'export originale.
</details>

<details>
<summary><b>Perché le modifiche non compaiono subito nel browser della console?</b></summary>

Mentre suona, la console tiene aperto il database e lo usa per riprodurre. Per sicurezza il mod non lo riscrive in quel momento: salva le scelte a parte e la scheda LIBRARY le mostra subito. Il browser le mostra dopo la sincronizzazione al computer.
</details>

<details>
<summary><b>Funziona insieme agli STEMS del toolkit?</b></summary>

Non ancora: occupano la stessa posizione nelle schede. Key Shift, Beat Jump e gli altri moduli sì (`--also keyshift`).
</details>

<details>
<summary><b>Serve la chiave della console. Da dove viene?</b></summary>

È nel pacchetto di sorgenti GPL che Pioneer DJ pubblica sul proprio sito. L'installatore te lo chiede, scarica il pacchetto da lì, conserva solo la chiave sul tuo computer e cancella il resto. La chiave non è in questo repository e non va condivisa.
</details>

<details>
<summary><b>Funziona con CDJ-3000 o altre console?</b></summary>

No. Il modulo è costruito per la XDJ-RX3 (firmware 1.19 e 1.20). Gli strumenti `rx3lm` per le playlist funzionano con qualunque chiavetta rekordbox in formato Device Library.
</details>

## Documentazione

| Documento | Contenuto |
|---|---|
| [GUIDA.md](GUIDA.md) | installazione e uso, passo passo |
| [UX_DESIGN.md](UX_DESIGN.md) | la scheda LIBRARY e il futuro tasto EDIT |
| [SYNC_PROTOCOL.md](SYNC_PROTOCOL.md) | come le modifiche arrivano in rekordbox |
| [SAFETY_AND_RECOVERY.md](SAFETY_AND_RECOVERY.md) | protezione dei dati e recupero |
| [ARCHITECTURE.md](ARCHITECTURE.md) | componenti, thread, strategie di scrittura |
| [DATABASE_FORMATS.md](DATABASE_FORMATS.md) | formato della libreria USB |
| [HARDWARE_ANALYSIS.md](HARDWARE_ANALYSIS.md) · [FIRMWARE_ANALYSIS.md](FIRMWARE_ANALYSIS.md) | la piattaforma XDJ-RX3 |
| [FEASIBILITY_REPORT.md](FEASIBILITY_REPORT.md) · [SOURCES.md](SOURCES.md) | ricerca e fonti |
| [TEST_PLAN.md](TEST_PLAN.md) · [TEST_RESULTS.md](TEST_RESULTS.md) | test |
| [INSTALLATION.md](INSTALLATION.md) | note tecniche per sviluppatori |
| [CHANGELOG.md](CHANGELOG.md) | versioni |

## Contribuire

Le prove su hardware sono la cosa più utile in questo momento. Se provi il mod, apri una segnalazione con versione firmware, sistema operativo e cosa hai visto. Per lo sviluppo: `python3 -m pytest` (test), `tools/build_toolkit.sh` (build ARM completo con i test del toolkit). **Non allegare mai** chiavi, firmware, musica o la tua libreria.

## Crediti e licenza

- [XDJ-RX3 Toolkit](https://github.com/Tratosca/rx3-toolkit) (MPL-2.0): la piattaforma che carica i moduli sulla console.
- [rekordbox-pdb](https://github.com/fragmede/rekordbox-pdb) (MIT): la documentazione del formato del database USB.
- [rekordcrate](https://github.com/Holzhaus/rekordcrate) (MPL-2.0) e [crate-digger](https://github.com/Deep-Symmetry/crate-digger) (EPL-2.0): riferimenti e verifiche del formato.
- [pyrekordbox](https://github.com/dylanljones/pyrekordbox) (MIT): accesso al database di rekordbox desktop.

Codice sotto licenza **MPL-2.0**. Nessun firmware, chiave, binario o font del costruttore è incluso. Progetto indipendente, non affiliato a Pioneer DJ / AlphaTheta; i marchi identificano solo l'hardware compatibile.
