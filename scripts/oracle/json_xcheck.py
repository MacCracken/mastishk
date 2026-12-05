#!/usr/bin/env python3
"""mastishk's JSON model against serde_json itself, through rasayan's measurement (port-parity §4.3).

    python3 -I -B scripts/oracle/json_xcheck.py . [../rasayan]

mastishk runs no Rust (ADR 001), so tests/golden/json.tsv comes from gen.py's model of serde_json 1.0.154 (its f64
and Display text, its string escapes, serde's derive rules on each document). rasayan 2.0.1's tests/golden/json.tsv
holds, for 20,120 rows, what serde_json 1.0.154 and Rust's Display wrote and decided: its generator ran them. Both
crates pin serde_json 1.0.154 and serde 1.0.229's derive, so this runs mastishk's models over rasayan's rows of the
kinds mastishk holds and requires the same tokens:

- writers: `serde_json::to_string<T>` for f64, String, u32, usize, Option<f64> and `[f64; 5]` (mastishk's array
  model), and `f64::fmt` (Rust's Display);
- readers: `serde_json::from_slice<T>` for the same scalars, `[f64; 5]`, and an all-f64 struct (rasayan's
  `MembranePermeability`, through mastishk's struct model with its three field names). A read value is the correctly
  rounded one on both sides, where serde_json misreads it (rasayan's rows record that and say so).

`char` and `i32` rows are skipped: no mastishk serde type holds one.

Unit enums (receptor's TransporterType and ReceptorSubtype, and from M2b on every unit-only enum) are read by
gen.serde_unit. rasayan has no such rows; pravash 2.0.0's Rust generator recorded serde_json reading two of its unit
enums, FlowRegime and BoundaryCondition, from 23 documents (the name, `{"Name":null}`, and the refusals), frozen in
its tests/golden/*.tsv. With a pravash checkout (the third argument, default ../pravash) they run through
gen.serde_unit too; without one that part is skipped and says so.

Reads no Rust and runs none; exits 1 on any difference.
"""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen  # noqa: E402
import golden as g  # noqa: E402
import textform as rs  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("-")]
root = pathlib.Path(args[0] if args else ".").resolve()
rasayan = pathlib.Path(args[1] if len(args) > 1 else root.parent / "rasayan").resolve()
theirs_path = rasayan / "tests/golden/json.tsv"
if not theirs_path.exists():
    print(f"json_xcheck: {theirs_path} not found (pass rasayan's checkout as the second argument)")
    sys.exit(2)


def tok_f(t):
    return gen.from_bits(int(t[2:], 16))


def tok_i(t):
    return int(t[2:])


def u64_of(n):
    return n + (1 << 64) if n < 0 else n


def s_wire(text):
    return g.s(text).wire


WRITERS = {
    "serde_json::to_string<f64>": lambda ins: s_wire(rs.json_f64(tok_f(ins[0]))),
    "f64::fmt": lambda ins: s_wire(rs.display_f64(tok_f(ins[0]))),
    "serde_json::to_string<String>": lambda ins: s_wire(json.dumps(g.unpct(ins[0][2:]).decode("utf-8"),
                                                                   ensure_ascii=False)),
    "serde_json::to_string<u32>": lambda ins: s_wire(str(tok_i(ins[0]))),
    "serde_json::to_string<usize>": lambda ins: s_wire(str(u64_of(tok_i(ins[0])))),
    "serde_json::to_string<Option<f64>>": lambda ins: s_wire("null" if ins[0] == "n:" else rs.json_f64(tok_f(ins[0]))),
    "serde_json::to_string<[f64; 5]>": lambda ins: s_wire("[" + ",".join(rs.json_f64(tok_f(t)) for t in ins) + "]"),
}
SKIPPED = ("serde_json::to_string<char>", "serde_json::to_string<i32>", "serde_json::from_slice<char>",
           "serde_json::from_slice<i32>")


def read(fn, doc):
    """mastishk's reader model on rasayan's reader `fn`: the wire tokens."""
    if fn == "serde_json::from_slice<[f64; 5]>":
        try:
            v = gen.py_json(doc)
            if not isinstance(v, list) or len(v) != 5:
                raise ValueError("not five")
            toks = [gen.f(gen.serde_f64(x)) for x in v]
        except (ValueError, RecursionError):
            toks = [g.err("Deserialize")]
    elif fn == "serde_json::from_slice<MembranePermeability>":
        try:
            toks = [gen.f(x) for x in gen.serde_struct(gen.py_json(doc), ["p_na", "p_k", "p_cl"])]
        except (ValueError, RecursionError, KeyError):
            toks = [g.err("Deserialize")]
    else:
        toks = gen.json_read(fn, doc)
    return [t.wire for t in toks]


def same(ours, golden):
    """Token lists equal; an `f:` NaN matches any NaN."""
    if len(ours) != len(golden):
        return False
    for a, b in zip(ours, golden):
        if a == b:
            continue
        if a.startswith("f:") and b.startswith("f:") and tok_f(a) != tok_f(a) and tok_f(b) != tok_f(b):
            continue
        return False
    return True


per = {}
skipped = bad = 0
for line in theirs_path.read_text().splitlines():
    if line.startswith("#") or not line.strip():
        continue
    fn, cls, ins, outs, *_ = line.split("\t")
    ins, outs = ins.split(" "), outs.split(" ")
    if fn in SKIPPED:
        skipped += 1
        continue
    if fn in WRITERS:
        want = [WRITERS[fn](ins)]
    elif fn.startswith("serde_json::from_slice<"):
        want = read(fn, g.unpct(ins[0][2:]))
    else:
        bad += 1
        print(f"NO MODEL  {fn}")
        continue
    per[fn] = per.get(fn, 0) + 1
    if not same(want, outs):
        bad += 1
        if bad <= 20:
            print(f"DIFFERS  {fn}({ins[0][:70]}): serde_json {outs[:4]}, mastishk's model {want[:4]}")
for fn in sorted(per):
    print(f"  {fn:<48} {per[fn]:>6} rows")
print(f"json_xcheck: {sum(per.values())} of rasayan's serde_json rows against mastishk's model ({skipped} char and i32 "
      f"rows skipped): {bad} difference(s)")

# Unit enums, through pravash's recordings: its enums' variants (pravash 1.3.0's FlowRegime and BoundaryCondition,
# in declaration order), and each row's document and serde_json's verdict.
UNIT_ENUMS = {"FlowRegime": ["Laminar", "Transitional", "Turbulent"],
              "BoundaryCondition": ["NoSlip", "FreeSlip", "Periodic"]}
pravash = pathlib.Path(args[2] if len(args) > 2 else root.parent / "pravash").resolve()
if (pravash / "tests/golden").is_dir():
    n_unit = unit_bad = 0
    for path in sorted((pravash / "tests/golden").glob("*.tsv")):
        for line in path.read_text().splitlines():
            if line.startswith("#") or not line.strip():
                continue
            fn, cls, ins, outs, *_ = line.split("\t")
            ty = fn.split("::")[0]
            if ty not in UNIT_ENUMS or fn != f"{ty}::from_json":
                continue
            names = UNIT_ENUMS[ty]
            doc = g.unpct(ins[2:])
            try:
                want = f"e:{ty}.{names[gen.serde_unit(gen.py_json(doc), names)]}"
            except (ValueError, RecursionError):
                want = "E:Deserialize"
            n_unit += 1
            if want != outs:
                unit_bad += 1
                print(f"DIFFERS  {fn}({doc[:60]!r}): serde_json {outs}, mastishk's model {want}")
    bad += unit_bad
    print(f"json_xcheck: {n_unit} of pravash's unit-enum rows (serde_json reading FlowRegime and BoundaryCondition) "
          f"against gen.serde_unit: {unit_bad} difference(s)")
else:
    print(f"json_xcheck: {pravash}/tests/golden not found: the unit-enum rows are skipped (pass pravash's checkout "
          f"as the third argument)")
sys.exit(1 if bad else 0)
