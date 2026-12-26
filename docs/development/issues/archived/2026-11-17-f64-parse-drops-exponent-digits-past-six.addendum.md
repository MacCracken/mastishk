<!-- Draft addendum: to be appended to cyrius/docs/development/issues/2026-11-17-f64-parse-drops-exponent-digits-past-six.md -->

**Status:** ✅ **RESOLVED** in cyrius 6.7.20 (closed here with mastishk 2.1.0).

**How it was closed.** The three rows below read 1.0, 1.0 and 10.0 through `msk_transmitter_state_from_json` on
6.7.24; the same program built by 6.7.18 still gives 0.0, a refusal and 10.0. This addendum was not sent: the issue
was closed first. `tests/json.tcyr` holds the first two rows, and two of about 100 KB whose values are outside the
doubles' range: the parse 6.7.20 replaced read those as 0.1 and 1.0. ADR 004 no longer lists the divergence.

## Also measured: mastishk 2.0.1 (2026-12-05, cyrius 6.7.18)

mastishk is a third consumer. Each of its 53 JSON readers reads an f64 field through bayan's float reader, so each
reaches `_f64_parse_n`. Its 2.0.1 audit (finding J7) measured the issue's two shapes through a public reader,
`msk_transmitter_state_from_json`, on x86_64:

| `level` token | Its value | mastishk 2.0.0 / 2.0.1 | serde_json |
|---|---|---|---|
| `0.` + 1,000,000 zeros + `1e1000001` | exactly 1.0 | 0.0, read without error | 1.0 |
| `1` + 1,000,000 zeros + `e-1000000` | exactly 1.0 | refused (∞, which the reader refuses as serde_json's "number out of range") | 1.0 |
| `1e` + 1,000,000 zeros + `1` | 10.0 | 10.0 | 10.0 |

The third row shows that leading zeros in the exponent are harmless: the accumulator is still 0 while it skips them.

mastishk records the first two rows as a mapped divergence (its ADR 004) and carries no stand-in yet; pramana's and
bodh's pre-pass is the model if it needs one. The issue's fix (a cap of `n + 400`) would make both rows read 1.0, and
mastishk's readers would need no change.
