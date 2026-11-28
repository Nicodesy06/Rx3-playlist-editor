# Rapporto di fattibilità — RX3 Library Manager (Phase 0)

Data: 2026-11-28 · Stato: **Phase 0 completata, Phase 1 completata in laboratorio, Phase 2–7 non iniziate**

## Classificazione delle affermazioni

| Tag | Significato |
|---|---|
| **VERIFIED** | Verificato direttamente in questa sessione (codice eseguito, file ispezionati, test riproducibili). |
| **SOURCE-SUPPORTED** | Affermato da una fonte identificata (documentazione ufficiale o progetto di reverse engineering), non verificato da noi. |
| **INFERRED** | Dedotto da più indizi; plausibile ma non dimostrato. |
| **UNKNOWN** | Nessuna evidenza sufficiente. |
| **BLOCKED** | Non verificabile senza un artefatto o un accesso che non abbiamo. |

Nessuna funzionalità di questo repository è stata eseguita su una XDJ-RX3 reale.

---

## 1. Risposta breve

**L'estensione nativa è tecnicamente plausibile ma non ancora dimostrata.** Esiste un percorso reale, già usato dalla community su hardware originale, per eseguire codice nativo dentro il processo che disegna l'interfaccia della RX3 senza flashare nulla (Tratosca/rx3-toolkit). Il formato del database USB è ormai sufficientemente documentato per leggere e modificare le playlist in modo sicuro, e questo repository lo dimostra in laboratorio contro due parser indipendenti e cinque export reali di rekordbox.

Il punto critico ancora aperto è **come scrivere sul database mentre `rbp` (l'applicazione della console) lo tiene aperto**, senza corrompere la sua cache e senza disturbare la riproduzione. La risposta richiede l'analisi statica del binario `rbp`, che solo il proprietario della console può ottenere legittimamente (Phase 3).

La sincronizzazione **a livello di Collection** con rekordbox non è offerta da rekordbox in forma automatica (le funzioni ufficiali importano playlist come *nuove* playlist): serve il Desktop Sync Bridge, che è già implementato e testato in simulazione.

## 2. Matrice delle evidenze principali

### 2.1 Piattaforma

| Affermazione | Classe | Fonte |
|---|---|---|
| SoC NXP i.MX 6Quad, ARMv7-A 32 bit, NEON, ABI softfp | SOURCE-SUPPORTED | Tratosca REFERENCES §1 |
| Linux 3.0.101, U-Boot 2009.08, BusyBox, glibc 2.13, SysV init | SOURCE-SUPPORTED | idem |
| Interfaccia = un unico binario C++ `rbp`, dinamico, **non strippato** (simboli leggibili) | SOURCE-SUPPORTED | idem |
| Grafica DirectFB su framebuffer; framebuffer 1280×800 nell'emulatore | SOURCE-SUPPORTED | Tratosca, report QEMU 29/09 |
| Root effettiva = tmpfs 60 MiB ricostruito ad ogni avvio | SOURCE-SUPPORTED | idem |
| 75 thread; audio `JuceALSA` SCHED_FIFO 99 su CPU 3; task DeviceSQL `DB_*`, `DBSMain_Tsk`, `DBComm_Tsk-*` RR 15–21 | SOURCE-SUPPORTED | Tratosca ADR-0002 (misure su hardware) |
| `rbp` usa il motore DeviceSQL (Ubiquitous) per il database USB; esistono `DBMCtrl_PageManagerOpen`, `DBSMain_OnHistoryCmd`, `djeplGetNewSearchResult_Content` | SOURCE-SUPPORTED | idem |
| RAM disponibile | UNKNOWN | non documentata nelle fonti |
| Touch controller TSC2007 | SOURCE-SUPPORTED | Tratosca core README |

### 2.2 Meccanismo di estensione

| Affermazione | Classe | Fonte |
|---|---|---|
| All'inserimento di una USB, una regola udev del costruttore decifra `autoexec.bin` (ISO 9660, AES-256-CBC per settore) e ne esegue lo script come root | SOURCE-SUPPORTED | Tratosca REFERENCES §2 |
| Il toolkit modifica la copia in RAM di `rbp` e inietta una libreria con `LD_PRELOAD`; nulla viene scritto nella flash | SOURCE-SUPPORTED | idem; codice `mod/autoexec.sh` ispezionato (VERIFIED che il codice fa questo) |
| Rollback automatico se il nuovo `rbp` non sopravvive 8 s | VERIFIED (nel codice) / non testato da noi | `mod/autoexec.sh` |
| Il toolkit gira su hardware originale (non solo emulato) | SOURCE-SUPPORTED | log hardware in REFERENCES (28/09), issue #47 di utenti con RX3 reale |
| L'ultima release dichiara però "alpha non ancora testata su hardware" | SOURCE-SUPPORTED | Tratosca README (22/11) |
| Firmware supportati: 1.19 e 1.20 (checksum di `rbp` registrati) | SOURCE-SUPPORTED | `mod/compatibility.sh` |
| Problema aperto: con fw 1.20 la riproduzione può fermarsi dopo il riavvio di `rbp` (#41) | SOURCE-SUPPORTED | issue #41 |
| La chiave di decifratura non è pubblicata; il proprietario la ricava dal pacchetto sorgenti GPL pubblicato da Pioneer | SOURCE-SUPPORTED | Tratosca docs, issue #23 |
| Esiste un framework di moduli con API per hook, pannelli, notifiche, input, righe Utility, colonne del browser | VERIFIED (header ispezionati, API v23) | `mod/modules/core/api/*.h` |
| Esiste un emulatore QEMU di `rbp` usato dagli autori | SOURCE-SUPPORTED | non pubblicato |

**Conclusione:** il toolkit **consente realmente di aggiungere funzionalità all'hardware originale** (SOURCE-SUPPORTED con evidenze multiple), in modo volatile e reversibile togliendo la chiavetta. Il progetto Raspberry Pi (`rx3-pi4-7inch` → `mutlisensor/Rx3-flx4`) invece esegue `rbp` su **hardware diverso** in un chroot ARM32: utile come ambiente di sviluppo/emulazione, non come estensione della console.

### 2.3 Database USB

| Affermazione | Classe | Fonte |
|---|---|---|
| La RX3 legge **solo** Device Library (`export.pdb`), non OneLibrary | SOURCE-SUPPORTED | Avviso AlphaTheta sui dispositivi USB |
| Formato `export.pdb` (pagine, heap, directory delle righe, bitmask, stringhe) | VERIFIED | il nostro motore legge/scrive file reali, riletti da 2 parser indipendenti |
| rekordbox salva in modo chirurgico: append, cancellazione via bit di presenza, update = delete+append | SOURCE-SUPPORTED | fragmede FORMAT.md (byte-diff di export consecutivi) |
| Gli ID delle playlist **non sono stabili** tra esportazioni successive | SOURCE-SUPPORTED | idem; il nostro bridge lo gestisce (lineage check) |
| Le RX3 della famiglia XDJ convertono la Tag List in una playlist `TAG LIST xxx` sulla USB; richiede una libreria rekordbox sul supporto | SOURCE-SUPPORTED | manuale XDJ-XZ; per la RX3 il manuale non è stato scaricabile (proxy 502) |
| I dispositivi Device Library scrivono playlist e History nella Device Library | SOURCE-SUPPORTED | USB Export Guide rekordbox (10/2025) |
| `rbp` contiene quindi un percorso di scrittura DeviceSQL riusabile | INFERRED | conseguenza delle due righe precedenti + simboli DeviceSQL |
| Scrivere `export.pdb` dall'esterno mentre `rbp` lo tiene aperto è sicuro | **UNKNOWN → presunto NON sicuro** | cache delle pagine del motore; va verificato |
| Gli `entry_index` con buchi sono accettati dai lettori | SOURCE-SUPPORTED | rekordbox stesso lascia buchi dopo cancellazioni |

### 2.4 Sincronizzazione con rekordbox

| Affermazione | Classe | Fonte |
|---|---|---|
| Devices → tasto destro su playlist → *Import Playlist* importa nella Collection | SOURCE-SUPPORTED | guide pubbliche, forum Pioneer |
| L'import crea una **nuova** playlist; non aggiorna quella originale | SOURCE-SUPPORTED/INFERRED | forum, comportamento descritto |
| MyTag, Matching, active censor non vengono recuperati nell'import | SOURCE-SUPPORTED | forum Pioneer |
| Alcuni utenti segnalano mancata deduplicazione delle tracce all'import | SOURCE-SUPPORTED (aneddotico) | forum Pioneer |
| "Update Collection" importi le modifiche alle playlist | UNKNOWN (presunto no) | da verificare in Phase 2 |
| pyrekordbox modifica le playlist di `master.db` (rekordbox 6/7) con controllo "rekordbox in esecuzione" | VERIFIED (codice) / non testato su un master.db reale | pyrekordbox |

### 2.5 Riferimento CDJ-3000X

| Affermazione | Classe |
|---|---|
| CDJ-3000X offre *Playlist Edit* (riordino) e *Playlist Bank* | SOURCE-SUPPORTED (pagina prodotto) |
| Aggiunta di tracce a playlist esistenti dal deck | UNKNOWN (nessuna fonte la conferma) |

## 3. Valutazione dei repository indicati

Dettagli e licenze in [SOURCES.md](SOURCES.md).

| Repository | Stato reale | Utilità |
|---|---|---|
| Prasanna14y/xdj-rx3 | Copia (storia git diversa, contenuto equivalente) di una versione di agosto 2026 di **Tratosca/rx3-toolkit**; fermo al 23/08. MPL-2.0 | Usare l'upstream, non questa copia |
| Tratosca/rx3-toolkit (upstream) | Attivo (22/11/2026), MPL-2.0, fw 1.19/1.20, alpha, framework moduli ricco, test host, emulatore privato | **Piattaforma di integrazione raccomandata** |
| DRCRecoveryData/rx3-pi4-7inch | 2 file (README + script), dipende da mutlisensor/Rx3-flx4; nessuna licenza esplicita | Solo come ambiente di sviluppo alternativo |
| mutlisensor/Rx3-flx4 | Progetto di ricerca, porting di `rbp` su Pi 5 | Idem |
| fragmede/rekordbox-pdb | 1 solo commit (05/07/2026), MIT, 44 test passano; scrittura solo **append** (niente rimozione/rinomina); README e FORMAT.md si contraddicono sulla validazione in rekordbox | Documentazione del formato eccellente; usato come **oracolo** |
| Holzhaus/rekordcrate | Attivo (23/11/2026), MPL-2.0, Rust, scrittura di export (crea playlist/aggiunge tracce), CLI | Usato come **secondo oracolo** |
| dylanljones/pyrekordbox | Attivo, MIT, editing completo playlist di `master.db` | Base dell'adapter Route A del bridge |
| Deep-Symmetry/crate-digger | EPL-2.0, specifica Kaitai di riferimento | Riferimento storico del formato |

## 4. Percorsi di implementazione (ordine di preferenza del brief)

### A. Estensione modulare del firmware originale — **raccomandata, in tre varianti di scrittura**

Modulo `library-manager` per il framework Tratosca: libreria ARMv7 caricata via `LD_PRELOAD` dalla chiavetta, UI tramite i servizi `panels`, `notices`, `input`, `settings`, `browse`.

| Variante | Come scrive | Pro | Contro / rischio |
|---|---|---|---|
| **S1 – motore nativo** | Chiama le funzioni DeviceSQL di `rbp` (le stesse della conversione Tag List) | Coerente con la cache, browser aggiornato nativamente | Richiede analisi statica di `rbp` (Phase 3); API interne non documentate |
| **S2 – punti sicuri** | Il nostro motore (porting C di `rx3lm.pdb`) scrive `export.pdb` solo quando nessun deck usa la chiavetta, poi forza la rilettura (messaggi USB `connect/mount` già usati dal toolkit) | Indipendente dalle API interne; WAL già progettato | Il browser mostra lo stato vecchio fino al punto sicuro; rilettura da validare |
| **S3 – solo journal** | La console registra le operazioni nel journal sulla chiavetta (file separato, mai aperto da `rbp`); il bridge le applica sul computer | Rischio minimo per la riproduzione | Le modifiche non appaiono nel browser nativo della console, solo nel pannello del modulo |

Regola di rilascio: S1 solo se verificata; altrimenti S3 + S2 al punto sicuro.

### B. Riutilizzo delle funzioni native di gestione playlist
Coincide con S1. La Tag List nativa è l'evidenza che il codice di scrittura esiste.

### C. Punti di estensione verificati
Le righe interattive di Utility e le notifiche del toolkit sono già verificate in emulatore; possono ospitare impostazioni (COPY/MOVE, destinazioni rapide) senza toccare il browser.

### D. Workflow Tag List + bridge — **disponibile oggi, senza modifiche alla console**
Il DJ usa la Tag List nativa e "CREATE PLAYLIST" per ogni destinazione; il bridge rileva le playlist `TAG LIST xxx` (rilevamento per differenza di stato, implementato e testato) e le versa nelle playlist della Collection scelte (`--resolve ID=into:<playlist>`, implementato).
- Mancano: Move, Remove, scelta della destinazione sulla console, rinomina.
- Interazioni: 2–4 pressioni per traccia + una sessione di sincronizzazione al computer.
- Rischio: nullo per la console (funzioni originali).

### E. Hardware esterno
Non investigato: richiede la tua approvazione.

## 5. Rischi principali

1. **Coerenza della cache DeviceSQL** (S2/S3 lo evitano by design; S1 lo risolve solo se usiamo il motore di `rbp`).
2. **Riavvio di `rbp`** richiesto dal toolkit per attivare i moduli: blocco temporaneo dello schermo e problema #41 su fw 1.20. Va fatto *prima* del set, mai durante.
3. **Scritture USB durante la riproduzione**: lo stream audio legge dalla stessa chiavetta. Il nostro protocollo scrive ~3 pagine (12 KiB) per operazione; l'effetto sul buffer audio va misurato in Phase 6.
4. **Dipendenza da un progetto alpha di terzi** (Tratosca): mitigata dal contributo upstream del modulo invece di un fork.
5. **Incompatibilità di versione**: il toolkit rifiuta firmware non registrati; anche il nostro modulo dovrà vincolarsi ai checksum di `rbp`.
6. **Re-export prima della sincronizzazione**: rekordbox sovrascrive la chiavetta; il journal conserva le modifiche (archiviate) e il CLI avvisa. Va spiegato all'utente nel workflow.

## 6. Cosa serve da te (solo l'indispensabile)

1. **Versione firmware** della tua RX3 (MENU/UTILITY → in fondo: `VERSION No.`).
2. Una **copia di `PIONEER/rekordbox/export.pdb` ed `exportExt.pdb`** di una chiavetta di prova esportata da rekordbox (non servono i file audio), più la versione di rekordbox installata. Serve per la Phase 2 su dati reali.
3. Per la Phase 3, la disponibilità a **estrarre localmente** il binario `rbp` dal pacchetto ufficiale (sorgenti GPL o aggiornamento firmware) seguendo la procedura documentata; il binario non verrà mai committato né redistribuito.
4. Più avanti, **autorizzazione esplicita** prima di qualsiasi test sulla console (Phase 6).

## 7. Prossimi passi

1. Phase 2 su un export reale (protocollo in [TEST_PLAN.md](TEST_PLAN.md) §P2): rx3lm modifica una copia, rekordbox la legge, *Import Playlist*, nuovo export.
2. Phase 3: analisi statica di `rbp` (simboli DeviceSQL, `DBSMain_*`, handler Tag List), mappa delle funzioni di scrittura e di refresh del browser.
3. Porting C del motore (`rx3lm.pdb` + WAL) come libreria senza allocazioni nel thread UI, test host identici a quelli Python.
4. Prototipo del modulo in emulatore (se gli autori del toolkit lo rendono disponibile) o sul Pi, con funzioni read-only (Show containing playlists) prima delle scritture.
