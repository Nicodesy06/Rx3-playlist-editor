# RX3 Library Manager

Gestione delle playlist rekordbox direttamente dalla Pioneer DJ XDJ-RX3: aggiungere, spostare, rimuovere, creare e classificare tracce durante il mix, e ritrovare tutto nella Collection di rekordbox.

> **Stato (2026-11-28): Phase 0 e Phase 1 completate.** Esiste un laboratorio funzionante e testato sul computer (motore del database USB, journal, recovery, sincronizzazione con rekordbox). **Nessun codice gira ancora sulla console** e niente è stato testato su una XDJ-RX3 o su rekordbox desktop. Non è un prodotto: non dichiararlo completato.

## Cosa c'è

| Componente | Stato | Dove |
|---|---|---|
| Ricerca di fattibilità | completata | [FEASIBILITY_REPORT.md](FEASIBILITY_REPORT.md) |
| Motore `export.pdb` (lettura, modifica chirurgica, validazione) | testato in laboratorio + 2 parser indipendenti + 5 export reali | `src/rx3lm/pdb/` |
| Operazioni playlist con undo | testate in laboratorio | `src/rx3lm/library.py` |
| Scrittura sicura su chiavetta (WAL, journal, backup, recovery) | testata con interruzioni simulate | `src/rx3lm/storage.py` |
| Desktop Sync Bridge (merge a 3 vie, Route A/B/D) | testato in simulazione; Route A non testata su un master.db reale | `src/rx3lm/sync/` |
| CLI di laboratorio | testata | `rx3lm` |
| Simulatore del flusso UI | **solo simulazione** | [`simulator/index.html`](simulator/index.html) |
| Modulo per la console | **progettato, non implementato** | [ARCHITECTURE.md](ARCHITECTURE.md) |

## Il percorso verso la console, in breve

La RX3 esegue un'unica applicazione Linux (`rbp`) su ARMv7. Il progetto [Tratosca/rx3-toolkit](https://github.com/Tratosca/rx3-toolkit) usa il meccanismo di manutenzione del costruttore (`autoexec.bin` su chiavetta) per caricare moduli nativi in RAM, senza flashare nulla: togli la chiavetta, riavvia, la console è originale. RX3 Library Manager è progettato come un modulo di quel framework. Il punto aperto è come scrivere sul database mentre `rbp` lo usa: le tre strategie (motore nativo, punti sicuri, solo journal) e i loro rischi sono in [FEASIBILITY_REPORT.md](FEASIBILITY_REPORT.md) §4.

**Disponibile già oggi, senza modificare la console** (Route D): usa la Tag List nativa e *CREATE PLAYLIST* sulla RX3; a casa `rx3lm sync` versa ogni `TAG LIST xxx` nella playlist della Collection che scegli.

## Avvio rapido (laboratorio)

```sh
python -m pip install -e ".[test]"
python -m pytest -q
python -c "from rx3lm.fixtures import make_acceptance_stick as m; m('/tmp/usb')"
rx3lm /tmp/usb tree
rx3lm /tmp/usb move INBOX "WARM UP" 1-10
rx3lm /tmp/usb undo
```

Dettagli: [INSTALLATION.md](INSTALLATION.md).

## Documenti

| Documento | Contenuto |
|---|---|
| [FEASIBILITY_REPORT.md](FEASIBILITY_REPORT.md) | verdetto, evidenze classificate, percorsi A–E, rischi, cosa serve |
| [SOURCES.md](SOURCES.md) | repository e documenti analizzati, licenze, date |
| [HARDWARE_ANALYSIS.md](HARDWARE_ANALYSIS.md) | SoC, thread, priorità, implicazioni |
| [FIRMWARE_ANALYSIS.md](FIRMWARE_ANALYSIS.md) | struttura nota, simboli rilevanti, piano Phase 3 |
| [DATABASE_FORMATS.md](DATABASE_FORMATS.md) | Device Library vs OneLibrary, tabelle, mappatura delle operazioni |
| [ARCHITECTURE.md](ARCHITECTURE.md) | componenti, thread, strategie di scrittura |
| [UX_DESIGN.md](UX_DESIGN.md) | Track options, selettore, Quick Classify |
| [SYNC_PROTOCOL.md](SYNC_PROTOCOL.md) | livelli di sync, merge, journal, route |
| [SAFETY_AND_RECOVERY.md](SAFETY_AND_RECOVERY.md) | garanzie, recovery, procedure manuali |
| [TEST_PLAN.md](TEST_PLAN.md) / [TEST_RESULTS.md](TEST_RESULTS.md) | piano su tre livelli e risultati |
| [CHANGELOG.md](CHANGELOG.md) | versioni |

## Maturità del codice

- **Sperimentale**: `sync/masterdb.py` (Route A), tutto ciò che riguarda la console.
- **Testato in simulazione**: tutto il resto di `src/rx3lm/`.
- **Validato su hardware**: nulla.

## Licenza e note legali

MPL-2.0 (compatibile con Tratosca/rx3-toolkit). Il formato del database segue la documentazione di [fragmede/rekordbox-pdb](https://github.com/fragmede/rekordbox-pdb) (MIT). Nessun firmware, chiave, binario o font del costruttore è incluso o redistribuito. Non affiliato a Pioneer DJ / AlphaTheta; i marchi identificano solo l'hardware compatibile. Tieni sempre un backup della chiavetta.
