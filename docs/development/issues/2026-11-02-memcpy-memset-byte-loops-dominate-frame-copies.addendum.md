<!-- Draft addendum: to be appended to cyrius/docs/development/issues/2026-11-02-memcpy-memset-byte-loops-dominate-frame-copies.md -->

## Also measured: mastishk (2026-12-02, cyrius 6.7.18)

mastishk's M0 probe 2 (`mastishk/scripts/probes/p2_layout.cyr`; `docs/development/port-parity.md` §3) copies its
`BrainState`, 2,736 bytes in 38 nested struct types, three ways on x86_64. Each figure is ns per copy over 200,000
copies:

| Copy | ns |
|---|---|
| struct assignment, `b = a` | 62 |
| a 342-word `load64` / `store64` loop | 836 |
| `memcpy(wb, wa, sizeof(...))` (the stdlib's byte loop) | 4,472 |

The stdlib's `memcpy` is 72× slower than the compiler's own struct copy of the same bytes, and 5× slower than a
naive word loop. mastishk copies state by assignment and keeps `memcpy` off every tick path, as rasayan did. A
consumer that copies a buffer whose size is known only at run time has no such way around it, and a word- or
chunk-wise `memcpy` (the proposal in this issue) would close most of the gap.

## Also measured: mastishk M4 part 4 (2026-12-02, cyrius 6.7.18)

Clones copy buffers whose size is known only at run time, the case the paragraph above leaves without a workaround.
mastishk's circuit clone (Rust's `circuit_tick_4pop_5syn` twin: a five-population circuit cloned, ticked at 0.016 s
and dropped) spent most of its time in `memcpy` and `memset`. ns per operation on x86_64, 200,000 operations:

| Operation | stdlib byte loops | word-at-a-time stand-in |
|---|---|---|
| `memcpy` of 80 bytes | 134 | 25 (ten word stores) |
| an empty circuit's clone and drop (three 80-byte copies and zeroings) | 409 | 94 |
| one population's clone and drop (a 12-byte name, 56-byte copy, 56-byte zeroing) | 232 | 84 |
| a five-population circuit's clone and drop | 1,854 | 678 |
| the twin (clone, tick, drop) | 2,425 | 1,227 |

mastishk now carries `_msk_copy` / `_msk_zero` (`src/owned.cyr`, ledger row L4: a word loop, then the tail bytes),
used by its buffer helpers, the circuit and pharmacology. Pharmacology's three-drug tick, which zeroes two 96-byte
blocks per tick, went from 4.37–4.41 µs to 4.07–4.09 µs back to back at the same load. A word- or chunk-wise
`memcpy` / `memset` in lib/string.cyr would let it delete both.

