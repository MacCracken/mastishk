# Security Policy

## Scope

Mastishk is a pure computational neuroscience library providing neurotransmitter dynamics, neural circuit simulation, sleep architecture, HPA axis modeling, and chronobiology for Rust. The core library performs no I/O and contains no `unsafe` code.

## Attack Surface

| Area | Risk | Mitigation |
|------|------|------------|
| Floating-point arithmetic | NaN/Inf propagation from extreme inputs | Non-finite `dt` rejected (`NonFiniteTimeDelta`); NaN doses treated as 0; levels clamped to 0.0..=1.0; division guarded |
| Serde deserialization | Crafted JSON with out-of-range values | Struct validation via serde derive; consumers should validate |
| Circuit simulation | Large population/synapse counts | Bounded by consumer input; no unbounded allocation |
| Spiking simulation | Huge `dt_ms`, hand-edited networks | Integer sub-step counts (no float-stall hang); buffers resized to `neurons.len()`; out-of-range synapse indices ignored, never indexed |
| Sleep/circadian/brain tick | Extreme dt values | Exact exponential updates; stage transitions bounded per tick; `BrainState` sub-steps capped at `MAX_SUBSTEPS` |
| AI client (opt-in) | Network I/O to daimon/hoosh | Feature-gated; not compiled by default |
| Dependencies | Supply chain compromise | Cyrius deps pinned by tag and locked (`cyrius.lock`, `cyrius deps --locked` in CI), `cyrius audit`; minimal core deps. The Rust 1.x line kept cargo-deny and cargo-audit (`rust-old/`) |

## Supported Versions

| Version | Supported |
|---------|-----------|
| 1.2.x | Yes |
| < 1.2 | No |

## Reporting

- Contact: **security@agnos.dev**
- Do not open public issues for security vulnerabilities
- 48-hour acknowledgement SLA
- 90-day coordinated disclosure

## Design Principles

- Zero `unsafe` code
- No `unwrap()` or `panic!()` in library code — all errors via `Result`
- All public types are `Send + Sync` (compile-time verified)
- No network I/O in core library (AI client is opt-in via feature flag)
- Minimal dependency surface (core depends only on serde, thiserror, tracing)
