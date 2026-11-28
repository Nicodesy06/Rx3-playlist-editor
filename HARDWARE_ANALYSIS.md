# Analisi hardware XDJ-RX3

Nessuna misura è stata eseguita da noi sulla console. Le righe riportano la classe dell'evidenza.

| Aspetto | Valore | Classe | Fonte |
|---|---|---|---|
| SoC | NXP i.MX 6Quad (4× Cortex-A9) | SOURCE-SUPPORTED | Tratosca REFERENCES §1 |
| ISA / ABI | ARMv7-A 32 bit LE, NEON, EABI5 softfp | SOURCE-SUPPORTED | idem; flag di cross-compilazione del toolkit |
| RAM | non nota | UNKNOWN | — |
| Flash interna | partizioni fisse: boot 3 MiB, env 1, kernel A/B 10+10, rootfs 30 (compresso, RO), settings 10, pdj 8 (archivio applicazione), core 30, gui 40, quickboot 102 | SOURCE-SUPPORTED | idem |
| Root a runtime | tmpfs 60 MiB composto dalle immagini di sistema e applicazione | SOURCE-SUPPORTED | idem |
| Display | touchscreen ~10" ; framebuffer 1280×800 nell'emulatore | SOURCE-SUPPORTED | report QEMU del toolkit |
| Touch | TSC2007 | SOURCE-SUPPORTED | core README del toolkit |
| Pulsanti fisici | codici a 16 bit; tabella completa ricavata staticamente dal binario (pad 0x4117–0x411e, modalità pad 0x4113–0x4116) | SOURCE-SUPPORTED | Appendice A del toolkit |
| Tasti browse | tabella pompata dal ciclo UI: 4 Source, 5 Browse, **6 Tag List**, 7 Playlist, 8 Search, 10 Menu/Utility (pressione lunga ≠ breve), 11 push encoder, 12/13 Load deck 1/2, 17 Back | SOURCE-SUPPORTED | idem |
| Audio | thread `JuceALSA` SCHED_FIFO 99 su CPU 3; `Player:0/1` SCHED_RR 35 | SOURCE-SUPPORTED | ADR-0002 (misura su RX3) |
| Database | task DeviceSQL `DB_*`, `DBSMain_Tsk`, `DBComm_Tsk-*` RR 15–21 | SOURCE-SUPPORTED | idem |
| UI | `UiMain`, `TouchPanel`, `JogCom:1/2`, `GpioManager` FIFO 98; `gui_task` RR 24 | SOURCE-SUPPORTED | idem |
| Real-time | `apl_start` imposta `kernel.sched_rt_runtime_us=-1` | SOURCE-SUPPORTED | idem |
| Temperatura osservata | 59→61 °C in 244 s di osservazione | SOURCE-SUPPORTED | report hardware 28/09 |
| Filesystem USB | FAT32 ed exFAT | SOURCE-SUPPORTED | manuale/FAQ rekordbox, toolkit |
| Porta USB posteriore (computer) | espone una shell telnet se il modulo diagnostico è attivo | SOURCE-SUPPORTED | toolkit (modulo `telnet`) |

## Implicazioni per il progetto

- **Nessuna operazione sul database può girare in un thread con priorità RT**: lavorare in un worker a bassa priorità (SCHED_OTHER, nice 19, I/O idle), sotto i task DeviceSQL nativi (RR 15–21) e lontano dalla CPU 3.
- Il thread UI (FIFO 98) può solo accodare richieste e leggere snapshot già pronti: niente I/O, niente allocazioni, niente attese (stesse regole del framework Tratosca per `tick()` e gli handler di input).
- La chiavetta è condivisa con lo streaming audio: scritture brevi, poche pagine, mai durante il caricamento di una traccia; misurare in Phase 6.
- Con `sched_rt_runtime_us=-1` un loop in un thread RT blocca un core per sempre: nessun codice nostro deve girare con priorità RT.
