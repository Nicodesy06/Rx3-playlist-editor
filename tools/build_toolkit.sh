#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Build the XDJ-RX3 performance core WITH the Library Manager module.
#
#   tools/build_toolkit.sh [workdir]        default: build/toolkit
#
# 1. checks out Tratosca/rx3-toolkit at the pinned, reviewed commit;
# 2. copies toolkit/library-manager and native/libmgr into its module tree;
# 3. registers the module (core manifest, composition root, symbol allowlist);
# 4. runs the toolkit's own `make hook` (ARMv7 .so) and `make test`.
#
# The result is build/toolkit/build/librx3_core.so. Turning it into the
# autoexec.bin that goes on the USB drive is the toolkit's step
# (`make autoexec KEY=...`) and needs the key you derive yourself from
# Pioneer's published GPL sources: it is never part of this repository.
set -eu
REPO=$(cd "$(dirname "$0")/.." && pwd)
WORK=${1:-$REPO/build/toolkit}
UPSTREAM=https://github.com/Tratosca/rx3-toolkit.git
PIN=692c757553aae87653262b986b8890acb1bb4c62   # 2026-11-22, API v23

if [ ! -d "$WORK/.git" ]; then
    git clone -q "$UPSTREAM" "$WORK"
fi
git -C "$WORK" fetch -q origin "$PIN" 2>/dev/null || true
git -C "$WORK" checkout -q --force "$PIN"
git -C "$WORK" clean -qfdx -e build

MOD="$WORK/mod/modules/library-manager"
rm -rf "$MOD"
mkdir -p "$MOD/libmgr"
cp -R "$REPO/toolkit/library-manager/." "$MOD/"
cp "$REPO/native/libmgr/lm.c" "$REPO/native/libmgr/lm.h" "$REPO/native/libmgr/lm_platform.h" "$MOD/libmgr/"
cp "$REPO/toolkit/README.module.md" "$MOD/README.md"

# Core: LIBRARY tab images (five ids below the glyph block). Upstream-able.
git -C "$WORK" apply "$REPO/toolkit/core-library-tab.patch"

python3 - "$WORK" <<'PY'
import json, pathlib, re, sys
w = pathlib.Path(sys.argv[1])
m = w / "mod/modules/core/manifest.json"
data = json.loads(m.read_text())
src = data["arm_hook"].setdefault("sources", [])
unit = "library-manager/rx3_library_manager_module.c"
if unit not in src:
    src.append(unit)
m.write_text(json.dumps(data, indent=2) + "\n")
c = w / "mod/modules/core/runtime/rx3_composition.c"
text = c.read_text()
if "rx3_library_manager_module" not in text:
    text = text.replace("const struct rx3_module *const rx3_bundle[] = {",
                        "extern const struct rx3_module rx3_library_manager_module;\n"
                        "const struct rx3_module *const rx3_bundle[] = {")
    text = re.sub(r"(&rx3_beatfx_eq_module)(\s*\n\};)", r"\1, &rx3_library_manager_module\2", text)
    c.write_text(text)
t = w / "tests/test_hook_symbols.py"
text = t.read_text()
if '"fsync"' not in text:
    # fsync is part of glibc 2.13's public ABI (rbp's libc). The journal must
    # reach the drive before a tap is reported as saved.
    text = text.replace('"close", "getenv",', '"close", "fsync", "getenv",')
    t.write_text(text)
PY
grep -q rx3_library_manager_module "$WORK/mod/modules/core/runtime/rx3_composition.c"

# The ARM build must succeed. The toolkit's own test suite is run and its
# result reported; on a machine without pycdlib/hexdump/the key source a few
# of its tests fail for environmental reasons (see TEST_RESULTS.md).
rm -f "$WORK/build/librx3_core.so"
(cd "$WORK" && make -s hook)
echo "built: $WORK/build/librx3_core.so"
if [ "${RX3LM_SKIP_TOOLKIT_TESTS:-0}" = "1" ]; then
    echo "toolkit tests: skipped (RX3LM_SKIP_TOOLKIT_TESTS=1)"
elif (cd "$WORK" && make -s test > "$WORK/build/toolkit-tests.log" 2>&1); then
    echo "toolkit tests: all passed"
else
    echo "toolkit tests: failures, see $WORK/build/toolkit-tests.log"
    grep -E '^(FAIL|ERROR):' "$WORK/build/toolkit-tests.log" | sort -u || true
fi
