# Guida: installazione e utilizzo

Questa guida porta dalla chiavetta rekordbox alla scheda **LIBRARY** sulla XDJ-RX3, e di nuovo in rekordbox.

> [!WARNING]
> **Software sperimentale, mai ancora eseguito su una XDJ-RX3.** Provalo a casa, con una chiavetta di prova e un export di prova, prima di usarlo in un set. Tieni sempre in borsa una chiavetta rekordbox normale. Non è affiliato a Pioneer DJ / AlphaTheta.

**Indice**

0. [Il modo più semplice: l'app](#0-il-modo-più-semplice-lapp)
1. [Cosa ti serve (da terminale)](#1-cosa-ti-serve-da-terminale)
2. [Installare il programma sul computer](#2-installare-il-programma-sul-computer)
3. [Preparare la chiavetta](#3-preparare-la-chiavetta)
4. [Mettere il mod sulla chiavetta](#4-mettere-il-mod-sulla-chiavetta)
5. [Usare la scheda LIBRARY sulla console](#5-usare-la-scheda-library-sulla-console)
6. [A casa: portare le modifiche in rekordbox](#6-a-casa-portare-le-modifiche-in-rekordbox)
7. [Tornare alla console originale](#7-tornare-alla-console-originale)
8. [Senza mod: Tag List + sincronizzazione](#8-senza-mod-tag-list--sincronizzazione)
9. [Gestire le playlist dal computer](#9-gestire-le-playlist-dal-computer)
10. [Problemi e soluzioni](#10-problemi-e-soluzioni)
11. [Riferimento comandi](#11-riferimento-comandi)

---

## 0. Il modo più semplice: l'app

Un'app con due schede, **Console** e **rekordbox**, che fa tutto quello che descrive questa guida senza usare il terminale e senza installare compilatori.

![L'app: scheda Console](docs/mockups/app-console.png)

### Scaricarla

Dalla pagina **[Releases](https://github.com/Nicodesy06/Rx3-playlist-editor/releases)** scarica il file per il tuo computer:

| Computer | File | Primo avvio |
|---|---|---|
| Windows 10/11 | `RX3-Library-Manager-Windows.zip` | estrai lo zip e apri `RX3 Library Manager.exe`. Se Windows SmartScreen avvisa: **Ulteriori informazioni → Esegui comunque** (l'app non è firmata) |
| Mac con Apple Silicon (M1/M2/M3/M4) | `RX3-Library-Manager-macOS-Apple-Silicon.dmg` | apri il `.dmg`, trascina l'app in **Applicazioni**. Al primo avvio: tasto destro sull'app → **Apri** → **Apri**. Se macOS dice che è danneggiata: nel Terminale `xattr -rc "/Applications/RX3 Library Manager.app"` |
| Mac con Intel | `RX3-Library-Manager-macOS-Intel.dmg` | come sopra |
| Linux x64 | `RX3-Library-Manager-Linux-x64.tar.gz` | estrai e avvia `RX3-Library-Manager` (se serve: `chmod +x RX3-Library-Manager`). Si apre nel browser se manca la finestra nativa |

### Usarla

1. **Collega la chiavetta** esportata da rekordbox. L'app la trova da sola; altrimenti **Scegli cartella…**.
2. Scheda **1 · Console**:
   - scegli da 2 a 5 playlist, nell'ordine in cui le vuoi sui pulsanti. L'anteprima mostra come appariranno sulla console;
   - scegli la **versione firmware** della tua RX3 (1.19 o 1.20);
   - se vuoi, aggiungi **KEY** (Key Shift);
   - premi **Installa sulla chiavetta**. La prima volta l'app chiede il permesso di scaricare la chiave della console dal pacchetto pubblicato da Pioneer DJ (punto 4 di questa guida).
3. Porta la chiavetta alla console e usa la scheda **LIBRARY** (punto 5).
4. A casa, scheda **2 · rekordbox**:
   - in rekordbox fai **File → Export Collection in xml format**; l'app trova il file sulla Scrivania, in Documenti o in Download;
   - premi **Controlla**: vedi cosa cambierà. Se una playlist è cambiata sia sulla console sia in rekordbox, scegli tu quale versione tenere;
   - premi **Applica** e segui i passi mostrati per importare in rekordbox.
5. Per tornare alla console originale: **Rimuovi il mod** nella scheda Console.

Il resto della guida descrive gli stessi passaggi da terminale, per chi preferisce o per usi avanzati.

## 1. Cosa ti serve (da terminale)

| | |
|---|---|
| 🎛️ **Console** | Pioneer DJ XDJ-RX3 con firmware **1.19** o **1.20**. Per controllare: accendi senza chiavette, tieni premuto **MENU (UTILITY)**, scorri in fondo fino a `VERSION No.` |
| 💾 **Chiavetta** | esportata da rekordbox in formato **Device Library**, FAT32 o exFAT. Per le prove usa una chiavetta dedicata |
| 💻 **Computer** | macOS o Linux. Su Windows serve **WSL2** (Ubuntu) per la parte del punto 4 |
| 🧰 **Strumenti** | Python 3.10 o più recente, `git`. Per costruire il mod (punto 4): `clang` e `lld` |
| 🌐 **Internet** | solo la prima volta, per scaricare il toolkit e la chiave della console (circa 250 MB) |

## 2. Installare il programma sul computer

### macOS

```sh
xcode-select --install                 # git e strumenti di base, se non li hai
brew install python llvm lld           # https://brew.sh
export PATH="$(brew --prefix llvm)/bin:$PATH"
git clone https://github.com/Nicodesy06/Rx3-playlist-editor.git
cd Rx3-playlist-editor
python3 -m venv .venv && . .venv/bin/activate
python3 -m pip install -e . pillow pycdlib cryptography
```

### Linux (Debian/Ubuntu) e Windows con WSL2

```sh
sudo apt update && sudo apt install -y git python3 python3-pip python3-venv clang lld
git clone https://github.com/Nicodesy06/Rx3-playlist-editor.git
cd Rx3-playlist-editor
python3 -m venv .venv && . .venv/bin/activate
python3 -m pip install -e . pillow pycdlib cryptography
```

Su Windows la chiavetta si trova in WSL sotto `/mnt/<lettera>`, per esempio `/mnt/e`.

Verifica: `rx3lm --help` deve mostrare l'elenco dei comandi. Ogni volta che apri un nuovo terminale, rientra nella cartella e riattiva l'ambiente con `. .venv/bin/activate`.

## 3. Preparare la chiavetta

1. In rekordbox esporta le tue playlist sulla chiavetta, come fai di solito.
2. **Fai una copia di sicurezza** della cartella `PIONEER` della chiavetta sul computer.
3. Controlla che il database sia leggibile:

   ```sh
   rx3lm /Volumes/USB validate        # su Linux/WSL: /media/<utente>/USB oppure /mnt/e
   rx3lm /Volumes/USB tree            # mostra cartelle e playlist con il numero di tracce
   ```

4. Scegli le playlist da avere sulla scheda LIBRARY (da 2 a 5; con 3 i nomi si leggono interi):

   ```sh
   rx3lm /Volumes/USB quick "INBOX" "WARM UP" "PEAK TIME"
   ```

   Se due playlist hanno lo stesso nome, usa il percorso completo: `"SETS/WARM UP"`.

> [!TIP]
> Nomi brevi si leggono meglio sui pad: circa 9 lettere con 3 playlist, 7 con 4, 6 con 5. Accenti e simboli vengono semplificati (`Après` diventa `APRES`).

## 4. Mettere il mod sulla chiavetta

Un solo comando, dalla cartella del progetto:

```sh
python3 tools/install_to_usb.py /Volumes/USB --firmware 1.19
```

(usa `--firmware 1.20` se la tua console ha la 1.20.)

Cosa succede:

1. **La prima volta** scarica [XDJ-RX3 Toolkit](https://github.com/Tratosca/rx3-toolkit) a una versione verificata, ci aggiunge il modulo Library Manager e compila il codice per la console. Ci vuole qualche minuto.
2. **La prima volta** chiede il permesso di scaricare il pacchetto di sorgenti GPL **pubblicato da Pioneer DJ** sul suo sito. Dentro c'è la chiave con cui la console accetta i file di manutenzione. Leggi i termini alla pagina indicata, poi scrivi `yes`. Viene tenuta solo la chiave, sul tuo computer; il resto viene cancellato. La chiave non sta in questo repository e non va condivisa.
3. Scrive sulla chiavetta `autoexec.bin` e `rx3-mod-manifest.json` (nella radice) e la cartella `RX3LM/`.

Opzioni utili:

| Opzione | Effetto |
|---|---|
| `--playlists "INBOX" "WARM UP" "PEAK TIME"` | sceglie anche le playlist della scheda (come il punto 3.4) |
| `--also keyshift beatjump-32bars` | aggiunge altri moduli del toolkit (non `stems`: occupa la stessa scheda) |
| `--key /percorso/aes256.key` | usa una chiave che hai già |

Alla fine **espelli** la chiavetta dal computer.

## 5. Usare la scheda LIBRARY sulla console

### Avvio

1. Accendi la RX3 **senza** chiavetta e aspetta che l'interfaccia sia pronta.
2. Inserisci la chiavetta.
3. Lo schermo si ferma per qualche secondo (la console riavvia la sua applicazione con il mod), poi torna. Non togliere la chiavetta e non spegnere in quel momento.
4. Nell'area delle schede di ogni deck compare **KEY | LIBRARY**. Se non hai scelto Key Shift compare solo **LIBRARY**.

### Classificare una traccia

Carica una traccia della chiavetta su un deck e tocca **LIBRARY**:

```
 KEY | LIBRARY
 [ INBOX ]  [ WARM UP ]  [ PEAK TIME ]  [ UNDO ]
```

| Gesto | Risultato |
|---|---|
| Tocchi una playlist **spenta** | la traccia viene aggiunta; il pulsante diventa blu; messaggio `ADDED TO …` |
| Tocchi una playlist **blu** | la traccia viene tolta da quella playlist; messaggio `REMOVED FROM …` |
| Tocchi **UNDO** | annulla l'ultimo tocco |

I pulsanti blu mostrano sempre in quali playlist della scheda si trova già la traccia caricata. Ogni deck ha la sua riga.

### COPY o MOVE

Nel menu **UTILITY** della console, sezione del toolkit:

| Opzione | Valori | Quando vale |
|---|---|---|
| `LIBRARY TAP` | **COPY**: la traccia resta anche nelle altre playlist. **MOVE**: aggiungendola a una playlist, esce dalle altre playlist della scheda | subito (entro un secondo) |
| `LIBRARY BUTTONS` | 2, 3, 4 o 5 playlist sulla scheda | al prossimo inserimento della chiavetta |

Esempio di flusso MOVE: metti `INBOX` sulla scheda insieme a `KEEP` e `PASS`. Ascolti la traccia nel mix e tocchi `KEEP`: la traccia esce da INBOX ed entra in KEEP.

> [!NOTE]
> **PASS è una playlist come le altre.** Nessun tocco cancella mai file audio o tracce dalla collezione.

### Messaggi

| Messaggio | Significato |
|---|---|
| `LOADING` | sta leggendo la libreria della chiavetta |
| `NO LIBRARY` | la chiavetta non ha una Device Library rekordbox |
| `LOAD A TRACK FROM THIS USB` | la traccia sul deck viene da un'altra chiavetta |
| `NOT SAVED: USB NOT WRITABLE` | la chiavetta non accetta scritture; non è cambiato nulla |

### Prima di togliere la chiavetta

Espellila dalla console come fai normalmente. Ogni tocco scrive qualche centinaio di byte sulla chiavetta.

### Cosa vedi nel browser della console

Il browser nativo della RX3 mostra le playlist **come erano all'esportazione** finché non sincronizzi al computer (punto 6). Le tue scelte sono comunque salvate sulla chiavetta, in `RX3LM/console.jsonl`, e la scheda LIBRARY le mostra subito.

## 6. A casa: portare le modifiche in rekordbox

> [!IMPORTANT]
> **Sincronizza prima di esportare di nuovo da rekordbox**, altrimenti l'esportazione sovrascrive la chiavetta. Le modifiche restano comunque nel journal e il programma ti avvisa.

### 6.1 Vedere cosa hai fatto sulla console

```sh
rx3lm /Volumes/USB console
```

### 6.2 Metodo consigliato: XML ufficiale di rekordbox

Usa solo funzioni ufficiali di rekordbox; non tocca il suo database.

1. In rekordbox: **File → Export Collection in xml format** e salva `collection.xml`.
2. Calcola cosa cambiare (non modifica nulla):

   ```sh
   rx3lm /Volumes/USB sync --collection-xml collection.xml
   ```

3. Applica:

   ```sh
   rx3lm /Volumes/USB sync --collection-xml collection.xml --apply --out import.xml
   ```

   Questo aggiorna le playlist sulla chiavetta (così anche il browser della console le vede) e crea `import.xml`.
4. In rekordbox: **Preferenze → Avanzate → Database → rekordbox xml → Imported Library**, seleziona `import.xml`. In **Preferenze → Vista → Layout** attiva **rekordbox xml** se non vedi il nodo nell'albero.
5. Nell'albero a sinistra apri **rekordbox xml → Playlists → RX3 SYNC …**, poi tasto destro su ogni playlist e **Import Playlist**.
6. Esegui i **passi manuali** stampati dal comando, per esempio "delete playlist …". Con questo metodo rekordbox importa playlist nuove: le playlist originali da sostituire vanno sistemate a mano.

### 6.3 Metodo diretto (sperimentale): database di rekordbox

Aggiorna direttamente le playlist originali della Collection. **Non è ancora stato provato su un database rekordbox reale.**

```sh
python3 -m pip install -e ".[desktop]"     # una volta
# chiudi rekordbox!
rx3lm /Volumes/USB sync --masterdb --apply --backup-dir ~/rx3lm-backup
```

Prima di scrivere fa una copia di sicurezza del database di rekordbox, e rifiuta di partire se rekordbox è aperto.

### 6.4 Conflitti

Se la stessa playlist è cambiata in modo incompatibile sia sulla console sia sul computer, il comando si ferma e spiega il conflitto. Scegli tu come risolverlo:

```sh
rx3lm /Volumes/USB sync --collection-xml collection.xml --resolve 12=console --apply
```

`12` è l'id della playlist sulla chiavetta (lo vedi con `rx3lm /Volumes/USB tree`). I valori possibili sono `console` (vince la console), `desktop` (vince il computer), `skip` (salta questa playlist) e, per una playlist nuova creata sulla console, `into:NOME` (versala in una playlist rekordbox esistente).

### 6.5 Dopo la sincronizzazione

Puoi esportare di nuovo da rekordbox come sempre: le modifiche fatte sulla console sono ormai nella Collection.

## 7. Tornare alla console originale

| Vuoi… | Fai |
|---|---|
| usare la console originale una volta | spegni, togli la chiavetta, riaccendi |
| togliere il mod dalla chiavetta | `python3 tools/install_to_usb.py /Volumes/USB --remove` |
| saltare il mod per un inserimento | tieni premuto **SHIFT** su uno dei deck mentre inserisci la chiavetta, finché la console non la riconosce (funzione del toolkit, non ancora provata su hardware) |
| riportare la chiavetta all'export originale | copia `RX3LM/baseline/export.<…>.pdb` su `PIONEER/rekordbox/export.pdb`, oppure esporta di nuovo da rekordbox |
| eliminare ogni traccia del progetto | dopo aver sincronizzato, cancella `RX3LM/`, `autoexec.bin` e `rx3-mod-manifest.json` |

Nella memoria della console non viene mai scritto niente.

## 8. Senza mod: Tag List + sincronizzazione

Funziona con la console originale, senza installare nulla sulla chiavetta.

1. Sulla RX3 aggiungi le tracce alla **Tag List** mentre mixi.
2. Quando hai finito una categoria: **TAG LIST → MENU → CREATE PLAYLIST**. Sulla chiavetta compare `TAG LIST 001`. Svuota la Tag List e ripeti per la categoria successiva.
3. A casa:

   ```sh
   rx3lm /Volumes/USB tree                         # trova l'id di TAG LIST 001
   rx3lm /Volumes/USB sync --collection-xml collection.xml
   ```

   La `TAG LIST 001` viene creata come playlist nuova. Per versarla invece in una playlist che hai già in rekordbox, indica l'id della Tag List sulla chiavetta e il nome della playlist di destinazione:

   ```sh
   rx3lm /Volumes/USB sync --collection-xml collection.xml --resolve 31="into:WARM UP" --apply
   ```

   (con più playlist dallo stesso nome usa il percorso, per esempio `into:SETS/WARM UP`.)

## 9. Gestire le playlist dal computer

Gli stessi comandi servono a riorganizzare una chiavetta senza rekordbox. Ogni modifica è protetta: copia di sicurezza, scrittura recuperabile anche se togli la chiavetta a metà, undo.

```sh
rx3lm /Volumes/USB show "INBOX"                       # tracce con il loro id
rx3lm /Volumes/USB move "INBOX" "WARM UP" 12,15-18    # sposta tracce
rx3lm /Volumes/USB add "PEAK TIME" 40 --dry-run       # prova senza scrivere
rx3lm /Volumes/USB remove "MAYBE" 33
rx3lm /Volumes/USB create "AFTER HOURS" --parent SETS
rx3lm /Volumes/USB rename "MAYBE" "MAYBE LATER"
rx3lm /Volumes/USB reorder "WARM UP" 5 1              # traccia in posizione 5 → 1
rx3lm /Volumes/USB contains 12                        # in quali playlist è la traccia 12
rx3lm /Volumes/USB delete "OLD" --yes                 # cancella la playlist, mai le tracce
rx3lm /Volumes/USB undo
rx3lm /Volumes/USB log
```

## 10. Problemi e soluzioni

| Problema | Soluzione |
|---|---|
| La scheda LIBRARY non compare | Controlla la versione firmware (1.19 o 1.20) e di aver acceso la console **senza** chiavetta prima di inserirla. Ricostruisci la chiavetta con `--also logging`, riprova e leggi `RX3_RUNTIME/session.txt`: deve terminare con `=== complete ===` |
| Lo schermo non torna dopo l'inserimento | Togli la chiavetta e spegni/riaccendi (anche dalla spina). La console riparte originale |
| Nessun suono dopo l'inserimento (firmware 1.20) | Problema noto del toolkit ([#41](https://github.com/Tratosca/rx3-toolkit/issues/41)): spegni, togli la chiavetta e segnala la versione |
| `NO LIBRARY` | Esporta di nuovo le playlist da rekordbox sulla chiavetta (formato Device Library) |
| I nomi sui pulsanti sono tagliati | Usa nomi più brevi o meno playlist (`LIBRARY BUTTONS`) |
| Il browser della console non mostra le modifiche | È normale fino alla sincronizzazione (punto 6) |
| `READ-ONLY` dal programma | Il database della chiavetta non supera i controlli: `rx3lm /Volumes/USB validate` per i dettagli, poi esporta di nuovo |
| Ho esportato da rekordbox prima di sincronizzare | `rx3lm /Volumes/USB log` mostra le modifiche archiviate; rifalle sulla console o dal computer |
| Il download della chiave fallisce | Rilancia: riprende da dove si era fermato. Oppure usa `--key` con una chiave ottenuta con l'app del toolkit |

Quando apri una segnalazione, indica versione firmware, sistema operativo e il messaggio esatto. **Non allegare mai** la chiave, il firmware, musica o la tua libreria.

## 11. Riferimento comandi

| Comando | Cosa fa |
|---|---|
| `rx3lm USB tree` | albero di cartelle e playlist con gli id |
| `rx3lm USB show PLAYLIST` | tracce di una playlist |
| `rx3lm USB add/remove PLAYLIST TRACCE` | aggiunge/toglie tracce (`1,4,10-20`) |
| `rx3lm USB move ORIGINE DESTINAZIONE TRACCE` | sposta tracce |
| `rx3lm USB create NOME [--parent CARTELLA] [--folder]` | nuova playlist o cartella |
| `rx3lm USB rename PLAYLIST NOME` | rinomina |
| `rx3lm USB delete PLAYLIST --yes [--recursive]` | elimina playlist o cartella (mai le tracce) |
| `rx3lm USB reorder PLAYLIST DA A` | sposta una traccia nella playlist |
| `rx3lm USB contains TRACCIA` | playlist che contengono la traccia |
| `rx3lm USB undo` · `log` · `validate` | annulla, cronologia, controllo |
| `rx3lm USB quick PLAYLIST…` | playlist della scheda LIBRARY |
| `rx3lm USB console [--apply]` | modifiche fatte sulla console |
| `rx3lm USB sync --collection-xml F [--apply] [--out F] [--resolve ID=…]` | sincronizzazione via XML ufficiale |
| `rx3lm USB sync --masterdb [--apply]` | sincronizzazione diretta (sperimentale) |
| `python3 tools/install_to_usb.py USB --firmware V [--playlists …] [--also …]` | mette il mod sulla chiavetta |
| `python3 tools/install_to_usb.py USB --remove` | toglie il mod |

Ogni comando che modifica accetta `--dry-run`, che mostra cosa farebbe senza scrivere.
