"""Probe 1's reference: the step-count arithmetic of BrainState::tick and IzhikevichNeuron::tick (rust-old/src/brain.rs,
rust-old/src/spiking.rs), in binary64 (D1), over the same cases as scripts/probes/p1_substeps.cyr. It prints the same
lines. Nothing here runs Rust (ADR 001). The Rust text it models:

    // brain.rs
    if max_step.is_finite() && max_step > 0.0 && dt > max_step {
        let steps = ((dt / max_step).ceil() as u64).clamp(1, MAX_SUBSTEPS);
        let step = dt / steps as f32;
    // spiking.rs
    if !(dt_ms.is_finite() && dt_ms > 0.0) { return false; }
    if dt_ms <= MAX_STEP_MS { return self.euler_step(input, dt_ms); }
    let full_steps = (dt_ms / MAX_STEP_MS) as u64;
    let remainder = dt_ms - full_steps as f32 * MAX_STEP_MS;
    ... if remainder > 0.0 { one more step }

`as u64` is Rust's saturating cast, capped at i64::MAX as the port's (ADR 002 row 15).

    python3 -I -B scripts/probes/p1_substeps.py > build/probes/p1.ref
"""
import math
import struct
import sys

MASK = (1 << 64) - 1
I64_MAX = (1 << 63) - 1
MAX_SUBSTEPS = 1209600
INF = math.inf


def bits(x):
    return struct.unpack("<Q", struct.pack("<d", x))[0]


def from_bits(b):
    return struct.unpack("<d", struct.pack("<Q", b))[0]


def ftext(x):
    return "nan" if x != x else f"{bits(x):016x}"


def as_u64(x):
    """Rust's saturating `as u64`, capped at i64::MAX (ADR 002 row 15)."""
    if x != x or x < 0.0:
        return 0
    if x >= 9223372036854775808.0:
        return I64_MAX
    return int(x)


def ceil(x):
    if x != x or math.isinf(x) or x == 0:
        return x
    c = float(math.ceil(x))
    return -0.0 if c == 0 and x < 0 else c


def div(a, b):
    if b == 0.0:
        if a == 0.0 or a != a:
            return math.nan
        return math.copysign(INF, a) * math.copysign(1.0, b)
    return a / b


def brain(dt, ms):
    head = f"b {ftext(dt)} {ftext(ms)} "
    if math.isfinite(ms) and ms > 0.0 and dt > ms:
        steps = min(max(as_u64(ceil(div(dt, ms))), 1), MAX_SUBSTEPS)
        return head + f"{steps} {ftext(div(dt, float(steps)))}"
    return head + "single"


def izh(dt):
    head = f"i {ftext(dt)} "
    if not (math.isfinite(dt) and dt > 0.0):
        return head + "noop"
    if dt <= 0.5:
        return head + "single"
    full = as_u64(dt / 0.5)
    rem = dt - float(full) * 0.5
    return head + f"{full} {ftext(rem)} {1 if rem > 0.0 else 0}"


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


def up(x):
    return from_bits(bits(x) + 1)


def down(x):
    return from_bits(bits(x) - 1)


MAXS = [1.0, 0.5, 0.25, 0.1, 0.016, 60.0, 600.0, 3600.0]
KS = [1.0, 2.0, 3.0, 7.0, 10.0, 59.0, 60.0, 61.0, 600.0, 3600.0, 86400.0, 1209599.0, 1209600.0, 1209601.0,
      1073741824.0, 4503599627370496.0]
SCALES = [1.0, 100.0, 10000.0, 1000000.0, 100000000.0]
IZH = [0.5, 1.0, 1.5, 2.0, 16.666666666666668, 33.333333333333336, 1000.0, 1000000.0, 1000000000000.0,
       9007199254740992.0, 9223372036854775808.0, 18446744073709551616.0, 0.25, 0.75]
IZH_SCALES = [1.0, 10.0, 100.0, 10000.0, 1000000000.0]


def main():
    out = []
    for ms in MAXS:
        for kk in KS:
            d0 = kk * ms
            out += [brain(d0, ms), brain(up(d0), ms), brain(down(d0), ms), brain(d0 + 0.5 * ms, ms)]
        out += [brain(0.0, ms), brain(1e30, ms)]
    out += [brain(1.0, 0.0), brain(1.0, -1.0), brain(1.0, INF), brain(1.0, math.nan)]
    rng = Rng(0x70317031)
    for n in range(20000):
        u, v = rng.unit(), rng.unit()
        dt = u * SCALES[n % 5]
        mx = v * 10.0 if n % 3 == 0 else MAXS[n % 8]
        out.append(brain(dt, mx))
    for x in IZH:
        out += [izh(x), izh(up(x)), izh(down(x))]
    for t in range(1, 41):
        out.append(izh(float(t) * 0.1))
    out += [izh(0.0), izh(-0.0), izh(-1.0), izh(INF), izh(math.nan)]
    for i in range(20000):
        out.append(izh(rng.unit() * IZH_SCALES[i % 5]))
    sys.stdout.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
