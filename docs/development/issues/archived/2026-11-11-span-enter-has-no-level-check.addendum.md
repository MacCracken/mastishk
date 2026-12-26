<!-- Draft addendum: to be appended to sakshi/docs/development/issues/2026-11-11-span-enter-has-no-level-check.md -->

**Status:** ✅ **RESOLVED** in sakshi 2.6.0 (closed here with mastishk 2.1.0).

**How it was closed.** sakshi added `sakshi_span_enter_at(level, name, name_len)` and `sakshi_span_exit_at(level)`,
which test the level; `sakshi_span_enter` stays always on. This addendum was not sent: the issue was closed first.
Probe 7 measures the new pair beside the others (cyrius 6.7.24, sakshi 2.7.1, the fastest of three runs of 10⁶ ticks,
a loaded machine): the plain tick 418 ns, a raw span filtered out +214, `sakshi_span_enter_at` filtered out +8, the
probe's own gated helper +9. mastishk opens no span: its source has none, and its events were level-gated already.

## Also measured: mastishk (2026-12-02, sakshi as vendored by cyrius 6.7.18)

mastishk's M0 probe 7 (`mastishk/scripts/probes/p7_log_cost.cyr`; `docs/development/port-parity.md` §3) timed the
same pair around its hottest small tick, the HPA axis: four exp calls and about 30 flops, 353–379 ns in Cyrius. Each
variant ran 10⁶ times on x86_64, three runs, under a load average of 4–6:

| Variant | Cost over the plain tick |
|---|---|
| a raw `sakshi_span_enter` / `_exit`, TRACE filtered out | +170 to +210 ns |
| the span behind a level test first | +3 to +13 ns |
| a raw `sakshi_trace` event, or a level-gated one, filtered out | 0 to +7 ns |
| any of them with TRACE on (the ring buffer) | +150 to +320 ns |

A raw span roughly halves the tick's throughput even with its level filtered out. mastishk 1.3.0 emits a `tracing`
event on every operation (64 sites), so its port routes every span and event through a level-gated helper (its D10),
as rasayan's does. A span API that tested the level itself would make the helper unnecessary, and the ask stands as
filed.
