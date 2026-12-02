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
