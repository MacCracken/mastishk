# Architectural decision records

One file per decision, `NNN-title.md`, written from [`template.md`](template.md). A record's status moves from
Proposed to Accepted, or to Superseded or Deprecated. Accepted records are amended, never rewritten.

| ADR | Title | Status |
|---|---|---|
| [001](001-cyrius-port-rust-spec-accuracy-reference.md) | Port to Cyrius as 2.0.0: Rust 1.3.0 is the functional spec, accuracy is the reference | Accepted |
| [002](002-port-api-divergences.md) | API divergences from Rust 1.3.0 | Accepted (rows appended as the port finds them; amended for 2.1.0) |
| [003](003-correct-rounding-is-the-accuracy-target.md) | Correct rounding is the accuracy target | Accepted (amended for 2.1.0: the functions are the stdlib's) |
| [004](004-serde-compatible-json-and-debug.md) | JSON byte-identical to serde_json, and Rust's Debug text | Accepted (amended for 2.1.0: the stdlib's printer and reader) |
| [005](005-f64-everywhere.md) | f64 everywhere | Accepted (P6's table appended at M0 part 3; class F corrected at 2.0.2: never built) |

The plan of record is the [port plan](../development/mastishk-port-plan.md); ADR 001 records its accepted decisions.
