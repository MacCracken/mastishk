#!/usr/bin/env bash
# mastishk — the M0 step 9 probes (port plan §5 step 9; write-ups in docs/development/port-parity.md §3).
#
#   bash scripts/probes/run.sh            # build every probe, run each and print what it measures
#   bash scripts/probes/run.sh --gate     # what scripts/gates.sh runs
#
# - Every probe builds on x86_64 with no warning line, except p10, which holds the f64 traps on purpose and must give
#   exactly its 8 diagnostics; p10's exponent-literal trap (-D P12_EXPONENT) must be a compile error.
# - p1 (sub-step counts) and p4 (the absorption Newton solve) must agree with their Python references
#   (scripts/probes/p1_substeps.py, p4_solve.py: rust-old/src read as text, nothing run in Rust) on every line, on
#   x86_64 ELF, aarch64 (qemu) and x86_64 PE (wine), one target at a time. Each run's line count must match, since
#   wine can truncate output under load and still exit 0.
# - p3 (the spike heap) must give its reference's trace (scripts/probes/p3_spike_heap.py) on four traces and a
#   10^6-operation one on ELF, and one trace on aarch64 and PE.
# - p2 (BrainState's shape) checks its own claims and exits 1 if one fails (ELF and aarch64).
# - --gate leaves out the pure measurements (p0, p10's run, p2's timings print but are not gated).
# Everything is written under build/probes/ (gitignored), never /tmp.
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT" || exit 2
OUT=build/probes
mkdir -p "$OUT"
GATE=0
[ "${1:-}" = "--gate" ] && GATE=1
FAILED=()

# The generated input of p2, and the references of p1 and p4.
python3 -I -B scripts/probes/p2_layout.py "$OUT/p2_layout.cyr" || FAILED+=("p2_layout.py")
python3 -I -B scripts/probes/p1_substeps.py > "$OUT/p1.ref" || FAILED+=("reference p1")
python3 -I -B scripts/probes/p4_solve.py > "$OUT/p4.ref" || FAILED+=("reference p4")
echo "references: p1 $(wc -l < "$OUT/p1.ref") lines, p4 $(wc -l < "$OUT/p4.ref") lines"

# Every probe builds; only p10 warns, and exactly as often as it has diagnosed traps.
for p in p0_math p1_substeps p2_layout p3_spike_heap p4_solve p10_f64_hygiene; do
    if ! cyrius build "scripts/probes/$p.cyr" "$OUT/$p" > "$OUT/$p.build" 2>&1; then
        FAILED+=("build $p")
        grep -vE '^note' "$OUT/$p.build" | head -5
        continue
    fi
    w=$(grep -c 'warning' "$OUT/$p.build")
    expect=0
    [ "$p" = p10_f64_hygiene ] && expect=8
    echo "probe build $p: $w warning lines (expected $expect)"
    [ "$w" -eq "$expect" ] || FAILED+=("build $p: $w warning lines, expected $expect")
done
if cyrius build -D P12_EXPONENT scripts/probes/p10_f64_hygiene.cyr "$OUT/p10e" > "$OUT/p10e.build" 2>&1; then
    FAILED+=("p10: an exponent literal compiled")
else
    grep -qE "expected ';', got identifier 'e'" "$OUT/p10e.build" || FAILED+=("p10: the exponent literal's error changed")
    echo "probe build p10 -D P12_EXPONENT: a compile error, as expected"
fi

# against <label> <reference> <cmd...>: runs one probe binary and requires exit 0 and output identical to the reference.
against() {
    local label="$1" ref="$2"
    shift 2
    "$@" > "$OUT/$label.out" 2> "$OUT/$label.err"
    local rc=$?
    if [ "$rc" -eq 0 ] && cmp -s "$OUT/$label.out" "$ref"; then
        echo "probe $label: identical to the reference ($(wc -l < "$ref") lines)"
    else
        echo "probe $label: exit $rc, $(wc -l < "$OUT/$label.out") of $(wc -l < "$ref") lines; first difference:"
        diff "$OUT/$label.out" "$ref" | head -4
        FAILED+=("probe $label")
    fi
}

# Cross-builds for the two other targets.
for p in p1_substeps p3_spike_heap p4_solve p2_layout; do
    cyrius build --aarch64 "scripts/probes/$p.cyr" "$OUT/$p-a64" > "$OUT/$p-a64.build" 2>&1 || FAILED+=("build $p --aarch64")
done
for p in p1_substeps p3_spike_heap p4_solve; do
    cyrius build --win "scripts/probes/$p.cyr" "$OUT/$p.exe" > "$OUT/$p-pe.build" 2>&1 || FAILED+=("build $p --win")
done

# p1 and p4 on three targets, one at a time.
for p in p1 p4; do
    bin=p1_substeps
    [ "$p" = p4 ] && bin=p4_solve
    against "$p-elf" "$OUT/$p.ref" "./$OUT/$bin"
    against "$p-aarch64" "$OUT/$p.ref" qemu-aarch64 "./$OUT/$bin-a64"
    against "$p-pe" "$OUT/$p.ref" env WINEDEBUG=-all wine "./$OUT/$bin.exe"
done

# p3: the traces.
k=0
for args in "99 1 16 20000" "99 7 1000 20000" "98 3 64 20000" "98 11 6 20000" "99 42 1048576 1000000"; do
    k=$((k + 1))
    python3 -I -B scripts/probes/p3_spike_heap.py $args > "$OUT/p3-$k.ref"
    against "p3-$k-elf" "$OUT/p3-$k.ref" "./$OUT/p3_spike_heap" $args
done
against "p3-1-aarch64" "$OUT/p3-1.ref" qemu-aarch64 "./$OUT/p3_spike_heap-a64" 99 1 16 20000
against "p3-1-pe" "$OUT/p3-1.ref" env WINEDEBUG=-all wine "./$OUT/p3_spike_heap.exe" 99 1 16 20000

# p2: its own claims.
for t in elf aarch64; do
    if [ "$t" = elf ]; then
        "./$OUT/p2_layout" > "$OUT/p2-$t.out" 2>&1
    else
        qemu-aarch64 "./$OUT/p2_layout-a64" > "$OUT/p2-$t.out" 2>&1
    fi
    rc=$?
    grep -E '^(ok|FAIL)|p2:|avg' "$OUT/p2-$t.out" | sed "s/^/  [$t] /"
    if [ "$rc" -ne 0 ] || ! grep -q 'p2: every claim holds' "$OUT/p2-$t.out"; then
        FAILED+=("probe p2 on $t")
    fi
done

# The measurements, outside --gate.
if [ "$GATE" -eq 0 ]; then
    echo "=== p0 (the math check)"
    "./$OUT/p0_math" | tail -12
    echo "=== p10 (the f64 traps)"
    "./$OUT/p10_f64_hygiene" | tail -6
fi

if [ "${#FAILED[@]}" -gt 0 ]; then
    echo "probes: FAILED: ${#FAILED[@]}"
    printf '  %s\n' "${FAILED[@]}"
    exit 1
fi
echo "probes: ok"
