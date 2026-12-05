#!/usr/bin/env python3
"""mastishk's Debug models against rustc's own output, through pravash's recordings (port-parity §4.4).

    python3 -I -B scripts/oracle/debug_xcheck.py . [../pravash]

mastishk runs no Rust (ADR 001). pravash 2.0.0 recorded Rust's Debug output with its Rust generator, before that
generator left its tree, and froze it (tests/golden/debug.tsv). Two of those recordings check mastishk's models:

1. `f64::debug`: rustc's `{:?}` of 6,871 doubles, against textform.debug_f64.
2. Its types' derived Debug in both forms, `{:?}` and `{:#?}`, against textform.debug_render: every all-f64 struct
   row (its name and field names read from the recorded text), and FluidParticle, whose fields nest a tuple struct
   (glam's `DVec3(..)`), an integer and an array.

A third recording, the code points rustc's `<str as Debug>` escapes, is vendored as it is (src/str_debug_data.cyr;
scripts/vendor_str_debug.py --check). Reads no Rust and runs none; exits 1 on any difference.
"""
import pathlib
import re
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import golden as g  # noqa: E402
import textform as rs  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("-")]
root = pathlib.Path(args[0] if args else ".").resolve()
pravash = pathlib.Path(args[1] if len(args) > 1 else root.parent / "pravash").resolve()
DEBUG_TSV = pravash / "tests/golden/debug.tsv"
if not DEBUG_TSV.exists():
    print(f"debug_xcheck: {DEBUG_TSV} not found (pass pravash's checkout as the second argument)")
    sys.exit(2)


def tok_f(t):
    return struct.unpack("<d", struct.pack("<Q", int(t[2:], 16)))[0]


def tok_s(t):
    return g.unpct(t[2:]).decode("utf-8")


bad = 0


def fail(msg):
    global bad
    bad += 1
    if bad <= 20:
        print(msg)


n_f64 = n_struct = n_particle = 0
for line in DEBUG_TSV.read_text().splitlines():
    if line.startswith("#") or not line.strip():
        continue
    fn, cls, ins, outs, *_ = line.split("\t")
    ins, outs = ins.split(" "), outs.split(" ")
    if fn == "f64::debug":
        n_f64 += 1
        x = tok_f(ins[0])
        if rs.debug_f64(x) != tok_s(outs[0]):
            fail(f"f64::debug({x!r}): rustc {tok_s(outs[0])!r}, model {rs.debug_f64(x)!r}")
        continue
    if not fn.endswith("::debug") or len(outs) != 2 or not all(t.startswith("s:") for t in outs):
        continue
    plain, pretty = tok_s(outs[0]), tok_s(outs[1])
    if fn == "FluidParticle::debug" and len(ins) == 18:
        xs = [tok_f(t) if t.startswith("f:") else int(t[2:]) for t in ins]

        def vec3(o):
            return ("tuple", "DVec3", [("f64", xs[o]), ("f64", xs[o + 1]), ("f64", xs[o + 2])])

        v = ("struct", "FluidParticle", [
            ("position", vec3(0)), ("velocity", vec3(3)), ("acceleration", vec3(6)), ("density", ("f64", xs[9])),
            ("pressure", ("f64", xs[10])), ("mass", ("f64", xs[11])), ("phase", ("int", xs[12])),
            ("conformation", ("list", [("f64", xs[13]), ("f64", xs[14]), ("f64", xs[15])])),
            ("temperature", ("f64", xs[16])), ("fuel", ("f64", xs[17]))])
        n_particle += 1
    elif all(t.startswith("f:") for t in ins):
        m = re.fullmatch(r"(\w+) \{ (.*) \}", plain)
        if m is None:
            continue
        keys = re.findall(r"(?:^|, )(\w+): ", m.group(2))
        if len(keys) != len(ins) or "(" in m.group(2) or "[" in m.group(2):
            continue
        v = ("struct", m.group(1), [(k, ("f64", tok_f(t))) for k, t in zip(keys, ins)])
        n_struct += 1
    else:
        continue
    if rs.debug_render(v, False) != plain:
        fail(f"{fn} {{:?}}: rustc {plain[:80]!r}, model {rs.debug_render(v, False)[:80]!r}")
    if rs.debug_render(v, True) != pretty:
        fail(f"{fn} {{:#?}}: rustc {pretty[:80]!r}, model {rs.debug_render(v, True)[:80]!r}")

print(f"debug_xcheck: rustc's Debug, recorded by pravash: {n_f64} f64s, {n_struct} all-f64 struct rows and "
      f"{n_particle} FluidParticle rows, each in {{:?}} and {{:#?}}: {bad} difference(s)")
sys.exit(1 if bad else 0)
