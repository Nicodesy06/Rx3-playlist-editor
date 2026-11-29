#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Library Manager. The code lives in the performance core's shared object;
# this script points it at the drive and installs the LIBRARY tab artwork.
# Nothing is written to the player: remove the drive and power-cycle to undo.

module_begin library-manager library_manager

LIBRARY_MANAGER_READY=0
LIBRARY_MANAGER_LINK=/tmp/rx3-libmgr

library_manager_prepare()
{
    [ -r "$CORE_OBJECT" ] || {
        say "Library Manager disabled: the performance core is not selected"
        return 0
    }
    module_disabled_by_switch library-manager && return 0
    # Options first: they are what Utility shows, library or not.
    LIBRARY_MANAGER_QUICK=$(module_setting library-manager.buttons 3)
    case "$LIBRARY_MANAGER_QUICK" in [2-5]) ;; *) LIBRARY_MANAGER_QUICK=3 ;; esac
    module_export RX3_LIBRARY_MANAGER_QUICK "$LIBRARY_MANAGER_QUICK" "Library Manager" || :
    LIBRARY_MANAGER_MODE=$(module_setting library-manager.mode copy)
    case "$LIBRARY_MANAGER_MODE" in copy|move) ;; *) LIBRARY_MANAGER_MODE=copy ;; esac
    module_export RX3_LIBRARY_MANAGER_MODE "$LIBRARY_MANAGER_MODE" "Library Manager" || :
    [ -r "$USB/PIONEER/rekordbox/export.pdb" ] || {
        say "Library Manager disabled: no rekordbox Device Library on this drive"
        return 0
    }
    # The engine only appends to files in RX3LM/; it never writes export.pdb.
    mkdir -p "$USB/RX3LM" 2>/dev/null || {
        say "Library Manager disabled: the drive is read-only"
        return 0
    }
    # One fixed path, repointed on each insertion: a drive that comes back
    # under another device name does not cost a restart (same as Samples).
    library_manager_next=$LIBRARY_MANAGER_LINK.$$
    rm -f "$library_manager_next"
    ln -s "$USB" "$library_manager_next" && mv -f "$library_manager_next" "$LIBRARY_MANAGER_LINK" || {
        rm -f "$library_manager_next"
        say "Library Manager disabled: could not link the drive"
        return 0
    }
    # The LIBRARY tab takes the right-hand (STEMS) position: the manifest
    # conflicts with stems. Slots 11-15 are this module's own artwork.
    stage_panel_asset library-manager 11 library-selected || return 1
    stage_panel_asset library-manager 12 key-selected-library || return 1
    stage_panel_asset library-manager 13 none-selected-library || return 1
    stage_panel_asset library-manager 14 single-library-none || return 1
    stage_panel_asset library-manager 15 single-library-selected || return 1
    module_export RX3_LIBRARY_MANAGER 1 "Library Manager" || :
    LIBRARY_MANAGER_READY=1
    say "Library Manager prepared for $USB"
}

library_manager_after_launch()
{
    [ "$LIBRARY_MANAGER_READY" = "1" ] || return 0
    say "Library Manager active"
}

register_prepare_hook library_manager_prepare
register_after_launch_hook library_manager_after_launch
