#!/usr/bin/env bash
# mastishk — the static-data budget (2.0.2): mastishk's own share of a consumer's static data, against a recorded
# budget. Run by scripts/gates.sh and CI.
#
#   bash scripts/static_data.sh     # one line per target, then a summary; exits 1 past the budget or on a warning
#
# Why: cycc prints `warning: large static data` once a program's globals pass 131,072 B, and a default build keeps
# every global, so each consumer pays for all of mastishk's globals whatever it calls. bhava's core plus
# mastishk 2.0.1 crossed the line (132,952 B on x86_64 ELF), and mastishk's own harnesses hit it twice
# (port-parity.md §4.21, the spiking replay's static buffers, and §4.30, lib/rasayan.cyr in tests/parity.tcyr).
# mastishk plus its stdlib leaves stays under the line, so growth showed first in a consumer. This step shows it here.
#
# What it measures, per target: the static data of a program that includes dist/mastishk.cyr, minus that of the empty
# program with the same stdlib leaves (the bundle's `# Requires` block; `cyrius build` also prepends cyrius.cyml's
# [deps] stdlib to both). A program's static data is the var area cycc's advisory counts. Since cyrius 6.7.21 the
# globals with a value are laid out apart from the zero ones, which take no room in the file: on ELF (x86_64, aarch64)
# they are the .data and .bss sections, both counted here; on PE they share .rdata with the string pool, so the figure
# is .rdata's size in memory (its VirtualSize) less the pool, which `CYRIUS_STATS=1` prints as `string_data`. A `const`
# (a string literal: the Debug escape set) has no storage and is not counted; every `var` is. Nothing is run: aarch64
# and PE are cross builds.
#
# The budget is the 2.0.2 figure plus a little room for scalar globals (docs/development/state.md records both). A
# new table or a larger one fails: raise the budget only with a CHANGELOG line that says why and what it costs a
# consumer, or hold the table as a `const` string literal instead (src/str_debug_data.cyr's form). The leaves' own
# share is the stdlib's, printed beside it: 71,728 B at 6.7.24, most of it ganita's tables, which 2.0.x held as
# literals of its own. `CYRIUS_DCE=1` drops the globals no reachable code uses, the leaves' and mastishk's alike.
set -u
cd "$(dirname "$0")/.." || exit 2

# Recorded budgets, in bytes (2.0.2 measured 6,152 B on x86_64 ELF and PE and 5,912 B on aarch64; 2.1.0 5,832, 5,818 and
# 5,600 B).
BUDGET_ELF=6400
BUDGET_AARCH64=6144
BUDGET_PE=6400

D=build/static
mkdir -p "$D"
[ -f dist/mastishk.cyr ] || { echo "static_data: dist/mastishk.cyr is missing (run cyrius distlib --all)"; exit 2; }
leaves=$(sed -n '/^# Requires/,/^$/p' dist/mastishk.cyr | grep '^include "lib/')
[ -n "$leaves" ] || { echo "static_data: no stdlib leaves in dist/mastishk.cyr's # Requires block"; exit 2; }
tail='var r = 0;
sys_exit_group(r);'
printf '%s\n%s\n' "$leaves" "$tail" > "$D/empty.cyr"
printf '%s\ninclude "dist/mastishk.cyr"\n%s\n' "$leaves" "$tail" > "$D/full.cyr"

fails=0
# The static data of an ELF file, in bytes: .data and .bss together; empty when it has neither.
elf_static() { # elf_static <file>
    local sizes s total=0
    sizes=$(readelf -SW "$1" 2>/dev/null |
        awk '{ for (i = 1; i < NF; i++) if ($i == ".data" || $i == ".bss") print $(i + 4) }')
    [ -n "$sizes" ] || return
    for s in $sizes; do total=$((total + 16#$s)); done
    echo "$total"
}
# The static data of a PE file built with CYRIUS_STATS=1, in bytes: .rdata's VirtualSize less the build log's
# string_data. The section table is read here: objdump prints a section's size in the file, which leaves out the zero
# globals at its end.
pe_static() { # pe_static <exe> <build log>
    local rd sd
    rd=$(python3 -I - "$1" <<'EOF'
import struct
import sys

b = open(sys.argv[1], "rb").read()
pe = struct.unpack_from("<I", b, 0x3C)[0]
count, opt = struct.unpack_from("<H", b, pe + 6)[0], struct.unpack_from("<H", b, pe + 20)[0]
for k in range(count):
    name, size = struct.unpack_from("<8sI", b, pe + 24 + opt + 40 * k)
    if name.rstrip(b"\0") == b".rdata":
        print(size)
EOF
    )
    sd=$(awk '$1 == "string_data:" { print $2 }' "$2")
    [ -n "$rd" ] && [ -n "$sd" ] && echo $((rd - sd))
}
measure() { # measure <name> <budget> [cyrius build flag]
    local name=$1 budget=$2 flag=${3:-} p v sz=()
    for p in empty full; do
        if ! CYRIUS_STATS=1 cyrius build $flag "$D/$p.cyr" "$D/$p-$name" > "$D/$p-$name.build" 2>&1; then
            echo "FAIL $name: the $p program did not build ($D/$p-$name.build)"
            fails=$((fails + 1))
            return
        fi
        if grep -i warning "$D/$p-$name.build" | grep -qviE '^warning:lib/'; then
            echo "FAIL $name: the $p program's build warns:"
            grep -i warning "$D/$p-$name.build" | grep -viE '^warning:lib/' | head -3
            fails=$((fails + 1))
        fi
        if [ "$name" = pe ]; then
            v=$(pe_static "$D/$p-$name" "$D/$p-$name.build")
        else
            v=$(elf_static "$D/$p-$name")
        fi
        if [ -z "$v" ]; then
            echo "FAIL $name: no static-data figure for $D/$p-$name"
            fails=$((fails + 1))
            return
        fi
        sz+=("$v")
    done
    local own=$((sz[1] - sz[0]))
    local verdict="within"
    if [ "$own" -gt "$budget" ]; then
        verdict="FAIL: over"
        fails=$((fails + 1))
    fi
    echo "static data $name: mastishk $own B (with the leaves ${sz[1]} B, the leaves alone ${sz[0]} B);" \
        "$verdict its budget of $budget B"
}
measure elf "$BUDGET_ELF"
measure aarch64 "$BUDGET_AARCH64" --aarch64
measure pe "$BUDGET_PE" --win
echo "static_data: 3 targets, $fails failures"
[ "$fails" -eq 0 ]
