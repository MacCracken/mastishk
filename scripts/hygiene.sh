#!/usr/bin/env bash
# mastishk — the per-file hygiene checks and the bundles' lint and vet (CLAUDE.md's cleanliness check). Shared by
# scripts/gates.sh and CI, so the two run the same checks (2.0.1 audit T1, T2, T3, T9).
#
#   bash scripts/hygiene.sh        # one line per refusal (FAIL …), then a summary; exits 1 on any
#
# - fmt: every source, test, bench, fuzz harness, probe and example file is formatted.
# - lint: each lints with no warning. `cyrius lint` parses one file alone, and refuses a module that needs another's
#   types or constants (src/brain.cyr and src/pharmacology.cyr at the pin). Such a module passes here only when a
#   cyrius.cyml bundle lists it, because the bundle's lint below then covers it. Any other refusal fails: a refusal
#   prints neither a warning nor a count, so a grep for warnings alone would pass it (T1).
#   p0 and p10 hold the f64 traps on purpose (their diagnostics are what they measure), so they are not linted.
# - doc: every public fn documented, in src/, the tests, the probes and the examples (T9).
# - the bundles: `cyrius lint` with no warning, and `cyrius vet` with no missing or untrusted dependency, on both.
#   src/main.cyr links no module (it is the scaffold binary), so its own build and vet check none of the library
#   (T2): the bundles are what consumers include.
set -u
cd "$(dirname "$0")/.." || exit 2
fails=0
fail() { echo "FAIL $*"; fails=$((fails + 1)); }
files=0
alone=0
# p2_layout.cyr includes the structs its generator writes (as scripts/probes/run.sh does first): a fresh checkout, as
# on CI, has none, and the probe would not parse.
mkdir -p build/probes
python3 -I -B scripts/probes/p2_layout.py build/probes/p2_layout.cyr > /dev/null \
    || fail "p2_layout.py (the probe's structs)"
for f in src/*.cyr tests/*.tcyr tests/*.bcyr tests/*.fcyr tests/*.cyr scripts/probes/*.cyr docs/examples/*.cyr; do
    [ -f "$f" ] || continue
    files=$((files + 1))
    cyrius fmt --check "$f" > /dev/null 2>&1 || fail "fmt $f"
    cyrius doc --check "$f" 2>&1 | grep -qE '[1-9][0-9]* undocumented' && fail "doc $f (an undocumented public fn)"
    case "$f" in scripts/probes/p0_*|scripts/probes/p10_*) continue ;; esac
    out=$(cyrius lint "$f" 2>&1)
    rc=$?
    if echo "$out" | grep -qE '^[1-9][0-9]* warnings?$|: warning'; then
        fail "lint $f ($(echo "$out" | grep -E '^[0-9]+ warnings?$' | tail -1))"
        echo "$out" | grep -E '^ +warn |: warning' | head -5
    elif [ "$rc" -ne 0 ]; then
        case "$f" in
            src/*)
                if grep -qF "\"$f\"" cyrius.cyml; then
                    echo "lint $f: not parsed alone; its bundle's lint covers it"
                    alone=$((alone + 1))
                else
                    fail "lint $f (refused, exit $rc, and no bundle lists it)"
                fi
                ;;
            *) fail "lint $f (refused, exit $rc)" ;;
        esac
    fi
done
for b in dist/mastishk.cyr dist/mastishk-biochemistry.cyr; do
    out=$(cyrius lint "$b" 2>&1)
    rc=$?
    count=$(echo "$out" | grep -E '^[0-9]+ warnings?$' | tail -1)
    if [ "$rc" -ne 0 ] || [ "$count" != "0 warnings" ]; then
        fail "lint $b (exit $rc, ${count:-no count})"
        echo "$out" | grep -E '^ +warn |: warning|error' | head -5
    fi
    out=$(cyrius vet "$b" 2>&1)
    rc=$?
    deps=$(echo "$out" | grep -E '^[0-9]+ deps, ' | tail -1)
    if [ "$rc" -ne 0 ] || ! echo "$deps" | grep -qE ' 0 untrusted, 0 missing$'; then
        fail "vet $b (exit $rc: ${deps:-no summary})"
    fi
    echo "bundle $b: lint ok, vet $deps"
done
echo "hygiene: $files files (fmt, lint, doc; $alone linted through their bundle), 2 bundles (lint, vet):" \
    "$fails failures"
[ "$fails" -eq 0 ]
