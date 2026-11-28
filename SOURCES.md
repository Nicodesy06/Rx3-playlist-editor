# Fonti

Consultate il 2026-11-28. "Ultimo commit" = data dell'ultimo commit sul ramo predefinito al momento del clone.

## Repository analizzati (clonati e ispezionati)

| Progetto | URL | Licenza | Ultimo commit | Note di verifica |
|---|---|---|---|---|
| XDJ-RX3 Toolkit (copia) | https://github.com/Prasanna14y/xdj-rx3 | MPL-2.0 | 2026-08-23 | 87 commit (Tratosca, François). Nessun hash in comune con l'upstream, contenuto equivalente alla versione di agosto; il README punta a `Tratosca/rx3-toolkit`. |
| XDJ-RX3 Toolkit (upstream) | https://github.com/Tratosca/rx3-toolkit | MPL-2.0 | 2026-11-22 | fw 1.19/1.20, 20 moduli, API core v23, 36 issue (12 aperte al 28/11). `REFERENCES.md` di 5361 righe: fonte principale per la piattaforma. |
| RX3 Pi 4 7" | https://github.com/DRCRecoveryData/rx3-pi4-7inch | nessuna dichiarata | 2026-10-15 | 2 file. Wrapper di `mutlisensor/Rx3-flx4`. |
| Rx3-flx4 (upstream del Pi) | https://github.com/mutlisensor/Rx3-flx4 | non verificata | 2026-10-08 | Porting di `rbp` su Raspberry Pi 5 in chroot ARM32 con DDJ-FLX4. |
| rekordbox-pdb | https://github.com/fragmede/rekordbox-pdb | MIT | 2026-07-05 (unico commit) | 44 test passano, 6 saltati (richiedono catture locali). FORMAT.md: documentazione byte-level del formato e del comportamento di scrittura. |
| rekordcrate | https://github.com/Holzhaus/rekordcrate | MPL-2.0 | 2026-11-23 | Rust; build `--features cli` riuscita; API `device::export` con creazione playlist; dati di test reali (export vuoto, demo, num_rows). |
| pyrekordbox | https://github.com/dylanljones/pyrekordbox | MIT | 2026-11-13 | `masterdb` con add/remove/move/create/rename/delete playlist; avviso e blocco del commit se rekordbox è in esecuzione; modulo `onelibrary`. |
| crate-digger | https://github.com/Deep-Symmetry/crate-digger | EPL-2.0 | 2026-09-11 | `rekordbox_pdb.ksy`, `rekordbox_anlz.ksy`. |

## Documentazione

| Documento | URL | Esito |
|---|---|---|
| DJ Link Analysis | https://djl-analysis.deepsymmetry.org/ | Riferimento noto per formati e protocollo; non riscaricato (coperto da crate-digger). |
| Manuale XDJ-RX3 | https://www.pioneer-dj.de/wp-content/uploads/2024/02/Pioneer-DJ-XDJ-RX3-User-Manual.pdf | **BLOCKED**: il proxy della sessione ha risposto 502. Le procedure Tag List sono state ricavate dal manuale XDJ-XZ (stessa famiglia). Da riverificare sul manuale RX3. |
| rekordbox USB Export Guide (10/2025) | https://cdn.rekordbox.com/files/20251021171528/USB_export_guide_en_251007.pdf | Scaricato (5 pagine, grafico). Device Library vs OneLibrary; playlist/History creati sul dispositivo finiscono nella libreria che il dispositivo usa; import da Devices. |
| Avviso AlphaTheta sui dispositivi USB | https://alphatheta.com/en/information/important-notice-for-customers-using-usb-devices-with-our-dj-equipment/ | RX3 elencata tra i lettori Device Library (via ricerca). |
| OneLibrary compatible USB export | https://cdn.rekordbox.com/files/20260317132052/OneLibrary-Compatible-USB-Device-Export-.pdf | Individuato; non analizzato in dettaglio (RX3 non legge OneLibrary). |
| FAQ Device Library Plus | https://rekordbox.com/en/support/faq/devicelibraryplus-6 | Le playlist della Device Library tradizionale non compaiono sui dispositivi DL Plus. |
| Storico firmware RX3 | https://www.pioneerdj.com/en/news/2024/xdj-models-and-squid-firmware/ (1.19), https://www.pioneerdj.com/-/media/pioneerdj/downloads/firmwares/systems/xdj-rx3/xdj-rx3-firmware-change-history-ver119-en.pdf | 1.10 (02/2022), 1.13 (07/2022, fix Tag List + Track Filter), 1.15 (04/2023), 1.18 (04/2024), 1.19 (08/2024). 1.20: noto solo dal toolkit (checksum). |
| Manuale XDJ-XZ, Tag List → playlist | https://manualslib.com/manual/1669855/Pioneer-Dj-Xdj-Xz.html?page=89 | Conversione in `[TAG LIST XXX]`; impossibile senza libreria rekordbox sul supporto. |
| CDJ-3000X | https://alphatheta.com/en/product/player/cdj-3000x/ | Playlist Edit (riordino), Playlist Bank. |
| Import di playlist da dispositivo | https://forums.pioneerdj.com/hc/ja/community/posts/900001437666 , https://rekordbox-set-list-manager.readthedocs.io/en/latest/rekordbox.html | Import Playlist, opzione Do not Copy, dati non recuperati (MyTag, Matching). |
| Codice sorgente GPL Pioneer | https://www.pioneerdj.com/en/support/open-source-code-distribution/gnu-open-source-license/ | Fonte legittima del root filesystem (non scaricato da noi). |

## Materiale proprietario

Nessun firmware, chiave, binario del costruttore, font o audio commerciale è stato scaricato, analizzato o incluso in questo repository. I file `export.pdb` reali usati come oracoli nei test provengono dai dati di test pubblici di rekordbox-pdb (MIT) e rekordcrate (MPL-2.0) e **non sono copiati** nel repository: `tools/fetch_oracles.sh` li scarica localmente.
