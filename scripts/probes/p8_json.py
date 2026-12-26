"""Probe 8's inputs and expected values (port plan §5 step 9, D6, ADR 004). Nothing here runs Rust (ADR 001).

    python3 -I -B scripts/probes/p8_json.py build/probes/p8      # writes floats.tsv, f32text.tsv and doc.json there

- floats.tsv, `bits <TAB> json <TAB> display`: doubles and serde_json 1.0.154's text of each (zmij: the shortest
  round-trip digits, ties to even; textform.json_f64) and Rust's Display (textform.display_f64; an exact tie rounds up).
  The stdlib's lib/float_text.cyr must write both byte for byte: 2.x's writers (D6). The doubles are special values,
  mastishk's ranges, every f32 value of the f32 sweep below widened (what a 1.x value becomes in 2.0), and seeded
  draws over every binade.
- f32text.tsv, `text <TAB> bits`: what a 1.x document holds for an f32 field: the shortest decimal digits that round
  back to the f32 (as serde_json's f32 writer chooses them), in both a positional and an exponent form, and the
  nearest f64 of that text (Python's correctly rounded float()). bayan must read each to those bits: D6 reads a 1.x
  value as the nearest f64 of its text (ADR 002 row 11).
- doc.json: one JSON array holding every f32text text, the shape bayan's value-tree reader sees in a 1.x document.
"""
import math
import os
import pathlib
import random
import struct
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "oracle"))
import textform as rs  # noqa: E402


def bits(x):
    return struct.unpack("<Q", struct.pack("<d", x))[0]


def fb(b):
    return struct.unpack("<d", struct.pack("<Q", b))[0]


def f32(x):
    """x rounded to binary32; ±inf past the range (struct.pack raises there instead)."""
    try:
        return struct.unpack("<f", struct.pack("<f", x))[0]
    except OverflowError:
        return math.copysign(math.inf, x)


def f32_from_bits(b):
    return struct.unpack("<f", struct.pack("<I", b))[0]


def shortest_f32_digits(v):
    """(digits, k): the shortest decimal that rounds back to the f32 v (|v| > 0), the closest such; k the exponent of the
    first digit."""
    for p in range(1, 10):
        s = f"{abs(v):.{p - 1}e}"
        if f32(float(s)) == abs(v):
            m, e = s.split("e")
            d = m.replace(".", "").rstrip("0") or "0"
            return d, int(e)
    raise ValueError(v)


def f32_texts(v):
    """A positional and an exponent text of the f32 v's shortest digits."""
    sign = "-" if v < 0 else ""
    if v == 0:
        return [sign + "0.0"]
    d, k = shortest_f32_digits(v)
    pos = sign + rs.positional(d, k, True)
    mant = d[0] + ("." + d[1:] if len(d) > 1 else "")
    exp = f"{sign}{mant}e{'+' if k > 0 else '-'}{abs(k)}"
    return [pos, exp] if pos != exp else [pos]


def main(out):
    os.makedirs(out, exist_ok=True)
    rng = random.Random(0x7008)
    f32s = [0.05, 0.3, 0.5, 0.2, 0.1, 0.7, 0.9, 1.0 / 60.0, 0.016, 86400.0, 1209600.0, 3960.0, 866.0, 2.5, 0.4, 8.0,
            1e-6, 2.3e-6, 6.43e-9, 3.4028234663852886e38, 1.1754943508222875e-38, 1.401298464324817e-45]
    f32s = [f32(x) for x in f32s]
    for _ in range(3000):
        f32s.append(f32(rng.random()))
    for _ in range(3000):
        b = rng.randrange(1, 0x7F800000)
        f32s.append(f32_from_bits(b))
    f32s += [-v for v in f32s[:200]]
    doubles = [0.0, -0.0, 1.0, -1.0, 0.1, 0.5, 100.0, 1e15, 1e16, 1e-5, 1e-6, 123456789012345.6, 5e-324,
               2.2250738585072014e-308, 1.7976931348623157e308, math.nan, math.inf, -math.inf, 0.30000000000000004]
    doubles += [float(v) for v in f32s]
    for _ in range(12000):
        doubles.append(fb(rng.randrange(0, 0x7FF0000000000000)) * rng.choice((1.0, -1.0)))
    for _ in range(4000):
        doubles.append(rng.uniform(0.0, 1.0))
    with open(os.path.join(out, "floats.tsv"), "w") as fh:
        for x in doubles:
            fh.write(f"{bits(x):016x}\t{rs.json_f64(x)}\t{rs.display_f64(x)}\n")
    texts = []
    for v in f32s:
        texts += f32_texts(v)
    with open(os.path.join(out, "f32text.tsv"), "w") as fh:
        for t in texts:
            fh.write(f"{t}\t{bits(float(t)):016x}\n")
    with open(os.path.join(out, "doc.json"), "w") as fh:
        fh.write("[" + ",".join(texts) + "]\n")
    print(f"p8_json: {len(doubles)} doubles, {len(texts)} f32 texts from {len(f32s)} f32 values")


if __name__ == "__main__":
    main(sys.argv[1])
