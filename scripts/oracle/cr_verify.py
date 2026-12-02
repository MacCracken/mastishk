"""Verify src/crmath.cyr's correctly rounded exp, ln, pow and cos against MPFR (ADR 003), on every target.

    python3 -I -B scripts/oracle/cr_verify.py --quick                # routine: a fixed 1/10 sample, ELF + aarch64
    python3 -I -B scripts/oracle/cr_verify.py                        # the full run, for the record: ELF, aarch64, PE
    python3 -I -B scripts/oracle/cr_verify.py --only ln,cos          # a subset of the four functions
    python3 -I -B scripts/oracle/cr_verify.py --targets elf          # of elf, aarch64 (qemu), pe (wine)
    python3 -I -B scripts/oracle/cr_verify.py --work DIR             # driver source, binaries and job files in DIR
                                                                     # (default build/cr-verify, gitignored)
    python3 -I -B scripts/oracle/cr_verify.py --quick --tamper ln    # self-test: must report mismatches and exit 1

Exit status 1 on any mismatch, fast/full disagreement or cross-target difference; 2 on a build or run failure.

rasayan 2.0.1's scripts/oracle/cr_verify.py (itself ushma's and kimiya's), adapted to mastishk's four primitives
(port plan §8.1): `_msk_km_cr_exp`, `_msk_km_cr_ln`, `_msk_km_cr_pow` and `_msk_km_cr_cos`, which
scripts/vendor_crmath.py vendors from kimiya 2.0.1 into src/crmath.cyr. Changes from rasayan's:
- expm1 is dropped (mastishk's library calls none) and cos is added, with kimiya 2.0.1's argument families for cos
  (scripts/oracle/cr_verify.py `args_sc`, seed 1008, unchanged): its specials, Lefèvre–Muller's hard cases, the
  doubles nearest k·π/2 and closest to multiples of π/2 per binade, the table edges, huge and tiny arguments. kimiya
  derives π from its MPFR table generator; here π and 2/π come from Machin's formula in exact integer arithmetic,
  and k·π/2 is rounded by Python's correctly rounded `float(Fraction)`;
- mastishk's own families replace rasayan's: the integrators' exp(−dt/τ), the Newton solve's and time_to_reach's ln,
  the Hill equation's (ec50/c)^n and smooth_ramp's cos(x·π);
- the exp overflow and underflow thresholds are found here, with mpfr_ref.py (rasayan read them from its table
  generator, which mastishk does not have);
- the driver includes src/crmath_data.cyr and src/crmath.cyr.

Everything else is rasayan's method, unchanged. For each primitive it generates seeded arguments (deterministic:
random.Random with fixed seeds), runs a Cyrius driver that calls the function on every argument on each target, and
compares every result bit for bit with the correctly rounded MPFR value (scripts/oracle/mpfr_ref.py: MPFR at 53 bits
with binary64's exponent range, subnormalized). Each primitive gets:
- about 10^6 arguments: binade-uniform over the domain plus the dense regions where the code changes path or the
  rounding is delicate, every special and exact case, and the known hard-to-round arguments;
- the accurate path forced (the `_msk_km_cr_<f>_acc` entry point) on 100,000 of them plus the special/hard and
  corpus sections;
- the fast path (`_msk_km_cr_<f>_fast`) checked against the full result wherever its rounding test passes;
- the same bits, and the same fast-path flags, on every target.

The driver is built into --work (build/cr-verify) with the project's cyrius.cyml, and any compiler warning fails the
build. Job and result files are written there too, never to /tmp, and deleted after each run. Targets run one at a
time, and a run counts only if its result file has exactly the expected size (one retry, reported). Every target
must give the same bits and the same fast-path flags as the first. No Rust anywhere (ADR 001).
"""
import array
import importlib.util
import math
import os
import random
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True   # no __pycache__ in scripts/oracle/
_here = Path(__file__).resolve().parent


def _load(name):
    """A sibling script by path (`-I` keeps the script's directory off sys.path)."""
    spec = importlib.util.spec_from_file_location(name, _here / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mpfr_ref = _load("mpfr_ref")

FUNCS = [  # (id, name, full entry, accurate entry, MPFR reference, glibc name, golden fn); ids as kimiya's
    (0, "exp", "_msk_km_cr_exp", "_msk_km_cr_exp_acc", mpfr_ref.exp, "exp", "f64::exp"),
    (3, "ln", "_msk_km_cr_ln", "_msk_km_cr_ln_acc", mpfr_ref.log, "log", "f64::ln"),
    (5, "pow", "_msk_km_cr_pow", "_msk_km_cr_pow_acc", mpfr_ref.pow, "pow", "f64::powf"),
    (7, "cos", "_msk_km_cr_cos", "_msk_km_cr_cos_acc", mpfr_ref.cos, "cos", "f64::cos"),
]
ARITY = {5: 2}   # argument words; 1 elsewhere
N_UNIFORM = 700_000
N_ACC = 100_000
QUICK_DIV = 10          # --quick keeps 1 argument in QUICK_DIV of every sampled section
QUICK_ACC = 10_000
FORCED = ("special+hard", "golden corpus (class C)")   # sections run whole in --quick, and all forced accurate

fb = mpfr_ref.from_bits
bits = mpfr_ref.bits
INF = float("inf")
NAN = float("nan")


def ulps(x, k):
    """x moved k ulps along the ordered bit line (k may be negative), staying finite."""
    b = bits(x)
    o = b if b < (1 << 63) else -(b & ((1 << 63) - 1))
    o += k
    nb = o if o >= 0 else ((-o) | (1 << 63))
    y = fb(nb)
    return y if math.isfinite(y) else x


def binade_uniform(rng, n, emin, emax, signs=(1, -1)):
    """n doubles with a uniformly random binade 2^e (emin <= e <= emax; the subnormal binades too) and a
    uniformly random significand in it."""
    out = []
    for _ in range(n):
        e = rng.randint(emin, emax)
        if e < -1022:   # a subnormal binade: the leading bit at 2^e
            k = e + 1074
            x = fb((1 << k) | rng.randrange(0, 1 << k))
        else:
            x = fb(((e + 1023) << 52) | rng.randrange(0, 1 << 52))
        out.append(rng.choice(signs) * x)
    return out


def around(x, k, rng=None, n=None):
    """x and k ulps either side (all of them), or n random offsets within +-k."""
    if n is None:
        return [ulps(x, d) for d in range(-k, k + 1)]
    return [ulps(x, rng.randint(-k, k)) for _ in range(n)]


SPECIALS = [0.0, -0.0, INF, -INF, NAN, fb(1), -fb(1), fb(0x0010000000000000), -fb(0x0010000000000000),
            fb(0x7FEFFFFFFFFFFFFF), -fb(0x7FEFFFFFFFFFFFFF), 1.0, -1.0, 2.0, 0.5, 10.0, 0.1, -0.1,
            fb(0x000FFFFFFFFFFFFF), 2.0 ** -54, -2.0 ** -54, 2.0 ** -53, -2.0 ** -53, 2.0 ** -30, -2.0 ** -30,
            2.0 ** -6, -2.0 ** -6, 708.0, -708.0, 307.0, -307.0]


def _b2f(mant, e, neg=False):
    ip, fp = mant.split(".")
    from fractions import Fraction
    v = Fraction(int(ip + fp, 2), 2 ** len(fp)) * Fraction(2) ** e
    x = float(v)
    return -x if neg else x


# Lefèvre–Muller 2003 worst-case database (Tables 4 and 5): exp and ln hardest-to-round arguments.
HARD_EXP = [
    _b2f("1.1110110100110001100011101111101101100010011111101010", -27, True),
    _b2f("1.0100000000000000000000000000000000000000000000110010", -46, True),
    _b2f("1.0000000000000000000000000000000000000000000000000001", -51, True),
    _b2f("1.1111111111111111111111111111111111111111111111111111", -53),
    _b2f("1.1111111111111111111111111111111111111111111110000000", -46),
    _b2f("1.0001111111111111111111111111111111111111111110101111", -45),
    _b2f("110.00001111010100101111001101111010111011001111110100", 0),
]
HARD_LN = [
    _b2f("1.1110101001110001110110000101110011101110000000100000", -509),
    _b2f("1.1001010001110110111000110000010011001101011111000111", -384),
    _b2f("1.0010011011101001110001001101001100100111100101100000", -232),
    _b2f("1.0110000100111001010101011101110010000000001011111000", -35),
    _b2f("1.0110001010101000100001100001001101100010100110110110", 678),
]
LN2 = 0.6931471805599453
LN10 = 2.302585092994046


def args_exp(rng, lim):
    ovf, unf = lim["EXP_OVF"], lim["EXP_UNF"]
    red = []
    for _ in range(30_000):  # reduction boundaries: (K + 1/2)·ln2/512 (K's rounding flips), K·ln2/512 (r ≈ 0)
        k = rng.randint(-550_000, 524_000)
        red.append(ulps((k + 0.5) * LN2 / 512, rng.randint(-3, 3)))
        red.append(ulps(k * LN2 / 512, rng.randint(-3, 3)))
    return [
        ("special+hard", list(SPECIALS) + HARD_EXP + [-h for h in HARD_EXP]),
        ("binade-uniform", binade_uniform(rng, N_UNIFORM, -1074, 9)),
        ("typical [-700,700]", [rng.uniform(-700.0, 700.0) for _ in range(50_000)]),
        ("[-1,1]", [rng.uniform(-1.0, 1.0) for _ in range(50_000)]),
        ("subnormal results", [rng.uniform(unf - 0.01, -708.0) for _ in range(120_000)]),
        ("overflow end", [rng.uniform(700.0, ovf + 0.01) for _ in range(40_000)]),
        ("thresholds+-ulps", around(ovf, 2000) + around(unf, 2000) + around(708.0, 500) + around(-708.0, 500)
         + around(-708.3964185322641, 2000)),                               # the last: results near DBL_MIN
        ("tiny |x|", [math.copysign(2.0 ** rng.uniform(-60, -25), rng.random() - 0.5) for _ in range(60_000)]
         + around(2.0 ** -54, 300) + around(-2.0 ** -54, 300) + around(2.0 ** -30, 300) + around(-2.0 ** -30, 300)),
        ("reduction edges", red),
    ]


# ── cos: kimiya 2.0.1's families (scripts/oracle/cr_verify.py args_sc, seed 1008), with π from Machin's formula ──

def _pi_scaled(bits_):
    """floor(π · 2^bits_), from Machin's formula π = 16·atan(1/5) − 4·atan(1/239) in exact integer arithmetic."""
    def atan_inv(n, scale):
        total, term, k, sign, n2 = 0, scale // n, 1, 1, n * n
        while term:
            total += sign * (term // k)
            term //= n2
            k += 2
            sign = -sign
        return total
    guard = 64
    s = 1 << (bits_ + guard)
    return (16 * atan_inv(5, s) - 4 * atan_inv(239, s)) >> guard


_PI_BITS = 1600
_PI_INT = _pi_scaled(_PI_BITS)


def _kpio2(k):
    """RN(k·π/2) as a double: Python's float(Fraction) rounds correctly."""
    from fractions import Fraction
    return float(Fraction(k * _PI_INT, 1 << (_PI_BITS + 1)))


def _twopi_int():
    """2/π to 1,344 bits as an integer T (2/π ≈ T/2^1344), kimiya's precision."""
    nb = 1344
    return (1 << (nb + 1 + _PI_BITS)) // _PI_INT, nb


# Lefèvre–Muller 2003 worst cases for cos (kimiya's HARD_COS) and the huge-argument cases of Hanrot, Lefèvre, Stehlé
# and Zimmermann (kimiya's HARD_SC_BIG), checked there with 400-bit MPFR.
HARD_COS = [float.fromhex(h) for h in (
    "0x1.8000000000009p-23", "0x1.8000000000024p-22", "0x1.2000000000f30p-18", "0x1.06b505550e6b2p-9",
    "0x1.97ccd3d2c438fp-6", "0x1.6b8a6273d7c21p+0")]
HARD_SIN = [float.fromhex(h) for h in (
    "0x1.e0000000001c2p-20", "0x1.598bae9e632f6p-7", "0x1.fe767739d0f6dp-2", "0x1.921fb54442d18p+0",
    "0x1.6756745770a51p+1")]
HARD_SC_BIG = [4621478864517314 * 2.0 ** 971, 5501214608935005 * 2.0 ** 971, 6381956970095103 * 2.0 ** 797]
PI = math.pi


def closest_to_pio2_multiples():
    """In every binade [2^e, 2^(e+1)), e = 0 ... 1023, the doubles m·2^(e−52) closest to a multiple of π/2 (kimiya's
    continued-fraction construction, unchanged)."""
    t, nb = _twopi_int()
    out = []
    for e in range(0, 1024):
        num, den = t, 1 << (nb - (e - 52))
        if nb - (e - 52) < 0:
            break
        p0, q0, p1, q1 = 0, 1, 1, 0
        a, b = num, den
        conv = []
        while b and q1 < (1 << 53):
            c = a // b
            a, b = b, a - c * b
            p0, q0, p1, q1 = p1, q1, c * p1 + p0, c * q1 + q0
            conv.append(q1)
        for q in conv:
            if q < (1 << 40) or q >= (1 << 53):
                continue
            tlo = -(-(1 << 52) // q)
            for tt in range(tlo, tlo + 4):
                m = tt * q
                if (1 << 52) <= m < (1 << 53):
                    out.append(math.ldexp(float(m), e - 52))
    return out


def args_cos(rng, lim):
    tiny_edges = [2.0 ** -26, 2.0 ** -27, 2.0 ** -25]
    sp = list(SPECIALS) + [ulps(v, d) for v in tiny_edges for d in range(-3, 4)] + \
        [k * PI / 2 for k in range(-40, 41)] + [ulps(k * PI / 2, d) for k in range(1, 9) for d in (-2, -1, 1, 2)] + \
        [2 * PI, -2 * PI, PI, -PI, 2.0 ** 20, ulps(2.0 ** 20, -1), 2.0 ** 1023, fb(0x7FEFFFFFFFFFFFFF)]
    hard = HARD_SIN + HARD_COS + HARD_SC_BIG + [ulps(h, d) for h in HARD_SC_BIG for d in (-2, -1, 1, 2)]
    hard += [-h for h in hard]
    near = []
    for _ in range(25_000):                        # RN(k π/2) ± ulps, k < 2^40
        k = rng.choice([rng.randint(1, 64), rng.randint(1, 1 << 12), rng.randint(1, 1 << 20), rng.randint(1, 1 << 40)])
        x = _kpio2(k)
        for d in (rng.randint(-40, 40), rng.randint(-3, 3), 0, rng.randint(-2000, 2000)):
            near.append(math.copysign(ulps(x, d), rng.random() - 0.5))
    closest = closest_to_pio2_multiples()
    closest = [ulps(x, d) for x in closest for d in (-1, 0, 1)]
    closest += [-x for x in closest]
    fft = [-(2.0 * PI) / (1 << k) for k in range(1, 21)] + [-(2.0 * PI) / n for n in range(2, 4097)] + \
        [-(2.0 * PI) / rng.randint(2, 1 << 20) for _ in range(40_000)]
    edges = []
    for _ in range(15_000):                        # r near (i + 1/2)/256: the table index's rounding
        i = rng.randint(-201, 201)
        k = rng.choice([0, 0, 1, 2, 3, rng.randint(1, 1 << 19)])
        x0 = k * PI / 2 + (i + 0.5) / 256
        edges += [ulps(x0, rng.randint(-3, 3)), ulps(k * PI / 2 + i / 256, rng.randint(-3, 3))]
    return [
        ("special+hard", sp + hard),
        ("binade-uniform", binade_uniform(rng, 470_000, -1074, 1023)),
        ("PR range [-2.2, 3.2]", [rng.uniform(-2.2, 3.2) for _ in range(100_000)]),
        ("[-8, 8]", [rng.uniform(-8.0, 8.0) for _ in range(40_000)]),
        ("near k*pi/2 (k < 2^40)", near),
        ("closest to k*pi/2 per binade", closest),
        ("FFT angles -2pi/n", fft),
        ("huge [2^20, 2^1024)", binade_uniform(rng, 90_000, 20, 1023)),
        ("[0, 2^20] and the 2^20 edge", [rng.uniform(-2.0 ** 20, 2.0 ** 20) for _ in range(40_000)]
         + around(2.0 ** 20, 2000) + around(-2.0 ** 20, 2000)),
        ("tiny |x|", [math.copysign(2.0 ** rng.uniform(-60, -18), rng.random() - 0.5) for _ in range(40_000)]
         + [ulps(v, d) for v in tiny_edges for d in range(-500, 501)]),
        ("table edges (i + 1/2)/256", edges),
    ]


def args_log(rng, lim):
    edges = []
    for _ in range(40_000):     # interval edges of the 512-entry table, in random binades
        j = rng.randrange(0, 512)
        e = rng.randint(-1021, 1022)
        b = 0x3FE7FC0000000000 + j * (1 << 43) + rng.randint(-4, 4)
        b = (b & 0x000FFFFFFFFFFFFF) | (((b >> 52) + e) << 52)
        if 0 < b < 0x7FF0000000000000:
            edges.append(fb(b))
    return [
        ("special+hard", list(SPECIALS) + HARD_LN + [-1.0, -INF, -2.5]),
        ("powers of 10", [10.0 ** k for k in range(-30, 31)]
         + [ulps(10.0 ** k, d) for k in range(-25, 26) for d in range(-50, 51) if d]),
        ("binade-uniform", binade_uniform(rng, N_UNIFORM, -1074, 1023, signs=(1,))),
        ("negative", binade_uniform(rng, 20_000, -1074, 1023, signs=(-1,))),
        ("near 1", [rng.uniform(1 - 2.0 ** -6, 1 + 2.0 ** -6) for _ in range(150_000)] + around(1.0, 3000)),
        ("[0.5,2]", [rng.uniform(0.5, 2.0) for _ in range(50_000)]),
        ("subnormal x", [fb(rng.randrange(1, 1 << 52)) for _ in range(30_000)]),
        ("table edges", edges),
    ]


# Published hard pow cases (Hubrecht, Jeannerod and Zimmermann, "Towards a correctly-rounded and fast power
# function in binary64 arithmetic", ARITH 2023, slides 2, 5 and 6): libraries that misrounded them.
HARD_POW = [
    (float.fromhex("0x1.0fbcd29b56829p-1"), float.fromhex("0x1.57347b643eac2p-1")),
    (float.fromhex("0x1.30b3e414e3d3bp-1"), float.fromhex("0x1.a6c0a38da8066p-1")),
    (float.fromhex("0x1.470574d68e0afp+1"), float.fromhex("0x1.02e0706205c0ep+1")),
    (float.fromhex("0x1.f80b060553772p-1"), float.fromhex("0x1.99cp+13")),      # 49 identical bits
    (float.fromhex("0x1.524ebae943097p+1"), float.fromhex("0x1.ep-2")),         # 64 identical bits
]


def pow_specials():
    """Every C99 Annex F special pair, over the special values of x and y."""
    xs = [0.0, -0.0, 1.0, -1.0, INF, -INF, NAN, 0.5, -0.5, 2.0, -2.0, fb(1), -fb(1), 1.5, -1.5,
          fb(0x7FEFFFFFFFFFFFFF), -fb(0x7FEFFFFFFFFFFFFF), 10.0, -10.0]
    ys = [0.0, -0.0, 1.0, -1.0, 2.0, -2.0, 3.0, -3.0, 0.5, -0.5, 2.5, -2.5, INF, -INF, NAN,
          fb(0x7FEFFFFFFFFFFFFF), -fb(0x7FEFFFFFFFFFFFFF), 2.0 ** 53, 2.0 ** 53 + 2, 2.0 ** 53 - 1,
          -(2.0 ** 53 - 1), 2.0 ** 64, 2.0 ** 63 + 2 ** 11, fb(1), -fb(1), 1e-300, 1075.0, -1075.0]
    return [(x, y) for x in xs for y in ys]


def args_pow(rng, lim):
    """(x, y) pairs over the regions that matter, by section."""
    def t_over(lo, hi, n, xgen):
        out = []
        for _ in range(n):
            x = xgen()
            l = math.log(x)
            if l == 0.0:
                continue
            out.append((x, rng.uniform(lo, hi) / l))
        return out
    pos = lambda: binade_uniform(rng, 1, -1074, 1023, signs=(1,))[0]
    near1 = lambda: 1.0 + math.copysign(2.0 ** rng.uniform(-52, -1), rng.random() - 0.5)
    exact = []
    for m in (1, 3, 5, 7, 9, 11, 13, 15, 17, 21, 25, 27, 49, 81, 125, 243, 625, 2187, 3**10, 3**20, 3**33, 5**22, 7**18):
        for e in range(-1100, 1050, 37):
            x = math.ldexp(float(m), e) if -1200 < e + m.bit_length() < 1024 else 0.0
            if not (0 < x < INF) or x != x:
                continue
            for n in range(1, 41):
                exact.append((x, float(n)))
                exact.append((x, -float(n)))
    for a in (1, 3, 5, 7, 9, 11, 13, 15, 27, 31, 101, 1001, 3**6, 65535, 2**26 - 1):
        for e in range(-540, 520, 23):
            for k, root in ((1, 2), (2, 4), (3, 8), (1, 2)):
                if a ** root >= 2 ** 53 or not (-1074 < root * e + (a ** root).bit_length() < 1024):
                    continue
                x = math.ldexp(float(a ** root), root * e)
                if not (0 < x < INF):
                    continue
                for n in range(1, 36, 2):
                    exact.append((x, n / 2 ** k))
                    exact.append((x, -n / 2 ** k))
    for e in range(-1080, 1024):                       # powers of two: exact, the tie 2^-1075, out of range
        for y in (0.5, 1.5, 2.0, 3.0, -0.5, -1.0, 0.25, 1.25):
            exact.append((math.ldexp(1.0, max(e, -1074)), y))
    exact += [(3 * 2.0 ** -215, 5.0), (9 * 2.0 ** -430, 2.5), (0.5, 1075.0), (0.5, 1074.0), (2.0, -1075.0),
              (4.0, -537.5), (0.25, 537.5), (10.0, 23.0), (10.0, 22.0), (27.0, float.fromhex("0x1.5555555555555p-2"))]
    sq = []                                            # perfect squares and cubes with y = 0.5, 1.5, 2.5, 1/3
    for _ in range(20_000):
        a = rng.randrange(1, 1 << 26)
        e = rng.randint(-330, 330)
        xs = math.ldexp(float(a * a), 2 * e)
        xc = math.ldexp(float(a ** 3), 3 * e) if a < (1 << 17) else xs
        for y in (0.5, 1.5, 2.5, -0.5, float.fromhex("0x1.5555555555555p-2")):
            sq.append((xs, y))
            sq.append((xc, y))
    negint = []
    for _ in range(60_000):
        x = -binade_uniform(rng, 1, -60, 60, signs=(1,))[0]
        n = rng.choice([rng.randint(-300, 300), rng.randint(-40, 40), 2 ** 53 + 2 * rng.randint(0, 99),
                        2 ** 53 - 1 - 2 * rng.randint(0, 99), rng.randint(-2000, 2000)])
        negint.append((x, float(n)))
    return [
        ("special+hard", pow_specials() + HARD_POW),
        ("x binade-uniform, y in [-1100,1100]", [(pos(), rng.uniform(-1100.0, 1100.0)) for _ in range(250_000)]),
        ("x binade-uniform, |y ln x| <= 745", t_over(-745.0, 709.0, 200_000, pos)),
        ("typical x in (0,100], y in [-10,10]", [(rng.uniform(1e-3, 100.0), rng.uniform(-10.0, 10.0)) for _ in range(50_000)]),
        ("subnormal results", t_over(-745.2, -708.3, 80_000, pos)),
        ("overflow end", t_over(700.0, 709.8, 60_000, pos)),
        ("x near 1, huge y", t_over(-745.0, 709.0, 120_000, near1)),
        ("x subnormal", [(fb(rng.randrange(1, 1 << 52)), rng.uniform(-1.5, 1.5)) for _ in range(30_000)]),
        ("negative x, integer y", negint),
        ("exact and midpoint families", exact),
        ("squares/cubes, y = 1/2, 3/2, 5/2, 1/3", sq),
        ("tiny |y|", [(pos(), math.copysign(2.0 ** rng.uniform(-80, -20), rng.random() - 0.5)) for _ in range(30_000)]),
        ("y = 2.5 (x^2.5)", [(binade_uniform(rng, 1, -500, 409, signs=(1,))[0], 2.5) for _ in range(40_000)]),
    ]


# ── mastishk's own families: its call sites over their ranges (port plan §8.1) ──

def msk_exp(rng):
    """The exact integrators' exp(−dt/τ): dt from 0.5 ms to 600 s (and BrainState's 1 s sub-steps), τ from 1 ms to
    30 days; Bateman's exp(−k·t), k in [0.01, 10] per hour, t up to a week in hours."""
    ints = [-(10.0 ** rng.uniform(-4.0, 2.8)) / (10.0 ** rng.uniform(-3.0, 6.42)) for _ in range(150_000)]
    bat = [-rng.uniform(0.01, 10.0) * rng.uniform(0.0, 168.0) for _ in range(60_000)]
    return [
        ("mastishk: integrators -dt/tau", ints),
        ("mastishk: Bateman -k*t", bat),
    ]


def msk_ln(rng):
    """The absorption Newton solve's ln r (r > 1) and ln(2/x) seed, and time_to_reach's ratio in (0, ∞)."""
    return [
        ("mastishk: Newton ln r, r in (1, 1e4]", [1.0 + 10.0 ** rng.uniform(-12.0, 4.0) for _ in range(80_000)]),
        ("mastishk: ratios 1e-9..1e9", [10.0 ** rng.uniform(-9.0, 9.0) for _ in range(80_000)]),
    ]


def msk_pow(rng):
    """The Hill equation's (ec50 / c)^n: the ratio over 1e-6 … 1e6, n in [0.5, 4] and the common integers."""
    hill = [(10.0 ** rng.uniform(-6.0, 6.0), rng.uniform(0.5, 4.0)) for _ in range(100_000)]
    hill += [(10.0 ** rng.uniform(-6.0, 6.0), n) for n in (1.0, 1.5, 2.0, 3.0, 4.0) for _ in range(5_000)]
    return [("mastishk: Hill (ec50/c)^n", hill)]


def msk_cos(rng):
    """smooth_ramp's cos(x·π), x in [0, 1], and its ends."""
    xs = [rng.random() * PI for _ in range(120_000)]
    xs += [ulps(v, d) for v in (0.0, PI / 2, PI) for d in range(-2000, 2001) if ulps(v, d) >= 0.0]
    return [("mastishk: smooth_ramp cos(x*pi)", xs)]


def golden_args(root, fn, arity):
    """Every class-C argument of `fn` in tests/golden/math.tsv, in file order."""
    out = []
    for line in (root / "tests/golden/math.tsv").read_text().split("\n"):
        if not line or line.startswith("#"):
            continue
        cols = line.split("\t")
        if cols[0] != fn or cols[1] != "C":
            continue
        vals = [fb(int(t[2:], 16)) for t in cols[2].split(" ")]
        if len(vals) != arity:
            raise ValueError(f"math.tsv: {fn} with {len(vals)} inputs")
        out.append(vals[0] if arity == 1 else (vals[0], vals[1]))
    if not out:
        raise ValueError(f"math.tsv: no class-C {fn} rows")
    return out


SEEDS = {"exp": 1001, "ln": 1004, "pow": 1006, "cos": 1008}          # kimiya's
MSK_SEEDS = {"exp": 4001, "ln": 4004, "pow": 4006, "cos": 4008}      # mastishk's own families


def gen_args(root, fid, name, gfn, lim, quick):
    """(arguments, accurate-forced arguments, [(section, start, end)]) for one function."""
    rng = random.Random(SEEDS[name])
    sections = {"exp": args_exp, "ln": args_log, "pow": args_pow, "cos": args_cos}[name](rng, lim)
    sections += {"exp": msk_exp, "ln": msk_ln, "pow": msk_pow, "cos": msk_cos}[name](random.Random(MSK_SEEDS[name]))
    sections.append(("golden corpus (class C)", golden_args(root, gfn, ARITY.get(fid, 1))))
    if quick:   # a fixed sample of each section, in order; the forced sections whole
        qr = random.Random(7)
        sections = [(tag, sec if tag in FORCED else [sec[i] for i in sorted(qr.sample(range(len(sec)),
                                                                                      len(sec) // QUICK_DIV))])
                    for tag, sec in sections]
    xs = []
    spans = []
    for tag, sec in sections:
        spans.append((tag, len(xs), len(xs) + len(sec)))
        xs += sec
    head = [a for tag, sec in sections if tag in FORCED for a in sec]
    k = QUICK_ACC if quick else N_ACC
    acc = head + [xs[i] for i in random.Random(77).sample(range(len(xs)), min(k, len(xs)))]
    return xs, acc, spans


# The driver. Its own names carry `crv_`: the stdlib leaves share one namespace with it.
PROBE = r'''# GENERATED by scripts/oracle/cr_verify.py; do not edit (the script rewrites it on every run).
#
# Reads job.bin (u64 words: function id, mode, n, then n arguments, two words each for pow) and writes res.bin.
# Mode 0: for each argument the function's result, the fast path's result, and one byte, 1 if the fast path's
# rounding test passed. Mode 1: the accurate path's result (twice) and a 0 byte. Exit status 0, or 2 to 5 on a bad
# job, a failed allocation or a failed write.
include "src/crmath_data.cyr"
include "src/crmath.cyr"

# --tamper's self-test: the id of a function whose result the driver corrupts at one argument, or -1.
var CRV_TAMPER = TAMPER_FID;

# The arity of function id fid, in argument words; 0 for an unknown id.
#must_use
fn crv_arity(fid): i64 {
    if (fid == 5) { return 2; }
    if (fid == 0 || fid == 3 || fid == 7) { return 1; }
    return 0;
}

# (full result, fast result, fast flag) in mode 0, (accurate result, accurate result, 0) in mode 1.
#must_use
fn crv_run(fid, mode, x: f64, y: f64): (f64, f64, i64) {
    if (mode == 1) {
        if (fid == 0) { var a: f64 = _msk_km_cr_exp_acc(x); return (a, a, 0); }
        if (fid == 3) { var d: f64 = _msk_km_cr_ln_acc(x); return (d, d, 0); }
        if (fid == 7) { var c: f64 = _msk_km_cr_cos_acc(x); return (c, c, 0); }
        var f: f64 = _msk_km_cr_pow_acc(x, y);
        return (f, f, 0);
    }
    if (fid == 0) { var g: f64 = _msk_km_cr_exp(x); var gf, go = _msk_km_cr_exp_fast(x); return (g, gf, go); }
    if (fid == 3) { var j: f64 = _msk_km_cr_ln(x); var jf, jo = _msk_km_cr_ln_fast(x); return (j, jf, jo); }
    if (fid == 7) { var h: f64 = _msk_km_cr_cos(x); var hf, ho = _msk_km_cr_cos_fast(x); return (h, hf, ho); }
    var l: f64 = _msk_km_cr_pow(x, y);
    var lf, lo = _msk_km_cr_pow_fast(x, y);
    return (l, lf, lo);
}

# Reads the job (its header first, for the size), runs every argument, writes the results.
fn main(): i64 {
    alloc_init();
    var hdr = alloc(24);
    if (file_read_all("job.bin", hdr, 24) != 24) { return 2; }
    var fid = load64(hdr);
    var mode = load64(hdr + 8);
    var n = load64(hdr + 16);
    var ar = crv_arity(fid);
    if (ar == 0 || mode < 0 || mode > 1 || n <= 0 || n > 50000000) { return 2; }
    var size = 8 * (3 + ar * n);
    var buf = alloc(size + 8);
    var out = alloc(17 * n + 8);
    if (buf == 0 || out == 0) { return 3; }
    if (file_read_all("job.bin", buf, size + 8) != size) { return 4; }
    var i = 0;
    while (i < n) {
        var at = buf + 24 + 8 * ar * i;
        var x: f64 = load64(at);
        var y: f64 = 0.0;
        if (ar == 2) { y = load64(at + 8); }
        var r, rf, ok = crv_run(fid, mode, x, y);
        store64(out + 8 * i, r);
        store64(out + 8 * n + 8 * i, rf);
        store8(out + 16 * n + i, ok);
        if (fid == CRV_TAMPER && i == n / 2) { store64(out + 8 * i, load64(out + 8 * i) ^ 1); }
        i = i + 1;
    }
    if (file_write_all("res.bin", out, 17 * n) != 17 * n) { return 5; }
    return 0;
}

var crv_status = main();
sys_exit_group(crv_status);
'''

TARGETS = {   # flags, binary, runner
    "elf": ([], "probe", []),
    "aarch64": (["--aarch64"], "probe-aarch64", ["qemu-aarch64"]),
    "pe": (["--win"], "probe.exe", ["wine"]),
}


def build(root, work, targets, tamper_fid):
    src = work / "probe.cyr"
    src.write_text(PROBE.replace("TAMPER_FID", str(tamper_fid)))
    for t in targets:
        flags, out, _ = TARGETS[t]
        r = subprocess.run(["cyrius", "build", *flags, str(src), str(work / out)], cwd=root,
                           capture_output=True, text=True)
        log = r.stdout + r.stderr
        bad = [ln for ln in log.splitlines() if any(w in ln.lower() for w in ("warn", "error", "refus"))]
        if r.returncode != 0 or bad or not (work / out).exists():
            print(log)
            print(f"cr_verify: driver build failed for {t} (exit {r.returncode})")
            sys.exit(2)


def run_probe(work, target, fid, mode, args):
    """(results, fast results, fast flags) for the arguments (floats, or (x, y) pairs for pow)."""
    _, out, runner = TARGETS[target]
    n = len(args)
    job = array.array("Q", (fid, mode, n))
    if isinstance(args[0], tuple):
        job.extend(bits(v) for a in args for v in a)
    else:
        job.extend(bits(a) for a in args)
    (work / "job.bin").write_bytes(job.tobytes())
    del job
    res = work / "res.bin"
    env = dict(os.environ, WINEDEBUG="-all") if target == "pe" else None
    for attempt in range(2):   # an emulator under load has been seen to exit 0 without its output, once
        if res.exists():
            res.unlink()
        r = subprocess.run([*runner, str(work / out)], cwd=work, capture_output=True, env=env)
        if r.returncode == 0 and res.exists() and res.stat().st_size == 17 * n:
            break
        if attempt == 0:
            size = res.stat().st_size if res.exists() else None
            print(f"  (retrying on {target}: exit {r.returncode}, res.bin {size} bytes, want {17 * n})")
    if r.returncode != 0 or not res.exists() or res.stat().st_size != 17 * n:
        print(r.stdout.decode(errors="replace")[-2000:], r.stderr.decode(errors="replace")[-2000:])
        size = res.stat().st_size if res.exists() else None
        print(f"cr_verify: driver failed on {target} (exit {r.returncode}, res.bin {size} bytes, want {17 * n})")
        sys.exit(2)
    data = res.read_bytes()
    res.unlink()
    (work / "job.bin").unlink()
    words = array.array("Q")
    words.frombytes(data[:16 * n])
    return words[:n], words[n:], data[16 * n:]


def _last_true(pred, lo, hi):
    """The last bit pattern in [lo, hi] (pred true at lo, false at hi) where pred holds: a binary search."""
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if pred(mid):
            lo = mid
        else:
            hi = mid
    return lo


def limits():
    """exp's overflow threshold (the largest x with a finite result) and underflow threshold (the most negative x with a
    nonzero result), from MPFR. Bit patterns increase with |x| on either side."""
    ovf = _last_true(lambda b: mpfr_ref.exp(fb(b)) < INF, bits(700.0), bits(720.0))
    unf = _last_true(lambda b: mpfr_ref.exp(fb(b)) > 0.0, bits(-740.0), bits(-750.0))
    return {"EXP_OVF": fb(ovf), "EXP_UNF": fb(unf)}


def same(a, b):
    """Bit-identical, or both NaN (the results compared against MPFR, whose NaN has no sign)."""
    if a == b:
        return True
    return math.isnan(fb(a)) and math.isnan(fb(b))


def ref_of(ref, a):
    return ref(*a) if isinstance(a, tuple) else ref(a)


def call(name, a):
    """`name(x)` or `name(x, y)`, the arguments as Python reads them back."""
    return f"{name}({', '.join(repr(v) for v in a)})" if isinstance(a, tuple) else f"{name}({a!r})"


def _libm(name, arity):
    import ctypes
    f = getattr(ctypes.CDLL("libm.so.6"), name)
    f.argtypes = [ctypes.c_double] * arity
    f.restype = ctypes.c_double
    return f


def special_checks(work, target, funcs):
    """Each function's special values and published hard cases: ours, MPFR and glibc. True if ours differs from
    MPFR anywhere (glibc is reported, not gated)."""
    failed = False
    for fid, name, _, _, ref, gname, _ in funcs:
        sp = {"exp": SPECIALS + HARD_EXP + [-h for h in HARD_EXP],
              "ln": SPECIALS + HARD_LN + [-1.0, -INF, -2.5],
              "pow": pow_specials() + HARD_POW,
              "cos": SPECIALS + HARD_COS + HARD_SIN + HARD_SC_BIG + [-h for h in HARD_SC_BIG]}[name]
        g = _libm(gname, ARITY.get(fid, 1))
        got, _, _ = run_probe(work, target, fid, 0, sp)
        n_om = n_og = n_mg = 0
        for i, a in enumerate(sp):
            m = bits(ref_of(ref, a))
            gl = bits(g(*a) if isinstance(a, tuple) else g(a))
            if not same(m, gl):
                n_mg += 1
                print(f"  special: MPFR and glibc differ at {call(name, a)}: MPFR {m:016x}, glibc {gl:016x}, "
                      f"ours {got[i]:016x}")
            n_om += not same(got[i], m)
            n_og += not same(got[i], gl)
        print(f"{name} special values and hard cases: {len(sp)}; ours vs MPFR {n_om} differ, ours vs glibc {n_og}, "
              f"MPFR vs glibc {n_mg}")
        failed |= bool(n_om)
    return failed


def main():
    argv = sys.argv[1:]
    known = {"--quick", "--only", "--targets", "--work", "--tamper"}
    flags = [a for a in argv if a.startswith("--")]
    if any(a not in known for a in flags) or "-h" in argv:
        print(__doc__.split("\n\n")[1])
        sys.exit(2)
    root = Path(__file__).resolve().parents[2]
    work = root / "build/cr-verify"
    quick = "--quick" in argv
    targets = ["elf", "aarch64"] if quick else ["elf", "aarch64", "pe"]
    if "--work" in argv:
        work = Path(argv[argv.index("--work") + 1]).resolve()
    if "--targets" in argv:
        targets = argv[argv.index("--targets") + 1].split(",")
    only = argv[argv.index("--only") + 1].split(",") if "--only" in argv else None
    tamper = argv[argv.index("--tamper") + 1] if "--tamper" in argv else None
    names = [f[1] for f in FUNCS]
    if any(t not in TARGETS for t in targets) or (only and any(o not in names for o in only)) or \
            (tamper is not None and tamper not in names):
        print(f"cr_verify: targets are {', '.join(TARGETS)}; functions are {', '.join(names)}")
        sys.exit(2)
    if sys.byteorder != "little":
        print("cr_verify: the job and result files are read as little-endian words")
        sys.exit(2)
    t_start = time.time()
    work.mkdir(parents=True, exist_ok=True)
    lim = limits()
    tamper_fid = next((f[0] for f in FUNCS if f[1] == tamper), -1)
    build(root, work, targets, tamper_fid)
    funcs = [f for f in FUNCS if only is None or f[1] in only]
    mode = "quick (1/%d of each sampled section)" % QUICK_DIV if quick else "full"
    print(f"cr_verify: {mode}; MPFR {mpfr_ref.VERSION}; targets {', '.join(targets)}; driver in {work}"
          + (f"; TAMPERED: {tamper}'s result has its last bit flipped at one argument per run" if tamper else ""))

    failed = False
    for fid, name, full, accname, ref, _, gfn in funcs:
        t0 = time.time()
        xs, acc, spans = gen_args(root, fid, name, gfn, lim, quick)
        want = array.array("Q", (bits(ref_of(ref, a)) for a in xs))
        want_acc = array.array("Q", (bits(ref_of(ref, a)) for a in acc))
        t_ref = time.time() - t0
        first = None
        for t in targets:
            t1 = time.time()
            got, gotf, flags = run_probe(work, t, fid, 0, xs)
            got_acc, _, _ = run_probe(work, t, fid, 1, acc)
            t_run = time.time() - t1
            bad = [i for i in range(len(xs)) if got[i] != want[i] and not same(got[i], want[i])]
            bad_acc = [i for i in range(len(acc)) if got_acc[i] != want_acc[i] and not same(got_acc[i], want_acc[i])]
            bad_fast = [i for i in range(len(xs)) if flags[i] == 1 and gotf[i] != got[i]]
            for i in bad[:5]:
                print(f"  MISMATCH {call(full, xs[i])} on {t}: got {got[i]:016x}, want {want[i]:016x}")
            for i in bad_acc[:5]:
                print(f"  MISMATCH {call(accname, acc[i])} on {t}: got {got_acc[i]:016x}, want {want_acc[i]:016x}")
            for i in bad_fast[:5]:
                print(f"  FAST/FULL DIFFER {call(full + '_fast', xs[i])} on {t}: {gotf[i]:016x} vs {got[i]:016x}")
            slow = len(xs) - sum(flags)
            if first is None:
                first = (got, got_acc, flags)
                xdiff = 0
            else:
                xdiff = sum(1 for a, b in zip(got, first[0]) if a != b) + \
                    sum(1 for a, b in zip(got_acc, first[1]) if a != b) + \
                    sum(1 for a, b in zip(flags, first[2]) if a != b)
            print(f"{name:6} {t:8} {len(xs):9,} args: {len(bad)} mismatches; accurate path forced on "
                  f"{len(acc):,}: {len(bad_acc)} mismatches; fast path: {len(bad_fast)} differ, fell back "
                  f"{slow:,} ({slow / len(xs):.2e}); bits or flags differing from {targets[0]}: {xdiff} "
                  f"[{t_run:.0f} s]")
            failed |= bool(bad or bad_acc or bad_fast or xdiff)
            if t == targets[0]:
                rates = [f"{tag} {(b - a) - sum(flags[a:b])}/{b - a}" for tag, a, b in spans]
                print("         fallbacks by section: " + "; ".join(rates))
        print(f"       [{name}: {time.time() - t0:.0f} s, of which arguments and MPFR {t_ref:.0f} s]")
        del xs, acc, want, want_acc, first

    failed |= special_checks(work, targets[0], funcs)
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    print(f"cr_verify: {time.time() - t_start:.0f} s; this script's peak memory {peak} MB")
    print("cr_verify: " + ("FAILED" if failed else "all results correctly rounded, identical on every target"))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
