# Security Policy

## Scope

Mastishk is a pure computational neuroscience library for Cyrius: neurotransmitter dynamics, receptors and
pharmacology, neural circuits and spiking networks, sleep architecture, HPA axis modeling and chronobiology. The
library performs no I/O beyond reading the `MASTISHK_LOG` environment variable and writing log events through
sakshi. It opens no sockets and no file. The first `msk_log_init` (or `msk_log_init_with_level`) asks the stdlib's
`getenv` for that one variable, once per process. On Linux and macOS the first `getenv` copies the whole environment
block, other variables included, from the process's initial stack into memory the stdlib keeps for the life of the
process; the same bytes stay on that stack as well. agnos reads its stack in place, and Windows is asked for the one
variable. (On Linux, code that no Cyrius entry point started, such as a shared object another program loads, reads
`/proc/self/environ` instead.) `getenv` also copies the variable's value onto the default allocator; mastishk keeps the
level it names, not the copy. A program that never calls `msk_log_init` reads no environment at all.

## Attack Surface

| Area | Risk | Mitigation |
|------|------|------------|
| Floating-point arithmetic | NaN/Inf propagation from extreme inputs | A non-finite `dt` is refused (`MSK_ERR_NON_FINITE_TIME_DELTA`) and a negative one too, the state untouched; NaN doses treated as 0; levels clamped to 0.0..=1.0; divisions guarded; Rust's NaN semantics kept for min, max and clamp |
| JSON readers | Crafted documents: out-of-range values, deep nesting, invalid UTF-8, sheer size | serde's derive rules on bayan's value tree; each type's validation where Rust's constructor validates; nesting capped at 512 levels, each of which costs up to about 1 KiB of the calling thread's stack; a raw control byte or invalid UTF-8 in any string or key refused; a field given twice, and a number past the largest double in a field, refused. A refusal is `MSK_ERR_DESERIALIZE`, and a tree its allocator refuses `MSK_ERR_OUT_OF_MEMORY`, with the output untouched. The default (non-`_a`) form keeps each tree on the global heap, which never frees: for a document it reads, at most 40 bytes for each byte (a brain document 5, a 2 MB network of short numbers 20, nested empty arrays 40); for one it refuses, at most 20 KiB more than that. Repeated reads of untrusted text use the `_a` form on an arena reset per document. A fixed arena's size bounds the tree, and one of 40 bytes for each byte of the document holds any tree a read builds. Fuzzed (`tests/mastishk.fcyr`) |
| Memory | Refused allocations, use after drop | A refused allocation is `MSK_ERR_OUT_OF_MEMORY` with the state unchanged, never an abort; a steady-state tick allocates nothing; `_drop` empties a value, so a second drop does nothing. A struct assignment of a type that owns buffers shares them: copy with `msk_<type>_clone` |
| Circuit simulation | Large population/synapse counts | Bounded by consumer input; growth through the allocator, refusable; out-of-range synapse indices skipped, never indexed |
| Spiking simulation | Huge `dt_ms`, hand-edited networks | Integer sub-step counts (no float-stall hang); a tick reserves its buffers before it changes anything; a synapse whose neuron index is out of range is skipped, never indexed |
| Sleep/circadian/brain tick | Extreme `dt` values | Exact exponential updates; stage transitions bounded per tick; `MskBrainState` sub-steps capped at `MSK_BRAIN_MAX_SUBSTEPS` |
| Logging | A hostile `MASTISHK_LOG` | Read once per process. Parsed against a fixed grammar; anything else is refused with one warning, and the default applies. Events are built on the stack, never allocating |
| Threads | One record stepped from two threads | A record is plain memory with no lock: stepping or reading one record from two threads at once is a data race, where Rust's `&mut` made it a compile error. Separate records may run on separate threads; the freelist that owns their buffers takes a lock. mastishk writes one process-wide value at run time: the level `MASTISHK_LOG` names, read once by the first `msk_log_init`. Through the stdlib, `msk_log_init` also sets lib/log.cyr's and sakshi's levels, which are the process's, and `getenv` remembers where the environment is with a plain check-then-store. So call `msk_log_init` before starting threads. Each constructor stores the freelist Allocator's five words, always the same ones. The global heap that the non-`_a` forms allocate from takes a lock. A JSON read writes none of bayan's globals (2.0.1): its parser state is on the stack |
| Dependencies | Supply chain compromise | The stdlib and rasayan are pinned by tag and locked (`cyrius.lock`, `cyrius deps --locked` in the gates), `cyrius audit`; rasayan is optional (`[lib.biochemistry]`). The Rust 1.x line (tag `1.3.0`) kept cargo-deny and cargo-audit; nothing here builds Rust |

## Supported Versions

| Version | Supported |
|---------|-----------|
| 2.1.x (Cyrius) | Yes |
| 2.0.x (Cyrius) | No: update to 2.1.x (no public name or signature changed; it needs cyrius 6.7.23) |
| 1.3.x (Rust) | Frozen; a 1.3.1 is the maintainer's call (ADR 001, D14) |
| < 1.3 | No |

## Reporting

- Contact: **security@agnos.dev**
- Do not open public issues for security vulnerabilities
- 48-hour acknowledgement SLA
- 90-day coordinated disclosure

## Design Principles

- No aborts in library code: no `panic`, `unwrap`, `assert_fatal` or aborting arithmetic in `src/`; every error is an
  `MSK_ERR_*` code in a value-form `Result`
- No allocation in a steady-state tick; owned buffers are released with `_drop`
- No I/O in the library beyond reading `MASTISHK_LOG` and writing log events
- Correctly rounded transcendentals, with the same bits on every target
- Minimal dependency surface: the Cyrius stdlib, and rasayan for `[lib.biochemistry]` only
