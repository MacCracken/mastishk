<!-- Draft addendum: to be appended to cyrius/docs/development/issues/2026-11-09-field-store-of-struct-call-copies-a-field-argument.md -->

**Status:** ✅ **RESOLVED** in cyrius 6.7.19 (closed here with mastishk 2.1.0).

**How it was closed.** The reproducer below, run for 2.1.0: `h.y = p2_half(h.x);` stores {8.0, 6.0} when 6.7.18
compiles it and {4.0, 3.0} when 6.7.24 does. This addendum was not sent: the issue was closed first. mastishk's ticks
write through pointers and never had the shape, so nothing changed in `src/`; the rule is gone from CLAUDE.md.

## Seen again: mastishk (2026-12-02, cyrius 6.7.18)

mastishk's M0 probe 2 (`mastishk/scripts/probes/p2_layout.cyr`; `docs/development/port-parity.md` §3) checks the
issue on 6.7.18 with the shape every one of its 41 `tick` functions has:

```cyrius
struct P2Pair { a: f64; b: f64; }                 # 16 bytes: returned through two registers
struct P2Holder { x: P2Pair; y: P2Pair; }
fn p2_half(p: P2Pair): P2Pair { var r: P2Pair = P2Pair { 0.0, 0.0 }; r.a = p.a * 0.5; r.b = p.b * 0.5; return r; }

var h: P2Holder = P2Holder { 8.0, 6.0, 0.0, 0.0 };
h.y = p2_half(h.x);          # h.y is {8.0, 6.0}: the argument, not {4.0, 3.0}
```

The issue still reproduces at 6.7.18. Binding the call to a local first (`var t: P2Pair = p2_half(h.x); h.y = t;`)
stores {4.0, 3.0}. mastishk writes that rule into its CLAUDE.md, and the probe pins it so a fix is noticed.

The array-field proposal (`proposals/2026-12-02-inline-fixed-array-struct-fields.md`, probe r7) met the same issue
through the nested-struct stand-in for an array field. Ports reach for that stand-in because array fields are missing,
and it lands on this bug.
