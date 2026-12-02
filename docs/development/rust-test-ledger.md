# Rust-test ledger

> **Generated** by `python3 -I -B scripts/rust_test_ledger.py .`; `--check` gates it (port plan §6.2). Every
> test of the frozen Rust spec (`rust-old/`, mastishk 1.3.0) ports to a Cyrius test whose doc comment names it
> (`# rust <file>: <test>`), at its module's milestone. Nothing is deferred: a test not ported yet is one whose
> milestone hasn't come. The golden corpus (`tests/golden/`) checks every ported function on its grid besides.
> mastishk 1.3.0 has no doc tests; `examples/basic.rs` is ported at M8 as `docs/examples/basic.cyr`.

**325 Rust tests:** 7 ported; 33 at M2a, 32 at M2b, 72 at M3, 61 at M4, 35 at M5, 62 at M6, 23 at M7.

| Rust file | Tests | Ported | Due, unported | Later (milestone) |
|---|---:|---:|---:|---|
| `src/autonomic.rs` | 3 | 0 | 0 | 3 (M3) |
| `src/biochemistry.rs` | 7 | 0 | 0 | 7 (M7) |
| `src/brain.rs` | 24 | 0 | 0 | 24 (M6) |
| `src/bridge.rs` | 15 | 0 | 0 | 15 (M7) |
| `src/chronobiology.rs` | 16 | 0 | 0 | 16 (M3) |
| `src/circuit.rs` | 16 | 0 | 0 | 16 (M4) |
| `src/coupling.rs` | 20 | 0 | 0 | 20 (M6) |
| `src/dmn.rs` | 9 | 0 | 0 | 9 (M4) |
| `src/eeg.rs` | 4 | 0 | 0 | 4 (M4) |
| `src/error.rs` | 3 | 3 | 0 | — |
| `src/gut_brain.rs` | 3 | 0 | 0 | 3 (M3) |
| `src/hpa.rs` | 17 | 0 | 0 | 17 (M3) |
| `src/inflammation.rs` | 7 | 0 | 0 | 7 (M3) |
| `src/neurotransmitter.rs` | 12 | 0 | 0 | 12 (M2a) |
| `src/pharmacology.rs` | 31 | 0 | 0 | 31 (M2b) |
| `src/receptor.rs` | 19 | 0 | 0 | 19 (M2a) |
| `src/regions.rs` | 30 | 0 | 0 | 30 (M4) |
| `src/sleep.rs` | 21 | 0 | 0 | 21 (M3) |
| `src/spiking.rs` | 32 | 0 | 0 | 32 (M5) |
| `tests/integration.rs` | 36 | 4 | 0 | 2 (M2a), 1 (M2b), 5 (M3), 2 (M4), 3 (M5), 18 (M6), 1 (M7) |
| **Total** | **325** | **7** | **0** | |

## Where each is ported

| Rust test | Cyrius test |
|---|---|
| `src/error.rs` `test_validate_dt_accepts_zero_and_positive` | `tests/error.tcyr` `accepts_zero_and_positive` |
| `src/error.rs` `test_validate_dt_rejects_negative` | `tests/error.tcyr` `rejects_negative` |
| `src/error.rs` `test_validate_dt_rejects_non_finite` | `tests/error.tcyr` `rejects_non_finite` |
| `tests/integration.rs` `test_error_display_invalid_circuit` | `tests/error.tcyr` `display_invalid_circuit` |
| `tests/integration.rs` `test_error_display_invalid_sleep_transition` | `tests/error.tcyr` `display_invalid_sleep_transition` |
| `tests/integration.rs` `test_error_display_level_out_of_range` | `tests/error.tcyr` `display_level_out_of_range` |
| `tests/integration.rs` `test_error_display_negative_time_delta` | `tests/error.tcyr` `display_negative_time_delta` |
