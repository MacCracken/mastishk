"""Probe 4's reference: rust-old/src/pharmacology.rs `solve_rate_ratio`, transcribed operation for operation in
binary64 (D1) on MPFR's correctly rounded ln (scripts/oracle/mpfr_ref.py) and Rust's `max` semantics, over the same
cases as scripts/probes/p4_solve.cyr (rasayan's xorshift64*). It prints the same lines: `x r iterations`.

    python3 -I -B scripts/probes/p4_solve.py > build/probes/p4.ref

Nothing here runs Rust (ADR 001). The Rust text it transcribes:

    let mut r = (2.0 / x) * (2.0 / x).ln().max(1.0);
    for _ in 0..30 {
        let f = r.ln() - x * (r - 1.0);
        let fp = 1.0 / r - x;
        if fp >= 0.0 { break; }
        let next = r - f / fp;
        if next.is_nan() || next <= 1.0 { break; }
        let done = (next - r).abs() <= 1e-6 * r;
        r = next;
        if done { break; }
    }
"""
import math
import pathlib
import struct
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "oracle"))
import mpfr_ref  # noqa: E402

MASK = (1 << 64) - 1
INF = math.inf


def bits(x):
    return struct.unpack("<Q", struct.pack("<d", x))[0]


def div(a, b):
    """IEEE a / b (Python raises on a zero divisor)."""
    if b == 0.0:
        if a == 0.0 or a != a:
            return math.nan
        return math.copysign(INF, a) * math.copysign(1.0, b)
    return a / b


def rmax(a, b):
    if b != b:
        return a
    return a if a > b else b


def mul(a, b):
    """IEEE a · b (Python's float product already is; 0 · inf is NaN)."""
    return a * b


def solve(x):
    two_x = div(2.0, x)
    r = mul(two_x, rmax(mpfr_ref.log(two_x), 1.0))
    k = 0
    while k < 30:
        k += 1
        f = mpfr_ref.log(r) - mul(x, r - 1.0)
        fp = div(1.0, r) - x
        if fp >= 0.0:
            break
        nxt = r - div(f, fp)
        if nxt != nxt or nxt <= 1.0:
            break
        done = abs(nxt - r) <= mul(0.000001, r)
        r = nxt
        if done:
            break
    return r, k


class Rng:
    def __init__(self, seed):
        self.s = seed if seed else 1

    def next(self):
        x = self.s
        x ^= x >> 12
        x ^= (x << 25) & MASK
        x ^= x >> 27
        self.s = x
        return (x * 0x2545F4914F6CDD1D) & MASK

    def unit(self):
        return float(self.next() >> 11) * (1.0 / 9007199254740992.0)


def ftext(x):
    """An f64 as its 16 hex digits, or `nan` for any NaN (as p_common.cyr's pc_f)."""
    return "nan" if x != x else f"{bits(x):016x}"


def line(x):
    r, k = solve(x)
    return f"{ftext(x)} {ftext(r)} {k}"


def main():
    out = []
    for x in (0.0, -0.0, 0.5, 0.98, 0.99, 0.999999, 1.0, 1.5, -1.0, 0.000001, 0.1, 0.25, 0.75, 0.9, 0.0000000001, 2.0,
              math.nan, INF):
        out.append(line(x))
    rng = Rng(0x70347034)
    for n in range(100000):
        u = rng.unit()
        fam = n % 4
        x = u if fam == 0 else u * 0.001 if fam == 1 else 1.0 - u * 0.001 if fam == 2 else 0.98 + u * 0.02
        out.append(line(x))
    sys.stdout.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
