#!/bin/sh
# Fetch the independent oracles used by tests/test_oracles.py into $1 (default ./.oracles)
# and print the environment variables to export. Needs git, cargo.
set -eu
D=${1:-.oracles}
mkdir -p "$D" "$D/real"
[ -d "$D/rekordbox-pdb" ] || git clone -q --depth 1 https://github.com/fragmede/rekordbox-pdb.git "$D/rekordbox-pdb"
[ -d "$D/rekordcrate" ]   || git clone -q --depth 1 https://github.com/Holzhaus/rekordcrate.git "$D/rekordcrate"
(cd "$D/rekordcrate" && cargo build -q --release --features cli)
cp "$D/rekordbox-pdb/tests/data/one-song-export.pdb" "$D/real/fragmede-one-song-export.pdb"
cp "$D/rekordbox-pdb/tests/data/bigger-export.pdb"   "$D/real/fragmede-bigger-export.pdb"
cp "$D/rekordcrate/data/complete_export/demo_tracks/PIONEER/rekordbox/export.pdb" "$D/real/rekordcrate-demo-export.pdb"
cp "$D/rekordcrate/data/complete_export/empty/PIONEER/rekordbox/export.pdb" "$D/real/rekordcrate-empty-export.pdb"
cp "$D/rekordcrate/data/pdb/num_rows/export.pdb" "$D/real/rekordcrate-num_rows-export.pdb"
A=$(cd "$D" && pwd)
echo "export RX3LM_ORACLE_PYPDB=$A/rekordbox-pdb/src"
echo "export RX3LM_REKORDCRATE=$A/rekordcrate/target/release/rekordcrate"
echo "export RX3LM_REAL_EXPORTS=$A/real"
