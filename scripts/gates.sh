#!/usr/bin/env bash
# mastishk — the full gate run (port plan §7): the reference side, the build and bundle, the parity corpus on three
# targets, benchmarks, hygiene, the lock and the audit, and the probes. Adapted from rasayan 2.0.1's scripts/gates.sh
# (ushma's and kimiya's before it). A step that needs a sibling checkout (rasayan, pravash) is reported as
# SKIP when the sibling is absent; a tool of this repo's own that is missing fails (2.0.1 audit T5).
#
#   bash scripts/gates.sh                                   # logs in build/gates/ (gitignored)
#   bash scripts/gates.sh > build/gates/gates.log 2>&1      # the whole run in one file
#
# Rules (CLAUDE.md, port plan §5 step 8):
# - everything is written under the repo (build/ is gitignored), never /tmp;
# - steps run one at a time: never two wine or qemu processes at once;
# - a wine run can be truncated under load and still exit 0, so every test log must carry its summary lines, and the
#   parity summary must be the same line on every target;
# - nothing is staged: the maintainer does all git;
# - no Rust is compiled or run anywhere (ADR 001).
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${OUT:-$ROOT/build/gates}"
case "$OUT" in
    /*) ;;
    *) OUT="$ROOT/$OUT" ;;
esac
case "$OUT" in
    "$ROOT"/*) ;;
    *) echo "gates.sh: OUT must be under the repo ($ROOT), not $OUT"; exit 2 ;;
esac
mkdir -p "$OUT"
cd "$ROOT" || exit 2

# Diagnostics that come from vendored lib/ (none at the pin so far). Anything else is mastishk's and fails the count.
KNOWN='^warning:lib/'

FAILED=()
TIMES=()
T0=$(date +%s)
now() { date +%s.%N; }
elapsed() { awk -v a="$1" -v b="$2" 'BEGIN { printf "%.1f", b - a }'; }
run() { # PAT=<grep -E> [TAILN=n] run <cmd...>
    echo "=== $*"
    local s e rc
    s=$(now)
    "$@" > "$OUT/step.out" 2>&1
    rc=$?
    e=$(now)
    grep -v '^note:' "$OUT/step.out" | grep -iE "${PAT:-.}" | tail -"${TAILN:-4}"
    echo "--- exit $rc ($(elapsed "$s" "$e") s)"
    TIMES+=("$(elapsed "$s" "$e") s  $*")
    [ "$rc" -eq 0 ] || FAILED+=("$* (exit $rc)")
}
skip() { echo "=== SKIP: $*"; }

# ── 1. The reference: the golden corpus against its accurate models (Python + MPFR; ADR 001; no Rust is run) ─────
PAT='self-checks|Error|assert' run python3 -I -B scripts/oracle/mpfr_ref.py
PAT='differ|not current|gen --check|Traceback' run python3 -I -B scripts/oracle/gen.py --check .
PAT='wrote|Traceback' run python3 -I -B scripts/oracle/gen.py --write .
PAT='FAILED|mpfr_ref --check|Traceback' run python3 -I -B scripts/oracle/mpfr_ref.py --check .
PAT='ok|stale|unverified' run python3 -I -B scripts/vendor_str_debug.py . --check
# ganita's four correctly rounded functions, as the pinned toolchain ships them, against MPFR (ADR 003): the hardest
# arguments' table for tests/rounding.tcyr, and a tenth of the verifier's five million on every target.
PAT='current|STALE|Traceback' run python3 -I -B scripts/oracle/rounding_cases.py --check
PAT='MISMATCH|DIFFER|cr_verify:|special values|args' TAILN=10 run python3 -I -B scripts/oracle/cr_verify.py --quick --targets elf,aarch64,pe
# MASTISHK_LOG's forms against Rust's own filter, and the JSON model against serde_json itself, through rasayan 2.0.1's
# frozen measurements (port-parity §4.2, §4.3).
if [ -f ../rasayan/tests/golden/logging.tsv ]; then
    PAT='DIFFERS|NOT THE SAME|logging_xcheck|Traceback' run python3 -I -B scripts/oracle/logging_xcheck.py . ../rasayan
    PAT='DIFFERS|NO MODEL|json_xcheck|Traceback' run python3 -I -B scripts/oracle/json_xcheck.py . ../rasayan
else
    skip "scripts/oracle/logging_xcheck.py and json_xcheck.py (need a rasayan checkout beside this one: ../rasayan)"
fi
# The Debug models against rustc's own output, through pravash 2.0.0's frozen recordings (port-parity §4.4).
if [ -f ../pravash/tests/golden/debug.tsv ]; then
    PAT='f64::debug|::debug|debug_xcheck|Traceback' run python3 -I -B scripts/oracle/debug_xcheck.py . ../pravash
else
    skip "scripts/oracle/debug_xcheck.py (needs a pravash checkout beside this one: ../pravash)"
fi

# ── 2. Build and bundle ──────────────────────────────────────────────────────────────────────────────────────────
# src/main.cyr is the scaffold binary and links no module (2.0.1 audit T2): its build checks the toolchain and the
# manifest. The library is its bundles, which distlib --check keeps current, hygiene.sh lints and vets, and the
# example and the docs' code build.
PAT='OK|error|warn|FAIL' run cyrius build src/main.cyr build/mastishk
bw=$(grep -i warning "$OUT/step.out" | grep -viE "$KNOWN" | wc -l)
echo "mastishk warning lines (build): $bw"
[ "$bw" -eq 0 ] || FAILED+=("cyrius build ($bw warning lines)")
PAT='current|stale|differ|error|checked' TAILN=6 run cyrius distlib --check
# mastishk's own static data (what a consumer gains by including dist/mastishk.cyr; on ELF, .data and .bss together)
# against its recorded budget (2.0.2): cycc's `large static data` advisory counts every global a program links, so
# growth here reaches consumers.
PAT='static data|static_data|FAIL' TAILN=8 run bash scripts/static_data.sh

# ── 3. The parity corpus on every target, one at a time: ELF, ELF --bounds, PE (wine), aarch64 (qemu) ─────────────
for t in '' --bounds --win --aarch64; do
    log="$OUT/test${t:-_elf}.log"
    echo "=== cyrius test $t"
    s=$(now)
    cyrius test $t > "$log" 2>&1
    rc=$?
    e=$(now)
    echo "--- exit $rc ($(elapsed "$s" "$e") s)"
    TIMES+=("$(elapsed "$s" "$e") s  cyrius test $t")
    grep -E 'parity summary' "$log"
    grep -E '^[0-9]+ passed, [0-9]+ failed' "$log" | tail -1
    warns=$(grep -i warning "$log" | grep -viE "$KNOWN" | wc -l)
    echo "mastishk warning lines: $warns"
    [ "$rc" -eq 0 ] || FAILED+=("cyrius test $t (exit $rc)")
    # Two harnesses since M7 part 2 (tests/parity.tcyr, and tests/parity_biochemistry.tcyr beside rasayan): every
    # summary they print must be clean.
    grep -qE 'parity summary: .* 0 failing' "$log" || FAILED+=("cyrius test $t (no clean parity summary)")
    grep -E 'parity summary' "$log" | grep -qvE ' 0 failing' && FAILED+=("cyrius test $t (a failing parity summary)")
    grep -qE '^[1-9][0-9]* passed, 0 failed$' "$log" || FAILED+=("cyrius test $t (no clean file summary)")
    [ "$warns" -eq 0 ] || FAILED+=("cyrius test $t ($warns mastishk warning lines)")
done
# The same corpus result on every target: one summary line, and the same per-function lines apart from the ungated
# builtin shadow lines (x87 on x86_64, the polyfills on aarch64: port-parity.md §2a).
echo "=== three targets: parity summaries and per-function lines"
# Each target's summaries (one per harness) as one line, so the targets compare as sets.
sums=$(for t in _elf --bounds --win --aarch64; do grep -E 'parity summary' "$OUT/test$t.log" | sort | paste -sd '|' -
    done | sort -u | wc -l)
echo "distinct parity summary sets across ELF, --bounds, PE, aarch64: $sums"
[ "$sums" -eq 1 ] || FAILED+=("parity summaries differ across targets ($sums distinct)")
gated() { grep -vE '^note:|^ +note: CYRIUS_TARGET_WIN|^warning:lib/|~ f64_(exp|ln|cos) builtin' "$1"; }
for t in --bounds --win --aarch64; do
    if ! diff <(gated "$OUT/test_elf.log") <(gated "$OUT/test$t.log") > "$OUT/diff$t.out"; then
        echo "test $t differs from ELF beyond the builtin shadow lines:"
        head -10 "$OUT/diff$t.out"
        FAILED+=("cyrius test $t output differs from ELF")
    fi
done

# ── 3a. The logging suite with MASTISHK_LOG set ───────────────────────────────────────────────────────────────────
# The suite asks the environment what msk_log_init must answer, and the runs above leave the variable unset. Here it must
# answer TRACE where the default is INFO, DEBUG or ERROR, so an init that never read the variable fails.
for t in '' --win --aarch64; do
    PAT='^[0-9]+ passed, [0-9]+ failed|FAIL' TAILN=8 run env MASTISHK_LOG=mastishk=trace \
        cyrius test $t tests/logging.tcyr
    grep -qE '^[1-9][0-9]* passed, 0 failed' "$OUT/step.out" ||
        FAILED+=("cyrius test $t tests/logging.tcyr with MASTISHK_LOG set (no clean summary)")
done

# ── 3b. The example (M8): docs/examples/basic.cyr on each target, its output the model's text ─────────────────────
# docs/examples/basic.expected is gen.py's (the f64 model of examples/basic.rs; gen.py --check keeps it current), and
# the example includes dist/mastishk.cyr (distlib --check keeps that current).
echo "=== docs/examples/basic.cyr on ELF, PE and aarch64"
s=$(now)
exfail=0
for t in elf pe aarch64; do
    case $t in
        elf) cyrius build docs/examples/basic.cyr "$OUT/basic-elf" > "$OUT/basic-elf.build" 2>&1 ;;
        pe) cyrius build --win docs/examples/basic.cyr "$OUT/basic-pe.exe" > "$OUT/basic-pe.build" 2>&1 ;;
        aarch64) cyrius build --aarch64 docs/examples/basic.cyr "$OUT/basic-aarch64" \
            > "$OUT/basic-aarch64.build" 2>&1 ;;
    esac || { echo "example $t: the build failed"; exfail=$((exfail + 1)); continue; }
    w=$(grep -i warning "$OUT/basic-$t.build" | grep -viE "$KNOWN" | wc -l)
    [ "$w" -eq 0 ] || { echo "example $t: $w mastishk warning lines in its build"; exfail=$((exfail + 1)); }
    case $t in
        elf) "$OUT/basic-elf" ;;
        pe) env WINEDEBUG=-all wine "$OUT/basic-pe.exe" ;;
        aarch64) qemu-aarch64 "$OUT/basic-aarch64" ;;
    esac > "$OUT/basic-$t.out" 2>&1
    rc=$?
    if [ "$rc" -eq 0 ] && cmp -s "$OUT/basic-$t.out" docs/examples/basic.expected; then
        echo "example $t: identical to docs/examples/basic.expected ($(wc -l < docs/examples/basic.expected) lines)"
    else
        echo "example $t: exit $rc, and its output differs from docs/examples/basic.expected"
        exfail=$((exfail + 1))
    fi
done
e=$(now)
echo "--- example failures $exfail ($(elapsed "$s" "$e") s)"
TIMES+=("$(elapsed "$s" "$e") s  docs/examples/basic.cyr on three targets")
[ "$exfail" -eq 0 ] || FAILED+=("docs/examples/basic.cyr ($exfail)")

# ── 3c. The docs' code (M8): every ```cyrius block in the README, the guides and the architecture pages ────────────
# Each is formatted, lint-clean, builds warning-free against dist/ and exits 0 on x86_64 (scripts/doc_examples.py).
PAT='DOC|doc examples' run python3 -I -B scripts/doc_examples.py .

# ── 4. Benchmarks, fuzzing, coverage, hygiene, lock, audit ───────────────────────────────────────────────────────
PAT='passed|failed|ns avg' TAILN=14 run cyrius bench
grep -qE '^=== [1-9][0-9]* passed, 0 failed ===$' "$OUT/step.out" || FAILED+=("cyrius bench (no clean summary)")
# --poison=ab runs each harness twice, with two fill patterns, so an overread shows too (2.0.1 audit T5).
PAT='passed|failed|FAIL|fuzz:' run cyrius fuzz --poison=ab --bounds
PAT='Functions executed|failed|below' run cyrius coverage --exec --min 80
# fmt, lint and doc per file, and both bundles' lint and vet: scripts/hygiene.sh, which CI runs too (2.0.1 audit T1–T3).
PAT='FAIL|hygiene:|bundle|not parsed alone' TAILN=30 run bash scripts/hygiene.sh
# --features biochemistry: rasayan (D5) is locked and vendored too, for probe 9 and [lib.biochemistry].
PAT='.' TAILN=2 run cyrius deps --locked --features biochemistry
# Read by its own exit status: never piped (a pipe would report the last command's status). Its fmt, lint and docs
# results come first and its benchmarks last, so they are printed apart (2.0.1 audit T9: a `tail` of the whole
# output showed only benchmark names that contain "error").
PAT='^[0-9]+ passed, [0-9]+ failed$|^=== [0-9]+ passed' TAILN=2 run cyrius audit
grep -E '^  (ok|skip|FAIL):|^  [0-9]+ (lint warnings|undocumented)' "$OUT/step.out"
# Every UPSTREAM(Ln) stand-in in src/ against the port plan's §10 ledger (2.0.1 audit T6).
PAT='FAIL|ledger rows|^ *L[0-9]+ ' TAILN=12 run python3 -I -B scripts/upstream_ledger.py --check

# ── 5. The probes (M0 step 9): every one builds warning-free, and those with a reference agree with it ──────────
PAT='probe|FAIL|caught|ok' TAILN=30 run bash scripts/probes/run.sh --gate

# The port's bookkeeping (surface_parity.py: every 1.3.0 public item has its Cyrius name; rust_test_ledger.py: every
# Rust test is ported) read the Rust text. Both held at the release (0 missing; 325 of 325), and 2.0.1 retired them
# with the text (audit T7).

echo "=== staged (must be empty: the maintainer does all git)"
git diff --cached --name-only
[ -z "$(git diff --cached --name-only)" ] || FAILED+=("staged files (the maintainer does all git)")

echo "=== step times"
printf '  %s\n' "${TIMES[@]}"
echo "=== total $(( $(date +%s) - T0 )) s"
if [ "${#FAILED[@]}" -gt 0 ]; then
    echo "=== FAILED: ${#FAILED[@]} step(s)"
    printf '  %s\n' "${FAILED[@]}"
    exit 1
fi
echo "=== all steps exited 0"
