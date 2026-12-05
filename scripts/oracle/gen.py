#!/usr/bin/env python3
"""mastishk's golden-row and data-file generator (port plan §5 steps 5–6; ADR 001).

    python3 -I -B scripts/oracle/gen.py --write .      # write tests/golden/ (never committed) and the data files
    python3 -I -B scripts/oracle/gen.py --check .      # regenerate in memory: golden digests and data files agree
    python3 -I -B scripts/oracle/gen.py --digests .    # rewrite scripts/oracle/digests.txt (after a reviewed change)

The reference is accuracy: each row's outputs are its function evaluated in binary64 with correctly rounded primitives
(MPFR, through mpfr_ref.py's binding), in the operation order of mastishk 1.3.0's source. rust-old/ is the functional
spec: rustsrc.py reads it as text; nothing here runs Rust. The Cyrius port is the second implementation: the parity
harness replays every row against it.

The golden corpus is not committed (D2): CI and local runs write it with `--write` before `cyrius test`.
`scripts/oracle/digests.txt` (one sha256 per file) is committed, and `--check` requires the in-memory corpus to match
it. With MPFR the only reference (no host libm), the digests are the same on every host.

Modules so far (M0 part 2a): `constants` (every scalar const of the spec's library code, class A) and `math` (each
std method the library calls, over mastishk's ranges: classes A, B and C).
"""
import fractions
import functools
import hashlib
import itertools
import json
import math
import pathlib
import re
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import golden as g  # noqa: E402
import mpfr_ref  # noqa: E402
import rustsrc as rs  # noqa: E402

ROOT = HERE.parents[1]
MPFR = mpfr_ref.VERSION
REGENERATE = "python3 -I -B scripts/oracle/gen.py --write ."
DIGESTS = HERE / "digests.txt"
MAX = sys.float_info.max
TINY = sys.float_info.min
SUB = 5e-324
NAN = math.nan
INF = math.inf
TWO63 = 9223372036854775808.0
TWO64 = 18446744073709551616.0
I64_MAX = 9223372036854775807

f = g.f
i = g.i


def bits(x):
    return struct.unpack("<Q", struct.pack("<d", x))[0]


def from_bits(b):
    return struct.unpack("<d", struct.pack("<Q", b))[0]


def next_up(x):
    return math.nextafter(x, INF)


def next_down(x):
    return math.nextafter(x, -INF)


# ── Rust 1.100's semantics, as rasayan's probe 0 and port-parity §0 recorded them (port plan §5 step 4) ──

def rmin(a, b):
    """`a.min(b)`: a NaN b gives a; otherwise the smaller, b when they compare equal (±0)."""
    if b != b:
        return a
    return a if a < b else b


def rmax(a, b):
    """`a.max(b)`: a NaN b gives a; otherwise the larger, b when they compare equal (±0)."""
    if b != b:
        return a
    return a if a > b else b


def rclamp(x, lo, hi):
    """`x.clamp(lo, hi)` (lo <= hi): NaN stays NaN, a zero keeps its sign."""
    if x < lo:
        x = lo
    if x > hi:
        x = hi
    return x


def rceil(x):
    """IEEE ceil, −0 kept: ceil(−0.5) is −0."""
    if x != x or math.isinf(x) or x == 0:
        return x
    c = float(math.ceil(x))
    return math.copysign(0.0, -1.0) if c == 0 and x < 0 else c


def as_u64(x):
    """Rust's saturating `x as u64`: NaN and x <= −1 give 0, truncation inside, 2^64 and past give u64::MAX."""
    if x != x or x < 0.0:
        return 0  # a negative fraction truncates to 0 too
    if x >= TWO64:
        return 2 ** 64 - 1
    return int(x)


def fmod(x, y):
    """C fmod, exact (Python's math.fmod is IEEE's), with Annex F's specials."""
    if x != x or y != y or math.isinf(x) or y == 0:
        return NAN
    if math.isinf(y):
        return x
    return math.fmod(x, y)


def rem_euclid(x, y):
    """Rust's `f64::rem_euclid`: `r = x % y`, then `r + |y|` when r < 0 (one rounding, in that add)."""
    r = fmod(x, y)
    return r + abs(y) if r < 0.0 else r


# ── the grids' generator (rasayan's xorshift64*) ──

LOG2_10 = 3.321928094887362


class Rng:
    def __init__(self, seed):
        self.s = max(seed, 1)

    def next(self):
        x = self.s
        x ^= x >> 12
        x ^= (x << 25) & 0xFFFFFFFFFFFFFFFF
        x ^= x >> 27
        self.s = x
        return (x * 0x2545F4914F6CDD1D) & 0xFFFFFFFFFFFFFFFF

    def unit(self):
        """Uniform in [0, 1): the top 53 bits as a fraction."""
        return float(self.next() >> 11) * (1.0 / 9007199254740992.0)

    def int(self, lo, hi):
        return lo + self.next() % (hi - lo + 1)

    def uniform(self, lo, hi):
        return lo + (hi - lo) * self.unit()

    def log_uniform(self, lo10, hi10):
        """Roughly 10^u, u uniform in [lo10, hi10): a binary exponent drawn uniformly over the binades, times a
        uniform mantissa in [1, 2); no transcendental."""
        lo = math.floor(lo10 * LOG2_10)
        hi = math.floor(hi10 * LOG2_10) - 1
        k = self.int(max(lo, -1074), min(hi, 1023))
        return (1.0 + self.unit()) * math.ldexp(1.0, k)


SPECIALS = [0.0, -0.0, 1.0, -1.0, 0.5, -0.5, 2.0, 1e-300, -1e-300, TINY, -TINY, SUB, -SUB, MAX, -MAX, INF, -INF,
            NAN, from_bits(0xFFF8000000000000), from_bits(0x7FF0000000000001)]


def same(a, b):
    return (a != a and b != b) or bits(a) == bits(b)


# ── the modules ──

def constants():
    """Every scalar const and static of the spec's library code, under D1 (binary64), class A. The one non-scalar
    item, `TransmitterTarget::ALL` (the enum's variants in index order), is covered by the enum rows of its module."""
    m = g.Module("constants")
    for it, v, _, _ in scalar_items():
        outs = [f(x) for x in v] if isinstance(v, tuple) else [f(v) if isinstance(v, float) else i(v)]
        m.row("const", "A", [g.s(it["path"])], outs, f"{'pub' if it['pub'] else 'private'} {it['ty']}")
    return m


EXCUSED = {"pharmacology::TransmitterTarget::ALL": "an enum list: pharmacology's enum rows (M2b)"}


def upper_snake(name):
    """`LocusCoeruleusState` → `LOCUS_COERULEUS_STATE`; `melatonin_curve` → `MELATONIN_CURVE`."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).upper()


def cyr_name(it):
    """The Cyrius name of a const (D4): `MSK_<MODULE>_[<SCOPE>_]<NAME>` for a public one, `_MSK_…` for a private one;
    the scope is the fn or impl the Rust item sits in (names repeat across fns: chronobiology's NADIR)."""
    parts = it["path"].split("#")[0].split("::")
    if "#" in it["path"]:
        raise SystemExit(f"gen: {it['path']}: a repeated path needs a naming rule")
    body = "_".join(upper_snake(p) for p in parts[:-1]) + "_" + parts[-1]
    return ("MSK_" if it["pub"] else "_MSK_") + body


def doc_of(module, it):
    """The item's Rust doc comment (its first paragraph), or its trailing `//` comment, as text lines."""
    lines = rs.rust_text(module).split("\n")
    at = it["line"] - 1
    docs, k = [], at
    while k > 0:
        k -= 1
        s = lines[k].strip()
        if s.startswith("#["):
            continue
        if s.startswith("///"):
            rest = s[3:]
            docs.append((rest[1:] if rest.startswith(" ") else rest).rstrip())
        else:
            break
    docs = docs[::-1]
    if "" in docs:
        docs = docs[: docs.index("")]
    if not docs:
        m = re.search(r";\s*//\s*(.*)$", lines[at])
        if m:
            docs = [m.group(1)]
    return docs


def scalar_items():
    """[(item, value, cyrius name, doc lines)] of every scalar const of the spec's library code; the coverage of all
    const / static items is proved here (each is a row or an EXCUSED entry)."""
    out, seen = [], 0
    for mod in rs.modules():
        src = rs.module_src(mod)
        items = rs.scan_items(mod, src)
        env = rs.module_env(items)
        for it in items:
            seen += 1
            if it["path"] in EXCUSED:
                continue
            out.append((it, rs.scalar_value(it, env), cyr_name(it), doc_of(mod, it)))
    if seen != len(out) + len(EXCUSED):
        raise SystemExit("gen: constants coverage does not add up")
    names = [n for _, _, n, _ in out]
    if len(set(names)) != len(names):
        raise SystemExit("gen: two constants map to one Cyrius name")
    return out


def cyr_value(v):
    return rs.positional_literal(v) if isinstance(v, float) else str(v)


def constants_data():
    """src/constants.cyr: every scalar const, public and private, as a Cyrius const (D4 names; D1 values)."""
    out = ["# mastishk — constants", "#",
           "# GENERATED by scripts/oracle/gen.py from mastishk 1.3.0's source (rust-old/, read as text). Do not edit.",
           f"# Regenerate: {REGENERATE}", "#",
           "# Every scalar const of the spec's library code, under D1 (ADR 005): an f32 const is the nearest f64 of its",
           "# decimal text, and a const expression is evaluated in binary64. Each f64 is the shortest decimal that",
           "# round-trips, written positionally (Cyrius has no exponent literals). tests/golden/constants.tsv pins every",
           "# bit, and tests/parity_const.cyr replays it.", "#",
           "# Names (D4): MSK_<MODULE>_[<SCOPE>_]<NAME> for a public const, _MSK_… for a private one; the scope is the fn",
           "# or impl the Rust item sits in. A tuple const is one const per element, suffixed _0, _1. Each comment is the",
           "# first paragraph of the Rust doc comment (or its trailing comment).", ""]
    for it, v, name, doc in scalar_items():
        out += [f"# {d}" if d else "#" for d in doc]
        out.append(f"# Rust: mastishk::{it['path']} ({'pub ' if it['pub'] else ''}{it['ty']})")
        if isinstance(v, tuple):
            for k, x in enumerate(v):
                out.append(f"const {name}_{k} = {cyr_value(x)};")
        else:
            out.append(f"const {name} = {cyr_value(v)};")
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def parity_const():
    """tests/parity_const.cyr: the `const` rows' dispatcher, one comparison per constant (the harness includes it)."""
    out = ["# parity_const.cyr — the `const` rows of tests/golden/constants.tsv, answered from src/constants.cyr.", "#",
           "# GENERATED by scripts/oracle/gen.py. Do not edit. Regenerate: " + REGENERATE, "",
           "# 1 when the row named a constant and its outputs were filled, -1 for an unusable row, 0 for an unknown name.",
           "fn _par_const(): i64 {",
           "    if (_par_in_n != 1 || load64(_par_in_k) != 115) { return 0 - 1; }",
           "    var np = load64(_par_in_v);",
           "    var nl = load64(_par_in_l);"]
    for it, v, name, _ in scalar_items():
        p = it["path"]
        if isinstance(v, tuple):
            out.append(f'    if (_par_eq(np, nl, "{p}") == 1) {{')
            for k in range(len(v)):
                out.append(f"        var c{k}: f64 = {name}_{k};")
                out.append(f"        _par_got_f(c{k});")
            out.append("        return 1;")
            out.append("    }")
        elif isinstance(v, float):
            out.append(f'    if (_par_cf(np, nl, "{p}", {name}) == 1) {{ return 1; }}')
        else:
            out.append(f'    if (_par_ci(np, nl, "{p}", {name}) == 1) {{ return 1; }}')
    out += ["    return 0;", "}"]
    lines = []
    for line in out:
        if len(line) > 120:
            # rasayan's wrap: break after the Rust path, the constant on a continuation line.
            head, _, tail = line.partition('", ')
            line = f'{head}",\n        {tail}'
            if any(len(x) > 120 for x in line.split("\n")):
                raise SystemExit(f"gen: parity_const.cyr line over 120 columns: {line}")
        lines.append(line)
    return "\n".join(lines) + "\n"


def math_rows():
    """Each std method mastishk's library calls (port plan §8.1), in the port's binary64 (D1), over special values,
    mastishk's ranges and seeded draws. Classes: A for the exact ones, B for one rounding of + − × ÷, C for the
    correctly rounded transcendentals."""
    m = g.Module("math")
    rng = Rng(0x6D617374)  # "mast"

    # abs, neg, is_finite, is_nan: every special value.
    for x in SPECIALS:
        m.row("f64::abs", "A", [f(x)], [f(abs(x) if x == x else from_bits(bits(x) & 0x7FFFFFFFFFFFFFFF))])
    for x in SPECIALS:
        m.row("f64::neg", "A", [f(x)], [f(from_bits(bits(x) ^ 0x8000000000000000))], "Rust's -x: the sign bit flips")
    for x in SPECIALS:
        m.row("f64::is_finite", "A", [f(x)], [g.b(math.isfinite(x))])
        m.row("f64::is_nan", "A", [f(x)], [g.b(x != x)])

    # min / max: every ordered pair of specials, then the library's operands (levels in [0, 1], rates, floors).
    for a in SPECIALS:
        for b in SPECIALS:
            m.row("f64::min", "A", [f(a), f(b)], [f(rmin(a, b))])
            m.row("f64::max", "A", [f(a), f(b)], [f(rmax(a, b))])
    for _ in range(300):
        a, b = rng.uniform(-0.5, 1.5), rng.uniform(-0.5, 1.5)
        m.row("f64::min", "A", [f(a), f(b)], [f(rmin(a, b))])
        m.row("f64::max", "A", [f(a), f(b)], [f(rmax(a, b))])

    # clamp: the library's bounds are literals with lo <= hi ([0, 1] at most sites, a few wider), so no row reaches
    # Rust's panic for lo > hi or a NaN bound.
    bounds = [(0.0, 1.0), (-1.0, 1.0), (0.0, 2.0), (0.0, 0.0), (-0.0, 1.0), (0.05, 0.95), (1.0, 1209600.0)]
    for lo, hi in bounds:
        for x in SPECIALS + [lo, hi, next_down(lo), next_up(lo), next_down(hi), next_up(hi)]:
            m.row("f64::clamp", "A", [f(x), f(lo), f(hi)], [f(rclamp(x, lo, hi))])
    for _ in range(300):
        x = rng.uniform(-1.0, 2.0)
        m.row("f64::clamp", "A", [f(x), f(0.0), f(1.0)], [f(rclamp(x, 0.0, 1.0))])

    # ceil, then `as u64`: brain's sub-step count `((dt / max_step).ceil() as u64).clamp(1, MAX_SUBSTEPS)` and
    # Izhikevich's `(dt_ms / MAX_STEP_MS) as u64`. Integers, ±1 ulp, halves, the cap, and the saturation ends.
    ints = [0.0, 1.0, 2.0, 3.0, 7.0, 600.0, 1200.0, 1209599.0, 1209600.0, 1209601.0, 2.0 ** 52, 2.0 ** 53]
    xs = list(SPECIALS)
    for k in ints:
        xs += [k, next_up(k), next_down(k), k + 0.5, -k, next_down(-k)]
    for x in xs:
        m.row("f64::ceil", "A", [f(x)], [f(rceil(x))])
    for x in xs + [TWO63, next_down(TWO63), TWO64, next_down(TWO64), 1e30]:
        u = as_u64(x)
        if u > I64_MAX:
            # ADR 002 row 15: the port's i64 cannot hold u64 values at or past 2^63; the helper saturates at
            # i64::MAX. Both call sites are unaffected (brain clamps to MAX_SUBSTEPS; Izhikevich's loop count is
            # unbounded either way).
            m.row("f64::as_u64", "A", [f(x)], [i(I64_MAX)], f"Rust {u}; ADR 002 row 15: saturates at i64::MAX")
        else:
            m.row("f64::as_u64", "A", [f(x)], [i(u)])
    for _ in range(200):
        dt, h = rng.log_uniform(-3, 6), rng.log_uniform(-1, 3)
        q = dt / h
        m.row("f64::ceil", "A", [f(q)], [f(rceil(q))])
        m.row("f64::as_u64", "A", [f(rceil(q))], [i(as_u64(rceil(q)))])

    # powi(2): rustc expands it to one multiply (melatonin's L², the dopamine inverted-U's (level − 0.5)²).
    for x in SPECIALS + [0.1, 1e154, 1.4e154, 1e-162, 100.0]:
        m.row("f64::powi", "B", [f(x), i(2)], [f(x * x)])
    for _ in range(200):
        x = rng.uniform(-1.0, 1.0) if rng.unit() < 0.5 else rng.log_uniform(-2, 5)
        m.row("f64::powi", "B", [f(x), i(2)], [f(x * x)])

    # rem_euclid(24): wrap_24's fallback. Exact fmod, then one rounding in the add (B).
    ys = list(SPECIALS)
    for k in (1, 2, 3, 100, 10 ** 6, 2 ** 40, 2 ** 52):
        for base in (24.0 * k, -24.0 * k):
            ys += [base, next_up(base), next_down(base)]
    for x in ys + [23.999999999999996, -1e-300, -SUB, 1e300, -1e300]:
        m.row("f64::rem_euclid", "B", [f(x), f(24.0)], [f(rem_euclid(x, 24.0))])
    for _ in range(300):
        x = rng.uniform(-200.0, 200.0) if rng.unit() < 0.5 else (1.0 if rng.unit() < 0.5 else -1.0) * rng.log_uniform(-3, 12)
        m.row("f64::rem_euclid", "B", [f(x), f(24.0)], [f(rem_euclid(x, 24.0))])

    # exp (C): every exact integrator's exp(−dt/τ) (dt from 0.5 ms to 600 s and τ from 1 ms to 30 days), Bateman's
    # exp(−k t), the waveforms; the subnormal and overflow ends.
    for x in SPECIALS + [-745.1332191019411, -745.2, 709.78, 709.8, -1e-17, -6.43e-9, -4.82e-8, -1e-300, 1e-300]:
        m.row("f64::exp", "C", [f(x)], [f(mpfr_ref.exp(x))])
    for _ in range(800):
        x = -rng.log_uniform(-12, 3) if rng.unit() < 0.85 else rng.uniform(-5.0, 5.0)
        m.row("f64::exp", "C", [f(x)], [f(mpfr_ref.exp(x))])

    # ln (C): the absorption Newton solve's seed and iterate (ln r, r > 1; ln(2/x)) and time_to_reach's ratio.
    for x in SPECIALS + [next_up(1.0), next_down(1.0), 2.0, 10.0, 1e-308, 1e308]:
        m.row("f64::ln", "C", [f(x)], [f(mpfr_ref.log(x))])
    for _ in range(500):
        x = rng.log_uniform(-12, 8)
        m.row("f64::ln", "C", [f(x)], [f(mpfr_ref.log(x))])

    # cos (C): smooth_ramp's cos(x·π), x in [0, 1]; and a wider band.
    for x in SPECIALS + [math.pi, math.pi / 2, math.pi / 4, 3.0, 1e6, 1e22]:
        m.row("f64::cos", "C", [f(x)], [f(mpfr_ref.cos(x))])
    for _ in range(400):
        x = rng.unit() * math.pi if rng.unit() < 0.8 else rng.uniform(-20.0, 20.0)
        m.row("f64::cos", "C", [f(x)], [f(mpfr_ref.cos(x))])

    # powf (C): the Hill equation's (ec50 / c)^n, ratio in (0, 1e6], n in [0.5, 4]; with C99's specials.
    pairs = [(a, b) for a in SPECIALS[:8] + [INF, NAN, 3.0] for b in (0.0, -0.0, 0.5, 1.0, 1.5, 2.0, 4.0, INF, NAN)]
    for a, b in pairs:
        m.row("f64::powf", "C", [f(a), f(b)], [f(mpfr_ref.pow(a, b))])
    for _ in range(800):
        a, b = rng.log_uniform(-6, 6), rng.uniform(0.5, 4.0)
        m.row("f64::powf", "C", [f(a), f(b)], [f(mpfr_ref.pow(a, b))])
    return m


def error_variants():
    """[(variant, message)] of `MastishkError`, in declaration order, the message being the `#[error("…")]` format up
    to its first payload (`negative time delta` of `negative time delta: {0}`), read from the spec's text."""
    src = rs.module_src("error")
    body = rs.block(src, r"pub enum MastishkError \{")
    out = []
    for m in re.finditer(r'#\[error\("([^"]*)"\)\]\s*(\w+)', body):
        fmt, name = m.group(1), m.group(2)
        out.append((name, fmt.split(": {")[0]))
    if [n for n, _ in out] != ["LevelOutOfRange", "InvalidCircuit", "InvalidSleepTransition", "NegativeTimeDelta",
                               "InvalidDrugParameter", "NonFiniteTimeDelta"]:
        raise SystemExit(f"gen: MastishkError's variants changed: {out}")
    return out


def display_variant(variant):
    """A function of the variant's named fields, in declaration order, giving thiserror's Display text: its
    `#[error("…")]` format with `{field}` as Display writes it (a String as itself, an f32 as `{}` writes it: D1, the
    f64's text) and `{field:?}` as Debug writes a String (rs.debug_str). Read from the spec's text; any other format
    spec fails loudly."""
    src = rs.module_src("error")
    body = rs.block(src, r"pub enum MastishkError \{")
    m = re.search(r'#\[error\("([^"]*)"\)\]\s*' + variant + r"\s*\{([^}]*)\}", body)
    if m is None:
        raise SystemExit(f"gen: MastishkError::{variant} is no struct variant with an #[error] format")
    fmt, fields = m.group(1), re.findall(r"(\w+)\s*:", m.group(2))

    def render(*args):
        env = dict(zip(fields, args))

        def sub(pm):
            key, spec = pm.group(1), pm.group(2)
            v = env[key]
            if spec == ":?":
                return rs.debug_str(v)
            if spec:
                raise SystemExit(f"gen: {variant}'s format has {{{key}{spec}}}, which display_variant does not model")
            return v if isinstance(v, str) else rs.display_f64(v)

        return re.sub(r"\{(\w+)(:[^}]*)?\}", sub, fmt)

    return render


def error_rows():
    """error.rs (M1 part 1): `validate_dt` (D1: on the f64 dt), each variant's message from its `#[error]` text, and
    the Display text of the payloads the library builds: an f64 for the two time-delta variants, a text for
    InvalidCircuit (and InvalidDrugParameter's same shape). Class A."""
    m = g.Module("error")
    rng = Rng(0x65727230)  # "err0"
    xs = list(SPECIALS) + [0.016, 1.0 / 60.0, 600.0, 1209600.0, 3.4028234663852886e38, -0.016, -1e-300, -SUB]
    xs += [rng.uniform(-1000.0, 1000.0) for _ in range(200)]
    for x in xs:
        if not math.isfinite(x):
            outs = [g.err("NonFiniteTimeDelta")]
        elif x < 0.0:
            outs = [g.err("NegativeTimeDelta")]
        else:
            outs = []
        m.row("error::validate_dt", "A", [f(x)], outs)
    variants = error_variants()
    for name, msg in variants:
        m.row("error::MastishkError::message", "A", [g.s(name)], [g.s(msg)])
    msgs = dict(variants)
    for name in ("NegativeTimeDelta", "NonFiniteTimeDelta"):
        for x in xs[:60]:
            m.row("error::MastishkError::display_f", "A", [g.s(name), f(x)],
                  [g.s(f"{msgs[name]}: {rs.display_f64(x)}")])
    texts = ["synapse 7 references population 9, but the circuit has 4", "neuron index 100 out of range (n = 100)",
             "", "a, b: \"quoted\" \u00e9"]
    for name in ("InvalidCircuit", "InvalidDrugParameter"):
        for t in texts:
            m.row("error::MastishkError::display_text", "A", [g.s(name), g.s(t)], [g.s(f"{msgs[name]}: {t}")])
        # A text that is not UTF-8 is read as Rust's String::from_utf8_lossy reads bytes (ADR 002 row 16).
        for raw in LOSSY:
            m.row("error::MastishkError::display_text", "A", [g.s(name), g.sb(raw)],
                  [g.s(f"{msgs[name]}: {rs.from_utf8_lossy(raw)}")])

    # LevelOutOfRange (declared only in 1.3.0; tests/integration.rs builds one): `{name} = {value} (expected
    # {min}..={max})`, the name as Display writes a String and each f32 as `{}` writes it (D1: the f64's text).
    level = display_variant("LevelOutOfRange")
    names = ["serotonin", "dopamine", "", "gaba \"a\"\n", "acetylcholine \u00e9"]
    triples = [(1.5, 0.0, 1.0), (-0.25, 0.0, 1.0), (NAN, 0.0, 1.0), (INF, -1.0, 1.0), (-0.0, 0.0, 1.0),
               (1e-7, 0.1, 0.9), (1e21, -MAX, MAX), (0.1 + 0.2, 0.0, 0.5), (-SUB, TINY, 1.0 / 3.0)]
    for k, name in enumerate(names):
        for v, lo, hi in triples:
            m.row("error::MastishkError::display_level", "A", [g.s(name), f(v), f(lo), f(hi)],
                  [g.s(level(name, v, lo, hi))])
        for _ in range(8):
            v, lo, hi = rng.uniform(-2.0, 2.0), rng.uniform(-1.0, 0.0), rng.uniform(0.0, 1.0)
            m.row("error::MastishkError::display_level", "A", [g.s(name), f(v), f(lo), f(hi)],
                  [g.s(level(name, v, lo, hi))])

    # InvalidSleepTransition (declared only): `{from:?} -> {to:?}`, each a String's Debug text.
    trans = display_variant("InvalidSleepTransition")
    stages = ["Wake", "NREM1", "NREM2", "NREM3", "REM"]
    for a in stages:
        for b in stages:
            m.row("error::MastishkError::display_transition", "A", [g.s(a), g.s(b)], [g.s(trans(a, b))])
    for a, b in [("", "REM"), ("Wake\n", "\"N3\""), ("back\\slash", "tab\there"), ("\u00e9", "\u0301x")]:
        m.row("error::MastishkError::display_transition", "A", [g.s(a), g.s(b)], [g.s(trans(a, b))])

    # A str's Debug text, which the transition's Display writes (and Population's and DrugProfile's Debug will, at
    # M4 and M2b): every branch of `impl Debug for str`, over bytes read as from_utf8_lossy reads them.
    for raw in DEBUG_STR:
        m.row("error::str::debug", "A", [g.sb(raw)], [g.s(rs.debug_str(rs.from_utf8_lossy(raw)))])
    pool = [bytes([c]) for c in range(0x20, 0x7F)] + [bytes([c]) for c in range(0x00, 0x20)] + [b"\x7f"]
    pool += [ch.encode() for ch in TEXT_CHARS] + [b"\x80", b"\xc0", b"\xe2\x82", b"\xed\xa0", b"\xf4\x90", b"\xff"]
    for _ in range(120):
        raw = b"".join(pool[int(rng.unit() * len(pool)) % len(pool)] for _ in range(1 + int(rng.unit() * 12)))
        m.row("error::str::debug", "A", [g.sb(raw)], [g.s(rs.debug_str(rs.from_utf8_lossy(raw)))])
    return m


# Code points the text rows use beyond ASCII, one per kind of char rustc's `<str as Debug>` treats its own way (the
# escape set is rustc's, src/str_debug_data.cyr; the comments give each one's general category and what rustc does).
# The Hangul fillers and the halfwidth sound marks are the six code points where a rule rebuilt from the category and
# Grapheme_Extend differs from rustc (port-parity §4.4).
TEXT_CHARS = [
    "\u00e9",      # Ll, printable
    "\u00a0",      # Zs NO-BREAK SPACE: escaped
    "\u00ad",      # Cf SOFT HYPHEN: escaped
    "\u0085",      # Cc NEXT LINE: escaped
    "\u0301",      # Mn COMBINING ACUTE ACCENT: grapheme-extended, escaped
    "\u20dd",      # Me COMBINING ENCLOSING CIRCLE: grapheme-extended, escaped
    "\u0bbe",      # Mc TAMIL VOWEL SIGN AA: Other_Grapheme_Extend, escaped
    "\u0903",      # Mc DEVANAGARI SIGN VISARGA: printable, not grapheme-extended
    "\uff9e",      # Lm HALFWIDTH KATAKANA VOICED SOUND MARK: Grapheme_Extend in Unicode 17, yet rustc writes it
    "\uff9f",      # Lm HALFWIDTH KATAKANA SEMI-VOICED SOUND MARK: the same
    "\u3164",      # Lo HANGUL FILLER: printable by category, yet rustc escapes it
    "\u115f",      # Lo HANGUL CHOSEONG FILLER: the same
    "\uffa0",      # Lo HALFWIDTH HANGUL FILLER: the same
    "\u200c",      # Cf ZERO WIDTH NON-JOINER: grapheme-extended, escaped
    "\u200d",      # Cf ZERO WIDTH JOINER: escaped
    "\u2028",      # Zl LINE SEPARATOR: escaped
    "\u2029",      # Zp PARAGRAPH SEPARATOR: escaped
    "\u0378",      # Cn (unassigned): escaped
    "\ufeff",      # Cf BYTE ORDER MARK: escaped
    "\uffff",      # Cn (noncharacter): escaped
    "\ufffd",      # So REPLACEMENT CHARACTER: printable
    "\ue000",      # Co private use: escaped
    "\u4e2d",      # Lo CJK: printable
    "\U0001f600",  # So emoji: printable
    "\U0001d165",  # Mc MUSICAL SYMBOL COMBINING STEM: Other_Grapheme_Extend, escaped
    "\U000e0041",  # Cf TAG LATIN CAPITAL LETTER A: escaped
    "\U000e0100",  # Mn VARIATION SELECTOR-17: escaped
    "\U0010fffd",  # Co plane-16 private use: escaped
    "\u02ff",      # Sk, the last code point below the Grapheme_Extend fast path: printable
    "\u0300",      # Mn, the first Grapheme_Extend code point: escaped
]

LOSSY = [b"a\x80b", b"\xc0\xaf", b"\xe2\x82", b"\xed\xa0\x80", b"\xf4\x90\x80\x80", b"\xf0\x9f\x98", b"ok\xff"]

DEBUG_STR = [
    b"", b"Wake", b"NREM3", b"it's", b'say "hi"', b"back\\slash", b"\x00\t\r\n", b"\x01\x1b\x1f\x7f", b" ~",
    "caf\u00e9".encode(), "e\u0301".encode(), "\u0301start".encode(), "\U0001f600 \u4e2d".encode(),
] + [ch.encode() for ch in TEXT_CHARS] + LOSSY


# ── logging (M1 part 2): the level MASTISHK_LOG gives mastishk's events ──
#
# logging.rs builds `EnvFilter::try_from_env("MASTISHK_LOG").unwrap_or_else(|_| EnvFilter::new(default))`
# (tracing-subscriber 0.3.23). The port reads the directives whose effect is one level for every mastishk target, and
# refuses the rest (ADR 002 row 8). This is that grammar, from rasayan 2.0.1's scripts/oracle/validate.py, whose rows
# came from Rust's own filter (same statement, same tracing-subscriber): a comma-separated list of level words (a name
# in any ASCII case, or a decimal 0-5; after `mastishk=` an optional `+`) and `mastishk`, `mastishk=`,
# `mastishk=<word>` items, the last mastishk item winning over the last word; no item at all gives OFF (ERROR for the
# default). A value outside the grammar is refused and the default applies (a refused default is ERROR); so does a
# variable that is not UTF-8, which Rust's `env::var` refuses. Each row's output is the level the port applies; the
# refused rows are noted, and port-parity §4.2 compares every form with what Rust's filter gave it for rasayan.

LOG_NAMES = {b"trace": "TRACE", b"debug": "DEBUG", b"info": "INFO", b"warn": "WARN", b"error": "ERROR", b"off": "OFF"}
LOG_DIGITS = {0: "OFF", 1: "ERROR", 2: "WARN", 3: "INFO", 4: "DEBUG", 5: "TRACE"}
CRATE = b"mastishk"


def event_targets():
    """`mastishk::<module>` for each module whose library code emits a tracing event, sorted."""
    out = []
    for path in sorted((ROOT / "rust-old/src").glob("*.rs")):
        lib = rs.library_part(path.read_text())  # up to the top-level #[cfg(test)]: pharmacology has an inner one
        if re.search(r"tracing::(trace|debug|info|warn|error)!", lib):
            out.append(f"mastishk::{path.stem}")
    return out


def log_word(w, plus):
    if plus and w.startswith(b"+"):
        w = w[1:]
    if re.fullmatch(rb"[0-9]+", w):
        return LOG_DIGITS.get(int(w))
    return LOG_NAMES.get(w.lower()) if w.isascii() else None


def log_list(text, empty):
    """The level of a list in the grammar, or None outside it."""
    target = word = None
    for item in text.split(b","):
        if not item:
            continue
        if item.startswith(CRATE):
            rest = item[len(CRATE):]
            if rest in (b"", b"="):
                target = "TRACE"
            elif rest.startswith(b"="):
                target = log_word(rest[1:], True)
                if target is None:
                    return None
            else:
                return None
        else:
            word = log_word(item, False)
            if word is None:
                return None
    return target or word or empty


def log_level_of(env, default):
    """(level, refused): the level logging applies for MASTISHK_LOG `env` (None: unset) and `default`, and whether the
    port refused the variable or (where it was used) the default."""
    if env is not None:
        try:
            env.decode("utf-8")
            lv = log_list(env, "OFF")
        except UnicodeDecodeError:
            lv = None
        if lv is not None:
            return lv, False
    dl = log_list(default, "ERROR")
    return (dl, env is not None) if dl is not None else ("ERROR", True)


# MASTISHK_LOG forms: rasayan 2.0.1's 196 rows' forms (tests/golden/logging.tsv there), the crate's name and its
# prefixes (`rasaya`, `ras`, `r`) carried over to mastishk's, and its modules to mastishk's (`hpa` has events,
# `receptor` none, `gut` is a prefix of `gut_brain`).
def _c(s):
    return s.replace(b"{c}", CRATE).replace(b"{p}", CRATE[:-1])


LOG_ENV_FORMS = [_c(s) for s in [
    b"trace", b"TRACE", b"Trace", b"debug", b"DEBUG", b"Debug", b"info", b"INFO", b"Info", b"warn", b"WARN", b"Warn",
    b"error", b"ERROR", b"Error", b"off", b"OFF", b"Off", b"", b" ", b"\t", b",", b",,",
    b"0", b"1", b"2", b"3", b"4", b"5", b"6", b"-1", b"deb", b"inf", b"err", b"warning", b"verbose", b"all", b"none",
    b"infoo", b"debug!", b"tracee", b"05", b"003", b"0000000000000000000005", b"99999999999999999999999", b"+3", b"+",
    b"-0", b"1.0", b" debug", b"debug ", b"\tdebug", b"debug\t", b"debug\n", b" debug ", b"de bug",
    b"{c}=trace", b"{c}=debug", b"{c}=info", b"{c}=warn", b"{c}=error", b"{c}=off", b"{c}=DEBUG", b"{c}=Warn",
    b"{c}=3", b"{c}", b"{c}=", b"=debug", b"{c}==debug", b"{c}=debug=info", b"Mastishk=debug", b"MASTISHK=debug",
    b"{c} =debug", b"{c}= debug", b" {c}=debug", b"{c}=debug ", b"{c}=verbose", b"{c}:debug", b"{c}=+3", b"{c}=03",
    b"{c}=+", b"{c}=6", b"{c}=-1", b"{c}=0", b"{c}=OFF,debug", b"{c},warn", b"{c}=,info",
    b"other=debug", b"bhava=trace", b"{c}x=debug", b"{p}=debug", b"m=trace", b"mas=warn", b"::=debug",
    b"{c}::hpa=debug", b"{c}::receptor=trace", b"{c}::gut=trace", b"{c}::gut_brain=trace", b"{c}::hpa", b"{c}::=trace",
    b"{c}::coupling=warn,{c}=trace",
    b"debug,info", b"info,debug", b"warn,trace", b"info,{c}=debug", b"{c}=debug,warn", b"warn,{c}=trace",
    b"{c}=debug,{c}=warn", b"{c}=warn,{c}=debug", b"debug,", b",debug", b"debug,,info", b"other=trace,{c}=error",
    b"{c}=trace,other=off", b"{c}::sleep=trace,{c}=warn", b"debug,{c}=off", b"off,{c}::hpa=trace",
    b"[span]=debug", b"{c}[span]=debug", b"{c}[{x}]=debug", b"[{x=1}]=trace", b"{c}[]=debug", b"[", b"{c}[",
    b"{c}[span", b"]=debug", b"{c}[{x=]=debug", b"{c}=debug;info", b"debug info", b"=", b"==", b"{c}==", b"info=",
    b"/debug", "débug".encode(), "{c}=débug".encode(), "マスティシュク=debug".encode(),
    b"debug\xff", b"\xfe",
]]
LOG_DEFAULTS = [_c(s) for s in [b"trace", b"debug", b"info", b"warn", b"error", b"off", b"DEBUG", b"", b" debug",
                                 b"{c}=debug", b"other=debug", b"debug,info", b"{c}::hpa=debug", b"nonsense"]]


def logging_rows():
    """logging.rs (M1 part 2): `init` over every MASTISHK_LOG form (and the variable unset), `init_with_level` over
    every default with the variable unset, read, refused and empty. Class A; one LevelFilter per row, the level every
    one of mastishk's event targets gets."""
    targets = event_targets()
    if len(targets) != 16:
        raise SystemExit(f"gen: {len(targets)} modules of rust-old/src emit tracing events; logging expects 16")
    m = g.Module("logging")

    def row(fn, ins, env, default):
        lv, refused = log_level_of(env, default)
        m.row(fn, "A", ins, [g.e("LevelFilter", lv)], "refused by the port (ADR 002 row 8)" if refused else None)

    row("logging::init", [g.NONE], None, b"info")
    for env in LOG_ENV_FORMS:
        row("logging::init", [g.sb(env)], env, b"info")
    for env in (None, b"debug", _c(b"{c}=verbose"), b""):
        for d in LOG_DEFAULTS:
            row("logging::init_with_level", [g.NONE if env is None else g.sb(env), g.sb(d)], env, d)
    return m


# ── json (M1 part 3a): serde_json 1.0.154's text and decisions, and Rust's Display of an f64 ──
#
# Writers: an f64 is rustsrc.json_f64 (the shortest round-trip digits, ties to even, positional while the decimal
# exponent is in −5..=15, `null` for NaN and ±inf) and Display rustsrc.display_f64 (an exact tie rounds up); a String
# is Python's json.dumps with ensure_ascii off, which escapes exactly what serde_json escapes, with lowercase hex.
#
# Readers: rasayan 2.0.1's model of serde's derive rules on serde_json (its scripts/oracle/validate.py, written against
# serde_json's own decisions on 1,265 documents; json_xcheck.py re-runs it on them). Python's json module parses
# strictly (no NaN / Infinity, no raw control character in a string, duplicates kept through object_pairs_hook); the
# bytes are decoded with surrogateescape, so an invalid UTF-8 byte inside a string survives as a lone surrogate and
# refuses only where a string is read or is a key, as serde_json decodes only those. Then by type: an f64 takes a
# finite number (a JSON integer converts correctly rounded); `-0` is −0.0 for an f64 and a float to an integer reader,
# so refused; an integer reader takes JSON integers in range only; a bool takes `true` / `false`; a String must encode
# to UTF-8; a struct reads by name (unknown fields ignored, a repeated known field refused) or as a sequence of exactly
# its field count. The value is the correctly rounded one (ADR 002 row 11), which Python's float() gives.

class NegZero(int):
    """The integer token `-0`: serde_json reads it as the float −0.0."""


def py_json(b):
    """The parsed document, or raises ValueError."""
    def bad_constant(name):
        raise ValueError(f"{name} is no JSON number")
    text = b.decode("utf-8", "surrogateescape")
    return json.loads(text, parse_constant=bad_constant, parse_int=lambda s: NegZero(0) if s == "-0" else int(s),
                      object_pairs_hook=lambda pairs: ("OBJ", pairs))


def utf8_ok(s):
    try:
        s.encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


def serde_f64(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError("not a number")
    if isinstance(v, NegZero):
        return -0.0
    x = float(v)
    if math.isinf(x):
        raise ValueError("number out of range")
    return x


def serde_int(v, lo, hi):
    if isinstance(v, bool) or not isinstance(v, int) or isinstance(v, NegZero):
        raise ValueError("not an integer")
    if not lo <= v <= hi:
        raise ValueError("out of range")
    return v


def serde_str(v):
    if not isinstance(v, str) or not utf8_ok(v):
        raise ValueError("not a valid string")
    return v


def serde_struct(v, names):
    if isinstance(v, tuple) and v[0] == "OBJ":
        got = {}
        for k, val in v[1]:
            if not utf8_ok(k):
                raise ValueError("key not UTF-8")
            if k in names:
                if k in got:
                    raise ValueError(f"duplicate field {k}")
                got[k] = val
        return [serde_f64(got[n]) if n in got else serde_f64(None) for n in names]
    if isinstance(v, list) and len(v) == len(names):
        return [serde_f64(x) for x in v]
    raise ValueError("not a struct")


TRANSMITTER_STATE = ["level", "baseline", "synthesis_rate", "clearance_rate"]


def json_read(fn, doc):
    """The output tokens serde's rules give for document bytes `doc` (E:Deserialize for a refusal)."""
    try:
        v = py_json(doc)
        if fn == "serde_json::from_slice<f64>":
            return [f(serde_f64(v))]
        if fn == "serde_json::from_slice<Option<f64>>":
            return [g.NONE] if v is None else [f(serde_f64(v))]
        if fn == "serde_json::from_slice<String>":
            return [g.s(serde_str(v))]
        if fn == "serde_json::from_slice<u32>":
            return [i(serde_int(v, 0, 2**32 - 1))]
        if fn == "serde_json::from_slice<usize>":
            n = serde_int(v, 0, 2**64 - 1)
            return [i(n - 2**64 if n >= 2**63 else n)]
        if fn == "serde_json::from_slice<bool>":
            if not isinstance(v, bool):
                raise ValueError("not a bool")
            return [g.b(v)]
        if fn == "serde_json::from_slice<Vec<f64>>":
            if not isinstance(v, list):
                raise ValueError("not a sequence")
            return [f(serde_f64(x)) for x in v]
        if fn == "serde_json::from_slice<[f64; 12]>":
            if not isinstance(v, list) or len(v) != 12:
                raise ValueError("not twelve")
            return [f(serde_f64(x)) for x in v]
        if fn == "serde_json::from_slice<TransmitterState>":
            return [f(x) for x in serde_struct(v, TRANSMITTER_STATE)]
    except (ValueError, RecursionError, KeyError):
        return [g.err("Deserialize")]
    raise SystemExit(f"gen: no reader model for {fn}")


def f32_of(x):
    """x rounded to binary32 (±inf past its range)."""
    try:
        return struct.unpack("<f", struct.pack("<f", x))[0]
    except OverflowError:
        return math.copysign(math.inf, x)


def f32_texts(v):
    """serde_json's positional and exponent texts of the f32 v's shortest digits (a 1.x document's numbers)."""
    sign = "-" if v < 0 else ""
    if v == 0:
        return [sign + "0.0"]
    for p in range(1, 10):
        s = f"{abs(v):.{p - 1}e}"
        if f32_of(float(s)) == abs(v):
            m, e = s.split("e")
            d, k = m.replace(".", "").rstrip("0") or "0", int(e)
            break
    pos = sign + rs.positional(d, k, True)
    mant = d[0] + ("." + d[1:] if len(d) > 1 else "")
    exp = f"{sign}{mant}e{'+' if k > 0 else '-'}{abs(k)}"
    return [pos, exp] if pos != exp else [pos]


def json_doubles(rng):
    """The doubles of the f64 text rows: specials, powers of ten and the forms' edges, 1.x's f32 values, random bit
    patterns and unit draws, and exact ties (a double halfway between two shortest decimals, where serde_json's
    ties-to-even and Display's round-up differ), found by the exact test in rustsrc.display_digits."""
    xs = [0.0, -0.0, 1.0, -1.0, 0.1, 0.5, 100.0, 1e15, 1e16, 1e-5, 1e-6, 123456789012345.6, SUB, -SUB, TINY, MAX, -MAX,
          NAN, INF, -INF, 0.30000000000000004, 9007199254740993.0, 2.0 ** 53, 2.0 ** 63, 2.0 ** 64, 1e21, 1e22, 1e23]
    for e in range(-30, 31):
        xs += [10.0 ** e, -(10.0 ** e), 1.5 * 10.0 ** e]
    xs += [9.999999999999999e15, 1.0000000000000002e16, 9.99999e-6, 1.00001e-5, 999999999999999.9]
    f32s = [0.05, 0.3, 0.5, 0.2, 0.1, 0.7, 0.9, 1.0 / 60.0, 0.016, 86400.0, 1209600.0, 3960.0, 866.0, 2.5, 0.4, 8.0,
            1e-6, 2.3e-6, 6.43e-9, 3.4028234663852886e38, 1.1754943508222875e-38, 1.401298464324817e-45]
    f32s += [rng.unit() for _ in range(1500)]
    f32s += [struct.unpack("<f", struct.pack("<I", int(rng.unit() * 0x7F800000)))[0] for _ in range(1500)]
    xs += [f32_of(v) for v in f32s]
    xs += [-f32_of(v) for v in f32s[:200]]
    for _ in range(4500):
        b = int(rng.unit() * 0x7FF0000000000000)
        x = struct.unpack("<d", struct.pack("<Q", b))[0]
        xs.append(x if rng.unit() < 0.5 else -x)
    xs += [rng.unit() for _ in range(1500)]
    ties = []
    while len(ties) < 60:
        m = int(rng.unit() * 2 ** 52) + 2 ** 52 | 1
        x = m / 2.0 ** (2 + int(rng.unit() * 7))
        if rs.display_digits(x) != rs.shortest(x):
            ties.append(x if len(ties) % 2 == 0 else -x)
    return xs + ties, ties


JSON_TEXTS = ["", "a", "abc", "Wake", "NREM3", "serotonin", "fluoxetine (SSRI)", "\"", "\\", "/", "\b", "\f", "\n",
              "\r", "\t", "\x00", "\x01", "\x1f", "\x7f", " ", "'", "a\"b\\c\nd", "é", " ", " ", " ",
              "﻿", "�", "中文", "\U0001f600", "é", "\U0010ffff", "line1\nline2\ttab"]


def json_rows():
    """json.rs (M1 part 3a): the shared writers and readers of src/json.cyr, one function per scalar kind mastishk's
    serde types hold, class A. Writers: serde_json's text of an f64 (and Rust's Display of it), a String, u32, usize,
    bool, Option<f64>, Vec<f64> / [f64; 12] and an all-f64 struct (TransmitterState). Readers: serde's decision on
    each document for the same kinds, the value correctly rounded."""
    m = g.Module("json")
    rng = Rng(0x6A736F6E)  # "json"
    xs, ties = json_doubles(rng)
    for x in xs:
        m.row("serde_json::to_string<f64>", "A", [f(x)], [g.s(rs.json_f64(x))])
    for x in xs:
        m.row("f64::fmt", "A", [f(x)], [g.s(rs.display_f64(x))])
    texts = list(JSON_TEXTS) + ["".join(chr(c) for c in range(k, k + 8)) for k in range(0, 128, 8)]
    for _ in range(100):
        texts.append("".join(rng_choice(rng, JSON_TEXTS[:30] + ["x", "y", "0"]) for _ in range(1 + int(rng.unit() * 6))))
    for s in texts:
        m.row("serde_json::to_string<String>", "A", [g.s(s)], [g.s(json.dumps(s, ensure_ascii=False))])
    for n in (0, 1, 9, 10, 99, 4294967295, 12345, 7, 100000, 65536, 2 ** 31):
        m.row("serde_json::to_string<u32>", "A", [i(n)], [g.s(str(n))])
    for n in (0, 1, 10, 2 ** 63 - 1, 2 ** 63, 2 ** 64 - 1, 2 ** 63 + 9, 2 ** 64 - 10, 1209600, 18446744073709551606):
        m.row("serde_json::to_string<usize>", "A", [i(n - 2 ** 64 if n >= 2 ** 63 else n)], [g.s(str(n))])
    for b in (True, False):
        m.row("serde_json::to_string<bool>", "A", [g.b(b)], [g.s("true" if b else "false")])
    m.row("serde_json::to_string<Option<f64>>", "A", [g.NONE], [g.s("null")])
    for x in (0.0, -0.0, 1.5, NAN, INF, SUB, 1e16, 0.1, -2.5):
        m.row("serde_json::to_string<Option<f64>>", "A", [f(x)], [g.s(rs.json_f64(x))])
    for n in (0, 1, 2, 3, 5, 12):
        arr = [xs[int(rng.unit() * len(xs))] for _ in range(n)]
        m.row("serde_json::to_string<Vec<f64>>", "A", [f(x) for x in arr],
              [g.s("[" + ",".join(rs.json_f64(x) for x in arr) + "]")])
    for _ in range(4):
        arr = [xs[int(rng.unit() * len(xs))] for _ in range(12)]
        m.row("serde_json::to_string<[f64; 12]>", "A", [f(x) for x in arr],
              [g.s("[" + ",".join(rs.json_f64(x) for x in arr) + "]")])
    for vals in ([0.5, 0.5, 0.01, 0.1], [1.0, 0.0, -0.0, NAN], [SUB, MAX, 1e-7, 1e16]):
        text = "{" + ",".join(f'"{k}":{rs.json_f64(x)}' for k, x in zip(TRANSMITTER_STATE, vals)) + "}"
        m.row("serde_json::to_string<TransmitterState>", "A", [f(x) for x in vals], [g.s(text)])
    for fn, docs in json_docs(rng, xs):
        for d in docs:
            m.row(fn, "A", [g.sb(d)], json_read(fn, d))
    return m, len(ties)


def rng_choice(rng, seq):
    return seq[int(rng.unit() * len(seq)) % len(seq)]


def json_docs(rng, xs):
    """(reader, [document bytes]) for every reader: each kind's valid forms, the lexical edges of JSON, serde's
    refusals, bayan's filed gaps (ADR 004's mapped rows), 1.x's f32 texts and seeded documents."""
    nums = [b"0", b"-0", b"1", b"-1", b"123", b"1e2", b"1E2", b"1e+2", b"1e-2", b"0.1", b"-0.0", b"1.5e-7", b"0.0",
            b"1.7976931348623157e308", b"1.7976931348623158e308", b"1.7976931348623159e308", b"1.8e308", b"1e400",
            b"-1e400", b"4.9e-324", b"5e-324", b"2.4703282292062327e-324", b"2.4703282292062328e-324", b"1e-400",
            b"2.2250738585072011e-308", b"2.2250738585072012e-308", b"9007199254740993", b"9007199254740992.5",
            b"9223372036854775807", b"9223372036854775808", b"18446744073709551615", b"18446744073709551616",
            b"123456789012345678901234567890", b"0.30000000000000004", b"0.3000000000000000444089209850062616169452667236328125",
            b"1.00000000000000011102230246251565404236316680908203125", b"1.000000000000000111022302462515654042363166809082031251",
            b"01", b"+1", b".5", b"5.", b"1.e2", b"1e", b"-", b"--1", b"0x10", b"NaN", b"Infinity", b"-Infinity", b"nan",
            b"null", b"true", b"false", b'"1"', b"[1]", b"{}", b" 1 ", b"\t1\n", b"\r\n1", b"1 2", b"", b" ", b"1,",
            b"1.0", b"-1.0", b"1e0", b"0e0", b"0E-0", b"100e-2", b"1000000000000000000000.0", b"1\x00"]
    f32docs = []
    for v in [0.1, 0.2, 0.3, 1.0 / 60.0, 0.016, 2.5, 1e-6, 6.43e-9, 3.4028234663852886e38, 1.401298464324817e-45]:
        f32docs += [t.encode() for t in f32_texts(f32_of(v))]
    for _ in range(250):
        v = f32_of(rng.unit() * 10.0 ** int(rng.unit() * 12 - 6))
        f32docs += [t.encode() for t in f32_texts(v)]
    rt = [rs.json_f64(xs[int(rng.unit() * len(xs))]).encode() for _ in range(300)]
    longd = []
    for _ in range(200):
        digits = "".join(str(int(rng.unit() * 10)) for _ in range(17 + int(rng.unit() * 9)))
        longd.append(f"{digits[0]}.{digits[1:]}e{int(rng.unit() * 600) - 300}".encode())
    f64docs = nums + f32docs + [d for d in rt if d != b"null"] + longd
    opt = [b"null", b" null ", b"1.5", b"-0", b"-0.0", b'"x"', b"true", b"1e400", b"0", b"[null]", b"nul"]
    strs = [b'""', b'"abc"', b'"\\n\\t\\\\\\"\\/\\b\\f\\r"', b'"\\u00e9"', b'"\\u00E9"', b'"\\ud83d\\ude00"',
            b'"\\ud83d"', b'"\\ude00"', b'"\\ud83dx"', b'"\\u0000"', b'"a\\u0000b"', "\"é中\U0001f600\"".encode(),
            b'"\xff"', b'"\xc3"', b'"\xed\xa0\x80"', b'"a\x01b"', b'"tab\tin"', b'"\x7f"', b'"unterminated', b'"\\x"',
            b'"\\u12"', b'"\\uZZZZ"', b"abc", b"1", b"null", b'["a"]', b' "a" ', b'"a" "b"', b"'a'", b'"\\/"',
            b'"\xe2\x80\xa8"', b'"\xef\xbb\xbf"', b'"\xf4\x90\x80\x80"', b'"\xc0\xaf"', b'"\\uDBFF\\uDFFF"',
            b'"\\uDC00\\uD800"', b'"\\u0041\\u0301"', b'"' + b"x" * 300 + b'"']
    u32s = [b"0", b"4294967295", b"4294967296", b"-1", b"1.0", b"1e2", b"-0", b"null", b" 7 ", b"07", b'"7"',
            b"12345", b"1e0", b"0.0", b"99999999999999999999", b"2147483648", b"true", b"[1]", b"4294967295.0"]
    usizes = [b"0", b"9223372036854775807", b"9223372036854775808", b"18446744073709551615", b"18446744073709551616",
              b"-1", b"1.0", b"1e3", b"-0", b"null", b" 42 ", b"1209600", b"0.5", b"184467440737095516150"]
    bools = [b"true", b"false", b"1", b"0", b'"true"', b"null", b"True", b" true ", b"tru", b"truex", b"[true]",
             b"false ", b"\ttrue\n"]
    vecs = [b"[]", b"[1]", b"[1,2.5,-3]", b"[1,null]", b"[1,]", b"[[1]]", b"{}", b"[1e400]", b"[-0]", b" [ 1 , 2 ] ",
            b"[" + b",".join(str(k).encode() for k in range(12)) + b"]", b"null", b"[0.1,0.2,0.30000000000000004]",
            b"[1 2]", b"[", b'["1"]', b"[true]", b"[1.7976931348623157e308,5e-324]"]
    arr12 = [b"[" + b",".join(str(k).encode() for k in range(n)) + b"]" for n in (11, 12, 13)]
    arr12 += [b"[" + b",".join(rs.json_f64(xs[int(rng.unit() * len(xs))]).replace("null", "0").encode()
                               for _ in range(12)) + b"]" for _ in range(4)]
    arr12 += [b"[0,0,0,0,0,0,0,0,0,0,0,null]", b"{}", b"[]"]
    ts = [b'{"level":0.5,"baseline":0.5,"synthesis_rate":0.01,"clearance_rate":0.1}',
          b'{"clearance_rate":0.1,"synthesis_rate":0.01,"baseline":0.5,"level":0.5}',
          b'{"level":1,"baseline":0,"synthesis_rate":-0,"clearance_rate":1e2}',
          b'{"level":0.5,"baseline":0.5,"synthesis_rate":0.01}',
          b'{"level":0.5,"baseline":0.5,"synthesis_rate":0.01,"clearance_rate":null}',
          b'{"level":0.5,"baseline":0.5,"synthesis_rate":0.01,"clearance_rate":"0.1"}',
          b'{"level":0.5,"baseline":0.5,"synthesis_rate":0.01,"clearance_rate":0.1,"extra":{"deep":[1,{"x":null}]}}',
          b'{"level":0.5,"level":0.6,"baseline":0.5,"synthesis_rate":0.01,"clearance_rate":0.1}',
          b'{"level":0.5,"baseline":0.5,"synthesis_rate":0.01,"clearance_rate":0.1,"x":1,"x":2}',
          b'{"level":0.5,"baseline":0.5,"synthesis_rate":0.01,"clearance_rate":0.1,"s":"\\ud800"}',
          b'{"level":0.5,"baseline":0.5,"synthesis_rate":0.01,"clearance_rate":0.1,"d":' + b"[" * 130 + b"]" * 130 + b"}",
          b'{"level":0.5,"baseline":0.5,"synthesis_rate":0.01,"clearance_rate":0.1,"s":"a\xffb"}',
          b'{"level":0.5,"baseline":0.5,"synthesis_rate":0.01,"clearance_rate":0.1,"s":"a\x01b"}',
          b'{"level":0.5,"baseline":0.5,"synthesis_rate":0.01,"clearance_rate":0.1,"\xff":1}',
          b'{"level":0.5,"baseline":0.5,"synthesis_rate":0.01,"clearance_rate":0.1,"n":18446744073709551615}',
          b"[0.5,0.5,0.01,0.1]", b"[0.5,0.5,0.01]", b"[0.5,0.5,0.01,0.1,0.2]", b"{}", b"null", b"[]",
          b'{"level":0.1,"baseline":0.2,"synthesis_rate":0.3,"clearance_rate":0.016666668}',
          b'{"level":1e400,"baseline":0.5,"synthesis_rate":0.01,"clearance_rate":0.1}',
          b' { "level" : 0.5 , "baseline" : 0.5 , "synthesis_rate" : 0.01 , "clearance_rate" : 0.1 } ']
    return [("serde_json::from_slice<f64>", f64docs), ("serde_json::from_slice<Option<f64>>", opt),
            ("serde_json::from_slice<String>", strs), ("serde_json::from_slice<u32>", u32s),
            ("serde_json::from_slice<usize>", usizes), ("serde_json::from_slice<bool>", bools),
            ("serde_json::from_slice<Vec<f64>>", vecs), ("serde_json::from_slice<[f64; 12]>", arr12),
            ("serde_json::from_slice<TransmitterState>", ts)]


# ── debug (M1 part 3b): Rust's derived Debug, `{:?}` and `{:#?}` ──
#
# rustsrc.debug_f64 is core's `float_to_general_debug`; rustsrc.debug_render writes a value the way core::fmt's
# DebugStruct, DebugTuple and DebugList write it, nesting through the PadAdapter (four spaces at the start of every
# line). debug_xcheck.py runs both over pravash's recordings of rustc itself (6,871 doubles; 44 struct rows in both
# forms, a nested tuple struct and an array among them): 0 differences.

def ts_value(xs):
    return ("struct", "TransmitterState", [(k, ("f64", x)) for k, x in zip(TRANSMITTER_STATE, xs)])


def debug_rows():
    """Rust's `{:?}` of an f64 over the json doubles, and the derived Debug of the shapes mastishk's types are made
    of, each row giving `{:?}` then `{:#?}`. Class A."""
    m = g.Module("debug")
    rng = Rng(0x64656267)  # "debg"
    xs, _ = json_doubles(rng)
    for x in xs:
        m.row("f64::debug", "A", [f(x)], [g.s(rs.debug_f64(x))])

    def both(fn, ins, v):
        m.row(fn, "A", ins, [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])

    def pick():
        return xs[int(rng.unit() * len(xs))]

    for vals in ([0.5, 0.5, 0.01, 0.1], [1.0, -0.0, 1e-7, 1e16], [NAN, INF, -INF, SUB]) + tuple(
            [pick() for _ in range(4)] for _ in range(12)):
        both("Debug<TransmitterState>", [f(x) for x in vals], ts_value(vals))
    both("Debug<Option<f64>>", [g.NONE], ("unit", "None"))
    for x in (0.0, -0.0, 1.5, 1e-5, 1e16, NAN, -INF, 0.1):
        both("Debug<Option<f64>>", [f(x)], ("tuple", "Some", [("f64", x)]))
    for n in (0, 1, 2, 3, 5, 12):
        vals = [pick() for _ in range(n)]
        both("Debug<Vec<f64>>", [f(x) for x in vals], ("list", [("f64", x) for x in vals]))
    both("Debug<Option<TransmitterState>>", [g.NONE], ("unit", "None"))
    for _ in range(3):
        vals = [pick() for _ in range(4)]
        both("Debug<Option<TransmitterState>>", [f(x) for x in vals], ("tuple", "Some", [ts_value(vals)]))
    for k in (0, 1, 2, 3):
        groups = [[pick() for _ in range(4)] for _ in range(k)]
        both("Debug<Vec<TransmitterState>>", [f(x) for grp in groups for x in grp],
             ("list", [ts_value(grp) for grp in groups]))
    for n in (0, 1, 3, 6):
        items = [None if rng.unit() < 0.4 else pick() for _ in range(n)]
        both("Debug<Vec<Option<f64>>>", [g.NONE if x is None else f(x) for x in items],
             ("list", [("unit", "None") if x is None else ("tuple", "Some", [("f64", x)]) for x in items]))
    both("Debug<Option<Vec<f64>>>", [g.b(False)], ("unit", "None"))
    for n in (0, 1, 4):
        vals = [pick() for _ in range(n)]
        both("Debug<Option<Vec<f64>>>", [g.b(True)] + [f(x) for x in vals],
             ("tuple", "Some", [("list", [("f64", x) for x in vals])]))
    return m


# ── neurotransmitter (M2a part 1) ──
#
# neurotransmitter.rs read as text: NeurotransmitterProfile::default()'s literal (each transmitter an
# `at_baseline(baseline, synthesis_rate, clearance_rate)` call, directly or through its `#[serde(default = "…")]`
# function) becomes src/neurotransmitter_data.cyr. The model transcribes every method in binary64 (D1), `exp`
# correctly rounded (MPFR), in the source's operation order.

NT_TRANSMITTERS = ["serotonin", "dopamine", "norepinephrine", "gaba", "glutamate", "oxytocin", "endorphins",
                   "acetylcholine", "bdnf", "histamine", "endocannabinoid", "orexin"]
TS_FIELDS = ["level", "baseline", "synthesis_rate", "clearance_rate"]


@functools.lru_cache(maxsize=None)
def nt_profile_fields():
    """NeurotransmitterProfile's fields in declaration order: (name, kind), kind "ts" or "f64" (a tuple: cached)."""
    src = rs.module_src("neurotransmitter")
    names = rs.struct_names(src, "NeurotransmitterProfile")
    want = NT_TRANSMITTERS[:2] + ["dopamine_phasic"] + NT_TRANSMITTERS[2:]
    if names != want:
        raise SystemExit(f"gen: NeurotransmitterProfile's fields changed: {names}")
    return tuple((n, "f64" if n == "dopamine_phasic" else "ts") for n in names)


def nt_serde_defaults():
    """{field: default fn} of NeurotransmitterProfile's `#[serde(default = "fn")]` fields."""
    src = rs.module_src("neurotransmitter")
    body = rs.block(src, r"pub struct NeurotransmitterProfile\b[^{;]*\{")
    return dict((f, fn) for fn, f in re.findall(r'#\[serde\(default = "(\w+)"\)\]\s*(?:///[^\n]*\n\s*)*pub (\w+):', body))


def nt_defaults():
    """{field: value}: a transmitter's (baseline, synthesis_rate, clearance_rate) from its at_baseline call, and
    dopamine_phasic's f64, from NeurotransmitterProfile::default() (D1: each literal the nearest f64 of its text)."""
    src = rs.module_src("neurotransmitter")
    names = [n for n, _ in nt_profile_fields()]
    out = {}
    for f, text in rs.default_fields(src, "NeurotransmitterProfile", names):
        m = re.fullmatch(r"(\w+)\(\)", text)
        if m:
            text = " ".join(rs.fn_body(src, m.group(1))[1:-1].split())
        m = re.fullmatch(r"TransmitterState::at_baseline\(([^,]+), ([^,]+), ([^,)]+)\)", text)
        if m:
            out[f] = tuple(rs.eval_const(a, {}) for a in m.groups())
        else:
            out[f] = rs.eval_const(text, {})
    return out


def nt_const(field, part=None):
    tail = field.upper() + ("_" + part.upper() if part else "")
    return f"MSK_NEUROTRANSMITTER_PROFILE_DEFAULT_{tail}"


def neurotransmitter_data():
    """src/neurotransmitter_data.cyr: NeurotransmitterProfile::default()'s values, one const each."""
    d = nt_defaults()
    serde = nt_serde_defaults()
    out = ["# mastishk — neurotransmitter data: the default transmitter levels and kinetics", "#",
           "# GENERATED by scripts/oracle/gen.py from mastishk 1.3.0's source (rust-old/, read as text). Do not edit.",
           f"# Regenerate: {REGENERATE}", "#",
           "# NeurotransmitterProfile::default(), from neurotransmitter.rs: each transmitter is",
           "# `TransmitterState::at_baseline(baseline, synthesis_rate, clearance_rate)` (its level starts at its baseline),",
           "# and the three added in 1.x come through their `#[serde(default = \"…\")]` functions, which supply the same",
           "# values to a document that lacks them. D1: every f32 literal is the nearest f64 of its decimal text.",
           "# tests/golden/neurotransmitter.tsv pins them.", ""]
    for f, kind in nt_profile_fields():
        if kind == "f64":
            out += [f"# Rust: mastishk::neurotransmitter::NeurotransmitterProfile::default().{f}",
                    f"const {nt_const(f)} = {cyr_value(d[f])};", ""]
            continue
        via = f", through {serde[f]}()" if f in serde else ""
        b, s, c = d[f]
        out += [f"# Rust: NeurotransmitterProfile::default().{f}{via}",
                f"const {nt_const(f, 'baseline')} = {cyr_value(b)};",
                f"const {nt_const(f, 'synthesis_rate')} = {cyr_value(s)};",
                f"const {nt_const(f, 'clearance_rate')} = {cyr_value(c)};", ""]
    return "\n".join(out).rstrip("\n") + "\n"


def validate_dt(dt):
    """None, or the error variant name validate_dt returns."""
    if not math.isfinite(dt):
        return "NonFiniteTimeDelta"
    if dt < 0.0:
        return "NegativeTimeDelta"
    return None


def ts_tick_unchecked(s, dt):
    """TransmitterState::tick_unchecked on [level, baseline, synthesis_rate, clearance_rate]."""
    level, baseline, synth, clear = s
    diff = baseline - level
    rate = synth if diff > 0.0 else clear
    level = level + diff * (1.0 - hpa_exp(-rate * dt))
    return [rclamp(level, 0.0, 1.0), baseline, synth, clear]


def nt_default_flat():
    """NeurotransmitterProfile::default() flattened in declaration order: 12 × 4 transmitter fields and phasic."""
    d = nt_defaults()
    out = []
    for f, kind in nt_profile_fields():
        out += [d[f]] if kind == "f64" else [d[f][0], d[f][0], d[f][1], d[f][2]]
    return out


def nt_split(flat):
    """{field: [4 values] or value} of a flattened profile."""
    out, k = {}, 0
    for f, kind in nt_profile_fields():
        if kind == "f64":
            out[f] = flat[k]
            k += 1
        else:
            out[f] = list(flat[k:k + 4])
            k += 4
    return out


def nt_join(prof):
    out = []
    for f, kind in nt_profile_fields():
        out += [prof[f]] if kind == "f64" else prof[f]
    return out


def nt_tick_all(flat, dt):
    """NeurotransmitterProfile::tick_all: the flattened profile after, or the error."""
    err = validate_dt(dt)
    if err:
        return err
    prof = nt_split(flat)
    for f in NT_TRANSMITTERS:
        prof[f] = ts_tick_unchecked(prof[f], dt)
    prof["dopamine_phasic"] = prof["dopamine_phasic"] * hpa_exp(-dt / 0.5)
    return nt_join(prof)


def nt_inhibition_ratio(gaba, glu):
    if glu > rs.GUARD_EPSILON:
        return rmin(gaba / glu, 100.0)
    return 100.0


def nt_arousal(ne, glu, gaba):
    return rclamp((ne + glu - gaba) / 2.0, 0.0, 1.0)


def nt_profile_json(flat):
    prof = nt_split(flat)
    parts = []
    for f, kind in nt_profile_fields():
        if kind == "f64":
            parts.append(f'"{f}":{rs.json_f64(prof[f])}')
        else:
            parts.append(f'"{f}":{{' + ",".join(f'"{k}":{rs.json_f64(x)}' for k, x in zip(TS_FIELDS, prof[f])) + "}")
    return "{" + ",".join(parts) + "}"


def nt_profile_value(flat):
    prof = nt_split(flat)
    fields = []
    for f, kind in nt_profile_fields():
        if kind == "f64":
            fields.append((f, ("f64", prof[f])))
        else:
            fields.append((f, ("struct", "TransmitterState", [(k, ("f64", x)) for k, x in zip(TS_FIELDS, prof[f])])))
    return ("struct", "NeurotransmitterProfile", fields)


def serde_ts(v):
    return serde_struct(v, TS_FIELDS)


def serde_profile(v):
    """serde's derive on a NeurotransmitterProfile node: the flattened profile, or raises ValueError. The three
    fields with `#[serde(default = "…")]` take their default when absent (by name) or past a short sequence."""
    fields = nt_profile_fields()
    names = [f for f, _ in fields]
    serde = nt_serde_defaults()
    d = nt_default_flat()
    dflt = nt_split(d)

    def read(f, kind, val):
        return serde_f64(val) if kind == "f64" else serde_ts(val)

    prof = {}
    if isinstance(v, tuple) and v[0] == "OBJ":
        got = {}
        for k, val in v[1]:
            if not utf8_ok(k):
                raise ValueError("key not UTF-8")
            if k in names:
                if k in got:
                    raise ValueError(f"duplicate field {k}")
                got[k] = val
        for f, kind in fields:
            if f in got:
                prof[f] = read(f, kind, got[f])
            elif f in serde:
                prof[f] = dflt[f]
            else:
                raise ValueError(f"missing field {f}")
        return nt_join(prof)
    if isinstance(v, list):
        if len(v) > len(fields):
            raise ValueError("trailing elements")
        for k, (f, kind) in enumerate(fields):
            if k < len(v):
                prof[f] = read(f, kind, v[k])
            elif f in serde:
                prof[f] = dflt[f]
            else:
                raise ValueError("short sequence")
        return nt_join(prof)
    raise ValueError("not a struct")


def neurotransmitter_rows():
    """neurotransmitter.rs (M2a part 1): every public method of TransmitterState and NeurotransmitterProfile, the
    profile's Default, its serde documents and Debug text, and trajectories. Class C where `exp` runs (a tick), T for
    trajectories, A elsewhere."""
    m = g.Module("neurotransmitter")
    rng = Rng(0x6E747231)  # "ntr1"
    E = rs.GUARD_EPSILON
    levels = [0.0, -0.0, 1.0, 0.5, 0.25, 1e-300, SUB, 0.9999999999999999, 1.0000000000000002, -1e-9, 2.0, NAN]
    for b, s, c in [(0.5, 0.02, 0.03), (0.0, 0.0, 0.0), (1.0, 1e9, 1e-9), (0.6, 0.05, 0.06), (NAN, -1.0, INF)]:
        m.row("neurotransmitter::TransmitterState::at_baseline", "A", [f(b), f(s), f(c)], [f(b), f(b), f(s), f(c)])
    deltas = [0.0, -0.0, 0.3, -0.3, 0.8, -2.0, 1e-17, -1e-17, 5.0, INF, -INF, NAN]
    for lv in levels:
        for dlt in deltas:
            st = [lv, 0.5, 0.02, 0.03]
            m.row("neurotransmitter::TransmitterState::stimulate", "A", [f(x) for x in st] + [f(dlt)],
                  [f(rclamp(lv + dlt, 0.0, 1.0)), f(0.5), f(0.02), f(0.03)])
    for lv in levels:
        st = [lv, 0.25, 0.02, 0.03]
        m.row("neurotransmitter::TransmitterState::deviation", "A", [f(x) for x in st], [f(lv - 0.25)])
    dts = [0.0, -0.0, 0.0005, 0.016, 1.0 / 60.0, 0.1, 1.0, 30.0, 600.0, 86400.0, 1e30, MAX, -1.0, -SUB, NAN, INF, -INF]
    states = [[0.9, 0.5, 0.1, 0.1], [0.1, 0.5, 0.1, 0.1], [0.5, 0.5, 0.02, 0.03], [1.0, 0.0, 0.0, 0.0],
              [0.0, 1.0, 1e9, 1e9], [0.3, 0.3000000000000001, 0.02, 0.03], [0.7, 0.4, 0.0, 0.05], [2.0, 0.5, 0.1, 0.1],
              [-1.0, 0.5, 0.1, 0.1], [NAN, 0.5, 0.1, 0.1], [0.5, NAN, 0.1, 0.1], [0.4, 0.6, INF, 0.1],
              [0.8, 0.2, 0.1, -0.1]]
    for _ in range(40):
        states.append([rng.unit(), rng.unit(), rng.log_uniform(-4, 0), rng.log_uniform(-4, 0)])
    for st in states:
        for dt in dts:
            err = validate_dt(dt)
            outs = [g.err(err)] if err else [f(x) for x in ts_tick_unchecked(st, dt)]
            m.row("neurotransmitter::TransmitterState::tick", "C", [f(x) for x in st] + [f(dt)], outs)
    m.row("neurotransmitter::NeurotransmitterProfile::default", "A", [], [f(x) for x in nt_default_flat()])
    profiles = [nt_default_flat()]
    for _ in range(30):
        prof = nt_split(nt_default_flat())
        for t in NT_TRANSMITTERS:
            prof[t][0] = rng.unit()
        prof["dopamine_phasic"] = rng.uniform(-1.0, 1.0)
        profiles.append(nt_join(prof))
    edge = nt_split(nt_default_flat())
    edge["serotonin"][0], edge["dopamine_phasic"], edge["gaba"][0] = 1.0, -1.0, 0.0
    profiles.append(nt_join(edge))
    for prof in profiles:
        for dt in dts:
            out = nt_tick_all(prof, dt)
            m.row("neurotransmitter::NeurotransmitterProfile::tick_all", "C", [f(x) for x in prof] + [f(dt)],
                  [g.err(out)] if isinstance(out, str) else [f(x) for x in out])
    for ph in (0.0, -0.0, 0.5, -0.5, 1.0, -1.0, 0.99, NAN):
        for mag in (0.0, 0.3, -0.3, 1.5, -1.5, 1e-17, INF, -INF, NAN):
            m.row("neurotransmitter::NeurotransmitterProfile::fire_dopamine_burst", "A", [f(ph), f(mag)],
                  [f(rclamp(ph + mag, -1.0, 1.0))])
    glus = [0.0, -0.0, E, next_up(E), next_down(E), 0.5, 1.0, 1e-300, -0.5, NAN, INF]
    gabas = [0.0, 0.5, 1.0, 50.0, 1e10, NAN, -0.5]
    for gl in glus:
        for ga in gabas:
            m.row("neurotransmitter::NeurotransmitterProfile::inhibition_ratio", "A", [f(ga), f(gl)],
                  [f(nt_inhibition_ratio(ga, gl))])
    vals = [0.0, 1.0, 0.5, 0.3, -0.0, 2.0, NAN, 1e-17]
    for ne in vals:
        for gl in vals:
            for ga in (0.0, 0.5, 1.0, NAN):
                m.row("neurotransmitter::NeurotransmitterProfile::arousal", "A", [f(ne), f(gl), f(ga)],
                      [f(nt_arousal(ne, gl, ga))])
    for x in (0.0, 0.4, 1.0, NAN):
        m.row("neurotransmitter::NeurotransmitterProfile::reward_sensitivity", "A", [f(x)], [f(x)])
        m.row("neurotransmitter::NeurotransmitterProfile::plasticity_rate", "A", [f(x)], [f(x)])
    # Trajectories (class T): a stimulated profile ticked `n` times at `dt`, the whole profile after.
    stim = nt_split(nt_default_flat())
    stim["dopamine"][0], stim["norepinephrine"][0], stim["serotonin"][0] = 0.7, 0.5, 0.95
    stim["dopamine_phasic"] = 0.8
    start = nt_join(stim)
    for dt, n in ((0.016, 3750), (1.0, 3600), (60.0, 1440), (600.0, 144), (0.0005, 2000)):
        cur = start
        for _ in range(n):
            cur = nt_tick_all(cur, dt)
        m.row("neurotransmitter::NeurotransmitterProfile::tick_all_n", "T", [f(x) for x in start] + [f(dt), i(n)],
              [f(x) for x in cur])
    # serde documents and Debug text.
    for prof in profiles[:8]:
        m.row("neurotransmitter::NeurotransmitterProfile::to_json", "A", [f(x) for x in prof],
              [g.s(nt_profile_json(prof))])
        v = nt_profile_value(prof)
        m.row("neurotransmitter::NeurotransmitterProfile::debug", "A", [f(x) for x in prof],
              [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    for st in states[:10]:
        text = "{" + ",".join(f'"{k}":{rs.json_f64(x)}' for k, x in zip(TS_FIELDS, st)) + "}"
        m.row("neurotransmitter::TransmitterState::to_json", "A", [f(x) for x in st], [g.s(text)])
        v = ("struct", "TransmitterState", [(k, ("f64", x)) for k, x in zip(TS_FIELDS, st)])
        m.row("neurotransmitter::TransmitterState::debug", "A", [f(x) for x in st],
              [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    for doc in nt_docs(profiles):
        try:
            outs = [f(x) for x in serde_profile(py_json(doc))]
        except (ValueError, RecursionError):
            outs = [g.err("Deserialize")]
        m.row("neurotransmitter::NeurotransmitterProfile::from_json", "A", [g.sb(doc)], outs)
    for doc in [b'{"level":0.5,"baseline":0.5,"synthesis_rate":0.02,"clearance_rate":0.03}', b"[0.1,0.2,0.3,0.4]",
                b'{"level":0.5}', b"[0.1,0.2,0.3]", b'{"level":0.016666668,"baseline":0.1,"synthesis_rate":0.02,'
                b'"clearance_rate":0.03,"x":null}', b"null"]:
        try:
            outs = [f(x) for x in serde_ts(py_json(doc))]
        except (ValueError, RecursionError):
            outs = [g.err("Deserialize")]
        m.row("neurotransmitter::TransmitterState::from_json", "A", [g.sb(doc)], outs)
    return m


def nt_docs(profiles):
    """NeurotransmitterProfile documents: 2.0's own, a 1.x save without the three later transmitters and in f32 text,
    sequence forms of 10 to 13 entries, and serde's refusals."""
    docs = [nt_profile_json(p).encode() for p in profiles[:6]]
    full = nt_profile_json(profiles[0])
    obj = json.loads(full)
    for drop in (["histamine"], ["histamine", "endocannabinoid", "orexin"], ["orexin"], ["serotonin"],
                 ["dopamine_phasic"]):
        docs.append(json.dumps({k: v for k, v in obj.items() if k not in drop}, separators=(",", ":")).encode())
    one_x = {k: v for k, v in obj.items() if k not in ("histamine", "endocannabinoid", "orexin")}
    one_x["serotonin"] = {"level": 0.016666668, "baseline": 0.5, "synthesis_rate": 0.02, "clearance_rate": 0.03}
    docs.append(json.dumps(one_x, separators=(",", ":")).encode())
    seq = [[v["level"], v["baseline"], v["synthesis_rate"], v["clearance_rate"]] if isinstance(v, dict) else v
           for v in obj.values()]
    for n in (9, 10, 11, 12, 13, 14):
        docs.append(json.dumps((seq + [0.0])[:n], separators=(",", ":")).encode())
    bad = dict(obj)
    bad["gaba"] = None
    docs.append(json.dumps(bad, separators=(",", ":")).encode())
    bad2 = dict(obj)
    bad2["gaba"] = {"level": 0.5, "baseline": 0.5, "synthesis_rate": 0.03}
    docs.append(json.dumps(bad2, separators=(",", ":")).encode())
    docs.append(full.replace('"dopamine_phasic":0.0', '"dopamine_phasic":0.0,"dopamine_phasic":0.1').encode())
    docs.append(full.replace('"dopamine_phasic":0.0', '"dopamine_phasic":0.0,"brain":{"x":[1,2]}').encode())
    docs.append(full.replace('"level":0.5', '"level":"0.5"', 1).encode())
    docs += [b"{}", b"[]", b"null", b'"x"']
    return docs


# ── receptor (M2a parts 2 and 3) ──
#
# receptor.rs read as text. Part 2: the two unit enums, ReceptorState (its exact per-regime tick:
# `tick_with_ema_alpha`, `relax`, `time_to_reach`, `occupancy_ema_alpha`) and ReceptorOccupancies. The model
# transcribes each in binary64 (D1), `exp` and `ln` correctly rounded (MPFR), in the source's operation order.

RS_FIELDS = ["availability", "baseline", "occupancy_ema", "tau_turnover", "k_des", "k_up"]


def fdiv(a, b):
    """IEEE a / b: Python raises on a zero divisor, where IEEE gives ±inf or NaN."""
    if b == 0.0:
        if a != a or a == 0.0:
            return NAN
        return INF if (math.copysign(1.0, a) < 0) == (math.copysign(1.0, b) < 0) else -INF
    return a / b


def snake(camel):
    """A Rust variant's field name: `NicotinicA4b2` -> `nicotinic_a4b2` (surface_parity.py's rule)."""
    return re.sub(r"(?<!^)([A-Z])", r"_\1", camel).lower()


@functools.lru_cache(maxsize=None)
def rc_enum(name):
    """The variants of receptor.rs's `pub enum <name>`, in declaration order: their values (ADR 002 row 9)."""
    body = rs.block(rs.module_src("receptor"), rf"pub enum {name}\b[^{{]*\{{")
    return re.findall(r"^\s*([A-Z]\w*),", body, re.M)


@functools.lru_cache(maxsize=None)
def rc_subtypes():
    """ReceptorSubtype's variants. ReceptorOccupancies' fields are their snake-case names in the same order, and
    `get` / `field_mut` map each variant to its own field, so the port indexes the struct by the variant's value:
    checked here, from the source."""
    src = rs.module_src("receptor")
    vs = rc_enum("ReceptorSubtype")
    names = [snake(v) for v in vs]
    if rs.struct_names(src, "ReceptorOccupancies") != names:
        raise SystemExit("gen: ReceptorOccupancies' fields are not ReceptorSubtype's variants in order")
    imp = rs.block(src, r"impl ReceptorOccupancies \{")
    for fn, pat in (("get", r"ReceptorSubtype::(\w+) => self\.(\w+)"),
                    ("field_mut", r"ReceptorSubtype::(\w+) => &mut self\.(\w+)")):
        arms = re.findall(pat, rs.fn_body(imp, fn))
        if arms != [(v, snake(v)) for v in vs]:
            raise SystemExit(f"gen: ReceptorOccupancies::{fn} does not map each variant to its own field")
    return vs


def packed_names(names):
    """A NUL-separated name list as little-endian words, NUL-padded to a whole word: the bytes a string literal of it
    would hold. Cyrius has no literal concatenation and lint caps a line at 120 columns, so a long list is data."""
    raw = b"".join(n.encode("ascii") + b"\0" for n in names)
    raw += b"\0" * (-len(raw) % 8)
    return [int.from_bytes(raw[k:k + 8], "little") for k in range(0, len(raw), 8)]


def cyr_names(var, names, what):
    words = packed_names(names)
    shown = "\\0".join(names[:2]) + ("\\0…" if len(names) > 2 else "\\0")
    count = f"{len(names)} names" if len(names) > 1 else "1 name"
    head = f"# {what}: {count}, NUL-separated (`{shown}`), packed 8 bytes a word."
    if len(head) > 120:
        cut = head.rindex(" ", 0, 120)
        out = [head[:cut], "#" + head[cut:]]
    else:
        out = [head]
    line = "    "
    rows = []
    for k, w in enumerate(words):
        item = f"0x{w:X}" + (", " if k + 1 < len(words) else "")
        if len(line) + len(item) > 116:
            rows.append(line.rstrip())
            line = "    "
        line += item
    rows.append(line.rstrip())
    return out + [f"var {var}: i64[{len(words)}] = {{"] + rows + ["};", ""]


def receptor_data():
    """src/receptor_data.cyr: receptor.rs's name lists (its enums' variants and its structs' fields, as Debug and
    serde write them), from the source."""
    src = rs.module_src("receptor")
    out = ["# mastishk — receptor data: the names receptor.rs's Debug and serde write", "#",
           "# GENERATED by scripts/oracle/gen.py from mastishk 1.3.0's source (rust-old/, read as text). Do not edit.",
           f"# Regenerate: {REGENERATE}", "#",
           "# Each list is NUL-separated in declaration order: an enum's variant names (a variant's value is its index),",
           "# a struct's field names. A string literal of the longer lists would pass lint's 120 columns, and Cyrius has",
           "# no literal concatenation, so each is the literal's bytes as little-endian words (both targets are",
           "# little-endian); src/json.cyr's and src/debug.cyr's name-list helpers read it at its address.",
           "# tests/golden/receptor.tsv pins every name through the Debug and serde rows.", ""]
    out += cyr_names("_MSK_TRANSPORTER_TYPE_NAMES", rc_enum("TransporterType"),
                     "Rust: receptor::TransporterType's variants")
    out += cyr_names("_MSK_RECEPTOR_SUBTYPE_NAMES", rc_subtypes(), "Rust: receptor::ReceptorSubtype's variants")
    out += cyr_names("_MSK_RECEPTOR_STATE_FIELDS", rs.struct_names(src, "ReceptorState"),
                     "Rust: receptor::ReceptorState's fields")
    out += cyr_names("_MSK_RECEPTOR_OCCUPANCIES_FIELDS", rs.struct_names(src, "ReceptorOccupancies"),
                     "Rust: ReceptorOccupancies' and ReceptorMap's fields")
    out += ["# ReceptorMap::default(), from receptor.rs: each receptor is `ReceptorState::new(baseline, tau_turnover,",
            "# k_des, k_up)` (availability at baseline, no occupancy history), and the ten added in 1.x come through",
            "# their `#[serde(default = \"…\")]` functions, which supply the same values to a document that lacks them.",
            "# D1: every f32 literal is the nearest f64 of its decimal text.", ""]
    serde = rc_map_serde_defaults()
    d = rc_map_defaults()
    fields = rc_map_fields()
    req = len(fields) - len(serde)
    if set(fields[req:]) != set(serde):
        raise SystemExit("gen: ReceptorMap's serde-defaulted fields are not its last ones")
    out += ["# The fields a ReceptorMap document must hold: the first nine, which have no serde default.",
            f"const _MSK_RECEPTOR_MAP_REQUIRED = {req};", ""]
    for fld in fields:
        via = f", through {serde[fld]}()" if fld in serde else ""
        out.append(f"# Rust: ReceptorMap::default().{fld}{via}")
        for part, x in zip(("baseline", "tau_turnover", "k_des", "k_up"), d[fld]):
            out.append(f"const {rc_map_const(fld, part)} = {cyr_value(x)};")
        out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def rc_relax(a0, b, lam, drive, t):
    """relax: the exact solution after t of dA/dt = λ·(b − A) + drive from a0."""
    if lam == INF:
        return b
    if lam > 0.0:
        fixed = b + fdiv(drive, lam)
        return fixed + (a0 - fixed) * hpa_exp(-lam * t)
    return a0 + drive * t


def rc_time_to_reach(a0, b, lam, drive):
    """time_to_reach: the time relax takes from a0 to b."""
    if lam > 0.0 and math.isfinite(lam):
        fixed = b + fdiv(drive, lam)
        return fdiv(mpfr_ref.log(fdiv(a0 - fixed, b - fixed)), lam)
    if drive != 0.0:
        return fdiv(b - a0, drive)
    return 0.0


def rc_ema_alpha(dt):
    """occupancy_ema_alpha: 1 − exp(−dt / 300)."""
    return 1.0 - hpa_exp(fdiv(-dt, 300.0))


def rc_tick_alpha(s, occ, dt, alpha):
    """ReceptorState::tick_with_ema_alpha on the 6 fields."""
    avail, base, ema, tau, kd, ku = s
    occ = rclamp(occ, -1.0, 1.0)
    ema = ema + (occ - ema) * alpha
    if dt <= 0.0:
        return [avail, base, ema, tau, kd, ku]
    e_ag = rmax(ema, 0.0)
    e_ant = rmax(-ema, 0.0)
    inv_tau = fdiv(1.0, tau) if tau > 0.0 else INF
    drive = ku * e_ant - kd * e_ag
    b = base
    lam_below = inv_tau + ku * (1.0 - e_ag)
    lam_above = inv_tau
    a0 = avail
    below = a0 < b
    lam = lam_below if below else lam_above
    a = rc_relax(a0, b, lam, drive, dt)
    if (below and a > b) or (not below and a < b):
        rest = rclamp(dt - rc_time_to_reach(a0, b, lam, drive), 0.0, dt)
        other = lam_above if below else lam_below
        a = rc_relax(b, b, other, drive, rest)
    return [rclamp(a, 0.0, 1.5), base, ema, tau, kd, ku]


def rc_tick(s, occ, dt):
    """ReceptorState::tick: the state after, or the error variant."""
    err = validate_dt(dt)
    if err:
        return err
    return rc_tick_alpha(s, occ, dt, rc_ema_alpha(dt))


def rc_state_value(s):
    return ("struct", "ReceptorState", [(k, ("f64", x)) for k, x in zip(RS_FIELDS, s)])


def rc_occ_value(o):
    return ("struct", "ReceptorOccupancies", [(snake(v), ("f64", x)) for v, x in zip(rc_subtypes(), o)])


def rc_fields_json(names, xs):
    return "{" + ",".join(f'"{k}":{rs.json_f64(x)}' for k, x in zip(names, xs)) + "}"


def serde_unit(v, names):
    """serde's derive on a unit-only enum through serde_json: the variant's index, or raises ValueError. serde_json
    takes the variant's name as a string, or as the one entry of an object whose value is `null` (`{"Sert":null}`);
    nothing else (no index, no other case)."""
    if isinstance(v, str):
        name = v
    elif isinstance(v, tuple) and v[0] == "OBJ" and len(v[1]) == 1 and v[1][0][1] is None:
        name = v[1][0][0]
    else:
        raise ValueError("not a unit variant")
    if not utf8_ok(name) or name not in names:
        raise ValueError("unknown variant")
    return names.index(name)


def rc_unit_docs(names):
    """Documents for a unit enum: each variant's two forms, and serde_json's refusals."""
    docs = [f'"{n}"'.encode() for n in names] + [f'{{"{n}":null}}'.encode() for n in names[::4]]
    n0, n1 = names[0], names[1]
    docs += [f' "{n0}" '.encode(), f'{{ "{n0}" : null }}'.encode(), f'"\\u{ord(n0[0]):04x}{n0[1:]}"'.encode(),
             f'{{"\\u{ord(n0[0]):04x}{n0[1:]}":null}}'.encode()]
    docs += [f'"{n0.lower()}"'.encode(), f'"{n0.upper()}"'.encode(), f'"{n0} "'.encode(), f'" {n0}"'.encode(),
             b'"Unknown"', b'""', f'{{"{n0}":1}}'.encode(), f'{{"{n0}":{{}}}}'.encode(), f'{{"{n0}":[]}}'.encode(),
             f'{{"{n0}":null,"{n1}":null}}'.encode(), f'{{"{n0}":null,"{n0}":null}}'.encode(), b"{}", b"0", b"1",
             b"null", b"true", f'["{n0}"]'.encode(), b"[]", f'"{n0}"x'.encode(), f'"{n0}\\u0000"'.encode(),
             b'"\\ud800"']
    return docs


def rc_try(fn, doc):
    try:
        return fn(py_json(doc))
    except (ValueError, RecursionError):
        return None


def receptor_rows():
    """receptor.rs (M2a part 2): TransporterType and ReceptorSubtype (Debug, serde), ReceptorState (new, tick, and
    the private relax, time_to_reach and occupancy_ema_alpha its tick is made of) and ReceptorOccupancies (Default,
    get, add, net_of), with their serde documents and Debug text. Class C where `exp` or `ln` runs, T for
    trajectories, A elsewhere."""
    m = g.Module("receptor")
    rng = Rng(0x72656370)  # "recp"
    vs = rc_subtypes()
    ts = rc_enum("TransporterType")
    # The enums: each variant's Debug (both forms) and serde text, and serde's reading of documents. A variant input is
    # its name (e:, for the reader) and its value (i:, its declaration index, which the harness passes); a read
    # variant is its value, so neither direction decodes through the port's own name list.
    for ty, names in (("TransporterType", ts), ("ReceptorSubtype", vs)):
        for k, v in enumerate(names):
            m.row(f"receptor::{ty}::debug", "A", [g.e(ty, v), i(k)], [g.s(v), g.s(v)])
            m.row(f"receptor::{ty}::to_json", "A", [g.e(ty, v), i(k)], [g.s(f'"{v}"')])
        for doc in rc_unit_docs(names):
            k = rc_try(lambda x: serde_unit(x, names), doc)
            m.row(f"receptor::{ty}::from_json", "A", [g.sb(doc)], [g.err("Deserialize") if k is None else i(k)])
    # ReceptorState::new.
    for b, tau, kd, ku in [(1.0, 604800.0, 2e-6, 1e-6), (0.0, 0.0, 0.0, 0.0), (-0.0, -5.0, -1.0, INF),
                           (NAN, NAN, 1e-300, SUB)]:
        m.row("receptor::ReceptorState::new", "A", [f(b), f(tau), f(kd), f(ku)],
              [f(b), f(b), f(0.0), f(tau), f(kd), f(ku)])
    # The pieces of the tick, alone (private: relax, time_to_reach, occupancy_ema_alpha).
    lams = [INF, 0.0, -0.0, -1e-6, 1e-6, 1.0 / 259200.0, 1.0, 1e300, NAN, SUB, MAX, -INF]
    drives = [0.0, -0.0, 4e-6, -8e-6, 0.5, NAN, INF]
    pairs = [(0.5, 1.0), (1.4, 1.0), (1.0, 1.0), (0.0, 0.8), (1.5, -0.0)]
    for a0, b in pairs:
        for lam in lams:
            for drive in drives:
                for t in (0.0, 1.0, 86400.0, 1e30):
                    m.row("receptor::relax", "C", [f(a0), f(b), f(lam), f(drive), f(t)],
                          [f(rc_relax(a0, b, lam, drive, t))])
                m.row("receptor::time_to_reach", "C", [f(a0), f(b), f(lam), f(drive)],
                      [f(rc_time_to_reach(a0, b, lam, drive))])
    for _ in range(60):
        a0, b = rng.uniform(0.0, 1.5), rng.uniform(0.5, 1.2)
        lam, drive = rng.log_uniform(-7, -2), rng.uniform(-1e-5, 1e-5)
        t = rng.log_uniform(-3, 6)
        m.row("receptor::relax", "C", [f(a0), f(b), f(lam), f(drive), f(t)], [f(rc_relax(a0, b, lam, drive, t))])
        m.row("receptor::time_to_reach", "C", [f(a0), f(b), f(lam), f(drive)], [f(rc_time_to_reach(a0, b, lam, drive))])
    alpha_dts = [0.0, -0.0, SUB, 1e-300, 0.0005, 0.016, 1.0, 60.0, 300.0, 3600.0, 86400.0, 604800.0, 1e30, MAX, INF,
                 -1.0, -INF, NAN]
    alpha_dts += [rng.log_uniform(-4, 6) for _ in range(40)]
    for dt in alpha_dts:
        m.row("receptor::occupancy_ema_alpha", "C", [f(dt)], [f(rc_ema_alpha(dt))])
    # ReceptorState::tick: the edges of every branch, then seeded states.
    edge = [[1.0, 1.0, 0.0, 604800.0, 2e-6, 1e-6], [1.0, 1.0, 0.0, 259200.0, 1e-5, 1e-6],
            [1.0, 1.0, 0.0, 100.0, 0.0, 0.1], [1.0, 1.0, 0.6, 172800.0, 3e-6, 2e-6], [1.4, 1.0, 0.5, 100.0, 1e-3, 1e-3],
            [1.3, 1.0, 0.0, 259200.0, 0.0, 0.01], [0.7, 1.0, 0.8, 259200.0, 1e-5, 5e-6],
            [1.3, 1.0, -0.6, 259200.0, 1e-5, 5e-6], [0.6, 1.0, -0.9, 100.0, 1e-3, 1e-2],
            [1.0, 1.0, -0.0, 345600.0, 2e-6, 1e-6],
            [1.0, 1.0, 0.3, 432000.0, 2e-6, 1e-6], [0.9999999999999999, 1.0, 0.0, 100.0, 0.0, 0.0],
            [1.0000000000000002, 1.0, 0.0, 100.0, 0.0, 0.0], [1.6, 1.0, 0.0, 100.0, 0.0, 0.0],
            [-0.5, 1.0, 0.0, 100.0, 0.0, 0.0],
            [0.5, 1.0, 0.4, 0.0, 1e-5, 5e-6], [0.5, 1.0, 0.4, -5.0, 1e-5, 5e-6], [0.5, 1.0, 0.4, INF, 1e-5, 5e-6],
            [1.2, 1.0, -0.4, INF, 1e-5, 5e-6], [0.5, 1.0, 0.4, NAN, 1e-5, 5e-6], [0.5, 1.0, 0.4, SUB, 1e-5, 5e-6],
            [0.5, 1.0, 0.4, MAX, 1e-5, 5e-6], [0.5, 1.0, 0.0, INF, 0.0, -1.0], [0.5, 1.0, -0.5, INF, 0.0, -1e-3],
            [1.2, 1.0, 0.5, INF, 1e-3, 0.0], [0.5, 1.0, 0.2, 100.0, -1e-3, 1e-3], [0.5, 1.0, 0.2, 100.0, INF, 1e-3],
            [0.5, 1.0, -0.2, 100.0, 1e-3, INF], [0.5, 1.0, 0.2, 100.0, 1e-3, NAN], [NAN, 1.0, 0.2, 100.0, 1e-3, 1e-3],
            [0.5, NAN, 0.2, 100.0, 1e-3, 1e-3], [0.5, 1.0, NAN, 100.0, 1e-3, 1e-3], [0.0, 0.0, -0.3, 100.0, 1e-3, 1e-3],
            [1.5, 1.5, 0.3, 100.0, 1e-3, 1e-3]]
    occs = [0.0, -0.0, 0.8, -0.8, 1.5, -2.0, NAN]
    dts = [0.0, -0.0, SUB, 0.0005, 1.0, 60.0, 3600.0, 86400.0, 604800.0, 1e6, 1e30, MAX, -1.0, NAN, INF, -INF]
    for st in edge:
        for occ in occs:
            for dt in dts:
                out = rc_tick(st, occ, dt)
                m.row("receptor::ReceptorState::tick", "C", [f(x) for x in st] + [f(occ), f(dt)],
                      [g.err(out)] if isinstance(out, str) else [f(x) for x in out])
    for _ in range(60):
        st = [rng.uniform(0.0, 1.5), rng.uniform(0.5, 1.2), rng.uniform(-1.0, 1.0), rng.log_uniform(2, 6.5),
              rng.log_uniform(-7, -3), rng.log_uniform(-7, -3)]
        for _ in range(3):
            occ = rng.uniform(-1.0, 1.0)
            for dt in (rng.log_uniform(-3, 0), rng.log_uniform(0, 3), rng.log_uniform(3, 7)):
                out = rc_tick(st, occ, dt)
                m.row("receptor::ReceptorState::tick", "C", [f(x) for x in st] + [f(occ), f(dt)],
                      [f(x) for x in out])
    # Trajectories (class T): a state ticked `n` times at one occupancy and dt, the state after (receptor.rs's tests'
    # scenarios, at coarser steps where a day of 1 s steps would make the model slow).
    for st, occ, dt, n in [([1.0, 1.0, 0.0, 259200.0, 1e-5, 1e-6], 0.8, 60.0, 1440),
                           ([0.6, 1.0, 0.9, 259200.0, 1e-5, 5e-6], 0.0, 60.0, 2880),
                           ([1.0, 1.0, 0.0, 259200.0, 1e-5, 5e-6], -0.8, 600.0, 432),
                           ([1.0, 1.0, 0.6, 172800.0, 3e-6, 2e-6], 0.6, 3600.0, 168),
                           ([1.4, 1.0, 0.5, 100.0, 1e-3, 1e-3], 0.5, 1.0, 5000),
                           ([1.0, 1.0, 0.0, 604800.0, 2e-6, 1e-6], 0.3, 1.0, 10000),
                           ([1.0, 1.0, 0.0, 100.0, 0.0, 0.1], 0.0, 1.0, 1000)]:
        cur = st
        for _ in range(n):
            cur = rc_tick(cur, occ, dt)
        m.row("receptor::ReceptorState::tick_n", "T", [f(x) for x in st] + [f(occ), f(dt), i(n)], [f(x) for x in cur])
    # ReceptorOccupancies.
    nv = len(vs)
    m.row("receptor::ReceptorOccupancies::default", "A", [], [f(0.0)] * nv)
    seeded = [rng.unit() for _ in range(nv)]
    seeded[3], seeded[7] = -0.0, NAN
    for k, v in enumerate(vs):
        m.row("receptor::ReceptorOccupancies::get", "A", [f(x) for x in seeded] + [g.e("ReceptorSubtype", v), i(k)],
              [f(seeded[k])])
    starts = [0.0, -0.0, 0.6, 1.0, NAN, 0.3]
    deltas = [0.6, -0.5, 0.0, -0.0, 1e-17, -1e-17, 2.0, NAN, INF, -INF]
    for k, v in enumerate(vs):
        grid = [(s0, d) for s0 in starts for d in deltas] if v in ("GabaA", "D2") else [
            (rng_choice(rng, starts), rng_choice(rng, deltas)) for _ in range(3)]
        for s0, d in grid:
            occ = [rng.unit() for _ in range(nv)]
            occ[k] = s0
            after = list(occ)
            after[k] = rclamp(s0 + d, 0.0, 1.0)
            m.row("receptor::ReceptorOccupancies::add", "A",
                  [f(x) for x in occ] + [g.e("ReceptorSubtype", v), i(k), f(d)], [f(x) for x in after])
    for _ in range(30):
        ag = [rng.unit() if rng.unit() < 0.6 else 0.0 for _ in range(nv)]
        ant = [rng.unit() if rng.unit() < 0.6 else 0.0 for _ in range(nv)]
        m.row("receptor::ReceptorOccupancies::net_of", "A", [f(x) for x in ag + ant],
              [f(a - b) for a, b in zip(ag, ant)])
    edge_ag, edge_ant = [0.0, -0.0, 1.0, NAN, INF] + [0.5] * (nv - 5), [-0.0, 0.0, 1.0, 0.5, INF] + [0.5] * (nv - 5)
    m.row("receptor::ReceptorOccupancies::net_of", "A", [f(x) for x in edge_ag + edge_ant],
          [f(a - b) for a, b in zip(edge_ag, edge_ant)])
    # serde documents and Debug text.
    occ_names = [snake(v) for v in vs]
    for st in edge[:10] + [[NAN, -0.0, INF, -INF, 1e-300, MAX]]:
        m.row("receptor::ReceptorState::to_json", "A", [f(x) for x in st], [g.s(rc_fields_json(RS_FIELDS, st))])
        v = rc_state_value(st)
        m.row("receptor::ReceptorState::debug", "A", [f(x) for x in st],
              [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    occ_samples = [[0.0] * nv, seeded, [rng.unit() for _ in range(nv)], [-0.5, 1e-7, 1e16, INF] + [0.25] * (nv - 4)]
    for o in occ_samples:
        m.row("receptor::ReceptorOccupancies::to_json", "A", [f(x) for x in o], [g.s(rc_fields_json(occ_names, o))])
        v = rc_occ_value(o)
        m.row("receptor::ReceptorOccupancies::debug", "A", [f(x) for x in o],
              [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    for doc in rc_state_docs(edge):
        out = rc_try(lambda x: serde_struct(x, RS_FIELDS), doc)
        m.row("receptor::ReceptorState::from_json", "A", [g.sb(doc)],
              [g.err("Deserialize")] if out is None else [f(x) for x in out])
    for doc in rc_occ_docs(occ_samples, occ_names):
        out = rc_try(lambda x: serde_struct(x, occ_names), doc)
        m.row("receptor::ReceptorOccupancies::from_json", "A", [g.sb(doc)],
              [g.err("Deserialize")] if out is None else [f(x) for x in out])
    receptor_map_rows(m, rng)
    return m


def rc_state_docs(states):
    """ReceptorState documents: 2.0's own, a 1.x save in f32 text, the sequence form, and serde's refusals."""
    docs = [rc_fields_json(RS_FIELDS, st).encode() for st in states[:5]]
    obj = json.loads(docs[0])
    docs.append(b'{"availability":0.87654322,"baseline":1.0,"occupancy_ema":0.016666668,"tau_turnover":604800.0,'
                b'"k_des":0.000002,"k_up":0.000001}')
    docs.append(b'{"availability":1,"baseline":1,"occupancy_ema":0,"tau_turnover":604800,"k_des":2e-6,"k_up":1E-6}')
    docs.append(b'{"k_up":1e-6,"k_des":2e-6,"tau_turnover":604800.0,"occupancy_ema":-0.0,"baseline":1.0,'
                b'"availability":1.0,"extra":{"a":[1,null]}}')
    for n in (5, 6, 7):
        docs.append(json.dumps((list(obj.values()) + [0.5])[:n], separators=(",", ":")).encode())
    for drop in ("availability", "occupancy_ema", "k_up"):
        docs.append(json.dumps({k: x for k, x in obj.items() if k != drop}, separators=(",", ":")).encode())
    full = docs[0].decode()
    docs.append(full.replace('"k_des":', '"k_des":null,"x":', 1).replace('"x":', '"k_des2":', 1).encode())
    docs.append(full.replace('"baseline":1.0', '"baseline":null').encode())
    docs.append(full.replace('"baseline":1.0', '"baseline":"1.0"').encode())
    docs.append(full.replace('"baseline":1.0', '"baseline":1.0,"baseline":1.0').encode())
    docs.append(full.replace('"baseline":1.0', '"baseline":1e400').encode())
    docs += [b"{}", b"[]", b"null", b'"ReceptorState"', b"[1,1,0,604800,2e-6,null]"]
    return docs


def rc_occ_docs(samples, names):
    """ReceptorOccupancies documents: 2.0's own, the sequence form of 18 to 20, and serde's refusals (no field has a
    default: every one is required)."""
    docs = [rc_fields_json(names, o).encode() for o in samples[:3] if all(math.isfinite(x) for x in o)]
    obj = json.loads(docs[0])
    for n in (18, 19, 20):
        docs.append(json.dumps((list(obj.values()) + [0.5])[:n], separators=(",", ":")).encode())
    for drop in ("ht1a", "gaba_a", "h1"):
        docs.append(json.dumps({k: x for k, x in obj.items() if k != drop}, separators=(",", ":")).encode())
    full = docs[0].decode()
    docs.append(full.replace('"d2":0.0', '"d2":0.25,"d3":7').encode())
    docs.append(full.replace('"d2":0.0', '"d2":null').encode())
    docs.append(full.replace('"d2":0.0', '"d2":-0.0').encode())
    docs.append(full.replace('"d2":0.0', '"d2":0.30000001').encode())
    docs += [b"{}", b"[]", b"null"]
    return docs


# ── ReceptorMap (M2a part 3) ──

@functools.lru_cache(maxsize=None)
def rc_map_fields():
    """ReceptorMap's fields: ReceptorSubtype's variants in order, as ReceptorOccupancies' are, with `get` and
    `get_mut` mapping each variant to its own field (checked)."""
    src = rs.module_src("receptor")
    names = rs.struct_names(src, "ReceptorMap")
    if names != [snake(v) for v in rc_subtypes()]:
        raise SystemExit("gen: ReceptorMap's fields are not ReceptorSubtype's variants in order")
    imp = rs.block(src, r"impl ReceptorMap \{")
    for fn, pat in (("get", r"ReceptorSubtype::(\w+) => &self\.(\w+)"),
                    ("get_mut", r"ReceptorSubtype::(\w+) => &mut self\.(\w+)")):
        if re.findall(pat, rs.fn_body(imp, fn)) != [(v, snake(v)) for v in rc_subtypes()]:
            raise SystemExit(f"gen: ReceptorMap::{fn} does not map each variant to its own field")
    return names


@functools.lru_cache(maxsize=None)
def rc_map_serde_defaults():
    """{field: default fn} of ReceptorMap's `#[serde(default = "fn")]` fields."""
    body = rs.block(rs.module_src("receptor"), r"pub struct ReceptorMap\b[^{;]*\{")
    return dict((f, fn) for fn, f in re.findall(r'#\[serde\(default = "(\w+)"\)\]\s*pub (\w+):', body))


@functools.lru_cache(maxsize=None)
def rc_map_defaults():
    """{field: (baseline, tau_turnover, k_des, k_up)} from ReceptorMap::default()'s `ReceptorState::new` calls, made
    directly or through the field's serde default function (the same function: checked)."""
    src = rs.module_src("receptor")
    serde = rc_map_serde_defaults()
    out = {}
    for fld, text in rs.default_fields(src, "ReceptorMap", rc_map_fields()):
        m = re.fullmatch(r"(\w+)\(\)", text)
        if m:
            if serde.get(fld) != m.group(1):
                raise SystemExit(f"gen: ReceptorMap::default().{fld} calls {m.group(1)}, not its serde default")
            text = " ".join(rs.fn_body(src, m.group(1))[1:-1].split())
        elif fld in serde:
            raise SystemExit(f"gen: ReceptorMap::default().{fld} is not its serde default function")
        m = re.fullmatch(r"ReceptorState::new\(([^,]+), ([^,]+), ([^,]+), ([^,)]+)\)", text)
        if not m:
            raise SystemExit(f"gen: ReceptorMap::default().{fld}: {text}")
        out[fld] = tuple(float(rs.eval_const(a, {})) for a in m.groups())
    return out


def rc_map_const(fld, part):
    return f"MSK_RECEPTOR_MAP_DEFAULT_{fld.upper()}_{part.upper()}"


def rc_map_default_flat():
    """ReceptorMap::default() flattened: 19 states of 6 fields, in declaration order."""
    d = rc_map_defaults()
    out = []
    for fld in rc_map_fields():
        b, tau, kd, ku = d[fld]
        out += [b, b, 0.0, tau, kd, ku]
    return out


def rc_quiescent(s):
    """ReceptorState::is_quiescent."""
    return s[2] == 0.0 and s[0] == s[1]


def rc_map_tick_all(flat, occ, dt):
    """ReceptorMap::tick_all: the flattened map after, or the error. One EMA factor for all 19; a receptor at rest
    with zero occupancy is skipped."""
    err = validate_dt(dt)
    if err:
        return err
    alpha = rc_ema_alpha(dt)
    out = []
    for k in range(len(occ)):
        s = list(flat[6 * k:6 * k + 6])
        if occ[k] != 0.0 or not rc_quiescent(s):
            s = rc_tick_alpha(s, occ[k], dt, alpha)
        out += s
    return out


def rc_map_json(flat):
    return "{" + ",".join(f'"{fld}":' + rc_fields_json(RS_FIELDS, flat[6 * k:6 * k + 6])
                          for k, fld in enumerate(rc_map_fields())) + "}"


def rc_map_value(flat):
    return ("struct", "ReceptorMap", [(fld, rc_state_value(flat[6 * k:6 * k + 6]))
                                      for k, fld in enumerate(rc_map_fields())])


def serde_rc_map(v):
    """serde's derive on a ReceptorMap node: the flattened map, or raises ValueError. The ten fields with
    `#[serde(default = "…")]` take their default when absent (by name) or past a short sequence."""
    names = rc_map_fields()
    serde = rc_map_serde_defaults()
    d = rc_map_default_flat()
    out = []
    if isinstance(v, tuple) and v[0] == "OBJ":
        got = {}
        for k, val in v[1]:
            if not utf8_ok(k):
                raise ValueError("key not UTF-8")
            if k in names:
                if k in got:
                    raise ValueError(f"duplicate field {k}")
                got[k] = val
        for k, fld in enumerate(names):
            if fld in got:
                out += serde_struct(got[fld], RS_FIELDS)
            elif fld in serde:
                out += d[6 * k:6 * k + 6]
            else:
                raise ValueError(f"missing field {fld}")
        return out
    if isinstance(v, list):
        if len(v) > len(names):
            raise ValueError("trailing elements")
        for k, fld in enumerate(names):
            if k < len(v):
                out += serde_struct(v[k], RS_FIELDS)
            elif fld in serde:
                out += d[6 * k:6 * k + 6]
            else:
                raise ValueError("short sequence")
        return out
    raise ValueError("not a struct")


def receptor_map_rows(m, rng):
    """ReceptorMap (M2a part 3): the Default, get / get_mut, is_quiescent, tick_all (class C) and trajectories
    (class T), the documents and the Debug text."""
    vs = rc_subtypes()
    nv = len(vs)
    dflt = rc_map_default_flat()
    m.row("receptor::ReceptorMap::default", "A", [], [f(x) for x in dflt])

    def seeded():
        flat = list(dflt)
        for k in range(nv):
            if rng.unit() < 0.7:
                flat[6 * k] = rng.uniform(0.3, 1.5)
                flat[6 * k + 2] = rng.uniform(-1.0, 1.0)
        return flat

    maps = [dflt] + [seeded() for _ in range(5)]
    sm = maps[1]
    for k, v in enumerate(vs):
        for fn in ("get", "get_mut"):
            m.row(f"receptor::ReceptorMap::{fn}", "A", [f(x) for x in sm] + [g.e("ReceptorSubtype", v), i(k)],
                  [f(x) for x in sm[6 * k:6 * k + 6]])
    m.row("receptor::ReceptorMap::is_quiescent", "A", [f(x) for x in dflt], [g.b(True)])
    for k in range(nv):
        b = dflt[6 * k]
        for at, x in ((2, 1e-300), (2, -0.0), (2, NAN), (0, next_down(b)), (0, next_up(b)), (1, 0.5)):
            flat = list(dflt)
            flat[6 * k + at] = x
            m.row("receptor::ReceptorMap::is_quiescent", "A", [f(y) for y in flat],
                  [g.b(all(rc_quiescent(flat[6 * j:6 * j + 6]) for j in range(nv)))])
    bench_occ = [0.0] * nv
    for name, x in (("D1", 0.4), ("D2", -0.3), ("GabaA", 0.6), ("Ht2a", 0.2), ("MuOpioid", 0.5)):
        bench_occ[vs.index(name)] = x
    test_occ = [0.0] * nv
    test_occ[vs.index("GabaA")] = 0.8
    edge_occ = [-0.0, NAN, 1.5, -2.0, 1e-300] + [0.0] * (nv - 5)
    occs = [[0.0] * nv, bench_occ, test_occ, edge_occ, [rng.uniform(-1.0, 1.0) for _ in range(nv)],
            [rng.unit() if rng.unit() < 0.3 else 0.0 for _ in range(nv)]]
    dts = [0.0, -0.0, 0.016, 1.0, 60.0, 3600.0, 86400.0, 604800.0, -1.0, NAN, INF]
    for flat in maps:
        for occ in occs:
            for dt in dts:
                out = rc_map_tick_all(flat, occ, dt)
                m.row("receptor::ReceptorMap::tick_all", "C", [f(x) for x in flat + occ] + [f(dt)],
                      [g.err(out)] if isinstance(out, str) else [f(x) for x in out])
    # Trajectories (class T): receptor.rs's test_receptor_map_tick_all at 1 min steps, the bench's occupancies at
    # its 1 s step, and a perturbed map recovering at zero occupancy.
    for flat, occ, dt, n in ((dflt, test_occ, 60.0, 1440), (dflt, bench_occ, 1.0, 3600),
                             (maps[2], [0.0] * nv, 600.0, 432)):
        cur = flat
        for _ in range(n):
            cur = rc_map_tick_all(cur, occ, dt)
        m.row("receptor::ReceptorMap::tick_all_n", "T", [f(x) for x in flat + occ] + [f(dt), i(n)],
              [f(x) for x in cur])
    for flat in maps[:3]:
        m.row("receptor::ReceptorMap::to_json", "A", [f(x) for x in flat], [g.s(rc_map_json(flat))])
        val = rc_map_value(flat)
        m.row("receptor::ReceptorMap::debug", "A", [f(x) for x in flat],
              [g.s(rs.debug_render(val, False)), g.s(rs.debug_render(val, True))])
    for doc in rc_map_docs(maps):
        out = rc_try(serde_rc_map, doc)
        m.row("receptor::ReceptorMap::from_json", "A", [g.sb(doc)],
              [g.err("Deserialize")] if out is None else [f(x) for x in out])


def rc_map_docs(maps):
    """ReceptorMap documents: 2.0's own, a 1.x save without the ten later receptors and in f32 text, sequence forms
    of 8 to 20 entries, and serde's refusals."""
    docs = [rc_map_json(flat).encode() for flat in maps[:2]]
    obj = json.loads(docs[0])
    serde = rc_map_serde_defaults()

    def dump(x):
        return json.dumps(x, separators=(",", ":")).encode()

    one_x = {k: x for k, x in obj.items() if k not in serde}
    one_x["d2"] = {"availability": 0.87654322, "baseline": 1.0, "occupancy_ema": 0.016666668,
                   "tau_turnover": 1209600.0, "k_des": 0.0000015, "k_up": 0.0000008}
    docs.append(dump(one_x))
    for drop in (["h1"], ["cb1"], ["ht1a"], ["gaba_b"], ["cb1", "ox2", "nicotinic_a7"]):
        docs.append(dump({k: x for k, x in obj.items() if k not in drop}))
    seq = [list(x.values()) for x in obj.values()]
    for n in (8, 9, 10, 18, 19, 20):
        docs.append(dump((seq + [seq[0]])[:n]))
    docs.append(dump([obj[k] for k in list(obj)[:12]]))
    bad = dict(obj)
    bad["nmda"] = None
    docs.append(dump(bad))
    bad2 = dict(obj)
    bad2["d1"] = {k: x for k, x in obj["d1"].items() if k != "k_up"}
    docs.append(dump(bad2))
    bad3 = dict(obj)
    bad3["beta"] = list(obj["beta"].values())[:5]
    docs.append(dump(bad3))
    full = docs[0].decode()
    docs.append(full.replace('"d1":', '"d1":{"availability":1.0},"d1":', 1).encode())
    docs.append(full.replace('"ht1a":', '"brain":{"ht1a":[1,2]},"ht1a":', 1).encode())
    docs += [b"{}", b"[]", b"null", b'"ReceptorMap"']
    return docs


# ── pharmacology (M2b) ──
#
# pharmacology.rs read as text. Part 1: `hill_equation`, DrugMechanism, ReceptorBinding and TransporterBinding, the
# private Absorption (its four kinds, `relative_concentration`, and the `solve_rate_ratio` Newton solve, transcribed
# with its iteration count, as probe P4 did), and the private TransmitterTarget maps with `mean_availability`. Binary64
# (D1), `exp`, `ln` and `pow` correctly rounded (MPFR), in the source's operation order.

LN_2 = float.fromhex("0x1.62e42fefa39efp-1")  # core::f64::consts::LN_2: D1 makes f32's LN_2 the f64 constant


def ph_src():
    return rs.module_src("pharmacology")


@functools.lru_cache(maxsize=None)
def ph_enum(name):
    """The variants of pharmacology.rs's (pub or private) `enum <name>`, in declaration order."""
    body = rs.block(ph_src(), rf"(?:pub )?enum {name}\b[^{{]*\{{")
    return re.findall(r"^\s*([A-Z]\w*)\b", body[1:-1], re.M)


@functools.lru_cache(maxsize=None)
def ph_absorption_kinds():
    """Absorption's variants and each one's fields: [(name, [field, ...])], in declaration order."""
    body = rs.block(ph_src(), r"enum Absorption\b[^{]*\{")
    return [(n, re.findall(r"(\w+):", fs)) for n, fs in re.findall(r"^\s*([A-Z]\w*)\s*\{([^}]*)\}", body[1:-1], re.M)]


@functools.lru_cache(maxsize=None)
def ph_targets():
    """TransmitterTarget's variants: the neurotransmitter profile's twelve transmitters in order, as transmitter_mut
    maps them (checked), so a target indexes the profile's transmitter table."""
    vs = ph_enum("TransmitterTarget")
    if [snake(v) for v in vs] != NT_TRANSMITTERS:
        raise SystemExit("gen: TransmitterTarget is not the profile's transmitters in order")
    arms = re.findall(r"TransmitterTarget::(\w+) => &mut nt\.(\w+)", rs.fn_body(ph_src(), "transmitter_mut"))
    if arms != [(v, snake(v)) for v in vs]:
        raise SystemExit("gen: transmitter_mut does not map each target to its own transmitter")
    return vs


@functools.lru_cache(maxsize=None)
def ph_receptor_transmitter():
    """receptor_to_transmitter as a table: each ReceptorSubtype's target index, in subtype order."""
    targets = ph_targets()
    out = {}
    body = rs.fn_body(ph_src(), "receptor_to_transmitter")
    for lhs, tgt in re.findall(r"((?:ReceptorSubtype::\w+\s*\|?\s*)+)=>\s*\{?\s*TransmitterTarget::(\w+)", body):
        for v in re.findall(r"ReceptorSubtype::(\w+)", lhs):
            if v in out:
                raise SystemExit(f"gen: receptor_to_transmitter maps {v} twice")
            out[v] = targets.index(tgt)
    if sorted(out) != sorted(rc_subtypes()):
        raise SystemExit("gen: receptor_to_transmitter does not cover ReceptorSubtype")
    return [out[v] for v in rc_subtypes()]


@functools.lru_cache(maxsize=None)
def ph_transmitter_receptors():
    """transmitter_receptors as lists: each target's receptor subtypes (by value), [] where the source's `_` arm
    gives none."""
    targets = ph_targets()
    vs = rc_subtypes()
    body = rs.fn_body(ph_src(), "transmitter_receptors")
    if not re.search(r"_ => &\[\]", body):
        raise SystemExit("gen: transmitter_receptors has no empty `_` arm")
    out = [[] for _ in targets]
    for tgt, lst in re.findall(r"TransmitterTarget::(\w+) => &\[([^\]]*)\]", body):
        out[targets.index(tgt)] = [vs.index(v) for v in re.findall(r"ReceptorSubtype::(\w+)", lst)]
    return out


@functools.lru_cache(maxsize=None)
def ph_transporter_transmitter():
    """transporter_to_transmitter as a table, in TransporterType order."""
    targets = ph_targets()
    arms = dict(re.findall(r"TransporterType::(\w+) => TransmitterTarget::(\w+)",
                           rs.fn_body(ph_src(), "transporter_to_transmitter")))
    ts = rc_enum("TransporterType")
    if sorted(arms) != sorted(ts):
        raise SystemExit("gen: transporter_to_transmitter does not cover TransporterType")
    return [targets.index(arms[t]) for t in ts]


def ph_hill(c, ec50, n, emax):
    """hill_equation: emax / (1 + (ec50/c)^n), 0 unless c > 0 and ec50 > 0."""
    if not (c > 0.0 and ec50 > 0.0):
        return 0.0
    return fdiv(emax, 1.0 + mpfr_ref.pow(fdiv(ec50, c), n))


def ph_solve(x):
    """solve_rate_ratio: (r, the number of loop entries, at most 30)."""
    two_x = fdiv(2.0, x)
    r = two_x * rmax(mpfr_ref.log(two_x), 1.0)
    k = 0
    while k < 30:
        k += 1
        fv = mpfr_ref.log(r) - x * (r - 1.0)
        fp = fdiv(1.0, r) - x
        if fp >= 0.0:
            break
        nxt = r - fdiv(fv, fp)
        if nxt != nxt or nxt <= 1.0:
            break
        done = abs(nxt - r) <= 1e-6 * r
        r = nxt
        if done:
            break
    return r, k


def ph_absorption(tmax, half_life):
    """Absorption::new: (kind, a, b, c): 0 Bateman (ka, ke, norm), 1 Coincident (tmax), 2 Instant (ke),
    3 RampThenGone (tmax); the port's unused payload words are 0.0."""
    if not (half_life > 0.0 and math.isfinite(half_life)):
        return (3, tmax, 0.0, 0.0)
    ke = fdiv(LN_2, half_life)
    if not (tmax > 0.0 and math.isfinite(tmax)):
        return (2, ke, 0.0, 0.0)
    x = ke * tmax
    if x >= 0.98:
        return (1, fdiv(1.0, ke), 0.0, 0.0)
    r, _ = ph_solve(x)
    ka = r * ke
    peak = mpfr_ref.exp(-ke * tmax) - mpfr_ref.exp(-ka * tmax)
    if peak > 0.0 and math.isfinite(peak):
        return (0, ka, ke, fdiv(1.0, peak))
    return (1, fdiv(1.0, ke), 0.0, 0.0)


def ph_rel_conc(ab, t):
    """Absorption::relative_concentration: in 0..=1, 0 for a non-finite value."""
    kind, a, b, c = ab
    if kind == 0:
        v = c * (mpfr_ref.exp(-b * t) - mpfr_ref.exp(-a * t))
    elif kind == 1:
        x = fdiv(t, a)
        v = x * mpfr_ref.exp(1.0 - x)
    elif kind == 2:
        v = mpfr_ref.exp(-a * t)
    elif t < a:
        v = fdiv(t, a)
    elif t <= a:
        v = 1.0
    else:
        v = 0.0
    return rclamp(v, 0.0, 1.0) if math.isfinite(v) else 0.0


def ph_absorption_value(ab):
    name, fields = ph_absorption_kinds()[ab[0]]
    return ("struct", name, [(fl, ("f64", x)) for fl, x in zip(fields, ab[1:])])


def ph_mean_availability(map_flat, target):
    """mean_availability: the mean of the target's receptors' availability (an f32 `sum`, folded from -0.0 as std
    folds a float sum), 1.0 with none."""
    subs = ph_transmitter_receptors()[target]
    if not subs:
        return 1.0
    s = -0.0
    for sub in subs:
        s = s + map_flat[6 * sub]
    return fdiv(s, float(len(subs)))


@functools.lru_cache(maxsize=None)
def ph_rb_fields():
    return rs.struct_names(ph_src(), "ReceptorBinding")


@functools.lru_cache(maxsize=None)
def ph_tb_fields():
    return rs.struct_names(ph_src(), "TransporterBinding")


def ph_rb_json(rb):
    """A ReceptorBinding [receptor, ec50, hill_coeff, emax, mechanism] as serde_json writes it."""
    vs, ms = rc_subtypes(), ph_enum("DrugMechanism")
    vals = [f'"{vs[rb[0]]}"', rs.json_f64(rb[1]), rs.json_f64(rb[2]), rs.json_f64(rb[3]), f'"{ms[rb[4]]}"']
    return "{" + ",".join(f'"{k}":{v}' for k, v in zip(ph_rb_fields(), vals)) + "}"


def ph_tb_json(tb):
    ts = rc_enum("TransporterType")
    vals = [f'"{ts[tb[0]]}"'] + [rs.json_f64(x) for x in tb[1:]]
    return "{" + ",".join(f'"{k}":{v}' for k, v in zip(ph_tb_fields(), vals)) + "}"


def ph_rb_value(rb):
    vs, ms = rc_subtypes(), ph_enum("DrugMechanism")
    vals = [("unit", vs[rb[0]]), ("f64", rb[1]), ("f64", rb[2]), ("f64", rb[3]), ("unit", ms[rb[4]])]
    return ("struct", "ReceptorBinding", list(zip(ph_rb_fields(), vals)))


def ph_tb_value(tb):
    vals = [("unit", rc_enum("TransporterType")[tb[0]])] + [("f64", x) for x in tb[1:]]
    return ("struct", "TransporterBinding", list(zip(ph_tb_fields(), vals)))


def serde_mixed(v, spec):
    """serde's derive on a struct of (name, reader) fields, none with a default: by name from an object, or by
    position from an array of exactly that many elements."""
    names = [n for n, _ in spec]
    if isinstance(v, tuple) and v[0] == "OBJ":
        got = {}
        for k, val in v[1]:
            if not utf8_ok(k):
                raise ValueError("key not UTF-8")
            if k in names:
                if k in got:
                    raise ValueError(f"duplicate field {k}")
                got[k] = val
        return [rd(got[n]) if n in got else rd(MISSING) for n, rd in spec]
    if isinstance(v, list) and len(v) == len(spec):
        return [rd(x) for (_, rd), x in zip(spec, v)]
    raise ValueError("not a struct")


class _Missing:
    pass


MISSING = _Missing()


def ph_reader(kind):
    def rd(x):
        if x is MISSING:
            raise ValueError("missing field")
        if kind == "f64":
            return serde_f64(x)
        return serde_unit(x, kind)
    return rd


def serde_rb(v):
    return serde_mixed(v, list(zip(ph_rb_fields(), [ph_reader(rc_subtypes())] + [ph_reader("f64")] * 3
                                   + [ph_reader(ph_enum("DrugMechanism"))])))


def serde_tb(v):
    return serde_mixed(v, list(zip(ph_tb_fields(), [ph_reader(rc_enum("TransporterType"))] + [ph_reader("f64")] * 3)))


def pharmacology_data():
    """src/pharmacology_data.cyr: pharmacology.rs's name lists and the tables of its private maps, from the source."""
    out = ["# mastishk — pharmacology data: names and maps, read from pharmacology.rs", "#",
           "# GENERATED by scripts/oracle/gen.py from mastishk 1.3.0's source (rust-old/, read as text). Do not edit.",
           f"# Regenerate: {REGENERATE}", "#",
           "# Name lists are NUL-separated in declaration order, as tables of a string literal's bytes (little-endian",
           "# words), as src/receptor_data.cyr's are. The maps are the private `match` functions' arms as tables, each",
           "# indexed by its argument's value. tests/golden/pharmacology.tsv pins every entry.", ""]
    out += cyr_names("_MSK_DRUG_MECHANISM_NAMES", ph_enum("DrugMechanism"), "Rust: DrugMechanism's variants")
    out += cyr_names("_MSK_RECEPTOR_BINDING_FIELDS", ph_rb_fields(), "Rust: ReceptorBinding's fields")
    out += cyr_names("_MSK_TRANSPORTER_BINDING_FIELDS", ph_tb_fields(), "Rust: TransporterBinding's fields")
    out += cyr_names("_MSK_DRUG_PROFILE_FIELDS", ph_dp_fields(), "Rust: DrugProfile's fields")
    out += cyr_names("_MSK_ACTIVE_DRUG_FIELDS", ph_ad_fields(), "Rust: ActiveDrug's fields")
    out += cyr_names("_MSK_PHARMACOLOGY_STATE_FIELDS", [n for n, _ in ph_struct_fields("PharmacologyState")],
                     "Rust: PharmacologyState's fields")
    out += cyr_names("_MSK_PHARMACOLOGY_STATE_KEYS", [k for _, k, _ in ph_serde_fields("PharmacologyState")],
                     "Rust: PharmacologyState's serde keys")
    out += cyr_names("_MSK_APPLIED_DRUG_EFFECTS_FIELDS", [n for n, _ in ph_struct_fields("AppliedDrugEffects")],
                     "Rust: AppliedDrugEffects' fields")
    snap = [n for n, _ in ph_struct_fields("ClearanceRateSnapshot")]
    if snap != NT_TRANSMITTERS:
        raise SystemExit("gen: ClearanceRateSnapshot's fields are not the profile's transmitters in order")
    out += cyr_names("_MSK_CLEARANCE_SNAPSHOT_FIELDS", snap, "Rust: ClearanceRateSnapshot's fields")
    kinds = ph_absorption_kinds()
    out += cyr_names("_MSK_ABSORPTION_NAMES", [n for n, _ in kinds], "Rust: the private Absorption's variants")
    for n, fields in kinds:
        out += cyr_names(f"_MSK_ABSORPTION_{snake(n).upper()}_FIELDS", fields, f"Rust: Absorption::{n}'s fields")
    rt = ph_receptor_transmitter()
    out += ["# Rust: receptor_to_transmitter, each ReceptorSubtype's TransmitterTarget (the profile's transmitter index).",
            f"var _MSK_RECEPTOR_TRANSMITTER: i64[{len(rt)}] = {{ {', '.join(map(str, rt))} }};", ""]
    tr = ph_transmitter_receptors()
    width = max(len(x) for x in tr)
    out += ["# Rust: transmitter_receptors, each TransmitterTarget's receptor count, then its subtypes in rows of "
            f"{width}.",
            f"var _MSK_TRANSMITTER_RECEPTOR_COUNT: i64[{len(tr)}] = {{ {', '.join(str(len(x)) for x in tr)} }};",
            f"var _MSK_TRANSMITTER_RECEPTORS: i64[{len(tr) * width}] = {{",
            "    " + ", ".join(str(v) for x in tr for v in x + [0] * (width - len(x))), "};",
            f"const _MSK_TRANSMITTER_RECEPTORS_WIDTH = {width};", ""]
    tt = ph_transporter_transmitter()
    out += ["# Rust: transporter_to_transmitter, each TransporterType's TransmitterTarget.",
            f"var _MSK_TRANSPORTER_TRANSMITTER: i64[{len(tt)}] = {{ {', '.join(map(str, tt))} }};", ""]
    out += ["# The six DrugProfile presets, from `impl DrugProfile`'s constructors: each name, half-life and Tmax",
            "# (seconds), and each binding's fields (an enum as its member). D1: every f32 literal is the nearest f64 of",
            "# its decimal text.", ""]
    vs, ts, ms = rc_subtypes(), rc_enum("TransporterType"), ph_enum("DrugMechanism")
    for fn, pr in ph_presets():
        P = f"MSK_DRUG_PROFILE_{fn.upper()}"
        out += [f"# Rust: DrugProfile::{fn}()", f'var {P}_NAME = "{pr["name"]}";',
                f"const {P}_HALF_LIFE = {cyr_value(pr['hl'])};", f"const {P}_ONSET_DELAY = {cyr_value(pr['od'])};"]
        for k, rb in enumerate(pr["rb"]):
            out += [f"const {P}_RB{k}_RECEPTOR = MSK_RECEPTOR_SUBTYPE_{snake(vs[rb[0]]).upper()};",
                    f"const {P}_RB{k}_EC50 = {cyr_value(rb[1])};", f"const {P}_RB{k}_HILL_COEFF = {cyr_value(rb[2])};",
                    f"const {P}_RB{k}_EMAX = {cyr_value(rb[3])};",
                    f"const {P}_RB{k}_MECHANISM = MSK_DRUG_MECHANISM_{snake(ms[rb[4]]).upper()};"]
        for k, tb in enumerate(pr["tb"]):
            out += [f"const {P}_TB{k}_TRANSPORTER = MSK_TRANSPORTER_TYPE_{ts[tb[0]].upper()};",
                    f"const {P}_TB{k}_EC50 = {cyr_value(tb[1])};", f"const {P}_TB{k}_HILL_COEFF = {cyr_value(tb[2])};",
                    f"const {P}_TB{k}_EMAX = {cyr_value(tb[3])};"]
        out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def pharmacology_rows():
    """pharmacology.rs (M2b part 1): hill_equation, DrugMechanism, ReceptorBinding and TransporterBinding (serde,
    Debug), the private Absorption (new, relative_concentration, solve_rate_ratio with its iteration count, Debug)
    and the private TransmitterTarget maps with mean_availability. Class C where `exp`, `ln` or `pow` runs, A
    elsewhere."""
    m = g.Module("pharmacology")
    rng = Rng(0x70686131)  # "pha1"
    vs = rc_subtypes()
    ts = rc_enum("TransporterType")
    ms = ph_enum("DrugMechanism")
    # hill_equation: the guard's edges, the overflow the source's form avoids, the tests' cases, seeded values.
    cs = [0.0, -0.0, SUB, 1e-300, 0.05, 0.3, 0.5, 1.0, 2.0, 10.0, 1e30, MAX, INF, -0.5, NAN]
    ec50s = [0.0, 0.08, 0.1, 0.5, 1e-300, INF, -0.1, NAN]
    ns = [0.0, 1.0, 1.5, 4.0, -1.0, 0.5, NAN]
    for c in cs:
        for ec in ec50s:
            for n in ns:
                for emax in (1.0, 0.9):
                    m.row("pharmacology::hill_equation", "C", [f(c), f(ec), f(n), f(emax)], [f(ph_hill(c, ec, n, emax))])
    for _ in range(300):
        c, ec = rng.log_uniform(-4, 1), rng.log_uniform(-3, 0)
        n, emax = rng.uniform(0.5, 4.0), rng.unit()
        m.row("pharmacology::hill_equation", "C", [f(c), f(ec), f(n), f(emax)], [f(ph_hill(c, ec, n, emax))])
    # The enums and the binding structs.
    for k, v in enumerate(ms):
        m.row("pharmacology::DrugMechanism::debug", "A", [g.e("DrugMechanism", v), i(k)], [g.s(v), g.s(v)])
        m.row("pharmacology::DrugMechanism::to_json", "A", [g.e("DrugMechanism", v), i(k)], [g.s(f'"{v}"')])
    for doc in rc_unit_docs(ms):
        k = rc_try(lambda x: serde_unit(x, ms), doc)
        m.row("pharmacology::DrugMechanism::from_json", "A", [g.sb(doc)], [g.err("Deserialize") if k is None else i(k)])
    rbs = [[7, 0.15, 1.2, 0.8, 2], [2, 0.15, 1.5, 0.6, 5], [4, 0.045, 1.5, 0.6, 5], [3, 0.2, 1.0, 0.9, 0],
           [18, -0.0, NAN, INF, 1], [16, 1e-7, 1e16, SUB, 4], [10, 0.3, 2.0, 0.5, 3]]
    tbs = [[0, 0.1, 1.5, 0.85], [1, 0.12, 1.5, 0.85], [2, 0.085, 1.3, 0.75], [0, -0.0, NAN, 1e-300]]

    def rb_in(rb):
        return [g.e("ReceptorSubtype", vs[rb[0]]), i(rb[0]), f(rb[1]), f(rb[2]), f(rb[3]),
                g.e("DrugMechanism", ms[rb[4]]), i(rb[4])]

    def tb_in(tb):
        return [g.e("TransporterType", ts[tb[0]]), i(tb[0])] + [f(x) for x in tb[1:]]

    for rb in rbs:
        m.row("pharmacology::ReceptorBinding::to_json", "A", rb_in(rb), [g.s(ph_rb_json(rb))])
        val = ph_rb_value(rb)
        m.row("pharmacology::ReceptorBinding::debug", "A", rb_in(rb),
              [g.s(rs.debug_render(val, False)), g.s(rs.debug_render(val, True))])
    for tb in tbs:
        m.row("pharmacology::TransporterBinding::to_json", "A", tb_in(tb), [g.s(ph_tb_json(tb))])
        val = ph_tb_value(tb)
        m.row("pharmacology::TransporterBinding::debug", "A", tb_in(tb),
              [g.s(rs.debug_render(val, False)), g.s(rs.debug_render(val, True))])
    rb_docs = [ph_rb_json(rb).encode() for rb in rbs if all(math.isfinite(x) for x in rb[1:4])]
    rb_docs += [b'["GabaA",0.15,1.2,0.8,"PositiveAllostericModulator"]', b'["GabaA",0.15,1.2,0.8]',
                b'{"receptor":"GabaA","ec50":0.15,"hill_coeff":1.2,"emax":0.8}',
                b'{"receptor":"gabaA","ec50":0.15,"hill_coeff":1.2,"emax":0.8,"mechanism":"Agonist"}',
                b'{"receptor":{"D2":null},"ec50":0.2,"hill_coeff":1,"emax":0.9,"mechanism":{"Antagonist":null}}',
                b'{"mechanism":"Releaser","emax":0.60000002,"hill_coeff":1.5,"ec50":0.045,"receptor":"Alpha1","x":1}',
                b'{"receptor":7,"ec50":0.15,"hill_coeff":1.2,"emax":0.8,"mechanism":"Agonist"}',
                b'{"receptor":"GabaA","ec50":null,"hill_coeff":1.2,"emax":0.8,"mechanism":"Agonist"}',
                b'{"receptor":"GabaA","ec50":0.1,"ec50":0.2,"hill_coeff":1.2,"emax":0.8,"mechanism":"Agonist"}',
                b"{}", b"[]", b"null"]
    for doc in rb_docs:
        out = rc_try(serde_rb, doc)
        m.row("pharmacology::ReceptorBinding::from_json", "A", [g.sb(doc)],
              [g.err("Deserialize")] if out is None else [i(out[0]), f(out[1]), f(out[2]), f(out[3]), i(out[4])])
    tb_docs = [ph_tb_json(tb).encode() for tb in tbs if all(math.isfinite(x) for x in tb[1:])]
    tb_docs += [b'["Dat",0.12,1.5,0.85]', b'["Dat",0.12,1.5]', b'{"transporter":"Sert","ec50":0.1,"hill_coeff":1.5}',
                b'{"transporter":"SERT","ec50":0.1,"hill_coeff":1.5,"emax":0.85}',
                b'{"transporter":{"Net":null},"ec50":0.1,"hill_coeff":1.3,"emax":0.7,"extra":[]}',
                b'{"transporter":"Net","ec50":"0.1","hill_coeff":1.3,"emax":0.7}', b"{}", b'"Sert"']
    for doc in tb_docs:
        out = rc_try(serde_tb, doc)
        m.row("pharmacology::TransporterBinding::from_json", "A", [g.sb(doc)],
              [g.err("Deserialize")] if out is None else [i(out[0])] + [f(x) for x in out[1:]])
    # solve_rate_ratio: P4's edges and seeded families, the iteration count with the root.
    xs = [0.0, -0.0, 0.5, 0.98, 0.99, 0.999999, 1.0, 1.5, -1.0, 0.000001, 0.1, 0.25, 0.75, 0.9, 0.0000000001, 2.0,
          NAN, INF, 1e-4, 0.035, 0.0945, 0.46, 0.97, next_down(0.98), SUB, MAX]
    xs += [rng.unit() for _ in range(150)] + [rng.log_uniform(-9, -1) for _ in range(60)]
    xs += [1.0 - rng.log_uniform(-12, -1) for _ in range(60)] + [rng.uniform(0.98, 1.0) for _ in range(30)]
    for x in xs:
        r, k = ph_solve(x)
        m.row("pharmacology::solve_rate_ratio", "C", [f(x)], [f(r), i(k)])
    # Absorption::new over every branch, then relative_concentration across each kind's time course.
    pairs = [(21600.0, 432000.0), (21600.0, 93600.0), (4500.0, 172800.0), (5400.0, 39600.0), (10800.0, 36000.0),
             (7200.0, 10800.0), (10.0, 100.0), (60.0, 600.0), (10000.0, 3600.0), (0.0, 3600.0), (-0.0, 3600.0),
             (100.0, 0.0), (NAN, 10.0), (1.0, 1.0), (21600.0, NAN), (21600.0, INF), (INF, 3600.0), (-5.0, 3600.0),
             (3600.0, -1.0), (SUB, 3600.0), (3600.0, SUB), (MAX, MAX), (1e-300, 1e300), (5000.0, 5000.0 / 0.98 * LN_2),
             (0.98 * 3600.0 / LN_2, 3600.0), (100.0, 1e300)]
    pairs += [(rng.log_uniform(0, 5), rng.log_uniform(1, 6)) for _ in range(40)]
    for tmax, hl in pairs:
        ab = ph_absorption(tmax, hl)
        m.row("pharmacology::Absorption::new", "C", [f(tmax), f(hl)], [i(ab[0])] + [f(x) for x in ab[1:]])
        ts_ = [0.0, -0.0, 1.0, 0.5 * tmax, tmax, next_down(tmax), next_up(tmax), 1.1 * tmax, 0.9 * tmax, 3.0 * hl,
               10.0 * hl, 1e9, MAX, INF, -1.0, NAN] if math.isfinite(tmax) and math.isfinite(hl) else [
            0.0, 1.0, 100.0, 1e9, MAX, INF, -1.0, NAN]
        for t in ts_:
            m.row("pharmacology::Absorption::relative_concentration", "C", [f(tmax), f(hl), f(t)],
                  [f(ph_rel_conc(ab, t))])
    for tmax, hl in pairs[:12]:
        ab = ph_absorption(tmax, hl)
        val = ph_absorption_value(ab)
        m.row("pharmacology::Absorption::debug", "A", [f(tmax), f(hl)],
              [g.s(rs.debug_render(val, False)), g.s(rs.debug_render(val, True))])
    # The private maps, and mean_availability over seeded receptor maps.
    targets = ph_targets()
    for k, v in enumerate(vs):
        m.row("pharmacology::receptor_to_transmitter", "A", [g.e("ReceptorSubtype", v), i(k)],
              [i(ph_receptor_transmitter()[k])], targets[ph_receptor_transmitter()[k]])
    for k, tgt in enumerate(targets):
        subs = ph_transmitter_receptors()[k]
        m.row("pharmacology::transmitter_receptors", "A", [g.e("TransmitterTarget", tgt), i(k)],
              [g.v(len(subs))] + [i(s) for s in subs])
    for k, t in enumerate(ts):
        tt = ph_transporter_transmitter()[k]
        m.row("pharmacology::transporter_to_transmitter", "A", [g.e("TransporterType", t), i(k)], [i(tt)],
              targets[tt])
    dflt = rc_map_default_flat()
    zero_map = list(dflt)
    for sub in (0, 1, 15):
        zero_map[6 * sub] = -0.0
    maps = [dflt, zero_map]
    for _ in range(6):
        mp = list(dflt)
        for sub in range(len(vs)):
            mp[6 * sub] = rng.uniform(0.0, 1.5)
        maps.append(mp)
    for mp in maps:
        for k, tgt in enumerate(targets):
            m.row("pharmacology::mean_availability", "A", [f(x) for x in mp] + [g.e("TransmitterTarget", tgt), i(k)],
                  [f(ph_mean_availability(mp, k))])
    drug_rows(m, Rng(0x70686132))  # "pha2"
    pharmacology_state_rows(m)
    pharmacology_state_serde_rows(m)
    return m


# ── pharmacology part 2: DrugProfile, its presets, ActiveDrug, the absorption cache ──

@functools.lru_cache(maxsize=None)
def ph_dp_fields():
    return rs.struct_names(ph_src(), "DrugProfile")


def ph_presets():
    """[(constructor, profile)] from `impl DrugProfile`'s six constructors, in source order. A profile is a dict:
    name, rb (ReceptorBindings as [receptor, ec50, hill_coeff, emax, mechanism]), tb (TransporterBindings as
    [transporter, ec50, hill_coeff, emax]), hl (half_life), od (onset_delay)."""
    imp = rs.block(ph_src(), r"impl DrugProfile \{")
    vs, ts, ms = rc_subtypes(), rc_enum("TransporterType"), ph_enum("DrugMechanism")

    def value(text):
        m = re.fullmatch(r"(ReceptorSubtype|TransporterType|DrugMechanism)::(\w+)", text)
        if m:
            return {"ReceptorSubtype": vs, "TransporterType": ts, "DrugMechanism": ms}[m.group(1)].index(m.group(2))
        return float(rs.eval_const(text, {}))

    def vec(text, ty, names):
        if text == "Vec::new()":
            return []
        m = re.fullmatch(r"vec!\[(.*)\]", text)
        if not m:
            raise SystemExit(f"gen: a preset's {ty} list: {text}")
        out = []
        for body in re.findall(rf"{ty} (\{{[^{{}}]*\}})", m.group(1)):
            fields = rs.struct_fields(body)
            if [k for k, _ in fields] != names:
                raise SystemExit(f"gen: a preset's {ty} fields: {fields}")
            out.append([value(v) for _, v in fields])
        return out

    out = []
    for fn in re.findall(r"pub fn (\w+)\(\) -> Self", imp):
        fields = rs.struct_fields(rs.block(rs.fn_body(imp, fn), r"Self \{"))
        if [k for k, _ in fields] != ph_dp_fields():
            raise SystemExit(f"gen: DrugProfile::{fn}'s fields: {fields}")
        d = dict(fields)
        name = re.fullmatch(r'"([^"\\]*)"\.into\(\)', d["name"])
        out.append((fn, {"name": name.group(1), "rb": vec(d["bindings"], "ReceptorBinding", ph_rb_fields()),
                         "tb": vec(d["transporter_bindings"], "TransporterBinding", ph_tb_fields()),
                         "hl": value(d["half_life"]), "od": value(d["onset_delay"])}))
    return out


@functools.lru_cache(maxsize=None)
def ph_dp_tb_default():
    """1 when DrugProfile's transporter_bindings carries `#[serde(default)]` (an absent list is empty)."""
    body = rs.block(ph_src(), r"pub struct DrugProfile\b[^{;]*\{")
    return re.findall(r"#\[serde\(default\)\]\s*pub (\w+):", body)


def ph_dp_out(p):
    """A profile as row tokens, in and out: its name, each list's length then its entries, half_life, onset_delay."""
    toks = [g.s(p["name"]), g.v(len(p["rb"]))]
    for rb in p["rb"]:
        toks += [i(rb[0]), f(rb[1]), f(rb[2]), f(rb[3]), i(rb[4])]
    toks.append(g.v(len(p["tb"])))
    for tb in p["tb"]:
        toks += [i(tb[0]), f(tb[1]), f(tb[2]), f(tb[3])]
    return toks + [f(p["hl"]), f(p["od"])]


def ph_dp_json(p):
    rbs = ",".join(ph_rb_json(rb) for rb in p["rb"])
    tbs = ",".join(ph_tb_json(tb) for tb in p["tb"])
    vals = [json.dumps(p["name"], ensure_ascii=False), f"[{rbs}]", f"[{tbs}]", rs.json_f64(p["hl"]),
            rs.json_f64(p["od"])]
    return "{" + ",".join(f'"{k}":{v}' for k, v in zip(ph_dp_fields(), vals)) + "}"


def ph_dp_value(p):
    vals = [("str", p["name"]), ("list", [ph_rb_value(rb) for rb in p["rb"]]),
            ("list", [ph_tb_value(tb) for tb in p["tb"]]), ("f64", p["hl"]), ("f64", p["od"])]
    return ("struct", "DrugProfile", list(zip(ph_dp_fields(), vals)))


def serde_dp(v):
    """serde's derive on a DrugProfile node: the profile, or raises ValueError. transporter_bindings carries
    `#[serde(default)]`: absent by name it is empty; in the sequence form it sits before two required fields, so
    only a sequence of exactly five reads."""
    def rd_vec(x, elem):
        if not isinstance(x, list):
            raise ValueError("not a sequence")
        return [elem(e) for e in x]

    readers = [serde_str, lambda x: rd_vec(x, serde_rb), lambda x: rd_vec(x, serde_tb), serde_f64, serde_f64]
    names = ph_dp_fields()
    defaulted = ph_dp_tb_default()
    if isinstance(v, tuple) and v[0] == "OBJ":
        got = {}
        for k, val in v[1]:
            if not utf8_ok(k):
                raise ValueError("key not UTF-8")
            if k in names:
                if k in got:
                    raise ValueError(f"duplicate field {k}")
                got[k] = val
        vals = []
        for n, rd in zip(names, readers):
            if n in got:
                vals.append(rd(got[n]))
            elif n in defaulted:
                vals.append([])
            else:
                raise ValueError(f"missing field {n}")
    elif isinstance(v, list) and len(v) == len(names):
        vals = [rd(x) for rd, x in zip(readers, v)]
    else:
        raise ValueError("not a DrugProfile")
    return {"name": vals[0], "rb": vals[1], "tb": vals[2], "hl": vals[3], "od": vals[4]}


def ph_ad_new(dose):
    """ActiveDrug::new's numbers: (plasma_concentration, time_since_admin, dose); a non-finite dose is 0."""
    return (0.0, 0.0, rclamp(dose, 0.0, 1.0) if math.isfinite(dose) else 0.0)


_PH_ABSORPTION = {}


def ph_absorption_memo(od, hl):
    """ph_absorption, remembered by its arguments' bits (as the port's cache keys them: −0.0 is not 0.0)."""
    key = (bits(od), bits(hl))
    if key not in _PH_ABSORPTION:
        _PH_ABSORPTION[key] = ph_absorption(od, hl)
    return _PH_ABSORPTION[key]


def ph_tick_pk(od, hl, dose, time, dt):
    """ActiveDrug::tick_pk_with at Absorption::new(onset_delay, half_life): (plasma, time) after."""
    t = time + dt
    return dose * ph_rel_conc(ph_absorption_memo(od, hl), t), t


@functools.lru_cache(maxsize=None)
def ph_ad_fields():
    return rs.struct_names(ph_src(), "ActiveDrug")


def ph_ad_json(p, plasma, time, dose):
    vals = [ph_dp_json(p), rs.json_f64(plasma), rs.json_f64(time), rs.json_f64(dose)]
    return "{" + ",".join(f'"{k}":{v}' for k, v in zip(ph_ad_fields(), vals)) + "}"


def ph_ad_value(p, plasma, time, dose):
    vals = [ph_dp_value(p), ("f64", plasma), ("f64", time), ("f64", dose)]
    return ("struct", "ActiveDrug", list(zip(ph_ad_fields(), vals)))


def serde_ad(v):
    spec = [("profile", lambda x: x if x is not MISSING else serde_dp(None)), ("plasma_concentration", ph_reader("f64")),
            ("time_since_admin", ph_reader("f64")), ("dose", ph_reader("f64"))]
    vals = serde_mixed(v, spec)
    return serde_dp(vals[0]), vals[1], vals[2], vals[3]


def ph_cache_run(keys):
    """AbsorptionCache::get over a sequence of (onset_delay, half_life) keys: per get, the entry count after it and
    the profile returned. Keys compare by their bits; a miss on a full cache (32) clears it first."""
    entries, out = [], []
    for od, hl in keys:
        key = (bits(od), bits(hl))
        hit = [ab for k, ab in entries if k == key]
        if hit:
            ab = hit[0]
        else:
            ab = ph_absorption(od, hl)
            if len(entries) >= 32:
                entries = []
            entries.append((key, ab))
        out.append((len(entries), ab))
    return out


def drug_rows(m, rng):
    """pharmacology.rs part 2 (M2b part 2): the six DrugProfile presets, DrugProfile's and ActiveDrug's serde and
    Debug, ActiveDrug's new, PK tick (class C, with trajectories T), is_negligible and occupancies, and the
    absorption cache."""
    presets = ph_presets()
    for fn, p in presets:
        m.row(f"pharmacology::DrugProfile::{fn}", "A", [], ph_dp_out(p))
    vs = rc_subtypes()
    custom = {"name": 'test "ssri"\n\u00e9\t\u0001', "rb": [[k % len(vs), 0.1 + 0.01 * k, 1.0 + k, 0.9, k]
                                                         for k in range(6)],
              "tb": [[k, 0.1, 1.5, 0.85] for k in range(3)], "hl": 100.0, "od": 10.0}
    odd = {"name": "", "rb": [[0, NAN, -0.0, INF, 4]], "tb": [], "hl": -0.0, "od": NAN}
    profiles = [p for _, p in presets] + [custom, odd]
    for p in profiles:
        m.row("pharmacology::DrugProfile::to_json", "A", ph_dp_out(p), [g.s(ph_dp_json(p))])
        val = ph_dp_value(p)
        m.row("pharmacology::DrugProfile::debug", "A", ph_dp_out(p),
              [g.s(rs.debug_render(val, False)), g.s(rs.debug_render(val, True))])
    for doc in dp_docs(profiles):
        out = rc_try(serde_dp, doc)
        m.row("pharmacology::DrugProfile::from_json", "A", [g.sb(doc)],
              [g.err("Deserialize")] if out is None else ph_dp_out(out))
    # ActiveDrug::new: the dose's clamp and the non-finite guard.
    for dose in (0.0, -0.0, 0.5, 1.0, 1.5, -0.5, 1e-300, NAN, INF, -INF, next_up(1.0), next_down(0.0)):
        m.row("pharmacology::ActiveDrug::new", "A", [f(dose)], [f(x) for x in ph_ad_new(dose)])
    # The PK tick (tick_pk_with at the profile's absorption): each preset over its course, and the degenerate kinds.
    courses = [(p["od"], p["hl"]) for _, p in presets] + [(10.0, 100.0), (60.0, 600.0), (10000.0, 3600.0),
                                                           (0.0, 3600.0), (100.0, 0.0), (NAN, 10.0), (1.0, 1.0)]
    for od, hl in courses:
        for dose in (0.8, 1.0, 0.0):
            for time in (0.0, 0.5 * od if math.isfinite(od) else 1.0, od if math.isfinite(od) else 2.0, 3.0 * hl
                         if math.isfinite(hl) else 3.0, 1e9):
                for dt in (0.0, 1.0, 60.0, 3600.0, 86400.0):
                    pl, t = ph_tick_pk(od, hl, dose, time, dt)
                    m.row("pharmacology::ActiveDrug::tick_pk", "C", [f(od), f(hl), f(dose), f(time), f(dt)],
                          [f(pl), f(t)])
    for _ in range(80):
        od, hl = rng.log_uniform(1, 5), rng.log_uniform(2, 6)
        dose, time, dt = rng.unit(), rng.log_uniform(0, 6), rng.log_uniform(-2, 4)
        pl, t = ph_tick_pk(od, hl, dose, time, dt)
        m.row("pharmacology::ActiveDrug::tick_pk", "C", [f(od), f(hl), f(dose), f(time), f(dt)], [f(pl), f(t)])
    # Trajectories (class T): each preset dosed at 0.8 and followed for two days at 1 min, then the tests' courses.
    for od, hl, dose, dt, n in [(p["od"], p["hl"], 0.8, 60.0, 2880) for _, p in presets] + [
            (5400.0, 39600.0, 1.0, 1.0, 5400), (7200.0, 10800.0, 0.5, 600.0, 192), (10.0, 100.0, 0.5, 1.0, 2100)]:
        pl, t = 0.0, 0.0
        for _ in range(n):
            pl, t = ph_tick_pk(od, hl, dose, t, dt)
        m.row("pharmacology::ActiveDrug::tick_pk_n", "T", [f(od), f(hl), f(dose), f(dt), i(n)], [f(pl), f(t)])
    # is_negligible: past onset and below 0.001, each one ulp either side.
    for od in (21600.0, 0.0, NAN):
        for t in (0.0, od, next_up(od), 1e9, NAN):
            for pl in (0.0, 0.001, next_down(0.001), 0.5, NAN, -0.0):
                m.row("pharmacology::ActiveDrug::is_negligible", "A", [f(od), f(t), f(pl)],
                      [g.b(t > od and pl < 0.001)])
    # occupancy_at / occupancy_at_transporter: the Hill curve at the plasma concentration.
    for _ in range(20):
        pl, ec, n, em = rng.unit(), rng.log_uniform(-2, 0), rng.uniform(1.0, 2.0), rng.unit()
        for fn in ("occupancy_at", "occupancy_at_transporter"):
            m.row(f"pharmacology::ActiveDrug::{fn}", "C", [f(pl), f(ec), f(n), f(em)], [f(ph_hill(pl, ec, n, em))])
    # ActiveDrug's documents and Debug text.
    states = [(presets[0][1], 0.0, 0.0, 0.8), (presets[4][1], 0.43, 7200.5, 0.7), (odd, NAN, -0.0, 1e-300)]
    for p, pl, t, d in states:
        ins = ph_dp_out(p) + [f(pl), f(t), f(d)]
        m.row("pharmacology::ActiveDrug::to_json", "A", ins, [g.s(ph_ad_json(p, pl, t, d))])
        val = ph_ad_value(p, pl, t, d)
        m.row("pharmacology::ActiveDrug::debug", "A", ins,
              [g.s(rs.debug_render(val, False)), g.s(rs.debug_render(val, True))])
    good = ph_ad_json(presets[1][1], 0.25, 3600.0, 0.5)
    obj = json.loads(good)
    ad_docs = [good.encode(), ph_ad_json(presets[5][1], 0.1, 1.0, 1.0).encode(),
               json.dumps([obj["profile"], 0.25, 3600.0, 0.5], separators=(",", ":")).encode(),
               json.dumps({k: x for k, x in obj.items() if k != "dose"}, separators=(",", ":")).encode(),
               json.dumps({**obj, "profile": None}, separators=(",", ":")).encode(),
               json.dumps({**obj, "dose": "0.5"}, separators=(",", ":")).encode(), b"{}", b"null"]
    for doc in ad_docs:
        out = rc_try(serde_ad, doc)
        m.row("pharmacology::ActiveDrug::from_json", "A", [g.sb(doc)],
              [g.err("Deserialize")] if out is None else ph_dp_out(out[0]) + [f(x) for x in out[1:]])
    # The absorption cache: hits return the cold solve's bits, a 33rd key clears it, keys compare by bits.
    keyss = [[(p["od"], p["hl"]) for _, p in presets] * 3,
             [(float(10 + k), 1000.0 + 7.0 * k) for k in range(40)] + [(10.0, 1000.0), (49.0, 1273.0)],
             [(0.0, 3600.0), (-0.0, 3600.0), (0.0, 3600.0), (NAN, 10.0), (NAN, 10.0), (100.0, 0.0), (100.0, -0.0)]]
    for keys in keyss:
        toks = []
        for n, ab in ph_cache_run(keys):
            toks += [i(n), i(ab[0])] + [f(x) for x in ab[1:]]
        m.row("pharmacology::AbsorptionCache::get", "A", [f(x) for key in keys for x in key], toks)
    # Its Debug text after a run: the derive's `AbsorptionCache { entries: [(t, h, Kind { .. }), ..] }`, each key the
    # port's u64 bits of an f64 (Rust's are an f32's u32 bits: D1).
    for keys in ([], keyss[0][:2], keyss[2]):
        entries = []
        for od, hl in keys:
            key = (bits(od), bits(hl))
            if key not in [k for k, _ in entries]:
                entries.append((key, ph_absorption(od, hl)))
        val = ("struct", "AbsorptionCache", [("entries", ("list", [
            ("tuple", "", [("int", k[0]), ("int", k[1]), ph_absorption_value(ab)]) for k, ab in entries]))])
        m.row("pharmacology::AbsorptionCache::debug", "A", [f(x) for key in keys for x in key] or [g.v(0)],
              [g.s(rs.debug_render(val, False)), g.s(rs.debug_render(val, True))])


def dp_docs(profiles):
    """DrugProfile documents: 2.0's own, a 1.x save in f32 text and without transporter_bindings, the sequence form,
    and serde's refusals."""
    docs = [ph_dp_json(p).encode() for p in profiles if all(math.isfinite(x) for x in (p["hl"], p["od"]))]
    obj = json.loads(docs[4])

    def dump(x):
        return json.dumps(x, separators=(",", ":"), ensure_ascii=False).encode()

    docs.append(dump({k: x for k, x in obj.items() if k != "transporter_bindings"}))
    docs.append(b'{"name":"alprazolam","bindings":[{"receptor":"GabaA","ec50":0.1,"hill_coeff":2.0,"emax":0.9,'
                b'"mechanism":"PositiveAllostericModulator"}],"half_life":39600.0,"onset_delay":5400.0}')
    docs.append(b'{"name":"x","bindings":[],"transporter_bindings":[],"half_life":0.016666668,"onset_delay":1E2}')
    seq = list(obj.values())
    for n in (3, 4, 5, 6):
        docs.append(dump((seq + [0.5])[:n]))
    for drop in ("name", "bindings", "half_life", "onset_delay"):
        docs.append(dump({k: x for k, x in obj.items() if k != drop}))
    docs.append(dump({**obj, "name": None}))
    docs.append(dump({**obj, "name": 7}))
    docs.append(dump({**obj, "bindings": None}))
    docs.append(dump({**obj, "bindings": [{"receptor": "D9", "ec50": 0.1, "hill_coeff": 1.0, "emax": 1.0,
                                           "mechanism": "Agonist"}]}))
    docs.append(dump({**obj, "transporter_bindings": {}}))
    docs.append(dump({**obj, "extra": [1, {"name": 2}]}))
    docs.append(b'{"name":"\\ud800","bindings":[],"half_life":1.0,"onset_delay":1.0}')
    docs.append(b'{"name":"caf\\u00e9 \\ud83d\\ude00","bindings":[],"half_life":1.0,"onset_delay":1.0}')
    docs.append(b'{"name":"a","name":"b","bindings":[],"half_life":1.0,"onset_delay":1.0}')
    docs += [b"{}", b"[]", b"null", b'"fluoxetine"']
    return docs


# ── pharmacology part 3a: the effect ledger and PharmacologyState's tick ──

def ph_const(name):
    """A pharmacology.rs const's value (src/constants.cyr's `_MSK_PHARMACOLOGY_<name>`), read from the source."""
    return module_consts("pharmacology")[name]


class PState:
    """A PharmacologyState in the model: receptors (the flattened map), drugs (dicts: p the profile, plasma, time,
    dose), the applied ledger (active, off, mult), the legacy snapshot (None or 12 clearance rates), the PAM cache, and
    the absorption cache's entries in insertion order ((key bits, profile); its values never change a result, the
    cache rows prove it, but its Debug text shows them)."""

    def __init__(self):
        self.rc = rc_map_default_flat()
        self.drugs = []
        self.active, self.off, self.mult = False, [0.0] * 12, [1.0] * 12
        self.legacy = None
        self.pam = 1.0
        self.cache = []


def ps_cache_get(st, od, hl):
    """AbsorptionCache::get's bookkeeping for one profile: a miss on a full cache clears it, then the entry goes in."""
    key = (bits(od), bits(hl))
    if any(k == key for k, _ in st.cache):
        return
    if len(st.cache) >= 32:
        st.cache = []
    st.cache.append((key, ph_absorption_memo(od, hl)))


def ps_administer(st, prof, dose):
    st.drugs.append({"p": prof, "plasma": 0.0, "time": 0.0, "dose": ph_ad_new(dose)[2]})


def ps_effects_remove(st, nt):
    """AppliedDrugEffects::remove on the profile dict `nt`."""
    if not st.active:
        return
    for k, t in enumerate(NT_TRANSMITTERS):
        off, mult = st.off[k], st.mult[k]
        if off == 0.0 and mult == 1.0:
            continue
        s = nt[t]
        if off != 0.0:
            s[1] = rclamp(s[1] - off, 0.0, 1.0)
        if mult > 0.0 and mult != 1.0:
            s[3] = fdiv(s[3], mult)
    st.active, st.off, st.mult = False, [0.0] * 12, [1.0] * 12


def ps_effects_apply(st, pending, nt):
    """AppliedDrugEffects::apply of `pending` (touched, off, mult) to `nt`, recording what was applied."""
    if not pending[0]:
        return
    st.active = True
    for k, t in enumerate(NT_TRANSMITTERS):
        if pending[1][k] == 0.0 and pending[2][k] == 1.0:
            continue
        s = nt[t]
        underlying = s[1]
        baseline = rclamp(underlying + pending[1][k], 0.0, 1.0)
        mult = pending[2][k]
        if mult < 1.0:
            denom = baseline + mult * (1.0 - baseline)
            if denom > 0.0:
                baseline = rclamp(fdiv(baseline, denom), 0.0, 1.0)
            s[3] = s[3] * mult
            st.mult[k] = mult
        s[1] = baseline
        st.off[k] = baseline - underlying


def ps_remove_effects(st, nt):
    """PharmacologyState::remove_effects: the legacy snapshot is taken (gone) whatever follows; it restores the
    drug-free clearance rates only while a drug is active; then the ledger's effects come off."""
    snap, st.legacy = st.legacy, None
    if snap is not None and st.drugs:
        for k, t in enumerate(NT_TRANSMITTERS):
            nt[t][3] = snap[k]
    ps_effects_remove(st, nt)


def ps_withdrawal(rc, pending):
    """apply_withdrawal_rebound: each postsynaptic receptor's deviation from baseline shifts its transmitter."""
    vs, tg = rc_subtypes(), ph_targets()

    def dev(name):
        k = vs.index(name)
        return rc[6 * k] - rc[6 * k + 1]

    gain = ph_const("WITHDRAWAL_GAIN")
    for d, tgt in ((dev("Ht2a"), "Serotonin"), (0.5 * (dev("D1") + dev("D2")), "Dopamine"), (dev("GabaA"), "Gaba"),
                   (dev("MuOpioid"), "Endorphins")):
        if d != 0.0:
            k = tg.index(tgt)
            pending[1][k] = pending[1][k] + d * gain
            pending[0] = True


def ps_tick(st, dt, nt):
    """PharmacologyState::tick on the profile dict `nt`: None, or the error's variant name."""
    err = validate_dt(dt)
    if err:
        return err
    ps_remove_effects(st, nt)
    for d in st.drugs:
        ps_cache_get(st, d["p"]["od"], d["p"]["hl"])
        d["plasma"], d["time"] = ph_tick_pk(d["p"]["od"], d["p"]["hl"], d["dose"], d["time"], dt)
    st.drugs = [d for d in st.drugs if not (d["time"] > d["p"]["od"] and d["plasma"] < 0.001)]
    pending = [False, [0.0] * 12, [1.0] * 12]
    pam = 1.0
    n_rc = len(rc_subtypes())
    if not st.drugs:
        ps_withdrawal(st.rc, pending)
        if not all(rc_quiescent(st.rc[6 * k:6 * k + 6]) for k in range(n_rc)):
            st.rc = rc_map_tick_all(st.rc, [0.0] * n_rc, dt)
    else:
        pending[0] = True
        ag, ant = [0.0] * n_rc, [0.0] * n_rc
        block, indirect = [0.0] * 12, [0.0] * 12
        rt, tt, tr = ph_receptor_transmitter(), ph_transporter_transmitter(), ph_transmitter_receptors()
        ms = ph_enum("DrugMechanism")
        off = pending[1]
        for i, d in enumerate(st.drugs):
            name = d["p"]["name"]
            if any(e["p"]["name"] == name for e in st.drugs[:i]):
                continue
            s = -0.0
            for e in st.drugs[i + 1:]:
                if e["p"]["name"] == name:
                    s = s + e["plasma"]
            conc = d["plasma"] + s
            for rec, ec50, hill, emax, mech in d["p"]["rb"]:
                occ = ph_hill(conc, ec50, hill, emax)
                eff = rclamp(occ * st.rc[6 * rec], 0.0, 1.0)
                tgt = rt[rec]
                m = ms[mech]
                if m == "Agonist":
                    ag[rec] = rclamp(ag[rec] + occ, 0.0, 1.0)
                    off[tgt] = off[tgt] + eff * ph_const("AGONIST_BASELINE_GAIN")
                elif m == "Antagonist":
                    ant[rec] = rclamp(ant[rec] + occ, 0.0, 1.0)
                    off[tgt] = off[tgt] - eff * ph_const("ANTAGONIST_BASELINE_GAIN")
                elif m == "PositiveAllostericModulator":
                    ag[rec] = rclamp(ag[rec] + occ, 0.0, 1.0)
                    pam = pam + eff * ph_const("PAM_GAIN")
                elif m == "PartialAgonist":
                    ag[rec] = rclamp(ag[rec] + occ, 0.0, 1.0)
                    underlying = nt[NT_TRANSMITTERS[tgt]][1] + off[tgt]
                    ceiling = emax * ph_const("PARTIAL_AGONIST_CEILING_SCALE")
                    if underlying < ceiling:
                        off[tgt] = off[tgt] + rmin(eff * ph_const("PARTIAL_AGONIST_RAISE_GAIN"), ceiling - underlying)
                    else:
                        off[tgt] = off[tgt] + -rmin(eff * ph_const("PARTIAL_AGONIST_LOWER_GAIN"), underlying - ceiling)
                elif m == "ReuptakeInhibitor":
                    block[tgt] = rmin(block[tgt] + eff, 1.0)
                else:
                    avail = ph_mean_availability(st.rc, tgt)
                    off[tgt] = off[tgt] + rclamp(occ * avail, 0.0, 1.0) * ph_const("RELEASER_BASELINE_GAIN")
                    indirect[tgt] = rmin(indirect[tgt] + occ, 1.0)
            for tr_, ec50, hill, emax in d["p"]["tb"]:
                occ = ph_hill(conc, ec50, hill, emax)
                tgt = tt[tr_]
                block[tgt] = rmin(block[tgt] + occ, 1.0)
        mx = ph_const("MAX_REUPTAKE_BLOCK")
        for k in range(12):
            pending[2][k] = 1.0 - block[k] * mx
        for k in range(12):
            drive = rmin(indirect[k] + block[k] * mx, 1.0)
            if drive > 0.0:
                for rec in tr[k]:
                    ag[rec] = rclamp(ag[rec] + drive, 0.0, 1.0)
        st.rc = rc_map_tick_all(st.rc, [a - b for a, b in zip(ag, ant)], dt)
    ps_effects_apply(st, pending, nt)
    st.pam = pam
    return None


def ps_run(ops):
    """A scenario from a default state and profile: the ops (("adm", profile, dose), ("run", dt, n), ("runnt", dt,
    n) also ticking the profile, ("remove",), ("set", word, x) on the profile, ("legacy", 12 rates)). Returns the
    row's input tokens and its output tokens: the final state, or the first refusal."""
    ins, st, nt, err = ps_build(ops)
    if err:
        return ins, [g.err(err)]
    outs = [f(x) for x in nt_join(nt)] + [f(x) for x in st.rc] + [g.b(st.active)] + [f(x) for x in st.off + st.mult]
    outs += [g.b(st.legacy is not None), f(st.pam), g.v(len(st.drugs))]
    for d in st.drugs:
        outs += [g.s(d["p"]["name"]), f(d["plasma"]), f(d["time"]), f(d["dose"])]
    return ins, outs


def ps_build(ops):
    """ps_run's replay: (input tokens, state, profile, the first refusal or None)."""
    st = PState()
    nt = nt_split(nt_default_flat())
    ins = []
    for op in ops:
        if op[0] == "adm":
            ins += [i(1)] + ph_dp_out(op[1]) + [f(op[2])]
            ps_administer(st, op[1], op[2])
        elif op[0] in ("run", "runnt"):
            ins += [i(2 if op[0] == "run" else 3), f(op[1]), i(op[2])]
            for _ in range(op[2]):
                err = ps_tick(st, op[1], nt)
                if err:
                    return ins, st, nt, err
                if op[0] == "runnt":
                    nt = nt_split(nt_tick_all(nt_join(nt), op[1]))
        elif op[0] == "remove":
            ins.append(i(4))
            ps_remove_effects(st, nt)
        elif op[0] == "set":
            ins += [i(5), i(op[1]), f(op[2])]
            flat = nt_join(nt)
            flat[op[1]] = op[2]
            nt = nt_split(flat)
        else:
            ins += [i(6)] + [f(x) for x in op[1]]
            st.legacy = list(op[1])
    return ins, st, nt, None


# ── pharmacology part 3b: PharmacologyState's serde and Debug ──

def ph_struct_fields(name):
    """[(field, serde attribute text)] of pharmacology.rs's (pub or private) `struct <name>`, in declaration order."""
    return struct_serde("pharmacology", name)[1]


def ph_serde_fields(name):
    """A struct's serde fields: [(Rust field, serde key, default kind)], default kind None (required), "default" or
    the default fn's name; skipped fields left out of reading, `skip_serializing` ones marked by key `None` in
    ph_serde_written."""
    out = []
    for fld, attrs in ph_struct_fields(name):
        if re.search(r"(?:^|,)\s*skip\s*(?:,|$)", attrs):
            continue
        key = re.search(r'rename = "(\w+)"', attrs)
        dflt = re.search(r'default = "(\w+)"', attrs)
        kind = dflt.group(1) if dflt else ("default" if re.search(r"(?:^|,)\s*default\s*(?:,|$)", attrs) else None)
        out.append((fld, key.group(1) if key else fld, kind))
    return out


def ph_serde_written(name):
    """The keys serde writes for `name`, in order: its fields less `skip` and `skip_serializing` ones."""
    return [key for (fld, key, _), (_, attrs) in zip(ph_serde_fields(name), [x for x in ph_struct_fields(name)
            if not re.search(r"(?:^|,)\s*skip\s*(?:,|$)", x[1])]) if "skip_serializing" not in attrs]


def ps_applied_json(st):
    vals = ["true" if st.active else "false", "[" + ",".join(rs.json_f64(x) for x in st.off) + "]",
            "[" + ",".join(rs.json_f64(x) for x in st.mult) + "]"]
    keys = [k for _, k, _ in ph_serde_fields("AppliedDrugEffects")]
    return "{" + ",".join(f'"{k}":{v}' for k, v in zip(keys, vals)) + "}"


def ps_json(st):
    """PharmacologyState as serde_json writes it: receptors, active_drugs, applied, gaba_pam_cache (the snapshot is
    never written and the cache is skipped)."""
    vals = {"receptors": rc_map_json(st.rc),
            "active_drugs": "[" + ",".join(ph_ad_json(d["p"], d["plasma"], d["time"], d["dose"]) for d in st.drugs)
            + "]", "applied": ps_applied_json(st), "gaba_pam_cache": rs.json_f64(st.pam)}
    keys = ph_serde_written("PharmacologyState")
    if keys != ["receptors", "active_drugs", "applied", "gaba_pam_cache"]:
        raise SystemExit(f"gen: PharmacologyState writes {keys}")
    return "{" + ",".join(f'"{k}":{vals[k]}' for k in keys) + "}"


def ps_value(st):
    """PharmacologyState's derived Debug: every field by its Rust name, the private ones and the cache included."""
    names = [n for n, _ in ph_struct_fields("PharmacologyState")]
    snap = ("unit", "None") if st.legacy is None else ("tuple", "Some", [("struct", "ClearanceRateSnapshot",
                                                         [(t, ("f64", x)) for t, x in zip(NT_TRANSMITTERS, st.legacy)])])
    ap = [n for n, _ in ph_struct_fields("AppliedDrugEffects")]
    applied = ("struct", "AppliedDrugEffects", [(ap[0], ("bool", st.active)),
               (ap[1], ("list", [("f64", x) for x in st.off])), (ap[2], ("list", [("f64", x) for x in st.mult]))])
    cache = ("struct", "AbsorptionCache", [("entries", ("list", [
        ("tuple", "", [("int", k[0]), ("int", k[1]), ph_absorption_value(ab)]) for k, ab in st.cache]))])
    vals = [rc_map_value(st.rc), ("list", [ph_ad_value(d["p"], d["plasma"], d["time"], d["dose"]) for d in st.drugs]),
            applied, snap, ("f64", st.pam), cache]
    return ("struct", "PharmacologyState", list(zip(names, vals)))


def serde_applied(v):
    """AppliedDrugEffects by serde: `active` defaults to false, the two 12-arrays are required; an inactive ledger
    must be the identity (2.0.1, audit M2)."""
    out = serde_applied_fields(v)
    if not out[0] and (any(x != 0.0 for x in out[1]) or any(x != 1.0 for x in out[2])):
        # Rust writes an inactive ledger only as the identity (remove resets it). Rust reads one with offsets, and its
        # next remove subtracts an offset nothing added; the port refuses the document (ADR 002 row 27).
        raise ValueError("an inactive AppliedDrugEffects with an effect")
    return out


def serde_applied_fields(v):
    """AppliedDrugEffects' three fields by serde's derive rules."""
    def arr(x):
        if not isinstance(x, list) or len(x) != 12:
            raise ValueError("not a [f32; 12]")
        return [serde_f64(e) for e in x]

    def boolean(x):
        if not isinstance(x, bool):
            raise ValueError("not a bool")
        return x

    readers = [boolean, arr, arr]
    fields = ph_serde_fields("AppliedDrugEffects")
    if isinstance(v, tuple) and v[0] == "OBJ":
        got = serde_obj_fields(v, [k for _, k, _ in fields])
        out = []
        for (fld, key, kind), rd in zip(fields, readers):
            if key in got:
                out.append(rd(got[key]))
            elif kind == "default":
                out.append(False)
            else:
                raise ValueError(f"missing field {key}")
        return out
    if isinstance(v, list) and len(v) == 3:
        return [rd(x) for rd, x in zip(readers, v)]
    raise ValueError("not an AppliedDrugEffects")


def serde_obj_fields(v, keys):
    """An object's known members by key (an unknown one ignored; a repeated known one or a non-UTF-8 key refused)."""
    got = {}
    for k, val in v[1]:
        if not utf8_ok(k):
            raise ValueError("key not UTF-8")
        if k in keys:
            if k in got:
                raise ValueError(f"duplicate field {k}")
            got[k] = val
    return got


def serde_ps(v):
    """PharmacologyState by serde: receptors and active_drugs required; applied, clearance_snapshot (an Option: null
    is None) and gaba_pam_cache (1.0) defaulted; the cache not read. By name, or a sequence of 2 to 5."""
    def drugs(x):
        if not isinstance(x, list):
            raise ValueError("not a sequence")
        return [serde_ad(e) for e in x]

    def snapshot(x):
        return None if x is None else serde_struct(x, NT_TRANSMITTERS)

    fields = ph_serde_fields("PharmacologyState")
    if [k for _, k, _ in fields] != ["receptors", "active_drugs", "applied", "clearance_snapshot", "gaba_pam_cache"]:
        raise SystemExit(f"gen: PharmacologyState reads {fields}")
    readers = [serde_rc_map, drugs, serde_applied, snapshot, serde_f64]
    defaults = [None, None, [False, [0.0] * 12, [1.0] * 12], None, 1.0]
    if isinstance(v, tuple) and v[0] == "OBJ":
        got = serde_obj_fields(v, [k for _, k, _ in fields])
        vals = []
        for (fld, key, kind), rd, d in zip(fields, readers, defaults):
            if key in got:
                vals.append(rd(got[key]))
            elif kind is not None:
                vals.append(d)
            else:
                raise ValueError(f"missing field {key}")
    elif isinstance(v, list) and 2 <= len(v) <= 5:
        vals = [rd(x) for rd, x in zip(readers, v)] + defaults[len(v):]
    else:
        raise ValueError("not a PharmacologyState")
    st = PState()
    st.rc = vals[0]
    st.drugs = [{"p": p, "plasma": pl, "time": t, "dose": d} for p, pl, t, d in vals[1]]
    st.active, st.off, st.mult = vals[2]
    st.legacy = vals[3]
    st.pam = vals[4]
    return st


def ps_read_out(st):
    """A read state as row tokens: receptors, the ledger, the snapshot (its flag, then its rates), the PAM multiplier,
    and each drug whole."""
    outs = [f(x) for x in st.rc] + [g.b(st.active)] + [f(x) for x in st.off + st.mult] + [g.b(st.legacy is not None)]
    if st.legacy is not None:
        outs += [f(x) for x in st.legacy]
    outs += [f(st.pam), g.v(len(st.drugs))]
    for d in st.drugs:
        outs += ph_dp_out(d["p"]) + [f(d["plasma"]), f(d["time"]), f(d["dose"])]
    return outs


def pharmacology_state_serde_rows(m):
    """PharmacologyState's serde and Debug (M2b part 3b): states built by scenarios written and shown, and documents
    read: 2.0's own, 1.1 saves with their clearance snapshot and no ledger, the sequence form, serde's refusals."""
    pre = dict(ph_presets())
    snapshot = [0.03, 0.05, 0.06, 0.03, 0.04, 0.02, 0.03, 0.04, 0.005, 0.06, 0.02, 0.05]
    flu, amp, dia = pre["ssri_fluoxetine"], pre["stimulant_amphetamine"], pre["benzodiazepine_diazepam"]
    builds = [[], [("adm", flu, 0.5)], [("adm", amp, 0.5), ("adm", dia, 0.6), ("adm", flu, 0.4), ("run", 60.0, 30)],
              [("adm", flu, 0.8), ("run", 60.0, 120), ("legacy", snapshot)],
              [("adm", ph_custom("odd \"name\"\n", tb=[(0, NAN, -0.0, INF)], hl=-0.0, od=1e-300), 1e-300),
               ("run", 1.0, 1)]]
    states = []
    for ops in builds:
        ins, st, nt, err = ps_build(ops)
        states.append(st)
        m.row("pharmacology::PharmacologyState::to_json", "A", ins or [g.v(0)], [g.s(ps_json(st))])
        val = ps_value(st)
        m.row("pharmacology::PharmacologyState::debug", "A", ins or [g.v(0)],
              [g.s(rs.debug_render(val, False)), g.s(rs.debug_render(val, True))])
    good = json.loads(ps_json(states[2]))
    one_one = {k: x for k, x in good.items() if k != "applied"}
    one_one["clearance_snapshot"] = dict(zip(NT_TRANSMITTERS, snapshot))

    def dump(x):
        return json.dumps(x, separators=(",", ":"), ensure_ascii=False).encode()

    docs = [ps_json(st).encode() for st in states[:3]] + [dump(one_one)]
    docs += [dump({**one_one, "clearance_snapshot": None}),
             dump({**one_one, "clearance_snapshot": {k: x for k, x in one_one["clearance_snapshot"].items()
                                                     if k != "orexin"}}),
             dump({**good, "applied": {**good["applied"], "baseline_offset": good["applied"]["baseline_offset"][:11]}}),
             dump({**good, "applied": {k: x for k, x in good["applied"].items() if k != "active"}}),
             dump({**good, "applied": {k: x for k, x in good["applied"].items() if k != "clearance_multiplier"}}),
             dump({**good, "applied": list(good["applied"].values())}),
             dump({**good, "applied": list(good["applied"].values())[1:]}),
             dump({k: x for k, x in good.items() if k != "gaba_pam_cache"}),
             dump({**good, "gaba_pam_cache": None}),
             dump({**good, "absorption": {"entries": [[1, 2, "x"]]}, "legacy_clearance": 7}),
             dump({**good, "active_drugs": None}),
             dump({k: x for k, x in good.items() if k != "receptors"}),
             dump({**good, "applied": {**good["applied"], "active": 1}})]
    seq = [good["receptors"], good["active_drugs"], good["applied"], dict(zip(NT_TRANSMITTERS, snapshot)),
           good["gaba_pam_cache"]]
    for n in range(1, 7):
        docs.append(dump((seq + [0.5])[:n]))
    docs += [b"{}", b"[]", b"null"]
    for doc in docs:
        out = rc_try(serde_ps, doc)
        m.row("pharmacology::PharmacologyState::from_json", "A", [g.sb(doc)],
              [g.err("Deserialize")] if out is None else ps_read_out(out))


def ph_custom(name, rb=(), tb=(), hl=100.0, od=10.0):
    return {"name": name, "rb": [list(b) for b in rb], "tb": [list(b) for b in tb], "hl": hl, "od": od}


def pharmacology_state_rows(m):
    """PharmacologyState (M2b part 3a): scenarios from a default state, each an op list and the whole state after
    (class T): receptor.rs's tests' courses (coarser where a day of 1 s steps would make the model slow), every
    mechanism, repeat doses, the 1.1 snapshot, single ticks over the time steps' edges."""
    pre = dict(ph_presets())
    vs, ms, ts = rc_subtypes(), ph_enum("DrugMechanism"), rc_enum("TransporterType")
    V, M, T = vs.index, ms.index, ts.index
    flu, ser, dia, alp = pre["ssri_fluoxetine"], pre["ssri_sertraline"], pre["benzodiazepine_diazepam"], \
        pre["benzodiazepine_alprazolam"]
    amp, mph = pre["stimulant_amphetamine"], pre["stimulant_methylphenidate"]
    test_ssri = ph_custom("test_ssri", tb=[(T("Sert"), 0.1, 1.0, 0.9)])
    short_agonist = ph_custom("test_agonist", rb=[(V("D1"), 0.2, 1.0, 0.9, M("Agonist"))], hl=600.0, od=60.0)
    ser_short = dict(ser, hl=100.0, od=10.0)
    antipsychotic = ph_custom("test_d2_antagonist", rb=[(V("D2"), 0.1, 1.0, 0.9, M("Antagonist"))], hl=86400.0,
                              od=3600.0)
    sink = ph_custom("every_mechanism", rb=[(V("D2"), 0.2, 1.0, 0.9, M("Agonist")), (V("Ht2a"), 0.1, 1.2, 0.8,
                     M("Antagonist")), (V("GabaA"), 0.15, 1.2, 0.8, M("PositiveAllostericModulator")),
                     (V("Ht2c"), 0.05, 1.0, 0.7, M("ReuptakeInhibitor")), (V("Ht1a"), 0.1, 1.5, 0.6,
                     M("PartialAgonist")), (V("Alpha1"), 0.045, 1.5, 0.6, M("Releaser"))],
                     tb=[(T("Net"), 0.1, 1.3, 0.7)], hl=7200.0, od=1800.0)
    partial_high = ph_custom("partial_high", rb=[(V("MuOpioid"), 0.1, 1.0, 0.05, M("PartialAgonist"))])
    degenerate = dict(ser, hl=0.0, od=0.0)
    snapshot = [0.03, 0.05, 0.06, 0.03, 0.04, 0.02, 0.03, 0.04, 0.005, 0.06, 0.02, 0.05]
    scenarios = [
        [("run", 1.0, 1)],
        [("adm", flu, 0.8), ("run", 1.0, 7200)],
        [("adm", amp, 0.7), ("run", 1.0, 3600)],
        [("adm", dia, 0.8), ("run", 1.0, 3600)],
        [("adm", test_ssri, 0.5), ("run", 1.0, 100), ("run", 1.0, 2000)],
        [("adm", amp, 0.5), ("run", 1.0, 3600)],
        [("adm", amp, 0.5), ("run", 30.0, 120)],
        [("adm", short_agonist, 0.6), ("run", 1.0, 300), ("run", 1.0, 12000), ("run", 600.0, 8640)],
        [("set", 3, 0.11), ("adm", ser_short, 0.5), ("run", 1.0, 50), ("run", 1.0, 3000)],
        [("adm", ser, 0.8), ("runnt", 60.0, 240)],
        [("adm", flu, 0.1), ("adm", flu, 0.1), ("run", 60.0, 120)],
        [("adm", flu, 0.2), ("run", 60.0, 120)],
        [("adm", amp, 1.0), ("adm", mph, 1.0), ("run", 1.0, 1800)],
        [op for _ in range(21) for op in (("adm", antipsychotic, 0.8), ("run", 600.0, 144))] + [("run", 600.0, 4320)],
        [("adm", degenerate, 0.5), ("adm", alp, NAN), ("run", 1.0, 10)],
        [("adm", amp, 0.08), ("run", 60.0, 180)],
        [op for _ in range(14) for op in (("adm", ser, 0.6), ("run", 300.0, 288))],
        [("run", -1.0, 1)],
        [("adm", flu, 0.5), ("run", NAN, 1)],
        [("adm", sink, 0.9), ("run", 60.0, 100), ("run", 600.0, 300)],
        [("adm", partial_high, 0.9), ("run", 60.0, 60)],
        [("adm", flu, 0.4), ("adm", amp, 0.3), ("adm", flu, 0.4), ("run", 60.0, 90), ("remove",), ("run", 60.0, 30)],
        [("adm", flu, 0.8), ("run", 60.0, 120), ("legacy", snapshot), ("run", 1.0, 1)],
        [("legacy", snapshot), ("run", 1.0, 1)],
        [("set", 13, 1.0), ("set", 16, 0.0), ("adm", sink, 1.0), ("run", 60.0, 30)],
        [("adm", mph, 0.7), ("run", 3600.0, 48), ("run", 86400.0, 30)],
    ]
    for ops in scenarios:
        ins, outs = ps_run(ops)
        m.row("pharmacology::PharmacologyState::run", "T", ins, outs)
    # Single ticks over the time steps' edges, from a state mid-course with three drugs.
    base = [("adm", amp, 0.5), ("adm", dia, 0.6), ("adm", flu, 0.4), ("run", 60.0, 30)]
    for dt in (0.0, -0.0, SUB, 0.016, 1.0, 600.0, 86400.0, 1e9, MAX, INF, -INF, -SUB):
        ins, outs = ps_run(base + [("run", dt, 1)])
        m.row("pharmacology::PharmacologyState::run", "T", ins, outs)


# ── hpa (M3 part 1) ──
#
# hpa.rs read as text: HpaKinetics (Default, scale_load_timescales, the two private load rates, PartialEq) and
# HpaState (Default, stress, tick, is_stressed, is_chronic), the private per_second / rate / decay, their serde and
# Debug. The model transcribes each in binary64 (D1), `exp` correctly rounded (MPFR), in the source's operation order.

HK_FIELDS = ["crh_clearance_tau_s", "crh_feedback_tau_s", "acth_tau_s", "cortisol_half_life_s", "adrenal_gain",
             "adrenal_half_saturation", "pituitary_feedback", "allostatic_days_to_chronic", "allostatic_recovery_days",
             "sensitization_tau_days"]
HS_FIELDS = ["crh", "acth", "cortisol", "cortisol_baseline", "allostatic_load", "feedback_gain", "sensitization",
             "kinetics"]
LN2 = mpfr_ref.log(2.0)


@functools.lru_cache(maxsize=None)
def struct_serde(module, name):
    """(container serde attribute text, ((field, serde attribute text), …)) of <module>.rs's (pub or private)
    `struct <name>`, fields in declaration order."""
    src = rs.module_src(module)
    m = re.search(rf"((?:[ \t]*#\[[^\n]*\]\s*)*)(?:pub(?:\(crate\))? )?struct {name}\b[^{{;]*\{{", src)
    if not m:
        raise SystemExit(f"gen: no struct {name} in {module}.rs")
    container = ",".join(re.findall(r"#\[serde\((.*)\)\]", m.group(1)))
    body = src[m.end() - 1: rs.matching(src, m.end() - 1) + 1][1:-1]
    out, attrs = [], ""
    for line in body.splitlines():
        t = line.strip()
        if t.startswith("#[serde("):
            attrs += t[len("#[serde("):-2] + ","
            continue
        fm = re.match(r"(?:pub(?:\(crate\))? )?(\w+):", t)
        if fm:
            out.append((fm.group(1), attrs))
            attrs = ""
    return container, tuple(out)


def serde_flag(attrs, word):
    return re.search(rf"(?:^|,)\s*{word}\s*(?:,|$)", attrs) is not None


@functools.lru_cache(maxsize=None)
def module_consts(module):
    """{NAME: value} of a module's consts, read from the source (src/constants.cyr's `_MSK_<MODULE>_<NAME>`)."""
    out = {}
    for _, v, cyr, _ in scalar_items():
        for pre in (f"_MSK_{module.upper()}_", f"MSK_{module.upper()}_"):
            if cyr.startswith(pre):
                out[cyr[len(pre):]] = v
    return out


def hpa_src():
    return rs.module_src("hpa")


@functools.lru_cache(maxsize=None)
def hpa_check():
    """The field lists the model and src/hpa.cyr are written against, checked against the source; and the serde
    attributes the readers model: HpaKinetics `#[serde(default)]` on the container, HpaState's last two fields."""
    src = hpa_src()
    hk, hs = rs.struct_names(src, "HpaKinetics"), rs.struct_names(src, "HpaState")
    if hk != HK_FIELDS or hs != HS_FIELDS:
        raise SystemExit(f"gen: hpa.rs's fields changed: {hk} {hs}")
    kc, kf = struct_serde("hpa", "HpaKinetics")
    sc, sf = struct_serde("hpa", "HpaState")
    if not serde_flag(kc, "default") or any(a for _, a in kf):
        raise SystemExit("gen: HpaKinetics' serde attributes changed")
    if sc or [serde_flag(a, "default") for _, a in sf] != [False] * 6 + [True] * 2 or any(
            a.strip(",") not in ("", "default") for _, a in sf):
        raise SystemExit("gen: HpaState's serde attributes changed")
    return True


@functools.lru_cache(maxsize=None)
def hpa_kinetics_default():
    hpa_check()
    return tuple(float(rs.eval_const(t, {})) for _, t in rs.default_fields(hpa_src(), "HpaKinetics", HK_FIELDS))


@functools.lru_cache(maxsize=None)
def hpa_state_default():
    out = []
    for fld, t in rs.default_fields(hpa_src(), "HpaState", HS_FIELDS):
        if fld == "kinetics":
            if t != "HpaKinetics::default()":
                raise SystemExit(f"gen: HpaState::default's kinetics is {t}")
            out += hpa_kinetics_default()
        else:
            out.append(float(rs.eval_const(t, {})))
    return tuple(out)


def hpa_spd():
    return module_consts("hpa")["SECONDS_PER_DAY"]


_HPA_EXP = {}


def hpa_exp(x):
    """exp, memoized by the argument (a fixed `dt` repeats each tick's arguments): MPFR's value, as mpfr_ref.exp's.
    The key is the float itself: −0 and +0 share one (exp gives 1 for both), and a NaN never matches one."""
    r = _HPA_EXP.get(x)
    if r is None:
        r = _HPA_EXP[x] = mpfr_ref.exp(x)
    return r


def hpa_per_second(d):
    return 1.0 / d if math.isfinite(d) and d > 0.0 else 0.0


def hpa_rate(tau):
    return 1.0 / tau if tau > 0.0 else INF


def hpa_decay(dt, tau):
    if dt <= 0.0:
        return 1.0
    if tau > 0.0:
        return hpa_exp(-dt / tau)
    return 0.0


def hk_acc_rate(k):
    return hpa_per_second(0.5 * k[7] * hpa_spd())


def hk_rec_rate(k):
    return hpa_per_second(k[8] * hpa_spd())


def hk_scale(k, factor):
    k = list(k)
    if math.isfinite(factor) and factor > 0.0:
        k[7] *= factor
        k[8] *= factor
        k[9] *= factor
    return k


def hs_stress(s, intensity):
    """HpaState::stress: (the state after, the effective intensity)."""
    s = list(s)
    eff = intensity * (1.0 + s[6] * 0.5)
    s[0] = rmin(s[0] + eff * 0.3, 1.0)
    return s, eff


def hs_tick(s, dt):
    """HpaState::tick on the flattened state (7 fields, then the 10 kinetics): the state after, or the refusal."""
    err = validate_dt(dt)
    if err:
        return err
    if dt == 0.0:
        return list(s)
    crh, acth, cort, base, load, fg, sens = s[:7]
    k = list(s[7:])
    drive = cort * fg
    feedback_rate = drive * hpa_rate(k[1]) if drive > 0.0 else 0.0
    crh_rate = hpa_rate(k[0]) + feedback_rate
    crh = rclamp(crh * hpa_exp(-crh_rate * dt), 0.0, 1.0)
    excess = rmax(cort - base, 0.0)
    acth_target = fdiv(rmin(crh * 1.67, 1.0), 1.0 + k[6] * excess)
    acth_keep = hpa_decay(dt, k[2])
    acth = rclamp(acth_target + (acth - acth_target) * acth_keep, 0.0, 1.0)
    half_sat = rmax(k[5], rs.GUARD_EPSILON)
    secretion = fdiv(acth, acth + half_sat)
    cort_target = base + k[4] * secretion
    cort_keep = hpa_decay(dt, k[3] / LN2)
    cort = rclamp(cort_target + (cort - cort_target) * cort_keep, 0.0, 1.0)
    if cort > base + 0.1:
        load = load + (cort - base) * hk_acc_rate(k) * dt
    if cort < base + 0.05:
        load = rmax(load - hk_rec_rate(k) * dt, 0.0)
    sens_target = rmin(load / 3.0, 1.0)
    sens_keep = hpa_decay(dt, k[9] * hpa_spd())
    sens = rclamp(sens_target + (sens - sens_target) * sens_keep, 0.0, 1.0)
    return [crh, acth, cort, base, load, fg, sens] + k


def hs_with(changes=None, kin=None):
    """HpaState::default() with fields changed ({name: value}) and kinetics fields changed ({name: value})."""
    s = list(hpa_state_default())
    for name, x in (changes or {}).items():
        s[HS_FIELDS.index(name)] = x
    for name, x in (kin or {}).items():
        s[7 + HK_FIELDS.index(name)] = x
    return s


def hs_run(start, ops):
    """A scenario from `start`: ("stress", x), ("tick", dt, n), ("sustain", x, dt, n) (stress then tick, n times),
    ("peak", dt, n) (n ticks, tracking the highest cortisol and its tick index as the Rust test does, from the
    cortisol before them). Returns (input tokens, output tokens): the final state and each peak scan's (peak, index),
    or the first refusal."""
    ins = [f(x) for x in start]
    s = list(start)
    peaks = []
    for op in ops:
        if op[0] == "stress":
            ins += [i(1), f(op[1])]
            s, _ = hs_stress(s, op[1])
            continue
        if op[0] == "tick":
            ins += [i(2), f(op[1]), i(op[2])]
        elif op[0] == "sustain":
            ins += [i(3), f(op[1]), f(op[2]), i(op[3])]
        else:
            ins += [i(4), f(op[1]), i(op[2])]
        dt, n = (op[2], op[3]) if op[0] == "sustain" else (op[1], op[2])
        peak, at = s[2], 0
        for t in range(n):
            if op[0] == "sustain":
                s, _ = hs_stress(s, op[1])
            s = hs_tick(s, dt)
            if isinstance(s, str):
                return ins, [g.err(s)]
            if s[2] > peak:
                peak, at = s[2], t
        if op[0] == "peak":
            peaks += [f(peak), i(at)]
    return ins, [f(x) for x in s] + peaks


def hk_json(k):
    return "{" + ",".join(f'"{n}":{rs.json_f64(x)}' for n, x in zip(HK_FIELDS, k)) + "}"


def hs_json(s):
    parts = [f'"{n}":{rs.json_f64(x)}' for n, x in zip(HS_FIELDS[:7], s[:7])]
    return "{" + ",".join(parts + [f'"kinetics":{hk_json(s[7:])}']) + "}"


def hk_value(k):
    return ("struct", "HpaKinetics", [(n, ("f64", x)) for n, x in zip(HK_FIELDS, k)])


def hs_value(s):
    return ("struct", "HpaState", [(n, ("f64", x)) for n, x in zip(HS_FIELDS[:7], s[:7])]
            + [("kinetics", hk_value(s[7:]))])


def serde_defaulted(v, specs, what):
    """serde's derive on a struct whose specs are (key, reader, default or MISSING): by name from an object (an
    absent field takes its default, or refuses without one), or by position from an array no longer than the field
    list whose missing tail all has defaults."""
    keys = [k for k, _, _ in specs]
    if isinstance(v, tuple) and v[0] == "OBJ":
        got = serde_obj_fields(v, keys)
        out = []
        for key, rd, d in specs:
            if key in got:
                out.append(rd(got[key]))
            elif d is MISSING:
                raise ValueError(f"missing field {key}")
            else:
                out.append(d)
        return out
    if isinstance(v, list) and len(v) <= len(specs):
        if any(d is MISSING for _, _, d in specs[len(v):]):
            raise ValueError("invalid length")
        return [rd(x) for (_, rd, _), x in zip(specs, v)] + [d for _, _, d in specs[len(v):]]
    raise ValueError(f"not a {what}")


def serde_hk(v):
    """HpaKinetics by serde: `#[serde(default)]` on the container, so every field takes HpaKinetics::default()'s
    value when absent, and a sequence of 0 to 10 reads."""
    return serde_defaulted(v, [(n, serde_f64, d) for n, d in zip(HK_FIELDS, hpa_kinetics_default())], "HpaKinetics")


def serde_hs(v):
    """HpaState by serde: crh … feedback_gain required, sensitization (0.0) and kinetics (HpaKinetics::default())
    defaulted by their `#[serde(default)]`; a sequence of 6 to 8."""
    specs = [(n, serde_f64, MISSING) for n in HS_FIELDS[:6]]
    specs += [("sensitization", serde_f64, 0.0), ("kinetics", serde_hk, list(hpa_kinetics_default()))]
    vals = serde_defaulted(v, specs, "HpaState")
    return vals[:7] + list(vals[7])


HK_DEGENERATE = {"crh_clearance_tau_s": 0.0, "acth_tau_s": -1.0, "cortisol_half_life_s": NAN,
                 "adrenal_half_saturation": 0.0, "allostatic_days_to_chronic": 0.0, "allostatic_recovery_days": INF,
                 "sensitization_tau_days": -3.0}


def hpa_rows():
    """hpa.rs (M3 part 1): every public method of HpaKinetics and HpaState, their Defaults and PartialEq, the private
    per_second, rate, decay and load rates, serde documents and Debug text, and the HPA scenarios (class T). Class C
    where `exp` runs (decay, tick), B for the other arithmetic, A for defaults, predicates and text."""
    m = g.Module("hpa")
    rng = Rng(0x68706131)  # "hpa1"
    K = list(hpa_kinetics_default())
    S = list(hpa_state_default())
    E = rs.GUARD_EPSILON
    m.row("hpa::HpaKinetics::default", "A", [], [f(x) for x in K])
    m.row("hpa::HpaState::default", "A", [], [f(x) for x in S])
    durs = [0.0, -0.0, 1.0, 0.5, 900.0, 866.0, 3960.0, 86400.0, 432000.0, 2592000.0, 345600.0, -1.0, -259200.0,
            1e-300, 3e-320, SUB, -SUB, TINY, MAX, -MAX, INF, -INF, NAN]
    for d in durs:
        m.row("hpa::per_second", "B", [f(d)], [f(hpa_per_second(d))])
        m.row("hpa::rate", "B", [f(d)], [f(hpa_rate(d))])
    dts = [0.0, -0.0, 0.0005, 0.016, 1.0, 60.0, 600.0, 3600.0, 3960.0, 86400.0, 1e30, MAX, SUB, -1.0, -SUB, NAN,
           INF, -INF]
    taus = [900.0, 866.0, 3960.0 / LN2, 345600.0, 14400.0, 1.0, 0.0, -0.0, -1.0, -259200.0, 1e-300, SUB, MAX, INF,
            -INF, NAN]
    for dt in dts:
        for tau in taus:
            m.row("hpa::decay", "C", [f(dt), f(tau)], [f(hpa_decay(dt, tau))])
    for days in [10.0, 30.0, 4.0, 10.0 / 24.0, 0.5, 0.0, -0.0, -1.0, 1e-300, SUB, MAX, INF, -INF, NAN]:
        k = list(K)
        k[7] = k[8] = days
        m.row("hpa::HpaKinetics::allostatic_accumulation_rate", "B", [f(days)], [f(hk_acc_rate(k))])
        m.row("hpa::HpaKinetics::allostatic_recovery_rate", "B", [f(days)], [f(hk_rec_rate(k))])
    kins = [K, hs_with(kin=HK_DEGENERATE)[7:], [rng.log_uniform(1, 5) for _ in range(10)]]
    kins.append([3.0, 7.0, MAX, -0.0, 0.5, NAN, 1.0, MAX, 1e-300, SUB])
    for k in kins:
        for fac in [1.0 / 24.0, 0.01, 1.0, 2.0, 24.0, 0.0, -0.0, -1.0, 1e-300, SUB, MAX, INF, -INF, NAN]:
            m.row("hpa::HpaKinetics::scale_load_timescales", "B", [f(x) for x in k] + [f(fac)],
                  [f(x) for x in hk_scale(k, fac)])
    pairs = [(K, K), (K, hk_scale(K, -1.0)), (K, hk_scale(K, 0.5)), (K, hk_scale(K, 1.0)), (K, kins[2])]
    for idx in range(10):
        a = list(K)
        a[idx] = -0.0 if K[idx] == 0.0 else next_up(K[idx])
        pairs.append((K, a))
        z = list(K)
        z[idx] = NAN
        pairs.append((z, z))
    zero = list(K)
    zero[4] = 0.0
    nzero = list(K)
    nzero[4] = -0.0
    pairs.append((zero, nzero))
    for a, b in pairs:
        m.row("hpa::HpaKinetics::eq", "A", [f(x) for x in a + b], [g.b(all(x == y for x, y in zip(a, b)))])
    for crh in [0.0, -0.0, 0.1, 0.5, 0.9, 1.0, 2.0, -1.0, NAN]:
        for sens in [0.0, 0.5, 1.0, -1.0, NAN]:
            for x in [0.0, -0.0, 0.3, 0.8, 1.0, -1.0, 5.0, 1e-300, MAX, INF, -INF, NAN]:
                s, _ = hs_stress(hs_with({"crh": crh, "sensitization": sens}), x)
                m.row("hpa::HpaState::stress", "B", [f(crh), f(sens), f(x)], [f(s[0])])
    for cort in [0.2, 0.35, next_up(0.35), next_down(0.35), 0.0, 1.0, NAN, -0.0]:
        for base in [0.2, 0.0, -0.15, 0.85, NAN]:
            s = hs_with({"cortisol": cort, "cortisol_baseline": base})
            m.row("hpa::HpaState::is_stressed", "A", [f(cort), f(base)], [g.b(s[2] > s[3] + 0.15)])
    for load in [0.0, 1.0, next_up(1.0), next_down(1.0), 2.0, -1.0, INF, NAN, -0.0]:
        m.row("hpa::HpaState::is_chronic", "A", [f(load)], [g.b(load > 1.0)])
    # tick: seeded states over every dt edge.
    stressed, _ = hs_stress(S, 0.8)
    states = [S, stressed, hs_with({"crh": 0.0, "acth": 0.0, "cortisol": 0.6}),
              hs_with({"crh": 1.0, "acth": 1.0, "cortisol": 0.3}, HK_DEGENERATE),
              hs_with({"feedback_gain": 0.0, "crh": 0.4}, {"crh_feedback_tau_s": 0.0}),
              hs_with({"cortisol": 0.30000000000000004, "allostatic_load": 0.5}),
              hs_with({"cortisol": 0.25, "allostatic_load": 0.5}),
              hs_with({"cortisol": next_down(0.25), "allostatic_load": 1e-9}),
              hs_with({"cortisol": 0.95, "allostatic_load": 2.9, "sensitization": 0.9}),
              hs_with({"crh": NAN}), hs_with({"cortisol": NAN}), hs_with({"acth": INF}),
              hs_with({"allostatic_load": INF}), hs_with(kin={"adrenal_half_saturation": -1.0}),
              hs_with(kin={"pituitary_feedback": -8.0}, changes={"cortisol": 0.325}),
              hs_with(kin={"crh_clearance_tau_s": INF, "acth_tau_s": INF, "cortisol_half_life_s": INF,
                           "sensitization_tau_days": INF}),
              hs_with(kin={"allostatic_days_to_chronic": 10.0 / 24.0, "allostatic_recovery_days": 30.0 / 24.0,
                           "sensitization_tau_days": 4.0 / 24.0})]
    for _ in range(24):
        s = [rng.unit(), rng.unit(), rng.unit(), rng.uniform(0.05, 0.4), rng.uniform(0.0, 3.0), rng.unit(), rng.unit()]
        states.append(s + ([rng.log_uniform(1, 5) for _ in range(4)] + [rng.uniform(0.5, 4.0), rng.uniform(0.1, 1.0),
                                                                          rng.uniform(1.0, 16.0)]
                           + [rng.log_uniform(-1, 2) for _ in range(3)] if rng.unit() < 0.5 else K))
    for s in states:
        for dt in dts:
            out = hs_tick(s, dt)
            m.row("hpa::HpaState::tick", "C", [f(x) for x in s] + [f(dt)],
                  [g.err(out)] if isinstance(out, str) else [f(x) for x in out])
    # The HPA scenarios (class T): every Rust test's run, the reference scenarios (port plan §6.2: the 66 min
    # cortisol half-life, Weitzman 1971; allostatic load at 1.0 after 10 days and recovering over 30, McEwen 1998),
    # dt-independence of one stressor's first 10 minutes, and one-step ticks at the bench's dt.
    fast = hs_with(kin=dict(zip(HK_FIELDS, hk_scale(K, 1.0 / 24.0))))
    scenarios = [
        (S, [("stress", 0.8), ("tick", 1.0, 1200)]),
        (S, [("stress", 1.0), ("tick", 1.0, 1800)]),
        (S, [("sustain", 0.5, 1.0, 3600)]),
        (S, [("stress", 1.0), ("tick", 1.0, 2700)]),
        (S, [("stress", 0.8), ("peak", 1.0, 5 * 3600)]),
        (S, [("stress", 0.8), ("peak", 60.0, 300)]),
        (hs_with({"crh": 0.0, "acth": 0.0, "cortisol": 0.6}), [("tick", 3960.0, 1)]),
        (hs_with({"crh": 0.0, "acth": 0.0, "cortisol": 0.6}), [("tick", 1.0, 3960)]),
        (S, [("sustain", 0.02, 60.0, 360)]),
        (S, [("sustain", 0.8, 60.0, 360)]),
        (S, [("stress", 0.8), ("tick", 60.0, 1440)]),
        (S, [("sustain", 0.3, 60.0, 14 * 24 * 60)]),
        (fast, [("sustain", 0.3, 60.0, 14 * 60)]),
        (hs_with(kin=HK_DEGENERATE), [("stress", 1.0), ("tick", 0.0, 1), ("tick", 1.0, 1), ("tick", 3600.0, 1)]),
        (hs_with({"feedback_gain": 0.0}, {"crh_feedback_tau_s": 0.0}), [("stress", 1.0), ("tick", 1.0, 1)]),
        (hs_with({"allostatic_load": 1.0}), [("tick", 3600.0, 14 * 24)]),
        (S, [("sustain", 0.3, 600.0, 10 * 144), ("tick", 3600.0, 30 * 24)]),
        (S, [("stress", 0.7), ("tick", 0.016, 1)]),
        (S, [("stress", 0.9), ("tick", 0.5, 20)]),
        (S, [("stress", 0.8), ("tick", 0.016, 37500)]),
        (S, [("stress", 0.8), ("tick", 0.5, 1200)]),
        (S, [("stress", 0.8), ("tick", 1.0, 600)]),
        (S, [("stress", 0.8), ("tick", 60.0, 10)]),
        (S, [("stress", 0.8), ("tick", 600.0, 1)]),
        (S, [("stress", 0.8), ("tick", 0.0005, 2000)]),
        (S, [("stress", 0.8), ("tick", 1.0, 10), ("tick", -1.0, 1), ("tick", 1.0, 10)]),
        (S, [("stress", 0.8), ("tick", 1.0, 10), ("tick", NAN, 1)]),
    ]
    for start, ops in scenarios:
        ins, outs = hs_run(start, ops)
        m.row("hpa::HpaState::run", "T", ins, outs)
    # serde documents and Debug text.
    for k in kins:
        m.row("hpa::HpaKinetics::to_json", "A", [f(x) for x in k], [g.s(hk_json(k))])
        v = hk_value(k)
        m.row("hpa::HpaKinetics::debug", "A", [f(x) for x in k],
              [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    for s in states[:8] + [states[-1]]:
        m.row("hpa::HpaState::to_json", "A", [f(x) for x in s], [g.s(hs_json(s))])
        v = hs_value(s)
        m.row("hpa::HpaState::debug", "A", [f(x) for x in s],
              [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    for doc in hk_docs(kins):
        try:
            outs = [f(x) for x in serde_hk(py_json(doc))]
        except (ValueError, RecursionError):
            outs = [g.err("Deserialize")]
        m.row("hpa::HpaKinetics::from_json", "A", [g.sb(doc)], outs)
    for doc in hs_docs(states):
        try:
            outs = [f(x) for x in serde_hs(py_json(doc))]
        except (ValueError, RecursionError):
            outs = [g.err("Deserialize")]
        m.row("hpa::HpaState::from_json", "A", [g.sb(doc)], outs)
    return m


def hk_docs(kins):
    """HpaKinetics documents: 2.0's own, partial objects (each absent field defaulted), sequences of 0 to 11,
    serde's refusals."""
    docs = [hk_json(k).encode() for k in kins[:3]]
    full = json.loads(hk_json(kins[2]))
    docs += [b"{}", b'{"acth_tau_s":600.0}', b'{"acth_tau_s":600}', b'{"sensitization_tau_days":0.16666667}',
             b'{"acth_tau_s":600.0,"x":[1,{"y":null}]}', b'{"acth_tau_s":null}', b'{"acth_tau_s":"600"}',
             b'{"acth_tau_s":1e400}', b'{"acth_tau_s":1.0,"acth_tau_s":2.0}', b"null", b"[]", b'"x"', b"1.0"]
    seq = list(full.values())
    for n in (1, 5, 9, 10, 11):
        docs.append(json.dumps((seq + [0.0])[:n], separators=(",", ":")).encode())
    docs.append(json.dumps(seq[:3] + [None], separators=(",", ":")).encode())
    return docs


def hs_docs(states):
    """HpaState documents: 2.0's own, 1.x saves (no sensitization, no kinetics, f32 text), partial kinetics,
    sequences of 5 to 9, serde's refusals."""
    docs = [hs_json(s).encode() for s in states[:4]]
    old = (b'{"crh":0.1,"acth":0.1,"cortisol":0.2,"cortisol_baseline":0.2,\n            "allostatic_load":0.0,'
           b'"feedback_gain":0.5,"sensitization":0.0}')
    part = (b'{"crh":0.1,"acth":0.1,"cortisol":0.2,"cortisol_baseline":0.2,\n            "allostatic_load":0.0,'
            b'"feedback_gain":0.5,"kinetics":{"acth_tau_s":600.0}}')
    docs += [old, part]
    obj = json.loads(hs_json(states[8]))
    for drop in (["sensitization"], ["kinetics"], ["sensitization", "kinetics"], ["crh"], ["feedback_gain"]):
        docs.append(json.dumps({k: v for k, v in obj.items() if k not in drop}, separators=(",", ":")).encode())
    one_x = {k: v for k, v in obj.items() if k not in ("sensitization", "kinetics")}
    one_x["cortisol"] = 0.21000001
    docs.append(json.dumps(one_x, separators=(",", ":")).encode())
    seq = [v for k, v in obj.items() if k != "kinetics"] + [list(obj["kinetics"].values())]
    for n in (5, 6, 7, 8, 9):
        docs.append(json.dumps((seq + [0.0])[:n], separators=(",", ":")).encode())
    seq2 = seq[:7] + [{"acth_tau_s": 600.0}]
    docs.append(json.dumps(seq2, separators=(",", ":")).encode())
    for k, bad in (("kinetics", None), ("sensitization", None), ("kinetics", []), ("kinetics", [1.0] * 11),
                   ("crh", "0.1"), ("kinetics", {"acth_tau_s": None})):
        d = dict(obj)
        d[k] = bad
        docs.append(json.dumps(d, separators=(",", ":")).encode())
    full = hs_json(states[0])
    docs.append(full.replace('"crh":0.1', '"crh":0.1,"crh":0.2', 1).encode())
    docs.append(full.replace('"crh":0.1', '"crh":0.1,"brain":{"x":[1,2]}', 1).encode())
    docs += [b"{}", b"[]", b"null", b'"x"']
    return docs


def hpa_data():
    """src/hpa_data.cyr: hpa.rs's field names (as Debug and serde write them) and its two Defaults, from the
    source."""
    hpa_check()
    out = ["# mastishk — hpa data: HpaKinetics' and HpaState's field names and defaults", "#",
           "# GENERATED by scripts/oracle/gen.py from mastishk 1.3.0's source (rust-old/, read as text). Do not edit.",
           f"# Regenerate: {REGENERATE}", "#",
           "# Each name list is NUL-separated in declaration order, as Debug and serde write the fields, packed as",
           "# little-endian words (a literal of it would pass lint's 120 columns). The defaults are HpaKinetics::",
           "# default() and HpaState::default(); D1: every f32 literal is the nearest f64 of its decimal text.",
           "# tests/golden/hpa.tsv pins every name and value.", ""]
    out += cyr_names("_MSK_HPA_KINETICS_FIELDS", HK_FIELDS, "Rust: hpa::HpaKinetics' fields")
    out += cyr_names("_MSK_HPA_STATE_FIELDS", HS_FIELDS, "Rust: hpa::HpaState's fields")
    out.append("# Rust: HpaKinetics::default()")
    for n, x in zip(HK_FIELDS, hpa_kinetics_default()):
        out.append(f"const MSK_HPA_KINETICS_DEFAULT_{n.upper()} = {cyr_value(x)};")
    out += ["", "# Rust: HpaState::default() (its kinetics: HpaKinetics::default())"]
    for n, x in zip(HS_FIELDS[:7], hpa_state_default()):
        out.append(f"const MSK_HPA_STATE_DEFAULT_{n.upper()} = {cyr_value(x)};")
    return "\n".join(out).rstrip("\n") + "\n"


# ── chronobiology (M3 part 2) ──
#
# chronobiology.rs read as text: CircadianState (Default, tick, signal_wake, set_photoperiod,
# serotonin_photoperiod_modifier, set_light, alertness, the private update_rhythms) and the private waveforms
# (wrap_24, wrapped_offset, smooth_ramp, the melatonin, light, cortisol and temperature curves), their serde and Debug.
# In binary64 (D1), `exp` and `cos` correctly rounded (MPFR), π the f64 nearest (D12), in the source's operation order.

CS_FIELDS = ["phase_hours", "melatonin", "cortisol_circadian", "temperature_deviation", "light_exposure",
             "photoperiod_hours", "last_wake_phase"]


def cs_src():
    return rs.module_src("chronobiology")


@functools.lru_cache(maxsize=None)
def cs_check():
    """CircadianState's fields and serde attributes as the model and src/chronobiology.cyr are written: the last two
    `#[serde(default = "…")]`, the rest none; Default ends by calling update_rhythms."""
    names = rs.struct_names(cs_src(), "CircadianState")
    if names != CS_FIELDS:
        raise SystemExit(f"gen: CircadianState's fields changed: {names}")
    cont, fields = struct_serde("chronobiology", "CircadianState")
    want = [""] * 5 + ['default = "default_photoperiod",', 'default = "default_wake_phase",']
    if cont or [a for _, a in fields] != want:
        raise SystemExit(f"gen: CircadianState's serde attributes changed: {cont} {fields}")
    body = " ".join(rs.fn_body(rs.block(cs_src(), r"impl Default for CircadianState \{"), "default").split())
    if not body.endswith("state.update_rhythms(); state }"):
        raise SystemExit("gen: CircadianState::default no longer ends with update_rhythms")
    return True


@functools.lru_cache(maxsize=None)
def cs_literal():
    """CircadianState::default()'s struct literal, before update_rhythms: {field: (value, via fn or None)}."""
    cs_check()
    out = {}
    for fld, text in rs.default_fields(cs_src(), "CircadianState", CS_FIELDS):
        m = re.fullmatch(r"(\w+)\(\)", text)
        via = None
        if m:
            via = m.group(1)
            text = " ".join(rs.fn_body(cs_src(), via)[1:-1].split())
        out[fld] = (float(rs.eval_const(text, {})), via)
    return out


def cs_k(name):
    return module_consts("chronobiology")[name]


def cs_wrap_24(x):
    if 0.0 <= x < 24.0:
        w = x
    elif -24.0 <= x < 0.0:
        w = x + 24.0
    elif 24.0 <= x < 48.0:
        w = x - 24.0
    else:
        w = rem_euclid(x, 24.0)
    return w - 24.0 if w >= 24.0 else w


def cs_wrapped_offset(hour, anchor, lo):
    return cs_wrap_24(hour - anchor - lo) + lo


_CS_COS = {}


def cs_smooth_ramp(x):
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    a = x * math.pi
    k = bits(a)
    if k not in _CS_COS:
        _CS_COS[k] = mpfr_ref.cos(a)
    return 0.5 * (1.0 - _CS_COS[k])


def cs_melatonin_curve(hour):
    d = cs_wrapped_offset(hour, cs_k("MELATONIN_CURVE_PEAK"), -12.0)
    if d < 0.0:
        return cs_smooth_ramp(1.0 + d / cs_k("MELATONIN_CURVE_RISE_HOURS"))
    return cs_smooth_ramp(1.0 - d / cs_k("MELATONIN_CURVE_FALL_HOURS"))


def cs_light_factor(lux):
    m = rmax(lux, 0.0)
    l2 = m * m
    sup = cs_k("MELATONIN_LIGHT_FACTOR_MAX_SUPPRESSION")
    if math.isinf(l2):
        # 2.0.1, audit M1 (ADR 002 row 26): where l² overflows, the factor's limit 1 − sup, which the finite path
        # reaches already at 1e154. Rust computes inf/inf there and returns NaN.
        return 1.0 - sup
    half = cs_k("MELATONIN_LIGHT_FACTOR_HALF_LUX")
    return 1.0 - sup * l2 / (l2 + half * half)


def cs_cortisol_curve(hour, wake):
    nadir, waking = cs_k("CORTISOL_CURVE_NADIR"), cs_k("CORTISOL_CURVE_WAKING")
    d = cs_wrapped_offset(hour, wake, -4.0)
    if d < 0.0:
        circadian = cs_smooth_ramp(1.0 + d / cs_k("CORTISOL_CURVE_PRE_WAKE_RISE_HOURS"))
    else:
        circadian = cs_smooth_ramp(1.0 - d / cs_k("CORTISOL_CURVE_DAY_DECLINE_HOURS"))
    x = d / cs_k("CORTISOL_CURVE_CAR_PEAK_HOURS")
    car = cs_k("CORTISOL_CURVE_CAR_AMPLITUDE") * x * hpa_exp(1.0 - x) if 0.0 <= x < 25.0 else 0.0
    return rclamp(nadir + (waking - nadir) * circadian + car, 0.0, 1.0)


def cs_temperature_curve(hour):
    rise = cs_k("TEMPERATURE_CURVE_RISE_HOURS")
    d = cs_wrapped_offset(hour, cs_k("TEMPERATURE_CURVE_NADIR"), 0.0)
    if d < rise:
        return cs_smooth_ramp(d / rise) - 0.5
    return cs_smooth_ramp(1.0 - (d - rise) / (24.0 - rise)) - 0.5


def cs_update(s):
    """update_rhythms on the flattened state."""
    s = list(s)
    h = s[0]
    s[1] = rclamp(cs_melatonin_curve(h) * cs_light_factor(s[4]), 0.0, 1.0)
    s[2] = cs_cortisol_curve(h, s[6])
    s[3] = cs_temperature_curve(h)
    return s


@functools.lru_cache(maxsize=None)
def cs_default():
    lit = cs_literal()
    return tuple(cs_update([lit[n][0] for n in CS_FIELDS]))


def cs_tick(s, dt):
    err = validate_dt(dt)
    if err:
        return err
    s = list(s)
    s[0] = cs_wrap_24(s[0] + dt)
    return cs_update(s)


def cs_with(**changes):
    s = list(cs_default())
    for name, x in changes.items():
        s[CS_FIELDS.index(name)] = x
    return s


def cs_photoperiod_modifier(p):
    return 0.7 + 0.6 * rclamp((p - 6.0) / 12.0, 0.0, 1.0)


def cs_alertness(mel, temp):
    return rclamp((1.0 - mel) * 0.6 + (temp + 0.5) * 0.4, 0.0, 1.0)


def cs_max_by_hour(fn):
    """The Rust tests' max_by_hour: over hours i / 100 for i in 0..2400, the first (hour, value) with the largest
    value (the fold's strict `>`), starting from (0, the lowest finite value)."""
    best = (0.0, -MAX)
    for k in range(2400):
        h = k / 100.0
        v = fn(h)
        if v > best[1]:
            best = (h, v)
    return best


CS_CURVES = {0: lambda h, w: cs_melatonin_curve(h), 1: lambda h, w: -cs_temperature_curve(h),
             2: lambda h, w: cs_temperature_curve(h), 3: cs_cortisol_curve}


def cs_run(start, ops):
    """A scenario from `start`: ("tick", dt, n), ("wake",), ("photo", x), ("light", x), ("scan", dt, n): n ticks
    tracking the highest melatonin, the lowest temperature deviation and the highest circadian cortisol, each with its
    tick index (the first such tick; from the values before the scan). Returns (input tokens, output tokens): the final
    state and each scan's six values, or the first refusal."""
    ins = [f(x) for x in start]
    s = list(start)
    scans = []
    for op in ops:
        if op[0] == "wake":
            ins.append(i(2))
            s[6] = s[0]
            continue
        if op[0] in ("photo", "light"):
            ins += [i(3 if op[0] == "photo" else 4), f(op[1])]
            if op[0] == "photo":
                s[5] = rclamp(op[1], 6.0, 18.0)
            else:
                s[4] = rmax(op[1], 0.0)
            continue
        ins += [i(1 if op[0] == "tick" else 5), f(op[1]), i(op[2])]
        mel, mel_at, tmp, tmp_at, cor, cor_at = s[1], 0, s[3], 0, s[2], 0
        for t in range(op[2]):
            s = cs_tick(s, op[1])
            if isinstance(s, str):
                return ins, [g.err(s)]
            if s[1] > mel:
                mel, mel_at = s[1], t
            if s[3] < tmp:
                tmp, tmp_at = s[3], t
            if s[2] > cor:
                cor, cor_at = s[2], t
        if op[0] == "scan":
            scans += [f(mel), i(mel_at), f(tmp), i(tmp_at), f(cor), i(cor_at)]
    return ins, [f(x) for x in s] + scans


def cs_json(s):
    return "{" + ",".join(f'"{n}":{rs.json_f64(x)}' for n, x in zip(CS_FIELDS, s)) + "}"


def cs_value(s):
    return ("struct", "CircadianState", [(n, ("f64", x)) for n, x in zip(CS_FIELDS, s)])


def serde_cs(v):
    """CircadianState by serde: the first five fields required, photoperiod_hours (12.0) and last_wake_phase (7.0)
    from their default functions; a sequence of 5 to 7."""
    lit = cs_literal()
    specs = [(n, serde_f64, MISSING) for n in CS_FIELDS[:5]]
    specs += [(n, serde_f64, lit[n][0]) for n in CS_FIELDS[5:]]
    return serde_defaulted(v, specs, "CircadianState")


def chronobiology_rows():
    """chronobiology.rs (M3 part 2): every public method of CircadianState, its Default, the private update_rhythms
    and waveforms (each over a 24 h grid at 1 min, plus edges), the Rust tests' max_by_hour extremes, scenarios (class
    T), serde documents and Debug text. Class C where `exp` or `cos` runs, B for the other arithmetic, A for the rest."""
    m = g.Module("chronobiology")
    rng = Rng(0x63726E31)  # "crn1"
    D = list(cs_default())
    m.row("chronobiology::CircadianState::default", "C", [], [f(x) for x in D])
    # wrap_24 and wrapped_offset: every range edge, the Rust test's grid, far-off values (rem_euclid).
    xs = [0.0, -0.0, 24.0, next_down(24.0), next_up(24.0), -24.0, next_up(-24.0), next_down(-24.0), 48.0,
          next_down(48.0), 47.5, -1e-9, -1e-17, -SUB, SUB, 1e-17, 12.0, -12.0, 23.999999999999996, 72.25, -72.25,
          1e6 + 0.1, -1e6 - 0.1, 1e30, -1e30, MAX, -MAX, INF, -INF, NAN, 2.0 ** 60, -(2.0 ** 60) + 0.5]
    xs += [k * 0.137 for k in range(-2000, 2000, 7)]
    for x in xs:
        m.row("chronobiology::wrap_24", "B", [f(x)], [f(cs_wrap_24(x))])
    for hour, anchor, lo in [(3.0, 3.0, -12.0), (15.0, 3.0, -12.0), (2.9, 3.0, -12.0), (7.0, 7.0, -4.0),
                             (2.999999, 7.0, -4.0), (3.0, 7.0, -4.0), (23.0, 7.0, -4.0), (4.5, 4.5, 0.0),
                             (4.499999, 4.5, 0.0), (0.0, 23.0, -4.0), (NAN, 7.0, -4.0), (8.0, NAN, -4.0),
                             (8.0, 7.0, NAN), (INF, 7.0, -4.0), (-3.0, 7.0, -4.0), (30.0, 3.0, -12.0)]:
        m.row("chronobiology::wrapped_offset", "B", [f(hour), f(anchor), f(lo)],
              [f(cs_wrapped_offset(hour, anchor, lo))])
    ramps = [0.0, -0.0, 1.0, next_down(1.0), next_up(0.0), SUB, 1e-300, 1e-8, 0.25, 0.5, 0.75, 1.0 / 3.0, -1.0, 2.0,
             1e300, INF, -INF, NAN]
    ramps += [rng.unit() for _ in range(40)]
    for x in ramps:
        m.row("chronobiology::smooth_ramp", "C", [f(x)], [f(cs_smooth_ramp(x))])
    # The 24 h waveforms at 1 min, and edges.
    hours = [k / 60.0 for k in range(1440)]
    edges = [-0.0, 24.0, next_down(24.0), 3.0, next_down(3.0), 7.5, 21.0, 4.5, 18.0, 15.0, -3.0, 30.0, 1e6, -1e6,
             MAX, INF, -INF, NAN]
    for h in hours + edges:
        m.row("chronobiology::melatonin_curve", "C", [f(h)], [f(cs_melatonin_curve(h))])
        m.row("chronobiology::temperature_curve", "C", [f(h)], [f(cs_temperature_curve(h))])
        m.row("chronobiology::cortisol_curve", "C", [f(h), f(7.0)], [f(cs_cortisol_curve(h, 7.0))])
    wake_edges = [(7.0, 7.0), (7.6, 7.0), (7.0 + 15.0, 7.0), (next_down(22.0), 7.0), (3.0, 7.0), (next_down(3.0), 7.0),
                  (23.0, 23.0), (2.0, 23.0), (0.0, 0.0), (5.0, 5.0), (10.6, 10.0), (8.0, -1.0), (8.0, 30.0),
                  (8.0, NAN), (NAN, 7.0), (8.0, INF)]
    wake_edges += [(k / 12.0, 23.0) for k in range(288)]
    wake_edges += [(rng.uniform(0.0, 24.0), rng.uniform(0.0, 24.0)) for _ in range(60)]
    for h, w in wake_edges:
        m.row("chronobiology::cortisol_curve", "C", [f(h), f(w)], [f(cs_cortisol_curve(h, w))])
    luxes = [0.0, -0.0, -1.0, 1.0, 50.0, 99.0, 100.0, 101.0, 500.0, 1000.0, 10000.0, 1e154, 1e155, 1e300, MAX, INF,
             -INF, NAN, SUB]
    luxes += [rng.log_uniform(-2, 5) for _ in range(30)]
    for lux in luxes:
        m.row("chronobiology::melatonin_light_factor", "B", [f(lux)], [f(cs_light_factor(lux))])
    # The Rust tests' max_by_hour extremes (class T: 2,400 evaluations each).
    for cid, w in [(0, 7.0), (1, 7.0), (2, 7.0), (3, 7.0), (3, 5.0), (3, 10.0), (3, 23.0), (3, 0.0)]:
        h, v = cs_max_by_hour(lambda hh: CS_CURVES[cid](hh, w))
        m.row("chronobiology::max_by_hour", "T", [i(cid), f(w)], [f(h), f(v)])
    # CircadianState's methods.
    states = [D, cs_with(phase_hours=3.0, light_exposure=0.0), cs_with(phase_hours=-3.0), cs_with(phase_hours=23.0),
              cs_with(phase_hours=next_down(24.0)), cs_with(phase_hours=NAN), cs_with(phase_hours=INF),
              cs_with(light_exposure=NAN), cs_with(last_wake_phase=NAN), cs_with(phase_hours=1e9, light_exposure=-5.0)]
    for _ in range(20):
        states.append([rng.uniform(0.0, 24.0), rng.unit(), rng.unit(), rng.uniform(-0.5, 0.5),
                       rng.log_uniform(-1, 4), rng.uniform(6.0, 18.0), rng.uniform(0.0, 24.0)])
    dts = [0.0, -0.0, 1.0 / 3600.0, 1.0 / 60.0, 0.016 / 3600.0, 0.25, 1.0, 6.0, 23.0, 24.0, 25.0, 1000.0, 1e30, MAX,
           SUB, -1.0, -SUB, NAN, INF, -INF]
    for s in states:
        for dt in dts:
            out = cs_tick(s, dt)
            m.row("chronobiology::CircadianState::tick", "C", [f(x) for x in s] + [f(dt)],
                  [g.err(out)] if isinstance(out, str) else [f(x) for x in out])
        m.row("chronobiology::CircadianState::update_rhythms", "C", [f(x) for x in s], [f(x) for x in cs_update(s)])
        m.row("chronobiology::CircadianState::alertness", "B", [f(s[1]), f(s[3])], [f(cs_alertness(s[1], s[3]))])
    for mel in [0.0, 1.0, 0.5, NAN, -0.0, 2.0]:
        for tmp in [-0.5, 0.5, 0.0, -2.0, 2.0, NAN]:
            m.row("chronobiology::CircadianState::alertness", "B", [f(mel), f(tmp)], [f(cs_alertness(mel, tmp))])
    for x in [6.0, 18.0, 12.0, 8.0, 16.0, 5.9, 18.1, 0.0, -0.0, -6.0, 1e30, INF, -INF, NAN, next_down(6.0),
              next_up(18.0)]:
        m.row("chronobiology::CircadianState::set_photoperiod", "A", [f(x)], [f(rclamp(x, 6.0, 18.0))])
        m.row("chronobiology::CircadianState::serotonin_photoperiod_modifier", "B", [f(x)],
              [f(cs_photoperiod_modifier(x))])
    for x in [0.0, -0.0, -1.0, 1.0, 500.0, -SUB, SUB, MAX, INF, -INF, NAN]:
        m.row("chronobiology::CircadianState::set_light", "A", [f(x)], [f(rmax(x, 0.0))])
    for ph in [8.0, 0.0, -0.0, 23.5, NAN]:
        m.row("chronobiology::CircadianState::signal_wake", "A", [f(ph)], [f(ph)])
    # Scenarios (class T): the Rust tests' runs, and the plan's 24 h waveforms through the state at 1 min.
    minute, quarter = 1.0 / 60.0, 0.25
    scenarios = [
        (D, [("tick", 6.0, 1)]),
        (cs_with(phase_hours=23.0), [("tick", 3.0, 1)]),
        (cs_with(phase_hours=-3.0), [("tick", 1.0, 1)]),
        (cs_with(phase_hours=3.0, light_exposure=0.0), [("tick", 0.0, 1)]),
        (cs_with(phase_hours=3.0, light_exposure=1000.0), [("tick", 0.0, 1)]),
        (cs_with(phase_hours=0.0, light_exposure=0.0), [("scan", minute, 1440)]),
        (cs_with(phase_hours=0.0, light_exposure=0.0), [("scan", 1.0 / 3600.0, 3600), ("scan", quarter, 96)]),
        (D, [("scan", minute, 7 * 1440)]),
        (D, [("tick", 16.0, 1), ("light", 0.0), ("scan", quarter, 32), ("wake",), ("light", 800.0),
             ("scan", minute, 960)]),
        (D, [("photo", 8.0), ("tick", 1.0, 72), ("photo", 30.0), ("light", -4.0), ("tick", 0.016 / 3600.0, 3600)]),
        (cs_with(phase_hours=1e9), [("tick", 0.5, 4)]),
        (D, [("tick", 1.0, 3), ("tick", -1.0, 1), ("tick", 1.0, 3)]),
        (D, [("tick", 2.0, 2), ("tick", NAN, 1)]),
    ]
    for start, ops in scenarios:
        ins, outs = cs_run(start, ops)
        m.row("chronobiology::CircadianState::run", "T", ins, outs)
    for s in states[:12]:
        m.row("chronobiology::CircadianState::to_json", "A", [f(x) for x in s], [g.s(cs_json(s))])
        v = cs_value(s)
        m.row("chronobiology::CircadianState::debug", "A", [f(x) for x in s],
              [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    for doc in cs_docs(states):
        try:
            outs = [f(x) for x in serde_cs(py_json(doc))]
        except (ValueError, RecursionError):
            outs = [g.err("Deserialize")]
        m.row("chronobiology::CircadianState::from_json", "A", [g.sb(doc)], outs)
    return m


def cs_docs(states):
    """CircadianState documents: 2.0's own, 1.x saves without photoperiod_hours or last_wake_phase (in f32 text),
    sequences of 4 to 8, serde's refusals."""
    docs = [cs_json(s).encode() for s in states[:4]]
    obj = json.loads(cs_json(states[12]))
    for drop in (["photoperiod_hours"], ["last_wake_phase"], ["photoperiod_hours", "last_wake_phase"],
                 ["phase_hours"], ["light_exposure"]):
        docs.append(json.dumps({k: v for k, v in obj.items() if k not in drop}, separators=(",", ":")).encode())
    one_x = {k: v for k, v in obj.items() if k not in ("photoperiod_hours", "last_wake_phase")}
    one_x["phase_hours"] = 8.016666
    docs.append(json.dumps(one_x, separators=(",", ":")).encode())
    seq = list(obj.values())
    for n in (4, 5, 6, 7, 8):
        docs.append(json.dumps((seq + [0.0])[:n], separators=(",", ":")).encode())
    for k, bad in (("photoperiod_hours", None), ("melatonin", None), ("last_wake_phase", "7"), ("phase_hours", True)):
        d = dict(obj)
        d[k] = bad
        docs.append(json.dumps(d, separators=(",", ":")).encode())
    full = cs_json(states[0])
    docs.append(full.replace('"phase_hours":8.0', '"phase_hours":8.0,"phase_hours":9.0', 1).encode())
    docs.append(full.replace('"phase_hours":8.0', '"phase_hours":8.0,"scn":{"x":[1,2]}', 1).encode())
    docs.append(full.replace('"phase_hours":8.0', '"phase_hours":1e400', 1).encode())
    docs += [b"{}", b"[]", b"null", b'"x"']
    return docs


def chronobiology_data():
    """src/chronobiology_data.cyr: CircadianState's field names and its Default's literal, from the source."""
    lit = cs_literal()
    out = ["# mastishk — chronobiology data: CircadianState's field names and default literal", "#",
           "# GENERATED by scripts/oracle/gen.py from mastishk 1.3.0's source (rust-old/, read as text). Do not edit.",
           f"# Regenerate: {REGENERATE}", "#",
           "# The name list is NUL-separated in declaration order, as Debug and serde write the fields, packed as",
           "# little-endian words. The values are CircadianState::default()'s struct literal, before its",
           "# update_rhythms() call fills the three rhythm fields from the phase; photoperiod_hours and",
           "# last_wake_phase come through their `#[serde(default = \"…\")]` functions, which supply the same values to",
           "# a document that lacks them. D1: every f32 literal is the nearest f64 of its decimal text.",
           "# tests/golden/chronobiology.tsv pins every name and value.", ""]
    out += cyr_names("_MSK_CIRCADIAN_STATE_FIELDS", CS_FIELDS, "Rust: chronobiology::CircadianState's fields")
    out.append("# Rust: CircadianState::default()'s literal")
    for n in CS_FIELDS:
        x, via = lit[n]
        if via:
            out.append(f"# through {via}()")
        out.append(f"const MSK_CIRCADIAN_STATE_DEFAULT_{n.upper()} = {cyr_value(x)};")
    return "\n".join(out).rstrip("\n") + "\n"


# ── sleep (M3 part 3) ──
#
# sleep.rs read as text: SleepStage, SleepState (Default, sleep_pressure, is_asleep, recovery_multiplier,
# consolidation_rate, tick_adenosine, fall_asleep, wake_up, tick_stage_transitions) and the private next_transition,
# nrem3_duration and rem_duration, their serde and Debug. In binary64 (D1), `exp` correctly rounded (MPFR), in the
# source's operation order; the transition loop transcribed with its 64-transition cap.

SL_FIELDS = ["stage", "adenosine", "sleep_debt", "time_in_stage", "total_sleep", "cycles_completed", "post_nrem3"]
SL_TYPES = ["SleepStage", "f32", "f32", "f32", "f32", "u32", "bool"]
SL_WAKE, SL_NREM1, SL_NREM2, SL_NREM3, SL_REM = range(5)
U32_MAX = 2 ** 32 - 1


def sl_src():
    return rs.module_src("sleep")


@functools.lru_cache(maxsize=None)
def sl_stages():
    """SleepStage's variants in declaration order (their values, ADR 002 row 9)."""
    body = rs.block(sl_src(), r"pub enum SleepStage\b[^{]*\{")
    names = re.findall(r"^\s*([A-Z]\w*),", body, re.M)
    if names != ["Wake", "Nrem1", "Nrem2", "Nrem3", "Rem"]:
        raise SystemExit(f"gen: SleepStage's variants changed: {names}")
    return names


@functools.lru_cache(maxsize=None)
def sl_check():
    """SleepState's fields, their types and serde attributes as the model and src/sleep.cyr are written: post_nrem3
    `#[serde(default)]`, the rest none."""
    names = rs.struct_names(sl_src(), "SleepState")
    body = rs.block(sl_src(), r"pub struct SleepState\b[^{;]*\{")
    types = re.findall(r"^\s*pub \w+: (\w+),", body, re.M)
    if names != SL_FIELDS or types != SL_TYPES:
        raise SystemExit(f"gen: SleepState's fields changed: {names} {types}")
    cont, fields = struct_serde("sleep", "SleepState")
    if cont or [a for _, a in fields] != [""] * 6 + ["default,"]:
        raise SystemExit(f"gen: SleepState's serde attributes changed: {cont} {fields}")
    return True


@functools.lru_cache(maxsize=None)
def sl_literal():
    """SleepState::default()'s literal: (stage, the four f64s, cycles_completed, post_nrem3 as 0 / 1)."""
    sl_check()
    out = []
    for fld, text in rs.default_fields(sl_src(), "SleepState", SL_FIELDS):
        if fld == "stage":
            m = re.fullmatch(r"SleepStage::(\w+)", text)
            out.append(sl_stages().index(m.group(1)))
        elif fld == "cycles_completed":
            out.append(int(text))
        elif fld == "post_nrem3":
            out.append({"false": 0, "true": 1}[text])
        else:
            out.append(float(rs.eval_const(text, {})))
    return tuple(out)


@functools.lru_cache(maxsize=None)
def sl_rate(fn):
    """The arms of `fn recovery_multiplier` / `fn consolidation_rate`: each stage's value, in stage order."""
    arms = dict(re.findall(r"SleepStage::(\w+) => ([\d.]+),", rs.fn_body(sl_src(), fn)))
    if sorted(arms) != sorted(sl_stages()):
        raise SystemExit(f"gen: {fn}'s arms changed: {arms}")
    return [float(rs.eval_const(arms[n], {})) for n in sl_stages()]


def sl_k(name):
    return module_consts("sleep")[name]


def sl_pressure(aden, debt):
    return rclamp(aden * 0.7 + (debt / 24.0) * 0.3, 0.0, 1.0)


def sl_nrem3(aden):
    return rclamp(sl_k("NREM3_HOURS_PER_PRESSURE") * (aden - sl_k("NREM3_PRESSURE_FLOOR")), 0.0,
                  sl_k("MAX_NREM3_HOURS"))


def sl_rem(cycles):
    return rmin(sl_k("FIRST_REM_HOURS") + sl_k("REM_GROWTH_HOURS") * float(cycles), sl_k("MAX_REM_HOURS"))


def sl_opening_nrem2(aden, cycles):
    """The opening NREM2's length and whether NREM3 follows (next_transition's NREM2 arm)."""
    onset = sl_k("NREM1_HOURS") if cycles == 0 else 0.0
    has = sl_nrem3(aden) > sl_k("MIN_NREM3_HOURS")
    ret = sl_k("RETURN_NREM2_HOURS") if has else 0.0
    return rmax(sl_k("CYCLE_HOURS") - sl_nrem3(aden) - ret - sl_rem(cycles) - onset, sl_k("MIN_NREM2_HOURS")), has


def sl_next(s):
    """next_transition: (next stage, the current stage's duration), or None."""
    stage, aden, _, tis, _, cyc, post = s
    nrem3, rem = sl_nrem3(aden), sl_rem(cyc)
    n1, ret = sl_k("NREM1_HOURS"), sl_k("RETURN_NREM2_HOURS")
    if stage == SL_NREM1 and tis > n1:
        return SL_NREM2, n1
    if stage == SL_NREM2 and post:
        return (SL_REM, ret) if tis > ret else None
    if stage == SL_NREM2:
        nrem2, has = sl_opening_nrem2(aden, cyc)
        if tis > nrem2:
            return (SL_NREM3 if has else SL_REM), nrem2
        return None
    if stage == SL_NREM3 and tis > nrem3:
        return SL_NREM2, nrem3
    if stage == SL_REM and tis > rem:
        return SL_NREM2, rem
    return None


def sl_transitions(s, dt):
    """tick_stage_transitions: (the state after, the number of transitions made)."""
    s = list(s)
    if s[0] == SL_WAKE or not (math.isfinite(dt) and dt > 0.0):
        return s, 0
    s[3] = s[3] + dt
    n = 0
    for _ in range(int(sl_k("MAX_TRANSITIONS_PER_TICK"))):
        nt = sl_next(s)
        if nt is None:
            break
        nxt, dur = nt
        if s[0] == SL_REM:
            s[5] = (s[5] + 1) & U32_MAX
        s[6] = 1 if s[0] == SL_NREM3 and nxt == SL_NREM2 else 0
        s[0] = nxt
        s[3] = s[3] - dur
        n += 1
    return s, n


def sl_tick_adenosine(s, dt):
    err = validate_dt(dt)
    if err:
        return err
    s = list(s)
    if s[0] == SL_WAKE:
        alpha = 1.0 - hpa_exp(-dt / 18.2)
        s[1] = s[1] + (1.0 - s[1]) * alpha
        s[2] = s[2] + rmax(dt, 0.0) * 0.125
    else:
        s[1] = s[1] * hpa_exp(-dt / 4.2)
        s[2] = rmax(s[2] - dt * 0.25, 0.0)
        s[4] = s[4] + dt
    s[1] = rclamp(s[1], 0.0, 1.0)
    return s


def sl_fall_asleep(s):
    s = list(s)
    if s[0] == SL_WAKE:
        s[0], s[3], s[4], s[5], s[6] = SL_NREM1, 0.0, 0.0, 0, 0
    return s


def sl_wake_up(s):
    s = list(s)
    if s[0] != SL_WAKE:
        s[0], s[3], s[6] = SL_WAKE, 0.0, 0
    return s


def sl_with(**changes):
    s = list(sl_literal())
    for name, x in changes.items():
        s[SL_FIELDS.index(name)] = x
    return s


def sl_toks(s):
    return [i(s[0])] + [f(x) for x in s[1:5]] + [i(s[5]), g.b(s[6])]


SL_OPS = {"aden": 1, "stages": 2, "night": 3, "night_sa": 4, "sleep": 5, "wake": 6, "stage": 7}


def sl_run(start, ops):
    """A scenario from `start`: ("aden", dt, n) n tick_adenosine; ("stages", dt, n) n tick_stage_transitions;
    ("night", dt, n) n steps of tick_adenosine then tick_stage_transitions, as the Rust tests' night() steps, and
    ("night_sa", dt, n) the other order (test_full_night_completes_cycles), each tallying what night() tallies;
    ("sleep",) fall_asleep; ("wake",) wake_up; ("stage", k) the stage set as a field. Returns (input tokens, output
    tokens): the final state, the transitions made in all, and per night: its transitions, the hours in NREM1, NREM2,
    NREM3 and REM after each step, NREM3's and REM's hours by cycle (min(cycles_completed, 7)), and the stage sequence
    (its length, the first 8 stages, -1 after its end). The first refusal ends the row."""
    ins = sl_toks(start)
    s = list(start)
    total = 0
    nights = []
    for op in ops:
        ins.append(i(SL_OPS[op[0]]))
        if op[0] in ("sleep", "wake"):
            s = sl_fall_asleep(s) if op[0] == "sleep" else sl_wake_up(s)
            continue
        if op[0] == "stage":
            ins.append(i(op[1]))
            s[0] = op[1]
            continue
        dt, n = op[1], op[2]
        ins += [f(dt), i(n)]
        made = 0
        hours, n3c, remc, seq = [0.0] * 4, [0.0] * 8, [0.0] * 8, [s[0]]
        for _ in range(n):
            if op[0] in ("aden", "night"):
                s = sl_tick_adenosine(s, dt)
                if isinstance(s, str):
                    return ins, [g.err(s)]
            if op[0] in ("stages", "night", "night_sa"):
                s, c = sl_transitions(s, dt)
                made += c
            if op[0] == "night_sa":
                s = sl_tick_adenosine(s, dt)
                if isinstance(s, str):
                    return ins, [g.err(s)]
            if op[0] in ("night", "night_sa"):
                cyc = min(s[5], 7)
                if SL_NREM1 <= s[0] <= SL_REM:
                    hours[s[0] - 1] += dt
                if s[0] == SL_NREM3:
                    n3c[cyc] += dt
                if s[0] == SL_REM:
                    remc[cyc] += dt
                if s[0] != seq[-1]:
                    seq.append(s[0])
        total += made
        if op[0] in ("night", "night_sa"):
            nights += ([i(made)] + [f(x) for x in hours + n3c + remc] + [i(len(seq))]
                       + [i(x) for x in (seq + [-1] * 8)[:8]])
    return ins, sl_toks(s) + [i(total)] + nights


def sl_json(s):
    parts = [f'"stage":"{sl_stages()[s[0]]}"'] + [f'"{n}":{rs.json_f64(x)}' for n, x in zip(SL_FIELDS[1:5], s[1:5])]
    parts += [f'"cycles_completed":{s[5]}', f'"post_nrem3":{"true" if s[6] else "false"}']
    return "{" + ",".join(parts) + "}"


def sl_value(s):
    return ("struct", "SleepState", [("stage", ("unit", sl_stages()[s[0]]))]
            + [(n, ("f64", x)) for n, x in zip(SL_FIELDS[1:5], s[1:5])]
            + [("cycles_completed", ("int", s[5])), ("post_nrem3", ("bool", s[6]))])


def serde_bool(v):
    if not isinstance(v, bool):
        raise ValueError("not a bool")
    return 1 if v else 0


def serde_sl(v):
    """SleepState by serde: every field required but post_nrem3, which `#[serde(default)]` makes false when absent; a
    sequence of 6 or 7. The stage by name, cycles_completed a u32."""
    specs = [("stage", lambda x: serde_unit(x, sl_stages()), MISSING)]
    specs += [(n, serde_f64, MISSING) for n in SL_FIELDS[1:5]]
    specs += [("cycles_completed", lambda x: serde_int(x, 0, U32_MAX), MISSING), ("post_nrem3", serde_bool, 0)]
    return serde_defaulted(v, specs, "SleepState")


def sl_bisect(pred, lo, hi):
    """The smallest f64 in (lo, hi] where the monotone predicate holds (it fails at lo, holds at hi), by bits; both
    positive."""
    a, b = bits(lo), bits(hi)
    while b - a > 1:
        mid = (a + b) // 2
        if pred(from_bits(mid)):
            b = mid
        else:
            a = mid
    return from_bits(b)


def sleep_rows():
    """sleep.rs (M3 part 3): SleepStage's Debug and serde; every public method of SleepState and its Default; the
    private next_transition, nrem3_duration and rem_duration at each threshold and one ulp either side; the transition
    loop at its 64-transition cap; full nights at several dt with transition counts (class T); serde documents and
    Debug text. Class C where `exp` runs, B for the other arithmetic, A for stages, counts, flags and text."""
    m = g.Module("sleep")
    rng = Rng(0x736C7031)  # "slp1"
    st = sl_stages()
    D = list(sl_literal())
    m.row("sleep::SleepState::default", "A", [], sl_toks(D))
    # SleepStage: a variant's input is its name (e:) and its value (i:); a read variant is its value.
    for k, v in enumerate(st):
        m.row("sleep::SleepStage::debug", "A", [g.e("SleepStage", v), i(k)], [g.s(v), g.s(v)])
        m.row("sleep::SleepStage::to_json", "A", [g.e("SleepStage", v), i(k)], [g.s(f'"{v}"')])
    for doc in rc_unit_docs(st):
        k = rc_try(lambda x: serde_unit(x, st), doc)
        m.row("sleep::SleepStage::from_json", "A", [g.sb(doc)], [g.err("Deserialize") if k is None else i(k)])
    # The per-stage maps.
    for k, v in enumerate(st):
        m.row("sleep::SleepState::is_asleep", "A", [g.e("SleepStage", v), i(k)], [g.b(k != SL_WAKE)])
        m.row("sleep::SleepState::recovery_multiplier", "A", [g.e("SleepStage", v), i(k)],
              [f(sl_rate("recovery_multiplier")[k])])
        m.row("sleep::SleepState::consolidation_rate", "A", [g.e("SleepStage", v), i(k)],
              [f(sl_rate("consolidation_rate")[k])])
    # sleep_pressure.
    adens = [0.0, -0.0, 0.3, 0.62, 1.0, 0.09, -1.0, 2.0, 1.5, SUB, 1e300, MAX, INF, -INF, NAN]
    debts = [0.0, -0.0, 1.0, 8.0, 24.0, 48.0, 16.0 / 3.0, -5.0, 1e308, MAX, INF, NAN]
    pairs = [(a, d) for a in adens for d in debts] + [(rng.unit(), rng.uniform(0.0, 30.0)) for _ in range(40)]
    for a, d in pairs:
        m.row("sleep::SleepState::sleep_pressure", "B", [f(a), f(d)], [f(sl_pressure(a, d))])
    # nrem3_duration and rem_duration, with their branch points: the 1-min NREM3 threshold, the floor and the cap.
    floor, n3max = sl_k("NREM3_PRESSURE_FLOOR"), sl_k("MAX_NREM3_HOURS")
    a_min = sl_bisect(lambda a: sl_nrem3(a) > sl_k("MIN_NREM3_HOURS"), floor, 1.0)
    a_cap = sl_bisect(lambda a: sl_nrem3(a) >= n3max, floor, 1.0)
    edge_adens = [floor, next_up(floor), next_down(floor), a_min, next_down(a_min), a_cap, next_down(a_cap), 0.62,
                  0.85, 0.4]
    for a in adens + edge_adens + [rng.unit() for _ in range(40)]:
        m.row("sleep::SleepState::nrem3_duration", "B", [f(a)], [f(sl_nrem3(a))])
    cycs = list(range(12)) + [100, 2 ** 31, U32_MAX]
    for c in cycs:
        m.row("sleep::SleepState::rem_duration", "B", [i(c)], [f(sl_rem(c))])
    # next_transition at each threshold and one ulp either side.
    probes = []

    def around(x):
        return [x, next_up(x), next_down(x)]

    for t in around(sl_k("NREM1_HOURS")) + [0.0, -0.0, -1.0, NAN, INF, 1e30]:
        probes.append(sl_with(stage=SL_NREM1, adenosine=0.62, time_in_stage=t))
    for t in around(sl_k("RETURN_NREM2_HOURS")) + [0.0, NAN, 1e30]:
        for c in (0, 3):
            probes.append(sl_with(stage=SL_NREM2, adenosine=0.62, time_in_stage=t, cycles_completed=c, post_nrem3=1))
    for a in edge_adens + [0.3, 0.2, 0.0, 1.0, NAN, INF, -INF]:
        for c in (0, 1, 2, 3, 4, 7, U32_MAX):
            thr, _ = sl_opening_nrem2(a, c)
            for t in around(thr):
                probes.append(sl_with(stage=SL_NREM2, adenosine=a, time_in_stage=t, cycles_completed=c))
    for a in edge_adens + [1.0, NAN]:
        for t in around(sl_nrem3(a)) + [NAN]:
            probes.append(sl_with(stage=SL_NREM3, adenosine=a, time_in_stage=t, cycles_completed=1))
    for c in cycs:
        for t in around(sl_rem(c)):
            probes.append(sl_with(stage=SL_REM, adenosine=0.3, time_in_stage=t, cycles_completed=c))
    probes.append(sl_with(stage=SL_WAKE, time_in_stage=100.0))
    for s in probes:
        nt = sl_next(s)
        m.row("sleep::SleepState::next_transition", "B", sl_toks(s),
              [i(-1)] if nt is None else [i(nt[0]), f(nt[1])])
    # tick_adenosine.
    states = [D, sl_with(stage=SL_NREM3, adenosine=0.8), sl_with(stage=SL_NREM2), sl_with(stage=SL_REM),
              sl_with(adenosine=0.0), sl_with(adenosine=1.0), sl_with(adenosine=NAN), sl_with(adenosine=INF),
              sl_with(adenosine=-0.5), sl_with(stage=SL_NREM1, adenosine=2.0), sl_with(sleep_debt=NAN),
              sl_with(stage=SL_NREM2, sleep_debt=1.0), sl_with(stage=SL_NREM2, sleep_debt=-0.0),
              sl_with(sleep_debt=-0.0, adenosine=-0.0), sl_with(stage=SL_REM, total_sleep=NAN, adenosine=-0.0)]
    for _ in range(16):
        states.append([rng.int(0, 4), rng.unit(), rng.uniform(0.0, 20.0), rng.uniform(0.0, 1.5), rng.uniform(0.0, 9.0),
                       rng.int(0, 7), rng.int(0, 1)])
    dts = [0.0, -0.0, 1.0 / 60.0, 1.0 / 3600.0, 0.016 / 3600.0, 0.25, 1.0, 4.0, 8.0, 16.0, 18.2, 100.0, 1e3, 1e30,
           MAX, SUB, -1.0, -SUB, NAN, INF, -INF]
    for s in states:
        for dt in dts:
            out = sl_tick_adenosine(s, dt)
            m.row("sleep::SleepState::tick_adenosine", "C", sl_toks(s) + [f(dt)],
                  [g.err(out)] if isinstance(out, str) else sl_toks(out))
        m.row("sleep::SleepState::fall_asleep", "A", sl_toks(s), sl_toks(sl_fall_asleep(s)))
        m.row("sleep::SleepState::wake_up", "A", sl_toks(s), sl_toks(sl_wake_up(s)))
    # tick_stage_transitions (with the transitions it made), from a night's states and from random ones.
    night = sl_fall_asleep(sl_with(adenosine=0.62))
    snaps = []
    for k in range(480):
        night = sl_tick_adenosine(night, 1.0 / 60.0)
        night, _ = sl_transitions(night, 1.0 / 60.0)
        if k % 37 == 0:
            snaps.append(list(night))
    for _ in range(16):
        snaps.append([1 + rng.int(0, 3), rng.unit(), rng.uniform(0.0, 3.0), rng.uniform(0.0, 0.8),
                      rng.uniform(0.0, 9.0), rng.int(0, 7), rng.int(0, 1)])
    snaps += [sl_with(time_in_stage=5.0), sl_with(stage=SL_NREM2, time_in_stage=NAN),
              sl_with(stage=SL_REM, adenosine=NAN, cycles_completed=U32_MAX)]
    sdts = [0.0, -0.0, 1.0 / 60.0, 1.0 / 3600.0, 0.016 / 3600.0, 0.1, 0.25, 1.5, 7.5, 8.0, 24.0, 1000.0, 1e30, MAX,
            SUB, -1.0, NAN, INF, -INF]
    for s in snaps:
        for dt in sdts:
            out, n = sl_transitions(s, dt)
            m.row("sleep::SleepState::tick_stage_transitions", "B", sl_toks(s) + [f(dt)], sl_toks(out) + [i(n)])
    # The 64-transition cap: the step that makes the 64th transition and the one that would make the 65th, ±1 ulp.
    cap = int(sl_k("MAX_TRANSITIONS_PER_TICK"))
    for s in (sl_fall_asleep(sl_with(adenosine=0.62)), sl_with(stage=SL_REM, adenosine=0.1, cycles_completed=9)):
        d64 = sl_bisect(lambda dt: sl_transitions(s, dt)[1] >= cap, 1.0, 1000.0)
        d65 = sl_bisect(lambda dt: sl_next(sl_transitions(s, dt)[0]) is not None and
                        sl_transitions(s, dt)[1] >= cap, d64, 1000.0)
        for dt in around(d64) + around(d65):
            out, n = sl_transitions(s, dt)
            m.row("sleep::SleepState::tick_stage_transitions", "B", sl_toks(s) + [f(dt)], sl_toks(out) + [i(n)])
            out2, n2 = sl_transitions(out, SUB)
            m.row("sleep::SleepState::tick_stage_transitions", "B", sl_toks(out) + [f(SUB)], sl_toks(out2) + [i(n2)])
    # Scenarios (class T): the Rust tests' runs, and full nights at several dt.
    minute = 1.0 / 60.0
    onset = sl_with(adenosine=0.62)
    scenarios = [
        (D, [("sleep",), ("night", 7.5, 1)]),
        (D, [("sleep",), ("night", minute, 450)]),
        (D, [("sleep",), ("night_sa", minute, 120)]),
        (D, [("sleep",), ("night_sa", minute, 480)]),
        (onset, [("sleep",), ("night", minute, 480)]),
        (sl_with(adenosine=0.85), [("sleep",), ("night", minute, 480)]),
        (sl_with(adenosine=0.4), [("sleep",), ("night", minute, 480)]),
        (onset, [("sleep",), ("night", minute, 240)]),
        (onset, [("sleep",), ("night", 1.0 / 3600.0, 28800)]),
        (onset, [("sleep",), ("night", 5.0 / 60.0, 96)]),
        (onset, [("sleep",), ("night", 0.25, 32)]),
        (onset, [("sleep",), ("night", 0.5, 16)]),
        (onset, [("sleep",), ("night", 1.5, 6)]),
        (onset, [("sleep",), ("night", 8.0, 1)]),
        (onset, [("sleep",), ("night_sa", 0.1, 80)]),
        (sl_with(adenosine=0.2), [("sleep",), ("night", minute, 480)]),
        (sl_with(adenosine=0.0), [("sleep",), ("night", minute, 480)]),
        (sl_with(adenosine=1.0), [("sleep",), ("night", minute, 600)]),
        (D, [("aden", minute, 960), ("sleep",), ("night", minute, 480), ("wake",), ("aden", minute, 960), ("sleep",),
             ("night", minute, 480), ("wake",)]),
        (D, [("aden", 0.25, 64), ("sleep",), ("night", 0.25, 32), ("wake",)] * 5),
        (D, [("aden", 1.0, 40), ("sleep",), ("night", minute, 600), ("wake",)]),
        (D, [("aden", 16.0, 1)]),
        (D, [("aden", 8.0, 1)]),
        (D, [("stage", SL_NREM3), ("aden", 4.0, 1)]),
        (D, [("stage", SL_NREM2), ("aden", 4.0, 1)]),
        (D, [("stages", 1.0, 1)]),
        (D, [("sleep",), ("stages", INF, 1), ("stages", NAN, 1)]),
        (D, [("sleep",), ("night", minute, 200), ("wake",), ("aden", minute, 60), ("sleep",), ("night", minute, 100)]),
        (D, [("sleep",), ("stages", 1000.0, 1), ("stages", SUB, 3)]),
        (D, [("aden", 1.0, 2), ("aden", -1.0, 1), ("aden", 1.0, 2)]),
        (D, [("sleep",), ("night", 0.1, 3), ("night", NAN, 1)]),
    ]
    for start, ops in scenarios:
        ins, outs = sl_run(start, ops)
        m.row("sleep::SleepState::run", "T", ins, outs)
    # serde and Debug.
    shown = [D, sl_fall_asleep(D), snaps[3], snaps[5], sl_with(stage=SL_NREM2, post_nrem3=1, cycles_completed=3),
             sl_with(stage=SL_REM, cycles_completed=U32_MAX, adenosine=-0.0, sleep_debt=1e-7), sl_with(adenosine=NAN),
             sl_with(time_in_stage=INF, total_sleep=-INF)] + states[15:19]
    for s in shown:
        m.row("sleep::SleepState::to_json", "A", sl_toks(s), [g.s(sl_json(s))])
        v = sl_value(s)
        m.row("sleep::SleepState::debug", "A", sl_toks(s), [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    for doc in sl_docs(shown):
        try:
            outs = sl_toks(serde_sl(py_json(doc)))
        except (ValueError, RecursionError):
            outs = [g.err("Deserialize")]
        m.row("sleep::SleepState::from_json", "A", [g.sb(doc)], outs)
    return m


def sl_docs(shown):
    """SleepState documents: 2.0's own (non-finite values excepted: serde_json writes them as null), 1.x saves without
    post_nrem3 (in f32 text), sequences of 5 to 8, the stage's two forms, serde's refusals. No integer `-0`: bayan's
    reading of it is a filed gap that the json module's reader rows map (ADR 004), and serde_json never writes one."""
    docs = [sl_json(s).encode() for s in shown[:6]]
    obj = json.loads(sl_json(shown[4]))
    docs.append(json.dumps({k: v for k, v in obj.items() if k != "post_nrem3"}, separators=(",", ":")).encode())
    docs.append(b'{"stage":"Nrem2","adenosine":0.6189823,"sleep_debt":0.0,"time_in_stage":0.016666668,'
                b'"total_sleep":0.15000002,"cycles_completed":0}')
    docs.append(b'{"stage":"Wake","adenosine":0.3,"sleep_debt":0.0,"time_in_stage":0.0,"total_sleep":0.0,'
                b'"cycles_completed":0,"post_nrem3":false,"rem_debt":1.5}')
    seq = list(obj.values())
    for n in (5, 6, 7, 8):
        docs.append(json.dumps((seq + [0.0])[:n], separators=(",", ":")).encode())
    full = sl_json(shown[4])
    for old, new in [('"stage":"Nrem2"', '"stage":{"Nrem2":null}'), ('"stage":"Nrem2"', '"stage":"nrem2"'),
                     ('"stage":"Nrem2"', '"stage":"Awake"'), ('"stage":"Nrem2"', '"stage":2'),
                     ('"stage":"Nrem2"', '"stage":null'), ('"stage":"Nrem2"', '"stage":{"Nrem2":1}'),
                     ('"cycles_completed":3', '"cycles_completed":4294967295'),
                     ('"cycles_completed":3', '"cycles_completed":4294967296'),
                     ('"cycles_completed":3', '"cycles_completed":-1'),
                     ('"cycles_completed":3', '"cycles_completed":3.0'), ('"cycles_completed":3', '"cycles_completed":3e0'),
                     ('"cycles_completed":3', '"cycles_completed":"3"'), ('"cycles_completed":3', '"cycles_completed":null'),
                     ('"post_nrem3":true', '"post_nrem3":1'), ('"post_nrem3":true', '"post_nrem3":null'),
                     ('"post_nrem3":true', '"post_nrem3":"true"'), ('"adenosine":0.3', '"adenosine":1e400'),
                     ('"adenosine":0.3', '"adenosine":null'),
                     ('"stage":"Nrem2",', ''), ('"cycles_completed":3,', ''),
                     ('"stage":"Nrem2"', '"stage":"Nrem2","stage":"Rem"'),
                     ('"stage":"Nrem2"', '"stage":"Nrem2","dream":{"x":[1,2]}')]:
        if old not in full:
            raise SystemExit(f"gen: sl_docs: {old} not in {full}")
        docs.append(full.replace(old, new, 1).encode())
    docs += [b"{}", b"[]", b"null", b'"Wake"', b'["Wake",0.3,0.0,0.0,0.0,0]', b'["Wake",0.3,0.0,0.0,0.0,0,true]']
    return docs


def sleep_data():
    """src/sleep_data.cyr: SleepStage's variant names, SleepState's field names, its Default's literal and the two
    per-stage maps (recovery_multiplier, consolidation_rate), from the source."""
    lit = sl_literal()
    st = sl_stages()
    out = ["# mastishk — sleep data: SleepStage's names, SleepState's field names, default literal and stage maps", "#",
           "# GENERATED by scripts/oracle/gen.py from mastishk 1.3.0's source (rust-old/, read as text). Do not edit.",
           f"# Regenerate: {REGENERATE}", "#",
           "# Name lists are NUL-separated in declaration order, as Debug and serde write them, packed as little-endian",
           "# words. The values are SleepState::default()'s struct literal (the stage as its SleepStage member, the",
           "# bool as 0 / 1) and the arms of recovery_multiplier and consolidation_rate, one const per stage. D1: every",
           "# f32 literal is the nearest f64 of its decimal text. tests/golden/sleep.tsv pins every name and value.", ""]
    out += cyr_names("_MSK_SLEEP_STAGE_NAMES", st, "Rust: SleepStage's variants")
    out += cyr_names("_MSK_SLEEP_STATE_FIELDS", SL_FIELDS, "Rust: sleep::SleepState's fields")
    out.append("# Rust: SleepState::default()'s literal")
    for n, x in zip(SL_FIELDS, lit):
        if n == "stage":
            val = f"MSK_SLEEP_STAGE_{st[x].upper()}"
        elif n in ("cycles_completed", "post_nrem3"):
            val = str(x)
        else:
            val = cyr_value(x)
        out.append(f"const MSK_SLEEP_STATE_DEFAULT_{n.upper()} = {val};")
    for fn in ("recovery_multiplier", "consolidation_rate"):
        out += ["", f"# Rust: SleepState::{fn}'s arms, by stage"]
        for name, x in zip(st, sl_rate(fn)):
            out.append(f"const _MSK_SLEEP_{fn.upper()}_{name.upper()} = {cyr_value(x)};")
    return "\n".join(out).rstrip("\n") + "\n"


# ── inflammation, gut_brain, autonomic (M3 part 4) ──
#
# Three plain states: each a struct of f64 fields that serde reads with every field required, a Default literal, a
# tick of correctly rounded `exp`s (MPFR) in the source's operation order, and a few readings. The helpers below are
# shared by the three.

IF_FIELDS = ["microglial_activation", "cytokine_level", "neuroinflammation", "sickness_behavior"]
GB_FIELDS = ["gut_serotonin", "vagal_tone", "microbiome_diversity", "interoceptive_signal"]
AU_FIELDS = ["sympathetic", "parasympathetic", "hrv"]
PLAIN = {"InflammationState": ("inflammation", IF_FIELDS), "GutBrainState": ("gut_brain", GB_FIELDS),
         "AutonomicState": ("autonomic", AU_FIELDS)}
# A plain state's fields that carry a serde attribute: {type: {field: (the attribute's text, its default)}}. Every
# other field of a plain state has none, and serde requires it.
PLAIN_SERDE = {}


@functools.lru_cache(maxsize=None)
def plain_default(ty):
    """The Default literal of plain state `ty`, after checking the struct's fields (all f32, public or private) and
    that serde has no attribute on it or its fields beyond PLAIN_SERDE's."""
    module, fields = PLAIN[ty]
    src = rs.module_src(module)
    body = rs.block(src, rf"pub struct {ty}\b[^{{;]*\{{")
    types = re.findall(r"^\s*(?:pub )?\w+: (\w+),", body, re.M)
    cont, attrs = struct_serde(module, ty)
    want = PLAIN_SERDE.get(ty, {})
    if rs.struct_names(src, ty) != fields or types != ["f32"] * len(fields) or cont or any(
            a != want.get(n, ("",))[0] for n, a in attrs):
        raise SystemExit(f"gen: {module}.rs's {ty} changed")
    return tuple(float(rs.eval_const(t, {})) for _, t in rs.default_fields(src, ty, fields))


def plain_with(ty, **changes):
    s = list(plain_default(ty))
    for name, x in changes.items():
        s[PLAIN[ty][1].index(name)] = x
    return s


def plain_json(ty, s):
    return "{" + ",".join(f'"{n}":{rs.json_f64(x)}' for n, x in zip(PLAIN[ty][1], s)) + "}"


def plain_value(ty, s):
    fields = PLAIN[ty][1]
    return ("struct", ty, [(n, ("f64", x)) for n, x in zip(fields, s)])


def serde_plain(ty, v):
    """serde's derive: by name from an object, or a sequence of the field count (shorter by the defaulted tail);
    every field required but PLAIN_SERDE's."""
    d = PLAIN_SERDE.get(ty, {})
    return serde_defaulted(v, [(n, serde_f64, d[n][1] if n in d else MISSING) for n in PLAIN[ty][1]], ty)


def plain_run(start, ops, tick, act=None, track=(), acts=(), calls=()):
    """A scenario from `start`: ("tick", dt, n) n ticks; ("act", x) the state's first action (op 2); ("do", k, x)
    action k of `acts` (op 5); ("scan", dt, n) n ticks tracking the largest value of each field in `track` and the
    tick that first reached it, from (0.0, 0) as the Rust tests' folds start; ("set", k, x) field k set; ("call", k,
    args, n) function k of `calls` with those arguments, n times (op 6). Returns (input tokens, output tokens): the
    final state and each scan's (peak, index) pairs, or the first refusal."""
    ins = [f(x) for x in start]
    s = list(start)
    scans = []
    for op in ops:
        if op[0] == "call":
            ins += [i(6), i(op[1]), i(len(op[2]))] + [f(a) for a in op[2]] + [i(op[3])]
            for _ in range(op[3]):
                s = calls[op[1]](s, *op[2])
                if isinstance(s, str):
                    return ins, [g.err(s)]
            continue
        if op[0] == "act":
            ins += [i(2), f(op[1])]
            s = act(s, op[1])
            continue
        if op[0] == "do":
            ins += [i(5), i(op[1]), f(op[2])]
            s = acts[op[1]](s, op[2])
            continue
        if op[0] == "set":
            ins += [i(4), i(op[1]), f(op[2])]
            s[op[1]] = op[2]
            continue
        ins += [i(1 if op[0] == "tick" else 3), f(op[1]), i(op[2])]
        peaks = [[0.0, 0] for _ in track]
        for t in range(op[2]):
            s = tick(s, op[1])
            if isinstance(s, str):
                return ins, [g.err(s)]
            for p, k in zip(peaks, track):
                if s[k] > p[0]:
                    p[0], p[1] = s[k], t
        if op[0] == "scan":
            for p in peaks:
                scans += [f(p[0]), i(p[1])]
    return ins, [f(x) for x in s] + scans


def plain_rows(m, ty, states, dts, tick, cls="C"):
    """The rows every plain state gets: Default, tick over states × dts (when it has a one-argument tick), to_json,
    Debug and from_json."""
    module = PLAIN[ty][0]
    m.row(f"{module}::{ty}::default", "A", [], [f(x) for x in plain_default(ty)])
    for s in states if tick else []:
        for dt in dts:
            out = tick(s, dt)
            m.row(f"{module}::{ty}::tick", cls, [f(x) for x in s] + [f(dt)],
                  [g.err(out)] if isinstance(out, str) else [f(x) for x in out])
    for s in states[:10]:
        m.row(f"{module}::{ty}::to_json", "A", [f(x) for x in s], [g.s(plain_json(ty, s))])
        v = plain_value(ty, s)
        m.row(f"{module}::{ty}::debug", "A", [f(x) for x in s],
              [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    for doc in plain_docs(ty, states):
        try:
            outs = [f(x) for x in serde_plain(ty, py_json(doc))]
        except (ValueError, RecursionError):
            outs = [g.err("Deserialize")]
        m.row(f"{module}::{ty}::from_json", "A", [g.sb(doc)], outs)


def plain_docs(ty, states):
    """Documents of a plain state: 2.0's own, 1.x saves in f32 text, each field missing, sequences of n − 1 to n + 1,
    an unknown field (ignored), serde's refusals."""
    fields = PLAIN[ty][1]
    docs = [plain_json(ty, s).encode() for s in states[:3]]
    obj = json.loads(plain_json(ty, states[0]))
    for k in fields:
        docs.append(json.dumps({a: b for a, b in obj.items() if a != k}, separators=(",", ":")).encode())
    f32_text = {k: float(f"{x:.8g}") for k, x in zip(fields, [0.1, 0.33333334, 0.6666667, 0.016666668])}
    docs.append(json.dumps(f32_text, separators=(",", ":")).encode())
    seq = list(obj.values())
    for n in (len(fields) - 1, len(fields), len(fields) + 1):
        docs.append(json.dumps((seq + [0.0])[:n], separators=(",", ":")).encode())
    full = plain_json(ty, states[0])
    first = f'"{fields[0]}":{rs.json_f64(states[0][0])}'
    for new in (f'"{fields[0]}":null', f'"{fields[0]}":"0.5"', f'"{fields[0]}":true', f'"{fields[0]}":1e400',
                first + "," + first, first + ',"extra":{"x":[1,2]}', f'"{fields[0]}":1', f'"{fields[0]}":-2.5e-3'):
        docs.append(full.replace(first, new, 1).encode())
    docs += [b"{}", b"[]", b"null", b'"x"', b"[[0.5]]"]
    return docs


def plain_data(module, items, enums=(), what=None, extra=()):
    """src/<module>_data.cyr: each plain state's field names and its Default's literal; `items` is [(type, the
    constants' prefix)], `enums` [(variable, variant names, description)] written first, `what` the header's name for
    several types, `extra` lines written last."""
    tys = [ty for ty, _ in items]
    what = tys[0] if len(tys) == 1 else what or f"the {len(tys)} region states"
    out = [f"# mastishk — {module} data: {what}' field names and default literals" if len(tys) > 1 else
           f"# mastishk — {module} data: {tys[0]}'s field names and default literal", "#",
           "# GENERATED by scripts/oracle/gen.py from mastishk 1.3.0's source (rust-old/, read as text). Do not edit.",
           f"# Regenerate: {REGENERATE}", "#",
           f"# {'The name list is' if len(tys) == 1 else 'Each name list is'} NUL-separated in declaration order, as "
           "Debug and serde write the fields, packed as",
           f"# little-endian words. The values are {tys[0] + '::default()' if len(tys) == 1 else 'each state'}'s "
           "struct literal. D1: every f32 literal is the" if len(tys) == 1 else
           "# little-endian words. The values are each state's Default struct literal. D1: every f32 literal is the",
           f"# nearest f64 of its decimal text. tests/golden/{module}.tsv pins every name and value.", ""]
    for var, names, what in enums:
        out += cyr_names(var, names, what)
    for ty, prefix in items:
        fields = PLAIN[ty][1]
        out += cyr_names(f"_MSK_{prefix}_FIELDS", fields, f"Rust: {module}::{ty}'s fields")
        out.append(f"# Rust: {ty}::default()'s literal")
        for n, x in zip(fields, plain_default(ty)):
            out.append(f"const MSK_{prefix}_DEFAULT_{n.upper()} = {cyr_value(x)};")
        out.append("")
    out += list(extra)
    return "\n".join(out).rstrip("\n") + "\n"


# inflammation.rs

def if_k(name):
    return module_consts("inflammation")[name]


def if_infect(s, intensity):
    s = list(s)
    s[0] = rmin(s[0] + intensity * 0.4, 1.0)
    return s


def if_tick(s, dt):
    err = validate_dt(dt)
    if err:
        return err
    m, c, n, k = s
    rest = if_k("RESTING_ACTIVATION")
    c_alpha = 1.0 - hpa_exp(-dt / if_k("CYTOKINE_TAU"))
    c = c + (m - c) * c_alpha
    excess = rmax((c - rest) / (1.0 - rest), 0.0)
    target = rmin(excess * if_k("NEURO_GAIN"), 1.0)
    n = n + (target - n) * (1.0 - hpa_exp(-dt / if_k("NEURO_TAU")))
    k = k + (n - k) * (1.0 - hpa_exp(-dt / if_k("SICKNESS_TAU")))
    m = rest + (m - rest) * hpa_exp(-dt / if_k("MICROGLIA_TAU"))
    return [rclamp(m, 0.0, 1.0), rclamp(c, 0.0, 1.0), rclamp(n, 0.0, 1.0), rclamp(k, 0.0, 1.0)]


def if_tryptophan(neuro):
    return rclamp(neuro * 0.6, 0.0, 1.0)


PLAIN_DTS = [0.0, -0.0, 0.0005, 0.016, 1.0, 60.0, 600.0, 3600.0, 7200.0, 43200.0, 86400.0, 1e7, 1e30, MAX, SUB,
             -1.0, -SUB, NAN, INF, -INF]


def plain_states(ty, rng, fixed):
    """`fixed` plus 20 random states, each field in [0, 1)."""
    n = len(PLAIN[ty][1])
    return [list(plain_default(ty))] + fixed + [[rng.unit() for _ in range(n)] for _ in range(20)]


def inflammation_rows():
    """inflammation.rs (M3 part 4): InflammationState's Default, infect, tick (class C: four `exp`s by MPFR) and
    tryptophan_depletion, the Rust tests' time courses as scenarios (class T), serde documents and Debug text."""
    m = g.Module("inflammation")
    rng = Rng(0x696E6631)  # "inf1"
    w = lambda **c: plain_with("InflammationState", **c)  # noqa: E731
    states = plain_states("InflammationState", rng, [
        w(microglial_activation=0.45), w(microglial_activation=1.0, cytokine_level=0.8, neuroinflammation=0.6),
        w(cytokine_level=0.05), w(cytokine_level=next_up(0.05)), w(cytokine_level=next_down(0.05)),
        w(cytokine_level=0.55), w(cytokine_level=0.525), w(microglial_activation=NAN), w(cytokine_level=INF),
        w(neuroinflammation=-0.5, sickness_behavior=2.0), w(microglial_activation=-0.0, cytokine_level=-0.0)])
    plain_rows(m, "InflammationState", states, PLAIN_DTS, if_tick)
    for s in states[:12]:
        for x in [0.0, -0.0, 0.8, 1.0, 0.5, 2.5, 3.0, -1.0, 1e300, INF, -INF, NAN, SUB]:
            m.row("inflammation::InflammationState::infect", "B", [f(v) for v in s] + [f(x)],
                  [f(v) for v in if_infect(s, x)])
    for x in [0.0, -0.0, 0.8, 1.0, 1.5, 1.0 / 0.6, next_up(1.0 / 0.6), -1.0, 1e308, MAX, INF, NAN, SUB]:
        m.row("inflammation::InflammationState::tryptophan_depletion", "B", [f(x)], [f(if_tryptophan(x))])
    D = list(plain_default("InflammationState"))
    run = lambda start, ops: plain_run(start, ops, if_tick, if_infect, (1, 3))  # noqa: E731
    scenarios = [
        (D, [("act", 0.8), ("tick", 60.0, 60)]),
        (D, [("act", 1.0), ("scan", 60.0, 72 * 60)]),
        (D, [("tick", 60.0, 48 * 60)]),
        (D, [("set", 2, 0.8)]),
        (D, [("act", 1.0), ("tick", 60.0, 6 * 60), ("tick", 60.0, 42 * 60)]),
        (D, [("act", 1.0), ("scan", 1.0, 6 * 3600)]),
        (D, [("act", 1.0), ("scan", 600.0, 36)]),
        (D, [("act", 1.0), ("scan", 3600.0, 6)]),
        (D, [("act", 1.0), ("tick", 21600.0, 1)]),
        (D, [("act", 1.0), ("scan", 0.016, 225000)]),
        (D, [("act", 0.5), ("tick", 3600.0, 4), ("act", 0.5), ("scan", 60.0, 24 * 60)]),
        (D, [("act", 0.3), ("act", 0.3), ("act", 0.3), ("act", 0.3), ("scan", 300.0, 12 * 24)]),
        (D, [("act", 1.0), ("tick", 60.0, 3), ("tick", -1.0, 1), ("tick", 60.0, 3)]),
        (D, [("act", 1.0), ("tick", 60.0, 2), ("tick", NAN, 1)]),
    ]
    for start, ops in scenarios:
        ins, outs = run(start, ops)
        m.row("inflammation::InflammationState::run", "T", ins, outs)
    return m


def inflammation_data():
    return plain_data("inflammation", [("InflammationState", "INFLAMMATION_STATE")])


# gut_brain.rs

def gb_tick(s, dt):
    err = validate_dt(dt)
    if err:
        return err
    gs, vt, md, io = s
    alpha = 1.0 - hpa_exp(-0.02 * dt)
    target = 0.3 + md * 0.4
    gs = gs + (target - gs) * alpha
    vt = vt + (0.5 - vt) * (1.0 - hpa_exp(-0.01 * dt))
    io = io + (gs * 0.5 - io) * alpha
    return [rclamp(gs, 0.0, 1.0), rclamp(vt, 0.0, 1.0), md, io]


def gut_brain_rows():
    """gut_brain.rs (M3 part 4): GutBrainState's Default, tick (class C: two `exp`s by MPFR), the two modifiers
    (class B), scenarios (class T), serde documents and Debug text."""
    m = g.Module("gut_brain")
    rng = Rng(0x67757431)  # "gut1"
    w = lambda **c: plain_with("GutBrainState", **c)  # noqa: E731
    states = plain_states("GutBrainState", rng, [
        w(gut_serotonin=1.0, vagal_tone=0.0, microbiome_diversity=1.0, interoceptive_signal=1.0),
        w(gut_serotonin=0.0, vagal_tone=1.0, microbiome_diversity=0.0, interoceptive_signal=0.0),
        w(microbiome_diversity=2.0), w(microbiome_diversity=-1.0), w(interoceptive_signal=5.0),
        w(gut_serotonin=NAN), w(vagal_tone=INF), w(microbiome_diversity=NAN), w(gut_serotonin=-0.0, vagal_tone=-0.0)])
    plain_rows(m, "GutBrainState", states, PLAIN_DTS, gb_tick)
    for x in [0.0, -0.0, 0.5, 1.0, 0.3, 2.0, -1.0, 1e308, MAX, INF, -INF, NAN, SUB] + [rng.unit() for _ in range(20)]:
        m.row("gut_brain::GutBrainState::central_serotonin_modifier", "B", [f(x)], [f(0.8 + x * 0.4)])
        m.row("gut_brain::GutBrainState::vagal_stress_buffer", "B", [f(x)], [f(x * 0.3)])
    D = list(plain_default("GutBrainState"))
    run = lambda start, ops: plain_run(start, ops, gb_tick, None, (0, 1, 3))  # noqa: E731
    scenarios = [
        (D, [("scan", 1.0, 600)]),
        (D, [("set", 1, 1.0), ("set", 2, 0.9), ("scan", 0.016, 37500)]),
        (D, [("set", 1, 1.0), ("set", 2, 0.9), ("scan", 1.0, 600)]),
        (D, [("set", 1, 1.0), ("set", 2, 0.9), ("scan", 60.0, 10)]),
        (D, [("set", 1, 1.0), ("set", 2, 0.9), ("tick", 600.0, 1)]),
        (D, [("set", 0, 0.0), ("set", 3, 1.0), ("set", 2, 0.1), ("scan", 5.0, 720)]),
        (D, [("set", 2, 1.0), ("tick", 3600.0, 24)]),
        (D, [("tick", 1.0, 3), ("tick", -1.0, 1), ("tick", 1.0, 3)]),
        (D, [("tick", 1.0, 2), ("tick", INF, 1)]),
    ]
    for start, ops in scenarios:
        ins, outs = run(start, ops)
        m.row("gut_brain::GutBrainState::run", "T", ins, outs)
    return m


def gut_brain_data():
    return plain_data("gut_brain", [("GutBrainState", "GUT_BRAIN_STATE")])


# autonomic.rs

def au_tick(s, dt):
    err = validate_dt(dt)
    if err:
        return err
    sy, pa, _ = s
    alpha = 1.0 - hpa_exp(-0.08 * dt)
    st = rmax(0.3 - pa * 0.2, 0.05)
    pt = rmax(0.5 - sy * 0.3, 0.05)
    sy = sy + (st - sy) * alpha
    pa = pa + (pt - pa) * alpha
    sy = rclamp(sy, 0.0, 1.0)
    pa = rclamp(pa, 0.0, 1.0)
    return [sy, pa, rclamp(pa * 0.7 + (1.0 - sy) * 0.3, 0.0, 1.0)]


def au_balance(sy, pa):
    total = sy + pa
    return pa / total if total > rs.GUARD_EPSILON else 0.5


def autonomic_rows():
    """autonomic.rs (M3 part 4): AutonomicState's Default, tick (class C: one `exp` by MPFR), balance with its
    `f32::EPSILON` guard ±1 ulp (class B), scenarios (class T), serde documents and Debug text."""
    m = g.Module("autonomic")
    rng = Rng(0x61757431)  # "aut1"
    w = lambda **c: plain_with("AutonomicState", **c)  # noqa: E731
    states = plain_states("AutonomicState", rng, [
        w(sympathetic=0.9, parasympathetic=0.1), w(sympathetic=0.0, parasympathetic=0.0), w(parasympathetic=1.0),
        w(sympathetic=1.0, parasympathetic=1.0), w(parasympathetic=1.25), w(sympathetic=1.5), w(sympathetic=NAN),
        w(parasympathetic=INF), w(hrv=NAN), w(sympathetic=-0.0, parasympathetic=-0.0)])
    plain_rows(m, "AutonomicState", states, PLAIN_DTS, au_tick)
    E = rs.GUARD_EPSILON
    pairs = [(0.3, 0.5), (0.9, 0.1), (0.0, 0.0), (-0.0, 0.0), (0.0, E), (0.0, next_up(E)), (0.0, next_down(E)),
             (E, 0.0), (next_up(E), 0.0), (E / 2.0, E / 2.0), (next_up(E / 2.0), E / 2.0), (-1.0, 2.0), (1.0, -1.0),
             (0.5, NAN), (NAN, 0.5), (INF, 0.5), (0.5, INF), (INF, INF), (MAX, MAX), (SUB, SUB), (1.0, 0.0)]
    pairs += [(rng.unit(), rng.unit()) for _ in range(40)]
    for sy, pa in pairs:
        m.row("autonomic::AutonomicState::balance", "B", [f(sy), f(pa)], [f(au_balance(sy, pa))])
    D = list(plain_default("AutonomicState"))
    run = lambda start, ops: plain_run(start, ops, au_tick, None, (0, 1, 2))  # noqa: E731
    scenarios = [
        (w(sympathetic=0.9, parasympathetic=0.1), [("tick", 0.0, 1)]),
        (D, [("scan", 1.0, 120)]),
        (D, [("set", 0, 1.0), ("set", 1, 0.0), ("scan", 0.016, 7500)]),
        (D, [("set", 0, 1.0), ("set", 1, 0.0), ("scan", 1.0, 120)]),
        (D, [("set", 0, 1.0), ("set", 1, 0.0), ("scan", 10.0, 12)]),
        (D, [("set", 0, 1.0), ("set", 1, 0.0), ("tick", 120.0, 1)]),
        (D, [("set", 0, 0.0), ("set", 1, 1.0), ("scan", 0.5, 240)]),
        (D, [("tick", 1.0, 3), ("tick", -1.0, 1), ("tick", 1.0, 3)]),
        (D, [("tick", 1.0, 2), ("tick", NAN, 1)]),
    ]
    for start, ops in scenarios:
        ins, outs = run(start, ops)
        m.row("autonomic::AutonomicState::run", "T", ins, outs)
    return m


def autonomic_data():
    return plain_data("autonomic", [("AutonomicState", "AUTONOMIC_STATE")])


# ── regions (M4) ──
#
# regions.rs read as text: ten plain region states, each with a Default, a tick of correctly rounded `exp`s (MPFR) in
# the source's operation order, single-argument actions and readings. Part 1: PfcState, AmygdalaState,
# HippocampusState, BasalGangliaState, CerebellumState; part 2 (below them): the reward circuit, the locus coeruleus,
# the raphe, the ACC and the insula.

PLAIN.update({
    "PfcState": ("regions", ["executive_control", "working_memory_load", "working_memory_capacity",
                             "goal_maintenance", "fatigue"]),
    "AmygdalaState": ("regions", ["activation", "threat_level", "fear_conditioning", "salience", "habituation"]),
    "HippocampusState": ("regions", ["encoding_strength", "consolidation_rate", "context_signal",
                                     "retrieval_strength", "neurogenesis"]),
    "BasalGangliaState": ("regions", ["go_signal", "nogo_signal", "reward_prediction", "prediction_error",
                                      "habit_strength"]),
    "CerebellumState": ("regions", ["motor_precision", "timing_accuracy", "error_signal", "adaptation_rate",
                                    "coordination"]),
})


def pfc_tick(s, dt):
    err = validate_dt(dt)
    if err:
        return err
    ec, wl, wc, gm, fa = s
    fa = fa + (0.0 - fa) * (1.0 - hpa_exp(-0.01 * dt))
    resting = 0.5 * (1.0 - fa * 0.5)
    ec = rclamp(ec + (resting - ec) * (1.0 - hpa_exp(-0.05 * dt)), 0.0, 1.0)
    wl = rclamp(wl + (0.0 - wl) * (1.0 - hpa_exp(-0.02 * dt)), 0.0, 1.0)
    gm = gm + (0.3 - gm) * (1.0 - hpa_exp(-0.01 * dt))
    return [ec, wl, wc, gm, fa]


def pfc_exert(s, effort):
    s = list(s)
    s[0] = rmin(s[0] + effort * 0.3, 1.0)
    s[4] = rmin(s[4] + effort * 0.1, 1.0)
    return s


def pfc_load(s, items):
    s = list(s)
    s[1] = rmin(s[1] + items, s[2])
    return s


def amy_tick(s, dt):
    err = validate_dt(dt)
    if err:
        return err
    ac, th, fc, sa, hb = s
    resting = 0.1 + fc * 0.1
    ac = rclamp(ac + (resting - ac) * (1.0 - hpa_exp(-0.15 * dt)), 0.0, 1.0)
    th = th + (0.0 - th) * (1.0 - hpa_exp(-0.2 * dt))
    sa = sa + (0.1 - sa) * (1.0 - hpa_exp(-0.1 * dt))
    hb = hb + (0.0 - hb) * (1.0 - hpa_exp(-0.005 * dt))
    return [ac, th, fc, sa, hb]


def amy_threat(s, intensity):
    ac, th, fc, sa, hb = s
    eff = intensity * (1.0 - hb * 0.7)
    return [rmin(ac + eff * 0.4, 1.0), rmin(th + eff * 0.5, 1.0), fc, sa, rmin(hb + 0.05, 1.0)]


def amy_stimulus(s, x):
    ac, th, fc, sa, hb = s
    return [rmin(ac + x * 0.2, 1.0), th, fc, rmin(sa + x * 0.4, 1.0), hb]


def amy_condition(s, x):
    s = list(s)
    s[2] = rmin(s[2] + x * 0.05, 1.0)
    return s


def amy_extinguish(s, x):
    s = list(s)
    s[2] = rmax(s[2] - x * 0.03, 0.0)
    return s


def hip_tick(s, dt):
    err = validate_dt(dt)
    if err:
        return err
    en, co, cx, rt, ng = s
    return [en + (0.4 - en) * (1.0 - hpa_exp(-0.08 * dt)), co + (0.2 - co) * (1.0 - hpa_exp(-0.03 * dt)),
            cx + (0.3 - cx) * (1.0 - hpa_exp(-0.05 * dt)), rt + (0.4 - rt) * (1.0 - hpa_exp(-0.04 * dt)),
            ng + (0.5 - ng) * (1.0 - hpa_exp(-0.001 * dt))]


def hip_encode(s, x):
    s = list(s)
    s[0] = rmin(s[0] + x * 0.3, 1.0)
    return s


def hip_context(s, x):
    s = list(s)
    s[2] = rmin(s[2] + x * 0.3, 1.0)
    return s


def bg_tick(s, dt):
    err = validate_dt(dt)
    if err:
        return err
    go, ng, rp, pe, hb = s
    go = go + (0.3 - go) * (1.0 - hpa_exp(-0.1 * dt))
    ng = ng + (0.3 - ng) * (1.0 - hpa_exp(-0.1 * dt))
    pe = pe + (0.0 - pe) * (1.0 - hpa_exp(-0.3 * dt))
    rp = rp + (0.3 - rp) * (1.0 - hpa_exp(-0.005 * dt))
    return [go, ng, rp, pe, hb]


def bg_initiate(s, x):
    s = list(s)
    s[0] = rmin(s[0] + x * 0.3, 1.0)
    return s


def bg_suppress(s, x):
    s = list(s)
    s[1] = rmin(s[1] + x * 0.3, 1.0)
    return s


def bg_reward(s, actual):
    go, ng, rp, pe, hb = s
    pe = rclamp(actual - rp, -1.0, 1.0)
    rp = rclamp(rp + (actual - rp) * 0.1, 0.0, 1.0)
    if pe > 0.0:
        hb = rmin(hb + pe * 0.02, 1.0)
    return [go, ng, rp, pe, hb]


def cb_tick(s, dt):
    err = validate_dt(dt)
    if err:
        return err
    mp, ta, es, ar, _ = s
    es = es + (0.0 - es) * (1.0 - hpa_exp(-0.2 * dt))
    if es < 0.2:
        cons = 1.0 - hpa_exp(-0.002 * dt)
        mp = mp + (0.8 - mp) * cons
    mp = rclamp(mp - es * ar * 0.05 * dt, 0.0, 1.0)
    ta = rclamp(ta + (0.7 - ta) * (1.0 - hpa_exp(-0.003 * dt)), 0.0, 1.0)
    return [mp, ta, es, ar, rclamp(mp * 0.6 + ta * 0.4, 0.0, 1.0)]


def cb_error(s, x):
    s = list(s)
    s[2] = rmin(s[2] + x * 0.5, 1.0)
    return s


def cb_practice(s, dt):
    s = list(s)
    s[0] = rmin(s[0] + 0.01 * dt, 1.0)
    s[1] = rmin(s[1] + 0.005 * dt, 1.0)
    return s


# Each region of part 1: (tick, [(action, fn)], [(reading, fn, kind)], tracked fields, fixed probe states).
STATE_OPS = {
    "PfcState": (pfc_tick, [("exert_control", pfc_exert), ("load_working_memory", pfc_load)],
                 [("impulse_control", lambda s: rclamp(s[0] * (1.0 - s[4] * 0.5), 0.0, 1.0), "f"),
                  ("available_capacity", lambda s: rmax(s[2] - s[1], 0.0), "f")], (0, 4), ()),
    "AmygdalaState": (amy_tick, [("perceive_threat", amy_threat), ("perceive_stimulus", amy_stimulus),
                                 ("condition_fear", amy_condition), ("extinguish_fear", amy_extinguish)],
                      [("threat_response", lambda s: rclamp(s[0] * s[1] * (1.0 - s[4] * 0.5), 0.0, 1.0), "f"),
                       ("emotional_salience", lambda s: rclamp(s[3] * s[0], 0.0, 1.0), "f")], (0, 1, 4), ()),
    "HippocampusState": (hip_tick, [("encode", hip_encode), ("provide_context", hip_context)],
                         [("memory_formation_rate", lambda s: s[0] * s[1] * (0.5 + s[4] * 0.5), "f"),
                          ("context_quality", lambda s: s[2] * s[3], "f")], (0, 2), ()),
    "BasalGangliaState": (bg_tick, [("initiate_action", bg_initiate), ("suppress_action", bg_suppress),
                                    ("receive_reward", bg_reward)],
                          [("action_selection", lambda s: rclamp(s[0] - s[1], 0.0, 1.0), "f"),
                           ("is_habitual", lambda s: s[4] > 0.6, "b")], (0, 3), ()),
    "CerebellumState": (cb_tick, [("signal_error", cb_error), ("practice", cb_practice)],
                        [("motor_output_quality", lambda s: rclamp(s[4] * (1.0 - s[2] * 0.5), 0.0, 1.0), "f"),
                         ("timing_quality", lambda s: rclamp(s[1] * (1.0 - s[2] * 0.3), 0.0, 1.0), "f")], (0, 2, 4), ()),
}

REGION_ARGS = [0.0, -0.0, 0.1, 0.5, 0.8, 1.0, 2.0, 3.5, 10.0, -0.5, -2.0, 1e300, MAX, INF, -INF, NAN, SUB]


def region_rows(m, ty, rng, fixed, scenarios):
    """A plain state's rows (a region's, dmn's, eeg's, brain's): the plain ones, its multi-argument functions over
    states × argument sets (class C), each action over states × arguments (class B), each reading over the states
    (class B; C for one that takes an `exp`, kind "c"; A for a bool or an enum value), and its scenarios (class
    T)."""
    tick, acts, reads, track, calls = STATE_OPS[ty]
    mod = PLAIN[ty][0]
    states = plain_states(ty, rng, fixed)
    plain_rows(m, ty, states, PLAIN_DTS, tick)
    for name, fn, argsets in calls:
        for s in states[:10]:
            for args in argsets:
                out = fn(s, *args)
                m.row(f"{mod}::{ty}::{name}", "C", [f(v) for v in s] + [f(a) for a in args],
                      [g.err(out)] if isinstance(out, str) else [f(v) for v in out])
    for name, fn in acts:
        for s in states[:12] + states[-4:]:
            for x in REGION_ARGS:
                m.row(f"{mod}::{ty}::{name}", "B", [f(v) for v in s] + [f(x)], [f(v) for v in fn(s, x)])
    for name, fn, kind in reads:
        for s in states:
            out = fn(s)
            m.row(f"{mod}::{ty}::{name}", {"f": "B", "c": "C"}.get(kind, "A"), [f(v) for v in s],
                  [g.b(out)] if kind == "b" else [i(out)] if kind == "i" else [f(out)])
    for start, ops in scenarios:
        ins, outs = plain_run(start, ops, tick, acts[0][1] if acts else None, track, [fn for _, fn in acts],
                              [fn for _, fn, _ in calls])
        m.row(f"{mod}::{ty}::run", "T", ins, outs)


def regions_rows():
    """regions.rs (M4 parts 1 and 2): its ten region states — each Default, tick (class C: the `exp`s by MPFR),
    action, reading and multi-argument tick, the Rust tests' runs as scenarios (class T), serde documents and Debug
    text."""
    m = g.Module("regions")
    rng = Rng(0x72656731)  # "reg1"
    pw = lambda **c: plain_with("PfcState", **c)  # noqa: E731
    region_rows(m, "PfcState", rng, [
        pw(fatigue=0.8), pw(fatigue=1.0, executive_control=1.0), pw(working_memory_load=0.7),
        pw(working_memory_load=0.9, working_memory_capacity=0.4), pw(fatigue=NAN), pw(executive_control=INF),
        pw(goal_maintenance=-1.0), pw(fatigue=-0.0, working_memory_load=-0.0), pw(working_memory_capacity=NAN)], [
        (pw(fatigue=0.8), [("tick", 1.0, 1000)]),
        (list(plain_default("PfcState")), [("act", 0.8), ("scan", 1.0, 120)]),
        (list(plain_default("PfcState")), [("do", 1, 2.0), ("do", 1, 0.3), ("scan", 0.016, 3750)]),
        (list(plain_default("PfcState")), [("act", 1.0), ("act", 1.0), ("act", 1.0), ("tick", 60.0, 10)]),
        (list(plain_default("PfcState")), [("act", 0.5), ("tick", 600.0, 1), ("tick", -1.0, 1)]),
    ])
    aw = lambda **c: plain_with("AmygdalaState", **c)  # noqa: E731
    AD = list(plain_default("AmygdalaState"))
    region_rows(m, "AmygdalaState", rng, [
        aw(habituation=1.0), aw(habituation=0.5, threat_level=0.9), aw(fear_conditioning=1.0, activation=0.9),
        aw(activation=NAN), aw(threat_level=INF), aw(salience=-0.5), aw(habituation=2.0),
        aw(activation=-0.0, threat_level=-0.0)], [
        (AD, [("act", 0.5), ("tick", 5.0, 1)] * 20),
        (AD, [("do", 2, 1.0), ("do", 3, 1.0)]),
        (AD, [("act", 1.0), ("scan", 1.0, 100)]),
        (AD, [("do", 1, 0.9), ("act", 0.4), ("scan", 0.016, 3750)]),
        (AD, [("do", 2, 1.0)] * 30 + [("scan", 10.0, 60)]),
        (AD, [("act", 1.0), ("tick", NAN, 1)]),
    ])
    hw = lambda **c: plain_with("HippocampusState", **c)  # noqa: E731
    HD = list(plain_default("HippocampusState"))
    region_rows(m, "HippocampusState", rng, [
        hw(encoding_strength=1.0, neurogenesis=1.0), hw(neurogenesis=0.0), hw(consolidation_rate=NAN),
        hw(context_signal=INF), hw(retrieval_strength=-1.0), hw(encoding_strength=-0.0)], [
        (HD, [("act", 0.8)]),
        (HD, [("act", 0.8), ("do", 1, 0.5), ("scan", 1.0, 300)]),
        (HD, [("tick", 3600.0, 24)]),
        (HD, [("act", 1.0), ("scan", 0.016, 3750)]),
        (HD, [("tick", -0.5, 1)]),
    ])
    bw = lambda **c: plain_with("BasalGangliaState", **c)  # noqa: E731
    BD = list(plain_default("BasalGangliaState"))
    region_rows(m, "BasalGangliaState", rng, [
        bw(habit_strength=0.6), bw(habit_strength=next_up(0.6)), bw(habit_strength=next_down(0.6)),
        bw(reward_prediction=1.0), bw(reward_prediction=0.0, prediction_error=-1.0), bw(go_signal=NAN),
        bw(nogo_signal=INF), bw(prediction_error=-0.0)], [
        (BD, [("act", 0.8)]),
        (BD, [("do", 2, 0.9)]),
        (BD, [("do", 2, 1.0)]),
        (BD, [("do", 2, 1.0), ("tick", 1.0, 1)] * 100),
        (BD, [("act", 0.8), ("do", 1, 0.4), ("scan", 0.5, 60)]),
        (BD, [("do", 2, 0.0), ("do", 2, -3.0), ("do", 2, 4.0), ("scan", 60.0, 60)]),
        (BD, [("tick", INF, 1)]),
    ])
    cw = lambda **c: plain_with("CerebellumState", **c)  # noqa: E731
    CD = list(plain_default("CerebellumState"))
    region_rows(m, "CerebellumState", rng, [
        cw(error_signal=0.2), cw(error_signal=next_up(0.2)), cw(error_signal=next_down(0.2)),
        cw(error_signal=1.0, adaptation_rate=1.0), cw(motor_precision=1.0, timing_accuracy=1.0),
        cw(error_signal=NAN), cw(adaptation_rate=INF), cw(motor_precision=-0.0)], [
        (CD, [("act", 0.8), ("tick", 1.0, 50)]),
        (CD, [("do", 1, 10.0)]),
        (CD, [("tick", 0.0, 1)]),
        (CD, [("act", 0.8), ("scan", 0.016, 3750)]),
        (CD, [("act", 0.8), ("scan", 1.0, 60)]),
        (CD, [("act", 1.0), ("tick", 60.0, 1)]),
        (CD, [("do", 1, 100.0), ("act", 0.3), ("scan", 10.0, 90)]),
        (CD, [("tick", -1.0, 1)]),
    ])
    regions_rows_2(m, rng)
    return m


# regions.rs, part 2 (M4 part 2): RewardCircuitState, LocusCoeruleusState, RapheState, AccState, InsulaState.

PLAIN.update({
    "RewardCircuitState": ("regions", ["vta_activity", "incentive_salience", "craving", "satiation", "sensitization"]),
    "LocusCoeruleusState": ("regions", ["tonic_rate", "phasic_burst", "explore_exploit"]),
    "RapheState": ("regions", ["firing_rate", "autoreceptor_inhibition"]),
    "AccState": ("regions", ["conflict_signal", "error_detection", "effort_allocation"]),
    "InsulaState": ("regions", ["body_awareness", "disgust", "empathy", "pain"]),
})


def rwd_tick(s, dt):
    err = validate_dt(dt)
    if err:
        return err
    vta, inc, _, sat, sen = s
    vta = rclamp(vta + (0.3 - vta) * (1.0 - hpa_exp(-0.1 * dt)), 0.0, 1.0)
    target = vta * (1.0 + sen * 0.5)
    inc = rclamp(inc + (target - inc) * (1.0 - hpa_exp(-0.08 * dt)), 0.0, 1.0)
    crav = rclamp(inc - sat * 0.8, 0.0, 1.0)
    sat = sat + (0.0 - sat) * (1.0 - hpa_exp(-0.03 * dt))
    sen = sen + (0.0 - sen) * (1.0 - hpa_exp(-0.0005 * dt))
    return [vta, inc, crav, sat, sen]


def rwd_cue(s, x):
    s = list(s)
    s[0] = rmin(s[0] + x * 0.3, 1.0)
    return s


def rwd_reward(s, x):
    s = list(s)
    s[3] = rmin(s[3] + x * 0.5, 1.0)
    s[4] = rmin(s[4] + x * 0.01, 1.0)
    return s


def lc_tick_toward(s, resting, dt):
    err = validate_dt(dt)
    if err:
        return err
    tonic, phasic, _ = s
    phasic = phasic * hpa_exp(-dt / 0.3)
    tonic = tonic + (resting - tonic) * (1.0 - hpa_exp(-0.05 * dt))
    return [tonic, phasic, rclamp(tonic * 1.5 - phasic, 0.0, 1.0)]


def lc_tick(s, dt):
    return lc_tick_toward(s, module_consts("regions")["LOCUS_COERULEUS_STATE_WAKE_RESTING_TONIC"], dt)


def lc_fire(s, x):
    s = list(s)
    s[1] = rmin(s[1] + x * 0.5, 1.0)
    return s


def lc_shift(s, x):
    s = list(s)
    s[0] = rmin(s[0] + x * 0.2, 1.0)
    return s


def raphe_twa(s, serotonin, ht1a, dt):
    err = validate_dt(dt)
    if err:
        return err
    fr, _ = s
    alpha = 1.0 - hpa_exp(-0.05 * dt)
    ai = serotonin * 0.5 * rmax(ht1a, 0.0)
    target = rclamp(0.6 - ai, 0.1, 0.8)
    return [fr + (target - fr) * alpha, ai]


def raphe_tick(s, serotonin, dt):
    return raphe_twa(s, serotonin, 1.0, dt)


def acc_tick(s, dt):
    err = validate_dt(dt)
    if err:
        return err
    co, er, ef = s
    alpha = 1.0 - hpa_exp(-0.15 * dt)
    co = co + (0.1 - co) * alpha
    er = er + (0.0 - er) * (1.0 - hpa_exp(-0.2 * dt))
    target = rclamp(co * 0.6 + er * 0.4, 0.0, 1.0)
    return [co, er, ef + (target - ef) * alpha]


def acc_conflict(s, x):
    s = list(s)
    s[0] = rmin(s[0] + x * 0.4, 1.0)
    return s


def acc_error(s, x):
    s = list(s)
    s[1] = rmin(s[1] + x * 0.5, 1.0)
    return s


def ins_tick(s, dt):
    err = validate_dt(dt)
    if err:
        return err
    aw, dg, em, pn = s
    alpha = 1.0 - hpa_exp(-0.1 * dt)
    dg = dg + (0.0 - dg) * alpha
    pn = pn + (0.0 - pn) * (1.0 - hpa_exp(-0.08 * dt))
    em = em + (0.3 - em) * (1.0 - hpa_exp(-0.03 * dt))
    aw = aw + (0.5 - aw) * (1.0 - hpa_exp(-0.05 * dt))
    return [aw, dg, em, pn]


def ins_update_from_body(s, sym, sick, dt):
    """`update_from_body`: no dt check, as the source has none; `exp` of any argument (MPFR gives ±inf and 0)."""
    aw, dg, em, pn = s
    alpha = 1.0 - hpa_exp(-0.1 * dt)
    aw = rclamp(aw + (sym * 0.3 + sick * 0.2) * alpha, 0.0, 1.0)
    pn = rclamp(pn + sick * 0.15 * alpha, 0.0, 1.0)
    return [aw, dg, em, pn]


def ins_disgust(s, x):
    s = list(s)
    s[1] = rmin(s[1] + x * 0.4, 1.0)
    return s


CALL_DTS = [0.0, -0.0, 0.016, 1.0, 60.0, 3600.0, 1e30, SUB, -1.0, NAN, INF]

STATE_OPS.update({
    "RewardCircuitState": (rwd_tick, [("reward_cue", rwd_cue), ("receive_reward", rwd_reward)],
                           [("wanting", lambda s: s[1], "f"), ("is_craving", lambda s: s[2] > 0.4, "b")], (0, 1, 2),
                           ()),
    "LocusCoeruleusState": (lc_tick, [("fire_phasic", lc_fire), ("shift_tonic", lc_shift)],
                            [("ne_output", lambda s: rclamp(s[0] + s[1] * 0.5, 0.0, 1.0), "f")], (0, 1, 2),
                            [("tick_toward", lc_tick_toward,
                              [(r, dt) for r in (0.3, 0.1, 0.0, 1.0, -0.5, NAN) for dt in CALL_DTS])]),
    "RapheState": (None, [], [("serotonin_synthesis_modifier", lambda s: 0.5 + s[0], "f")], (0,),
                   [("tick", raphe_tick, [(x, dt) for x in (0.0, 0.5, 1.0, 1.2, 2.0, -0.4, NAN, INF)
                                          for dt in CALL_DTS]),
                    ("tick_with_autoreceptor", raphe_twa,
                     [(x, h, dt) for x in (0.5, 1.2, -0.4, NAN) for h in (1.0, 0.0, -0.0, -1.0, 0.4, NAN, INF)
                      for dt in (0.0, 0.016, 1.0, 1e30, -1.0, NAN)])]),
    "AccState": (acc_tick, [("signal_conflict", acc_conflict), ("signal_error", acc_error)],
                 [("control_demand", lambda s: s[2], "f")], (0, 1, 2), ()),
    "InsulaState": (ins_tick, [("signal_disgust", ins_disgust)], [], (0, 1, 3),
                    [("update_from_body", ins_update_from_body,
                      [(sy, sk, dt) for sy in (0.0, 0.3, -1.0, NAN) for sk in (0.0, 0.5, 3.0, INF)
                       for dt in (0.0, -0.0, 0.016, 60.0, 1e30, -1.0, -1e30, NAN, INF, -INF)])]),
})


def regions_rows_2(m, rng):
    """M4 part 2's regions, after part 1's."""
    rw = lambda **c: plain_with("RewardCircuitState", **c)  # noqa: E731
    RD = list(plain_default("RewardCircuitState"))
    region_rows(m, "RewardCircuitState", rng, [
        rw(craving=0.4), rw(craving=next_up(0.4)), rw(craving=next_down(0.4)), rw(satiation=1.0, incentive_salience=0.9),
        rw(sensitization=1.0, vta_activity=1.0), rw(vta_activity=NAN), rw(sensitization=INF), rw(satiation=-0.0)], [
        (RD, [("act", 0.8)]),
        (RD, [("act", 0.8), ("tick", 1.0, 1), ("do", 1, 0.9), ("tick", 1.0, 1)]),
        (RD, [("act", 1.0), ("tick", 1.0, 100)]),
        (RD, [("act", 1.0), ("scan", 0.016, 3750)]),
        (RD, [("do", 1, 1.0), ("act", 1.0), ("tick", 60.0, 1)] * 50 + [("scan", 60.0, 120)]),
        (RD, [("tick", -1.0, 1)]),
    ])
    lw = lambda **c: plain_with("LocusCoeruleusState", **c)  # noqa: E731
    LD = list(plain_default("LocusCoeruleusState"))
    region_rows(m, "LocusCoeruleusState", rng, [
        lw(phasic_burst=1.0), lw(tonic_rate=1.0, phasic_burst=0.0), lw(tonic_rate=0.0, phasic_burst=1.0),
        lw(tonic_rate=NAN), lw(phasic_burst=INF), lw(tonic_rate=-0.0, phasic_burst=-0.0)], [
        (LD, [("act", 1.0), ("scan", 0.016, 120)]),
        (LD, [("act", 1.0), ("scan", 0.1, 30)]),
        (LD, [("act", 1.0), ("tick", 3.0, 1)]),
        (LD, [("do", 1, 2.0), ("call", 0, (0.05, 0.016), 3750), ("call", 0, (0.0, 1.0), 60), ("tick", 1.0, 60)]),
        (LD, [("call", 0, (0.3, -1.0), 1)]),
    ])
    pdf = list(plain_default("RapheState"))
    region_rows(m, "RapheState", rng, [[0.1, 0.0], [0.8, 0.5], [NAN, 0.0], [INF, 1.0], [-0.0, -0.0]], [
        (pdf, [("call", 0, (1.0, 1.0), 60)]),
        (pdf, [("call", 0, (1.0, 0.016), 3750)]),
        (pdf, [("call", 1, (1.0, 0.1, 1.0), 120)]),
        (pdf, [("call", 1, (1.0, 1.0, 1.0), 30), ("call", 1, (1.0, 0.5, 1.0), 30), ("call", 1, (1.0, 0.0, 1.0), 30)]),
        (pdf, [("call", 0, (0.5, 1.0), 2), ("call", 0, (0.5, NAN), 1)]),
    ])
    aw = lambda **c: plain_with("AccState", **c)  # noqa: E731
    ACD = list(plain_default("AccState"))
    region_rows(m, "AccState", rng, [
        aw(conflict_signal=1.0, error_detection=1.0), aw(effort_allocation=1.0), aw(conflict_signal=NAN),
        aw(error_detection=INF), aw(conflict_signal=-0.0)], [
        (ACD, [("act", 0.8), ("do", 1, 0.6), ("scan", 0.1, 60)]),
        (ACD, [("act", 1.0), ("scan", 0.016, 1875)]),
        (ACD, [("act", 1.0), ("tick", 30.0, 1)]),
        (ACD, [("tick", INF, 1)]),
    ])
    iw = lambda **c: plain_with("InsulaState", **c)  # noqa: E731
    ID = list(plain_default("InsulaState"))
    region_rows(m, "InsulaState", rng, [
        iw(disgust=1.0, pain=1.0), iw(body_awareness=1.0, empathy=0.0), iw(pain=NAN), iw(disgust=INF),
        iw(body_awareness=-0.0)], [
        (ID, [("act", 1.0), ("scan", 0.5, 60)]),
        (ID, [("call", 0, (0.8, 0.6, 1.0), 30), ("scan", 1.0, 60)]),
        (ID, [("call", 0, (0.8, 0.6, 0.016), 1875), ("tick", 0.016, 1875)]),
        (ID, [("call", 0, (0.5, 0.5, -2.0), 1)]),
        (ID, [("tick", -1.0, 1)]),
    ])


def regions_data():
    return plain_data("regions", [("PfcState", "PFC_STATE"), ("AmygdalaState", "AMYGDALA_STATE"),
                                  ("HippocampusState", "HIPPOCAMPUS_STATE"),
                                  ("BasalGangliaState", "BASAL_GANGLIA_STATE"),
                                  ("CerebellumState", "CEREBELLUM_STATE"),
                                  ("RewardCircuitState", "REWARD_CIRCUIT_STATE"),
                                  ("LocusCoeruleusState", "LOCUS_COERULEUS_STATE"), ("RapheState", "RAPHE_STATE"),
                                  ("AccState", "ACC_STATE"), ("InsulaState", "INSULA_STATE")])


# ── dmn and eeg (M4 part 3) ──
#
# dmn.rs: DmnState (engage_task, rest, meditate, update_rumination, tick, self_referential). eeg.rs: EegBand and
# EegState (tick_toward a target state, dominant_band, total_power). Plain states, through the same helpers.

PLAIN.update({
    "DmnState": ("dmn", ["dmn_activation", "tpn_activation", "meditation_depth", "rumination"]),
    "EegState": ("eeg", ["delta", "theta", "alpha", "beta", "gamma"]),
})


def dmn_engage(s, x):
    s = list(s)
    s[1] = rmin(s[1] + x * 0.3, 1.0)
    s[0] = rmax(s[0] - x * 0.2, 0.0)
    return s


def dmn_rest(s, x):
    s = list(s)
    s[0] = rmin(s[0] + x * 0.2, 1.0)
    s[1] = rmax(s[1] - x * 0.1, 0.0)
    return s


def dmn_meditate(s, dt):
    err = validate_dt(dt)
    if err:
        return err
    dm, tp, md, ru = s
    md = rmin(md + 0.05 * dt, 1.0)
    dm = rmax(dm - md * 0.1 * dt, 0.0)
    ru = rmax(ru - md * 0.15 * dt, 0.0)
    return [dm, tp, md, ru]


def dmn_rumination(s, valence, dt):
    err = validate_dt(dt)
    if err:
        return err
    s = list(s)
    if valence < 0.0 and s[0] > 0.5:
        push = s[0] * (-valence) * 0.1 * dt
        s[3] = rmin(s[3] + push, 1.0)
    else:
        s[3] = rmax(s[3] - 0.02 * dt, 0.0)
    return s


def dmn_tick(s, dt):
    err = validate_dt(dt)
    if err:
        return err
    s = list(s)
    if s[2] != 0.0:
        s[2] = s[2] * hpa_exp(-dt / 300.0)
    return s


@functools.lru_cache(maxsize=None)
def eeg_bands():
    body = rs.block(rs.module_src("eeg"), r"pub enum EegBand\b[^{]*\{")
    names = re.findall(r"^\s*([A-Z]\w*),", body, re.M)
    if names != ["Delta", "Theta", "Alpha", "Beta", "Gamma"]:
        raise SystemExit(f"gen: EegBand's variants changed: {names}")
    return names


def eeg_toward(s, t0, t1, t2, t3, t4, dt):
    err = validate_dt(dt)
    if err:
        return err
    a = 1.0 - hpa_exp(-0.5 * dt)
    return [x + (tg - x) * a for x, tg in zip(s, (t0, t1, t2, t3, t4))]


def eeg_dominant(s):
    """dominant_band: Iterator::max_by over (power, band) with partial_cmp, NaN comparing Equal; std's max_by keeps
    the later element unless the earlier compares Greater."""
    best = 0
    for k in range(1, 5):
        if not s[best] > s[k]:
            best = k
    return best


def eeg_total(s):
    return s[0] + s[1] + s[2] + s[3] + s[4]


STATE_OPS.update({
    "DmnState": (dmn_tick, [("engage_task", dmn_engage), ("rest", dmn_rest)],
                 [("self_referential", lambda s: rclamp(s[0] - s[1] * 0.5, 0.0, 1.0), "f")], (0, 2, 3),
                 [("meditate", dmn_meditate, [(dt,) for dt in (0.0, -0.0, 0.016, 1.0, 5.0, 20.0, 60.0, 1e30, SUB,
                                                               -1.0, NAN, INF)]),
                  ("update_rumination", dmn_rumination,
                   [(v, dt) for v in (-0.7, -1.0, 0.5, 0.0, -0.0, -SUB, NAN, -INF, 2.0)
                    for dt in (0.0, 1.0, 5.0, 60.0, 1e30, -1.0, NAN)])]),
    "EegState": (None, [], [("dominant_band", eeg_dominant, "i"), ("total_power", eeg_total, "f")], (0, 1, 2, 3, 4),
                 [("tick_toward", eeg_toward,
                   [tg + (dt,) for tg in ((0.8, 0.1, 0.05, 0.02, 0.01), (0.1, 0.15, 0.5, 0.3, 0.1),
                                          (1.0, 1.0, 1.0, 1.0, 1.0), (NAN, 0.5, 0.5, 0.5, 0.5),
                                          (-1.0, 2.0, INF, 0.0, -0.0))
                    for dt in (0.0, -0.0, 0.016, 1.0, 2.0, 60.0, 1e30, -1.0, NAN)])]),
})


def dmn_rows():
    """dmn.rs (M4 part 3): DmnState's Default, tick (class C: the meditation fade's `exp`, skipped at a zero depth),
    meditate and update_rumination (class C, their branches each side), the two actions and self_referential (class
    B), the Rust tests' runs (class T), serde documents and Debug text."""
    m = g.Module("dmn")
    rng = Rng(0x646D6E31)  # "dmn1"
    w = lambda **c: plain_with("DmnState", **c)  # noqa: E731
    D = list(plain_default("DmnState"))
    region_rows(m, "DmnState", rng, [
        w(dmn_activation=0.5), w(dmn_activation=next_up(0.5)), w(dmn_activation=next_down(0.5)),
        w(dmn_activation=0.8, rumination=0.5), w(meditation_depth=1.0), w(meditation_depth=-0.0),
        w(meditation_depth=NAN), w(dmn_activation=0.9, tpn_activation=0.1), w(dmn_activation=0.1, tpn_activation=0.9),
        w(rumination=INF)], [
        (D, [("call", 0, (1.0,), 1), ("tick", 1.0, 1)] * 60 + [("tick", 1.0, 1800)]),
        (D, [("act", 1.0)]),
        (w(dmn_activation=0.3), [("do", 1, 1.0)]),
        (w(dmn_activation=0.8), [("call", 0, (1.0,), 20)]),
        (w(dmn_activation=0.8), [("call", 1, (-0.7, 5.0), 1)]),
        (w(dmn_activation=0.8, rumination=0.5), [("call", 1, (0.5, 5.0), 1)]),
        (D, [("call", 0, (-1.0,), 1)]),
        (D, [("call", 1, (-0.5, -1.0), 1)]),
        (D, [("call", 0, (0.016,), 3750), ("scan", 0.016, 3750)]),
        (w(dmn_activation=0.9), [("call", 1, (-1.0, 1.0), 60), ("call", 0, (1.0,), 30), ("scan", 1.0, 600)]),
    ])
    return m


def eeg_rows():
    """eeg.rs (M4 part 3): EegBand's Debug and serde; EegState's Default, tick_toward a target (class C: one `exp` by
    MPFR), dominant_band (std's max_by: ties and NaN take the later band) and total_power, the Rust tests' runs (class
    T), serde documents and Debug text."""
    m = g.Module("eeg")
    rng = Rng(0x65656731)  # "eeg1"
    bands = eeg_bands()
    for k, v in enumerate(bands):
        m.row("eeg::EegBand::debug", "A", [g.e("EegBand", v), i(k)], [g.s(v), g.s(v)])
        m.row("eeg::EegBand::to_json", "A", [g.e("EegBand", v), i(k)], [g.s(f'"{v}"')])
    for doc in rc_unit_docs(bands):
        k = rc_try(lambda x: serde_unit(x, bands), doc)
        m.row("eeg::EegBand::from_json", "A", [g.sb(doc)], [g.err("Deserialize") if k is None else i(k)])
    D = list(plain_default("EegState"))
    region_rows(m, "EegState", rng, [
        [0.5] * 5, [0.1, 0.5, 0.5, 0.2, 0.1], [0.9, 0.1, 0.9, 0.1, 0.9], [NAN, 0.1, 0.5, 0.3, 0.1],
        [0.1, NAN, 0.5, 0.3, 0.1], [0.1, 0.2, 0.5, 0.3, NAN], [NAN] * 5, [-0.0, 0.0, -0.0, 0.0, -0.0],
        [INF, 0.5, INF, 0.1, 0.0], [-INF, -1.0, -2.0, -3.0, -4.0], [0.8, 0.1, 0.05, 0.02, 0.01]], [
        (D, [("call", 0, (0.8, 0.1, 0.05, 0.02, 0.01, 1.0), 100)]),
        (D, [("call", 0, (0.8, 0.1, 0.05, 0.02, 0.01, 0.016), 375)]),
        (D, [("call", 0, (0.05, 0.6, 0.2, 0.1, 0.05, 0.1), 50), ("call", 0, (0.1, 0.15, 0.5, 0.3, 0.1, 2.0), 5)]),
        (D, [("call", 0, (0.1, 0.1, 0.1, 0.1, 0.1, -1.0), 1)]),
    ])
    return m


def dmn_data():
    return plain_data("dmn", [("DmnState", "DMN_STATE")])


def eeg_data():
    return plain_data("eeg", [("EegState", "EEG_STATE")],
                      [("_MSK_EEG_BAND_NAMES", eeg_bands(), "Rust: EegBand's variants")])


# ── circuit (M4 part 4) ──
#
# circuit.rs read as text: NeuralPopulation (new, tick and the crate-private tick_unchecked, activation), Synapse,
# Circuit (new / Default, add_population, add_synapse with InvalidCircuit, tick, tick_with_gain, the private
# propagate through its 32-population stack buffer, apply_hebbian), their serde and Debug. In binary64 (D1), `exp`
# correctly rounded (MPFR), in the source's operation order. A population is [name, rate, resting_rate, tau,
# excitatory]; a synapse [from, to, weight]; a circuit (populations, synapses).

CI_POP = ["name", "rate", "resting_rate", "tau", "excitatory"]
CI_SYN = ["from", "to", "weight"]
CI_CIRCUIT = ["populations", "synapses"]
U64 = 2 ** 64


def ci_src():
    return rs.module_src("circuit")


@functools.lru_cache(maxsize=None)
def ci_check():
    """The three structs' fields and types as the model and src/circuit.cyr are written, with no serde attribute."""
    src = ci_src()
    want = {"NeuralPopulation": (CI_POP, ["String", "f32", "f32", "f32", "bool"]),
            "Synapse": (CI_SYN, ["usize", "usize", "f32"]),
            "Circuit": (CI_CIRCUIT, ["Vec<NeuralPopulation>", "Vec<Synapse>"])}
    for ty, (names, types) in want.items():
        body = rs.block(src, rf"pub struct {ty}\b[^{{;]*\{{")
        got = re.findall(r"^\s*pub \w+: ([\w<>]+),", body, re.M)
        cont, attrs = struct_serde("circuit", ty)
        if rs.struct_names(src, ty) != names or got != types or cont or any(a for _, a in attrs):
            raise SystemExit(f"gen: circuit.rs's {ty} changed: {got}")
    if module_consts("circuit")["STACK_POPULATIONS"] != 32:
        raise SystemExit("gen: STACK_POPULATIONS changed")
    return True


def pop_new(name, resting, tau, exc):
    return [name, resting, resting, tau, 1 if exc else 0]


def pop_tick_unchecked(p, inp, dt):
    p = list(p)
    target = rclamp(p[2] + inp, 0.0, 1.0)
    alpha = 1.0 - hpa_exp(-dt / p[3]) if p[3] > 0.0 else 1.0
    p[1] = rclamp(p[1] + (target - p[1]) * alpha, 0.0, 1.0)
    return p


def pop_tick(p, inp, dt):
    err = validate_dt(dt)
    return err if err else pop_tick_unchecked(p, inp, dt)


def ci_reason(fr, to, n):
    """InvalidCircuit's reason for add_synapse: usize indices in decimal (the port's i64 read unsigned)."""
    return f"synapse {fr % U64}->{to % U64} out of bounds (population count: {n})"


def ci_valid(k, n):
    """`k < n` for a usize index: an i64 below 0 reads as one past 2^63."""
    return 0 <= k < n


def ci_propagate(pops, syns, gain, dt):
    n = len(pops)
    inputs = [0.0] * n
    for fr, to, w in syns:
        if ci_valid(fr, n) and ci_valid(to, n):
            inputs[to] = inputs[to] + pops[fr][1] * w * gain
    return [pop_tick_unchecked(p, x, dt) for p, x in zip(pops, inputs)]


def ci_hebbian(pops, syns, lr):
    out = []
    n = len(pops)
    for fr, to, w in syns:
        if ci_valid(fr, n) and ci_valid(to, n):
            pre, post = pops[fr], pops[to]
            sign = 1.0 if (w > 0.0 or (w == 0.0 and pre[4])) else -1.0
            w = sign * rclamp(abs(w) + lr * pre[1] * post[1], 0.0, 1.0)
        out.append([fr, to, w])
    return out


def ci_pop_toks(p, named=True):
    return ([g.s(p[0])] if named else []) + [f(p[1]), f(p[2]), f(p[3]), g.b(p[4])]


def ci_state_toks(pops, syns, named=False):
    toks = [g.v(len(pops))]
    for p in pops:
        toks += ci_pop_toks(p, named)
    toks.append(g.v(len(syns)))
    for fr, to, w in syns:
        toks += [i(fr), i(to), f(w)]
    return toks


CI_OPS = {"pop": 1, "syn": 2, "tick": 3, "gain": 4, "hebb": 5, "raw": 6, "arousal": 7}


def ci_run(ops):
    """A circuit built and run from empty: ("pop", name, resting, tau, exc) add_population; ("syn", from, to, w)
    add_synapse; ("tick", dt, n); ("gain", g, dt, n) tick_with_gain; ("hebb", lr, n) apply_hebbian; ("raw", from, to,
    w) a synapse pushed by hand (Rust's public `synapses` field); ("arousal", ne, glu, gaba, pam, k_ne, k_glu,
    k_interact, k_gaba, dt, n) coupling's apply_arousal_circuit_coupling n times (M6 part 1). Returns (input tokens,
    output tokens): each add's
    result (the population's index; 0 or E:InvalidCircuit for a synapse), then the populations (without names) and
    synapses; the first refused tick ends the row."""
    ins, outs = [], []
    pops, syns = [], []
    for op in ops:
        ins.append(i(CI_OPS[op[0]]))
        if op[0] == "pop":
            ins += [g.s(op[1]), f(op[2]), f(op[3]), g.b(op[4])]
            outs.append(i(len(pops)))
            pops.append(pop_new(*op[1:]))
        elif op[0] in ("syn", "raw"):
            ins += [i(op[1]), i(op[2]), f(op[3])]
            if op[0] == "raw" or (ci_valid(op[1], len(pops)) and ci_valid(op[2], len(pops))):
                syns.append([op[1], op[2], op[3]])
                if op[0] == "syn":
                    outs.append(i(0))
            else:
                outs.append(g.err("InvalidCircuit"))
        elif op[0] == "hebb":
            ins += [f(op[1]), i(op[2])]
            for _ in range(op[2]):
                syns = ci_hebbian(pops, syns, op[1])
        elif op[0] == "arousal":
            ne, glu, gaba, pam, dt, n = op[1], op[2], op[3], op[4], op[9], op[10]
            ins += [f(x) for x in op[1:10]] + [i(n)]
            gain = cp_gain(ne, glu, gaba, pam, op[5:9])
            for _ in range(n):
                err = validate_dt(dt)
                if err:
                    return ins, outs + [g.err(err)]
                pops = ci_propagate(pops, syns, gain, dt)
        else:
            gain, dt, n = (1.0, op[1], op[2]) if op[0] == "tick" else (op[1], op[2], op[3])
            ins += ([] if op[0] == "tick" else [f(gain)]) + [f(dt), i(n)]
            for _ in range(n):
                err = validate_dt(dt)
                if err:
                    return ins, outs + [g.err(err)]
                pops = ci_propagate(pops, syns, gain, dt)
    return ins, outs + ci_state_toks(pops, syns)


def ci_pop_json(p):
    return ("{" + f'"name":{json.dumps(p[0], ensure_ascii=False)},"rate":{rs.json_f64(p[1])},'
            f'"resting_rate":{rs.json_f64(p[2])},"tau":{rs.json_f64(p[3])},'
            f'"excitatory":{"true" if p[4] else "false"}' + "}")


def ci_syn_json(s):
    return "{" + f'"from":{s[0]},"to":{s[1]},"weight":{rs.json_f64(s[2])}' + "}"


def ci_json(pops, syns):
    return ('{"populations":[' + ",".join(ci_pop_json(p) for p in pops) + '],"synapses":['
            + ",".join(ci_syn_json(s) for s in syns) + "]}")


def ci_pop_value(p):
    return ("struct", "NeuralPopulation", [("name", ("str", p[0])), ("rate", ("f64", p[1])),
                                           ("resting_rate", ("f64", p[2])), ("tau", ("f64", p[3])),
                                           ("excitatory", ("bool", p[4]))])


def ci_syn_value(s):
    return ("struct", "Synapse", [("from", ("int", s[0])), ("to", ("int", s[1])), ("weight", ("f64", s[2]))])


def ci_value(pops, syns):
    return ("struct", "Circuit", [("populations", ("list", [ci_pop_value(p) for p in pops])),
                                  ("synapses", ("list", [ci_syn_value(s) for s in syns]))])


USIZE_MAX_I64 = 2 ** 63 - 1


def serde_pop(v):
    out = serde_mixed(v, [("name", lambda x: serde_str(_req(x))), ("rate", lambda x: serde_f64(_req(x))),
                          ("resting_rate", lambda x: serde_f64(_req(x))), ("tau", lambda x: serde_f64(_req(x))),
                          ("excitatory", lambda x: serde_bool(_req(x)))])
    return out


def serde_syn(v):
    return serde_mixed(v, [("from", lambda x: serde_int(_req(x), 0, USIZE_MAX_I64)),
                           ("to", lambda x: serde_int(_req(x), 0, USIZE_MAX_I64)),
                           ("weight", lambda x: serde_f64(_req(x)))])


def _req(x):
    if x is MISSING:
        raise ValueError("missing field")
    return x


def serde_circuit(v):
    def vec(x, rd):
        if not isinstance(_req(x), list):
            raise ValueError("not a sequence")
        return [rd(e) for e in x]
    return serde_mixed(v, [("populations", lambda x: vec(x, serde_pop)), ("synapses", lambda x: vec(x, serde_syn))])


def ci_bench_4():
    """Rust's bench_circuit_tick circuit: five populations (the bench's name says 4) and five synapses."""
    return [("pop", "excitatory_1", 0.3, 0.1, True), ("pop", "inhibitory_1", 0.2, 0.2, False),
            ("pop", "excitatory_2", 0.25, 0.15, True), ("pop", "excitatory_3", 0.35, 0.12, True),
            ("pop", "inhibitory_2", 0.2, 0.25, False),
            ("syn", 0, 1, 0.5), ("syn", 1, 0, -0.3), ("syn", 0, 3, 0.4), ("syn", 3, 4, 0.6), ("syn", 4, 1, -0.2)]


def ci_bench_32():
    ops = [("pop", f"p{k}", 0.3, 0.1, k % 4 != 0) for k in range(32)]
    for k in range(32):
        w = -0.3 if k % 4 == 0 else 0.2
        ops += [("syn", k, (k + 1) % 32, w), ("syn", k, (k + 7) % 32, w)]
    return ops


def circuit_rows():
    """circuit.rs (M4 part 4): NeuralPopulation's new, tick (class C: the `exp` by MPFR; τ ≤ 0 and NaN take the
    instant path) and activation; Circuit's add_synapse refusals and their reason text; circuits built and run (class
    T): every Rust test's, both Rust benches' circuits, the 40-population heap path, Hebbian runs, gains and
    hand-built synapses; serde documents and Debug text for all three types."""
    ci_check()
    m = g.Module("circuit")
    rng = Rng(0x63697231)  # "cir1"
    names = ["test", "A", "", "inhibitory_2", "é中😀", 'q"\\\n\t\x01', "p31"]
    for nm in names:
        for rest, tau, exc in [(0.2, 0.5, True), (0.5, 0.0, False), (-0.5, -1.0, True), (NAN, INF, False)]:
            m.row("circuit::NeuralPopulation::new", "A", [g.s(nm), f(rest), f(tau), g.b(exc)],
                  ci_pop_toks(pop_new(nm, rest, tau, exc)))
    pops = [pop_new("t", 0.2, 0.5, True), pop_new("t", 0.5, 0.1, False), pop_new("t", 0.2, 0.0, True),
            pop_new("t", 0.2, -0.5, True), pop_new("t", 0.2, NAN, True), pop_new("t", 0.2, INF, True),
            pop_new("t", 0.2, SUB, True), ["t", 0.9, 0.1, 0.3, 1], ["t", NAN, 0.3, 0.1, 0], ["t", 0.0, 1.0, 2.0, 1],
            ["t", -0.0, -0.0, 0.1, 0], ["t", 0.5, 0.5, 1e-300, 1]]
    pops += [["t", rng.unit(), rng.unit(), rng.log_uniform(-2, 1), rng.int(0, 1)] for _ in range(12)]
    inputs = [0.0, -0.0, 0.5, 0.3, -0.4, 1.5, -2.0, NAN, INF, -INF]
    dts = [0.0, -0.0, 0.016, 0.5, 1.0, 60.0, 1e30, SUB, -1.0, NAN, INF]
    for p in pops:
        for x in inputs:
            for dt in dts:
                out = pop_tick(p, x, dt)
                m.row("circuit::NeuralPopulation::tick", "C", ci_pop_toks(p, False) + [f(x), f(dt)],
                      [g.err(out)] if isinstance(out, str) else ci_pop_toks(out, False))
        m.row("circuit::NeuralPopulation::activation", "B", ci_pop_toks(p, False), [f(p[1] - p[2])])
    for fr, to, n in [(0, 99, 1), (99, 0, 1), (5, 5, 5), (0, 0, 0), (12345678901, 3, 7), (2 ** 63 - 1, 0, 2)]:
        m.row("circuit::Circuit::add_synapse_reason", "A", [i(fr), i(to), i(n)], [g.s(ci_reason(fr, to, n))])
    # Circuits built and run (class T).
    ab = [("pop", "A", 0.5, 0.1, True), ("pop", "B", 0.1, 0.1, True), ("syn", 0, 1, 0.5)]
    ei = [("pop", "E", 0.8, 0.1, True), ("pop", "I", 0.8, 0.1, False), ("syn", 0, 1, 0.2), ("syn", 1, 0, -0.2)]
    big = [("pop", f"p{k}", 0.2, 0.5, True) for k in range(40)] + [("syn", 0, 39, 0.5)]
    scenarios = [
        ab + [("tick", 0.5, 1)],
        [("pop", "A", 0.8, 0.1, True), ("pop", "B", 0.5, 0.1, False), ("syn", 0, 1, -0.5), ("tick", 0.5, 1)],
        [("tick", 1.0, 1)],
        [("pop", "A", 0.5, 0.1, True), ("tick", -0.5, 1)],
        [("pop", "A", 0.5, 0.1, True), ("syn", 0, 99, 0.5), ("syn", 99, 0, 0.5), ("syn", -1, 0, 0.5)],
        ab + [("gain", 2.0, 0.5, 1)],
        ab + [("gain", 1.0, 0.5, 1)],
        ei + [("hebb", 0.05, 100)],
        [("pop", "I", 0.5, 0.1, False), ("pop", "E", 0.5, 0.1, True), ("syn", 0, 1, 0.0), ("hebb", 0.1, 1)],
        big + [("tick", 1.0, 1)],
        [("pop", "A", 0.5, 0.1, True), ("raw", 0, 7, 0.5), ("raw", -3, 0, 0.5), ("tick", 1.0, 1), ("hebb", 0.1, 1)],
        [("gain", 1.0, -1.0, 1)],
        ci_bench_4() + [("tick", 0.016, 1)],
        ci_bench_4() + [("tick", 0.016, 3750)],
        ci_bench_32() + [("tick", 0.016, 1)],
        ci_bench_32() + [("tick", 0.016, 3750)],
        ci_bench_32() + [("tick", 1.0, 30), ("hebb", 0.01, 10), ("tick", 1.0, 30)],
        [("pop", f"p{k}", 0.3, 0.1, k % 2 == 0) for k in range(33)]
        + [("syn", k, (k + 1) % 33, 0.3 if k % 2 == 0 else -0.3) for k in range(33)] + [("tick", 0.1, 50)],
        ab + [("gain", 0.0, 0.5, 1), ("gain", -1.0, 0.5, 1), ("gain", NAN, 0.5, 1), ("gain", INF, 0.5, 1)],
        ab + [("syn", 1, 1, 1.0), ("syn", 0, 0, -1.0), ("tick", 0.1, 100), ("hebb", 0.5, 3), ("tick", 60.0, 2)],
        [("pop", "Z", 0.3, 0.0, True), ("pop", "N", 0.3, NAN, False), ("pop", "M", 0.3, -1.0, True),
         ("syn", 0, 1, 0.7), ("syn", 1, 2, -0.7), ("syn", 2, 0, 0.0), ("tick", 0.0, 1), ("tick", 0.2, 5),
         ("hebb", 2.0, 1), ("hebb", -0.5, 2)],
        ab + [("syn", 0, 1, NAN), ("syn", 1, 0, -0.0), ("hebb", 0.1, 2), ("tick", 0.5, 2), ("tick", INF, 1)],
    ]
    built = []
    for ops in scenarios:
        ins, outs = ci_run(ops)
        m.row("circuit::Circuit::run", "T", ins, outs)
    # serde and Debug: each type's documents written and read.
    sample_pops = [pop_new(nm, 0.3, 0.1, k % 2 == 0) for k, nm in enumerate(names)] + [pops[7], pops[8], pops[10]]
    for p in sample_pops:
        m.row("circuit::NeuralPopulation::to_json", "A", ci_pop_toks(p), [g.s(ci_pop_json(p))])
        v = ci_pop_value(p)
        m.row("circuit::NeuralPopulation::debug", "A", ci_pop_toks(p),
              [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    sample_syns = [[0, 1, 0.5], [1, 0, -0.3], [0, 0, 0.0], [7, 99, -0.0], [2 ** 40, 3, NAN], [2 ** 63 - 1, 0, 1e-7]]
    for s in sample_syns:
        m.row("circuit::Synapse::to_json", "A", [i(s[0]), i(s[1]), f(s[2])], [g.s(ci_syn_json(s))])
        v = ci_syn_value(s)
        m.row("circuit::Synapse::debug", "A", [i(s[0]), i(s[1]), f(s[2])],
              [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    circuits = [([], []), ([pop_new("excitatory", 0.3, 0.1, True), pop_new("inhibitory", 0.2, 0.2, False)],
                           [[0, 1, 0.5], [1, 0, -0.3]]),
                ([pop_new("A", 0.5, 0.1, True)], []), (sample_pops[:4], sample_syns[:4])]
    for pops_c, syns_c in circuits:
        toks = ci_state_toks(pops_c, syns_c, True)
        m.row("circuit::Circuit::to_json", "A", toks, [g.s(ci_json(pops_c, syns_c))])
        v = ci_value(pops_c, syns_c)
        m.row("circuit::Circuit::debug", "A", toks, [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    for doc in ci_pop_docs(sample_pops):
        try:
            outs = ci_pop_toks(serde_pop(py_json(doc)))
        except (ValueError, RecursionError):
            outs = [g.err("Deserialize")]
        m.row("circuit::NeuralPopulation::from_json", "A", [g.sb(doc)], outs)
    for doc in ci_syn_docs():
        try:
            s = serde_syn(py_json(doc))
            outs = [i(s[0]), i(s[1]), f(s[2])]
        except (ValueError, RecursionError):
            outs = [g.err("Deserialize")]
        m.row("circuit::Synapse::from_json", "A", [g.sb(doc)], outs)
    for doc in ci_docs(circuits):
        try:
            pc, sc = serde_circuit(py_json(doc))
            outs = ci_state_toks(pc, sc, True)
        except (ValueError, RecursionError):
            outs = [g.err("Deserialize")]
        m.row("circuit::Circuit::from_json", "A", [g.sb(doc)], outs)
    return m


def ci_pop_docs(sample):
    docs = [ci_pop_json(p).encode() for p in sample[:5]]
    full = ci_pop_json(pop_new("A", 0.5, 0.1, True))
    for old, new in [('"name":"A"', '"name":"\\u0041\\u00e9"'), ('"name":"A"', '"name":"\\ud800"'),
                     ('"name":"A"', '"name":7'), ('"name":"A"', '"name":null'), ('"excitatory":true', '"excitatory":1'),
                     ('"excitatory":true', '"excitatory":"true"'), ('"rate":0.5', '"rate":0.50000006'),
                     ('"rate":0.5,', ''), ('"tau":0.1', '"tau":1e400'), ('"name":"A"', '"name":"A","name":"B"'),
                     ('"name":"A"', '"name":"A","extra":[{"y":1}]')]:
        assert old in full, old
        docs.append(full.replace(old, new, 1).encode())
    docs += [b'["A",0.5,0.5,0.1,true]', b'["A",0.5,0.5,0.1]', b'["A",0.5,0.5,0.1,true,1]', b"{}", b"null",
             b'{"name":"a\x01b","rate":0.5,"resting_rate":0.5,"tau":0.1,"excitatory":false}']
    return docs


def ci_syn_docs():
    return [b'{"from":0,"to":1,"weight":0.5}', b'{"from":3,"to":2,"weight":-0.30000001}', b"[0,1,0.5]", b"[0,1]",
            b'{"from":-1,"to":1,"weight":0.5}', b'{"from":1.0,"to":1,"weight":0.5}', b'{"from":0,"weight":0.5}',
            b'{"from":9223372036854775807,"to":0,"weight":0.5}', b'{"from":0,"to":"1","weight":0.5}',
            b'{"from":0,"to":1,"weight":null}', b'{"to":1,"from":0,"weight":1e-7,"x":null}', b"{}", b"[]"]


def ci_docs(circuits):
    docs = [ci_json(p, s).encode() for p, s in circuits]
    docs += [b'{"populations":[],"synapses":[]}', b'{"populations":[]}', b'{"synapses":[]}', b"[[],[]]", b"[[]]",
             b'{"populations":null,"synapses":[]}', b'{"populations":[{}],"synapses":[]}',
             b'{"populations":[["A",0.5,0.5,0.1,true]],"synapses":[[0,0,0.25]]}',
             b'{"populations":[],"synapses":[{"from":5,"to":6,"weight":1.0}]}',
             b'{"synapses":[],"populations":[],"populations":[]}', b"null", b"{}"]
    return docs


def circuit_data():
    """src/circuit_data.cyr: the three structs' field names."""
    ci_check()
    out = ["# mastishk — circuit data: NeuralPopulation's, Synapse's and Circuit's field names", "#",
           "# GENERATED by scripts/oracle/gen.py from mastishk 1.3.0's source (rust-old/, read as text). Do not edit.",
           f"# Regenerate: {REGENERATE}", "#",
           "# Each name list is NUL-separated in declaration order, as Debug and serde write the fields, packed as",
           "# little-endian words. tests/golden/circuit.tsv pins every name.", ""]
    out += cyr_names("_MSK_NEURAL_POPULATION_FIELDS", CI_POP, "Rust: circuit::NeuralPopulation's fields")
    out += cyr_names("_MSK_SYNAPSE_FIELDS", CI_SYN, "Rust: circuit::Synapse's fields")
    out += cyr_names("_MSK_CIRCUIT_FIELDS", CI_CIRCUIT, "Rust: circuit::Circuit's fields")
    return "\n".join(out).rstrip("\n") + "\n"


# ── spiking, part 1 (M5a) ──
#
# spiking.rs read as text, its neurons and rules: IzhikevichNeuron (the four presets, tick with its 0.5 ms Euler
# sub-steps and single-step fast path, the private euler_step), LifNeuron (default_params, the exact tick with the
# refractory split and the f32::EPSILON τ floor), SpikingNeuron (a tagged struct, ADR 002 row 10), SpikingSynapse,
# StdpRule and BcmRule (update_threshold, weight_change), their serde and Debug. In binary64 (D1), `exp` correctly
# rounded (MPFR), in the source's operation order. The network is M5b's.

IZ_FIELDS = ["v", "u", "a", "b", "c", "d"]
LIF_FIELDS = ["v", "v_rest", "v_thresh", "v_reset", "tau_m", "r_m", "refractory_ms", "refractory_remaining_ms"]
SYN_FIELDS = ["from", "to", "weight", "delay_ms"]
STDP_FIELDS = ["a_plus", "a_minus", "tau_plus", "tau_minus"]
BCM_FIELDS = ["theta_m", "tau_theta"]
IZ_PRESETS = ["regular_spiking", "fast_spiking", "chattering", "intrinsically_bursting"]


def spk_src():
    return rs.module_src("spiking")


@functools.lru_cache(maxsize=None)
def spk_check():
    """The five structs' fields (all f32 but the synapse's indices) and serde attributes as the model and
    src/spiking.cyr are written: LifNeuron's last two defaulted (a default function, then `default`), the rest none;
    SpikingNeuron's two newtype variants."""
    src = spk_src()
    want = {"IzhikevichNeuron": (IZ_FIELDS, [""] * 6), "LifNeuron": (LIF_FIELDS, [""] * 6 + [
        'default = "default_refractory_ms",', "default,"]), "SpikingSynapse": (SYN_FIELDS, [""] * 4),
        "StdpRule": (STDP_FIELDS, [""] * 4), "BcmRule": (BCM_FIELDS, [""] * 2)}
    for ty, (names, attrs) in want.items():
        cont, got = struct_serde("spiking", ty)
        if rs.struct_names(src, ty) != names or cont or [a for _, a in got] != attrs:
            raise SystemExit(f"gen: spiking.rs's {ty} changed: {got}")
    body = rs.block(src, r"pub enum SpikingNeuron\b[^{]*\{")
    if re.findall(r"^\s*(\w+)\((\w+)\),", body, re.M) != [("Izhikevich", "IzhikevichNeuron"), ("Lif", "LifNeuron")]:
        raise SystemExit("gen: SpikingNeuron's variants changed")
    return True


def spk_literal(head, fn, fields):
    """The `Self { … }` literal of `fn <fn>` in the block after `head`, as floats in `fields` order (a call to a
    private default function is read through its body)."""
    spk_check()
    body = rs.fn_body(rs.block(spk_src(), head), fn)
    out = []
    lit = dict(rs.struct_fields(rs.block(body[1:], r"Self \{")))
    for name in fields:
        text = lit[name]
        m = re.fullmatch(r"(\w+)\(\)", text)
        if m:
            text = " ".join(rs.fn_body(spk_src(), m.group(1))[1:-1].split())
        out.append(float(rs.eval_const(text, {})))
    return out


@functools.lru_cache(maxsize=None)
def iz_preset(name):
    return tuple(spk_literal(r"impl IzhikevichNeuron \{", name, IZ_FIELDS))


@functools.lru_cache(maxsize=None)
def lif_default():
    return tuple(spk_literal(r"impl LifNeuron \{", "default_params", LIF_FIELDS))


@functools.lru_cache(maxsize=None)
def stdp_default():
    return tuple(spk_literal(r"impl Default for StdpRule \{", "default", STDP_FIELDS))


@functools.lru_cache(maxsize=None)
def bcm_default():
    return tuple(spk_literal(r"impl Default for BcmRule \{", "default", BCM_FIELDS))


def iz_euler(n, inp, step):
    v, u, a, b, c, d = n
    v = v + step * (0.04 * v * v + 5.0 * v + 140.0 - u + inp)
    u = u + step * a * (b * v - u)
    if v >= 30.0:
        return [c, u + d, a, b, c, d], True
    return [v, u, a, b, c, d], False


def iz_tick(n, inp, dt):
    """IzhikevichNeuron::tick: (the neuron after, spiked, the Euler steps taken)."""
    mx = module_consts("spiking")["TICK_MAX_STEP_MS"]
    n = list(n)
    if not (math.isfinite(dt) and dt > 0.0):
        return n, False, 0
    if dt <= mx:
        n, s = iz_euler(n, inp, dt)
        return n, s, 1
    full = as_u64(dt / mx)
    rem = dt - float(full) * mx
    spiked = False
    for _ in range(full):
        n, s = iz_euler(n, inp, mx)
        spiked = spiked or s
    steps = full
    if rem > 0.0:
        n, s = iz_euler(n, inp, rem)
        spiked = spiked or s
        steps += 1
    return n, spiked, steps


def lif_tick(n, inp, dt):
    """LifNeuron::tick: (the neuron after, spiked)."""
    n = list(n)
    if not (math.isfinite(dt) and dt > 0.0):
        return n, False
    v, vr, vt, vreset, tau_m, rm, refr, rem = n
    if rem > 0.0:
        v = vreset
        if dt <= rem:
            return [v, vr, vt, vreset, tau_m, rm, refr, rem - dt], False
        dt = dt - rem
        rem = 0.0
    tau = rmax(tau_m, rs.GUARD_EPSILON)
    v_inf = vr + rm * inp
    v = v_inf + (v - v_inf) * hpa_exp(-dt / tau)
    if v >= vt:
        rem = rmax(refr, 0.0) if math.isfinite(refr) else 0.0
        return [vreset, vr, vt, vreset, tau_m, rm, refr, rem], True
    return [v, vr, vt, vreset, tau_m, rm, refr, rem], False


def bcm_update(r, post, dt):
    r = list(r)
    if not (math.isfinite(dt) and dt > 0.0):
        return r
    target = post * post
    alpha = 1.0 - hpa_exp(-dt / r[1]) if r[1] > 0.0 else 1.0
    r[0] = r[0] + (target - r[0]) * alpha
    return r


def bcm_change(r, pre, post, lr):
    return lr * pre * post * (post - r[0])


def sn_tick(sn, inp, dt):
    """SpikingNeuron::tick on (kind, izhikevich, lif): (the tagged neuron after, spiked)."""
    kind, iz, lf = sn
    if kind == 0:
        iz, s, _ = iz_tick(iz, inp, dt)
    else:
        lf, s = lif_tick(lf, inp, dt)
    return (kind, iz, lf), s


def spk_fire_run(kind, start, inp, dt, n):
    """n ticks of a neuron (0 Izhikevich, 1 LIF) at a fixed input: (the neuron after, spike count, the tick of the
    first spike or -1, the tick of the last or -1)."""
    count, first, last = 0, -1, -1
    s = list(start)
    for k in range(n):
        if kind == 0:
            s, sp, _ = iz_tick(s, inp, dt)
        else:
            s, sp = lif_tick(s, inp, dt)
        if sp:
            count += 1
            last = k
            if first < 0:
                first = k
    return s, count, first, last


# ── the network (M5b): SpikingNetwork, its spike heap (D9) and its f64 clock (D13) ──

NET_FIELDS = ["neurons", "synapses", "spike_times", "last_spiked", "inputs", "external", "in_flight", "spiked",
              "clock_ms", "time_ms", "stdp"]
NET_TYPES = ["Vec<SpikingNeuron>", "Vec<SpikingSynapse>", "Vec<Option<f64>>", "Vec<usize>", "Vec<f32>", "Vec<f32>",
             "BinaryHeap<SpikeEvent>", "Vec<bool>", "f64", "f32", "Option<StdpRule>"]
NET_ATTRS = ["", "", "", "", "", "default,", "default,", "skip,", "default,", "", ""]
NET_EPS = 1e-9  # the delivery tolerance: `event.arrival_ms > now + 1e-9` ends delivery


@functools.lru_cache(maxsize=None)
def net_check():
    """SpikingNetwork's fields, types and serde attributes and SpikeEvent's fields as the model and src/spiking.cyr
    are written (D9, D13), SpikeEvent's Ord, and the tick's and STDP's literals the model transcribes."""
    src = spk_src()
    body = rs.block(src, r"pub struct SpikingNetwork\b[^{;]*\{")
    got = re.findall(r"^\s*(?:pub )?\w+: ([\w<>]+),", body, re.M)
    cont, attrs = struct_serde("spiking", "SpikingNetwork")
    if rs.struct_names(src, "SpikingNetwork") != NET_FIELDS or got != NET_TYPES or cont or \
            [a for _, a in attrs] != NET_ATTRS:
        raise SystemExit(f"gen: spiking.rs's SpikingNetwork changed: {got} {attrs}")
    ev = rs.block(src, r"\nstruct SpikeEvent\b[^{;]*\{")
    if re.findall(r"^\s*(\w+): (\w+),", ev, re.M) != [("arrival_ms", "f64"), ("synapse", "usize")]:
        raise SystemExit("gen: SpikeEvent changed")
    flat = " ".join(src.split())
    for text in ["other .arrival_ms .total_cmp(&self.arrival_ms) .then_with(|| other.synapse.cmp(&self.synapse))",
                 "if event.arrival_ms > now + 1e-9 {", "arrival_ms: now + f64::from(syn.delay_ms.max(0.0)),",
                 "if let Some(syn) = self.synapses.get(synapse) && syn.to < n {",
                 "if (0.0..rule.tau_plus * 3.0).contains(&delta_t) { rule.a_plus * (-delta_t / rule.tau_plus).exp()",
                 "if (0.0..rule.tau_minus * 3.0).contains(&delta_t) { -rule.a_minus * (-delta_t / rule.tau_minus).exp()",
                 "(syn.weight + dw).clamp(0.0, 2.0)", "(syn.weight + dw).clamp(-2.0, 0.0)"]:
        if text not in flat:
            raise SystemExit(f"gen: spiking.rs's network changed: {text}")
    return True


def sh_key(x):
    """f64::total_cmp's order as a signed integer key on x's bits (-NaN < -inf < ... < -0 < +0 < ... < +NaN)."""
    b = bits(x)
    k = b ^ (((-(b >> 63)) & (U64 - 1)) >> 1)
    return k - U64 if k >> 63 else k


def sh_cmp(a, b):
    """SpikeEvent's Ord read min-first: -1 when (arrival, synapse) a pops before b, 0 on a tie, 1 after."""
    ka, kb = sh_key(a[0]), sh_key(b[0])
    if ka != kb:
        return -1 if ka < kb else 1
    return (a[1] > b[1]) - (a[1] < b[1])


def sh_sift_up(d, pos):
    """std's BinaryHeap::sift_up (start 0) on the min-first order."""
    x = d[pos]
    while pos > 0:
        parent = (pos - 1) // 2
        if sh_cmp(x, d[parent]) >= 0:
            break
        d[pos] = d[parent]
        pos = parent
    d[pos] = x


def sh_push(d, x):
    """BinaryHeap::push: append, then sift_up."""
    d.append(x)
    sh_sift_up(d, len(d) - 1)


def sh_pop(d):
    """BinaryHeap::pop: the last element into the root's place, sift_down_to_bottom(0), then sift_up (D9; the
    transcription probe P3 checks, scripts/probes/p3_spike_heap.py)."""
    item = d.pop()
    if not d:
        return item
    item, d[0] = d[0], item
    end = len(d)
    x = d[0]
    pos, child = 0, 1
    while child < end - 1:
        if sh_cmp(d[child + 1], d[child]) <= 0:
            child += 1
        d[pos] = d[child]
        pos = child
        child = 2 * pos + 1
    if child == end - 1:
        d[pos] = d[child]
        pos = child
    d[pos] = x
    sh_sift_up(d, pos)
    return item


def net_new():
    """SpikingNetwork::new(): neurons (kind, izhikevich, lif) as sn_tick takes them, synapses [from, to, weight,
    delay], spike_times (None or the tick's start), last_spiked, inputs, external, the heap's backing array of
    (arrival, synapse), the f64 clock `time_ms` (D13), and the STDP rule or None."""
    return {"neurons": [], "synapses": [], "spike_times": [], "last": [], "inputs": [], "external": [], "heap": [],
            "spiked": [], "time": 0.0, "stdp": None}


def net_resize(v, n, fill):
    del v[n:]
    v.extend([fill] * (n - len(v)))


def net_valid(k, n):
    """`k < n` for a usize index: an i64 below 0 reads as one past 2^63."""
    return 0 <= k < n


def net_add_neuron(net, sn):
    idx = len(net["neurons"])
    net["neurons"].append(sn)
    net["inputs"].append(0.0)
    net["external"].append(0.0)
    net["spike_times"].append(None)
    return idx


def net_synapse_reason(fr, to, n):
    return f"spiking synapse {fr % U64}->{to % U64} out of bounds (neuron count: {n})"


def rs_display_f64(x):
    """Rust's Display of a non-finite float (the only values the input refusals print)."""
    return "NaN" if x != x else ("inf" if x > 0 else "-inf")


def net_input_reason(k, c, n):
    """set_input's refusal reason: the index first, then the current; None when it is accepted."""
    if not net_valid(k, n):
        return f"input for neuron {k % U64} out of bounds (neuron count: {n})"
    if not math.isfinite(c):
        return f"input for neuron {k % U64} is not finite: {rs_display_f64(c)}"
    return None


def net_inputs_reason(cs, n):
    if len(cs) != n:
        return f"{len(cs)} input currents for {n} neurons"
    for k, c in enumerate(cs):
        if not math.isfinite(c):
            return f"input for neuron {k} is not finite: {rs_display_f64(c)}"
    return None


def net_set_input(net, k, c):
    n = len(net["neurons"])
    if net_input_reason(k, c, n) is not None:
        return "InvalidCircuit"
    if len(net["external"]) < n:
        net_resize(net["external"], n, 0.0)
    net["external"][k] = c
    return None


def net_set_inputs(net, cs):
    if net_inputs_reason(cs, len(net["neurons"])) is not None:
        return "InvalidCircuit"
    net["external"] = list(cs)
    return None


def net_input(net, k):
    ext = net["external"]
    return ext[k] if net_valid(k, len(ext)) else 0.0


def net_stdp(net, now):
    """apply_stdp: nearest-neighbour pairing on arrival time, each synapse whose pre- or postsynaptic neuron spiked at
    `now` (and not both), its weight kept on its side of zero."""
    a_plus, a_minus, tau_plus, tau_minus = net["stdp"]
    st = net["spike_times"]
    for syn in net["synapses"]:
        fr, to, w, d = syn
        if not (net_valid(fr, len(st)) and net_valid(to, len(st))):
            continue
        pre, post = st[fr], st[to]
        pre_now = pre is not None and pre == now
        post_now = post is not None and post == now
        delay = rmax(d, 0.0)
        dw = 0.0
        if pre is not None and post_now and not pre_now:
            delta = now - (pre + delay)
            if 0.0 <= delta < tau_plus * 3.0:
                dw = a_plus * hpa_exp(-delta / tau_plus)
        elif post is not None and pre_now and not post_now:
            delta = (now + delay) - post
            if 0.0 <= delta < tau_minus * 3.0:
                dw = -a_minus * hpa_exp(-delta / tau_minus)
        if dw != 0.0:
            syn[2] = rclamp(w + dw, 0.0, 2.0) if w >= 0.0 else rclamp(w + dw, -2.0, 0.0)


def net_tick(net, dt):
    """SpikingNetwork::tick: None, or the error validate_dt returns (the network unchanged)."""
    err = validate_dt(dt)
    if err:
        return err
    now = net["time"]
    neurons, syns, heap = net["neurons"], net["synapses"], net["heap"]
    n = len(neurons)
    net_resize(net["spike_times"], n, None)
    net_resize(net["external"], n, 0.0)
    inputs = list(net["external"])
    net["inputs"] = inputs
    spiked = [False] * n
    net["spiked"] = spiked
    while heap:
        if heap[0][0] > now + NET_EPS:
            break
        idx = sh_pop(heap)[1]
        if net_valid(idx, len(syns)) and net_valid(syns[idx][1], n):
            inputs[syns[idx][1]] = inputs[syns[idx][1]] + syns[idx][2]
    last = []
    for k in range(n):
        neurons[k], s = sn_tick(neurons[k], inputs[k], dt)
        if s:
            net["spike_times"][k] = now
            spiked[k] = True
            last.append(k)
    net["last"] = last
    if last:
        for idx, (fr, to, w, d) in enumerate(syns):
            if net_valid(fr, n) and spiked[fr]:
                sh_push(heap, (now + rmax(d, 0.0), idx))
        if net["stdp"] is not None:
            net_stdp(net, now)
    net["time"] = now + dt
    return None


def net_mix(h, x):
    """One FNV-1a step on a 64-bit word (the spike-index digest)."""
    return ((h ^ (x % U64)) * 0x100000001B3) % U64


def net_signed(h):
    return h - U64 if h >> 63 else h


def sn_toks(sn):
    kind, iz, lf = sn
    return [i(kind)] + [f(x) for x in (iz if kind == 0 else lf)]


def net_toks(net):
    """The full state, class T: neurons, synapses, spike_times, last_spiked, inputs, external, the heap's backing
    array in index order, the clock and the STDP rule."""
    toks = [g.v(len(net["neurons"]))]
    for sn in net["neurons"]:
        toks += sn_toks(sn)
    toks.append(g.v(len(net["synapses"])))
    for fr, to, w, d in net["synapses"]:
        toks += [i(fr), i(to), f(w), f(d)]
    toks.append(g.v(len(net["spike_times"])))
    toks += [g.NONE if t is None else f(t) for t in net["spike_times"]]
    toks.append(g.v(len(net["last"])))
    toks += [i(k) for k in net["last"]]
    for key in ("inputs", "external"):
        toks.append(g.v(len(net[key])))
        toks += [f(x) for x in net[key]]
    toks.append(g.v(len(net["heap"])))
    for a, idx in net["heap"]:
        toks += [f(a), i(idx)]
    toks.append(f(net["time"]))
    toks += [g.NONE] if net["stdp"] is None else [f(x) for x in net["stdp"]]
    return toks


NET_OPS = {"iz": 1, "lif": 2, "push_iz": 3, "push_lif": 4, "syn": 5, "raw": 6, "set_iz": 7, "input": 8, "inputs": 9,
           "clear": 10, "stdp": 11, "time": 12, "tick": 13, "read": 14, "inflight": 15, "last": 16, "set_lif": 17,
           "drive": 18, "json": 19, "debug": 20, "reload": 21}


def net_run(ops, state=True, keep=None):
    """A network built and run from empty, one op at a time; returns (input tokens, output tokens).
    ("iz", 6 f64) / ("lif", 8 f64) add_neuron, out its index; ("push_iz", …) / ("push_lif", …) a neuron pushed onto the
    public `neurons` field; ("syn", from, to, w, delay) add_synapse, out 0 or E:InvalidCircuit; ("raw", …) a synapse
    pushed onto `synapses`; ("set_iz", k, 6 f64) / ("set_lif", k, 8 f64) `neurons[k] = …`; ("input", k, c) set_input
    and ("inputs", [c, …]) set_inputs, out 0 or E:InvalidCircuit; ("clear",) clear_inputs; ("stdp", rule or None);
    ("time", t) `time_ms = t`; ("tick", dt, n) n ticks, out the spike count and the FNV-1a digest of each tick's
    spike count and indices, or the refusal (which ends the row); ("drive", k, dv, dt, n) n times a tick then
    `v += dv` on neuron k when it is an Izhikevich one (the integration test's drive), out as for a tick; ("read",
    k) input(k); ("inflight",) spikes_in_flight; ("last",) last_spikes; ("json",) the JSON text (net_json);
    ("debug",) both Debug texts; ("reload",) the network written as JSON and read back in its place, out 0, or
    E:Deserialize with the network kept (a non-finite arrival or clock is written as null, which no f64 reads). Then
    the full state (net_toks), unless `state` is False. `keep`, a dict, gets the network at the end as "net"."""
    net = net_new()
    ins, outs = [], []
    for op in ops:
        name = op[0]
        ins.append(i(NET_OPS[name]))
        if name in ("iz", "lif", "push_iz", "push_lif"):
            vals = list(op[1])
            ins += [f(x) for x in vals]
            kind = 0 if name.endswith("iz") else 1
            sn = (kind, vals if kind == 0 else list(iz_preset("regular_spiking")), vals if kind == 1 else list(lif_default()))
            if name.startswith("push"):
                net["neurons"].append(sn)
            else:
                outs.append(i(net_add_neuron(net, sn)))
        elif name in ("syn", "raw"):
            fr, to, w, d = op[1:]
            ins += [i(fr), i(to), f(w), f(d)]
            n = len(net["neurons"])
            if name == "raw" or (net_valid(fr, n) and net_valid(to, n)):
                net["synapses"].append([fr, to, w, d])
                if name == "syn":
                    outs.append(i(0))
            else:
                outs.append(g.err("InvalidCircuit"))
        elif name in ("set_iz", "set_lif"):
            k, vals = op[1], list(op[2])
            ins += [i(k)] + [f(x) for x in vals]
            kind = 0 if name == "set_iz" else 1
            net["neurons"][k] = (kind, vals if kind == 0 else list(iz_preset("regular_spiking")),
                                 vals if kind == 1 else list(lif_default()))
        elif name == "input":
            ins += [i(op[1]), f(op[2])]
            err = net_set_input(net, op[1], op[2])
            outs.append(g.err(err) if err else i(0))
        elif name == "inputs":
            ins += [g.v(len(op[1]))] + [f(x) for x in op[1]]
            err = net_set_inputs(net, op[1])
            outs.append(g.err(err) if err else i(0))
        elif name == "clear":
            net["external"] = []
        elif name == "stdp":
            rule = op[1]
            ins += [g.b(rule is not None)] + [f(x) for x in (rule if rule is not None else (0.0,) * 4)]
            net["stdp"] = None if rule is None else tuple(rule)
        elif name == "time":
            ins.append(f(op[1]))
            net["time"] = op[1]
        elif name in ("tick", "drive"):
            k, dv = (op[1], op[2]) if name == "drive" else (0, 0.0)
            dt, n = op[-2], op[-1]
            ins += ([i(k), f(dv)] if name == "drive" else []) + [f(dt), i(n)]
            count, h = 0, 0xCBF29CE484222325
            for _ in range(n):
                err = net_tick(net, dt)
                if err:
                    if keep is not None:
                        keep["net"] = net
                    return ins, outs + [g.err(err)]
                count += len(net["last"])
                h = net_mix(h, len(net["last"]))
                for x in net["last"]:
                    h = net_mix(h, x)
                if name == "drive" and net["neurons"][k][0] == 0:
                    kind, iz, lf = net["neurons"][k]
                    iz = list(iz)
                    iz[0] = iz[0] + dv
                    net["neurons"][k] = (kind, iz, lf)
            outs += [i(count), i(net_signed(h))]
        elif name == "read":
            ins.append(i(op[1]))
            outs.append(f(net_input(net, op[1])))
        elif name == "inflight":
            outs.append(i(len(net["heap"])))
        elif name == "last":
            outs += [g.v(len(net["last"]))] + [i(x) for x in net["last"]]
        elif name == "json":
            outs.append(g.s(net_json(net)))
        elif name == "debug":
            v = net_value(net)
            outs += [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))]
        elif name == "reload":
            try:
                net = serde_net(py_json(net_json(net).encode()))
                outs.append(i(0))
            except ValueError:
                outs.append(g.err("Deserialize"))
    if keep is not None:
        keep["net"] = net
    return ins, outs + (net_toks(net) if state else [])


def iz_json(n):
    return "{" + ",".join(f'"{k}":{rs.json_f64(x)}' for k, x in zip(IZ_FIELDS, n)) + "}"


def lif_json(n):
    return "{" + ",".join(f'"{k}":{rs.json_f64(x)}' for k, x in zip(LIF_FIELDS, n)) + "}"


def sn_json(sn):
    kind, iz, lf = sn
    return '{"Izhikevich":' + iz_json(iz) + "}" if kind == 0 else '{"Lif":' + lif_json(lf) + "}"


def spk_value(ty, fields, vals):
    return ("struct", ty, [(k, ("f64", x)) for k, x in zip(fields, vals)])


def sn_value(sn):
    kind, iz, lf = sn
    if kind == 0:
        return ("tuple", "Izhikevich", [spk_value("IzhikevichNeuron", IZ_FIELDS, iz)])
    return ("tuple", "Lif", [spk_value("LifNeuron", LIF_FIELDS, lf)])


def syn_value(s):
    return ("struct", "SpikingSynapse", [("from", ("int", s[0] % U64)), ("to", ("int", s[1] % U64)),
                                         ("weight", ("f64", s[2])), ("delay_ms", ("f64", s[3]))])


def serde_iz(v):
    return serde_defaulted(v, [(k, serde_f64, MISSING) for k in IZ_FIELDS], "IzhikevichNeuron")


def serde_lif(v):
    specs = [(k, serde_f64, MISSING) for k in LIF_FIELDS[:6]]
    specs += [("refractory_ms", serde_f64, lif_default()[6]), ("refractory_remaining_ms", serde_f64, 0.0)]
    return serde_defaulted(v, specs, "LifNeuron")


def serde_sn(v):
    """serde_json's externally tagged enum of two newtype variants: an object of exactly one entry, the variant's
    name and its payload."""
    if not (isinstance(v, tuple) and v[0] == "OBJ" and len(v[1]) == 1):
        raise ValueError("not a newtype variant")
    key, val = v[1][0]
    if key == "Izhikevich":
        return (0, serde_iz(val), list(lif_default()))
    if key == "Lif":
        return (1, list(iz_preset("regular_spiking")), serde_lif(val))
    raise ValueError("unknown variant")


def serde_syn5(v):
    return serde_mixed(v, [("from", lambda x: serde_int(_req(x), 0, USIZE_MAX_I64)),
                           ("to", lambda x: serde_int(_req(x), 0, USIZE_MAX_I64)),
                           ("weight", lambda x: serde_f64(_req(x))), ("delay_ms", lambda x: serde_f64(_req(x)))])


NET_SERDE = [k for k in NET_FIELDS if k != "spiked"]  # serde's fields: `spiked` is #[serde(skip)]
EVENT_FIELDS = ["arrival_ms", "synapse"]


def syn_json(s):
    return "{" + f'"from":{s[0] % U64},"to":{s[1] % U64},"weight":{rs.json_f64(s[2])},"delay_ms":{rs.json_f64(s[3])}' + "}"


def net_json(net):
    """serde_json's text of the port's network (M5b part 2): 1.3.0's keys in its order (`spiked` skipped), D1's f64
    text, and the one f64 clock (D13) as both `clock_ms` and `time_ms`, so a 1.x reader resumes at the f64 clock (its
    f32 mirror then equals the clock's f32). The heap is its backing array in index order."""
    t = net["time"]
    rule = "null" if net["stdp"] is None else \
        "{" + ",".join(f'"{k}":{rs.json_f64(x)}' for k, x in zip(STDP_FIELDS, net["stdp"])) + "}"
    vals = ["[" + ",".join(sn_json(sn) for sn in net["neurons"]) + "]",
            "[" + ",".join(syn_json(x) for x in net["synapses"]) + "]",
            "[" + ",".join("null" if x is None else rs.json_f64(x) for x in net["spike_times"]) + "]",
            "[" + ",".join(str(k % U64) for k in net["last"]) + "]",
            "[" + ",".join(rs.json_f64(x) for x in net["inputs"]) + "]",
            "[" + ",".join(rs.json_f64(x) for x in net["external"]) + "]",
            "[" + ",".join(f'{{"arrival_ms":{rs.json_f64(a)},"synapse":{k % U64}}}' for a, k in net["heap"]) + "]",
            rs.json_f64(t), rs.json_f64(t), rule]
    return "{" + ",".join(f'"{k}":{v}' for k, v in zip(NET_SERDE, vals)) + "}"


def serde_event(v):
    return serde_mixed(v, [("arrival_ms", lambda x: serde_f64(_req(x))),
                           ("synapse", lambda x: serde_int(_req(x), 0, USIZE_MAX_I64))])


def serde_net(v):
    """serde's derive on SpikingNetwork, then the port's clock (D13): the network the document reads as. The vectors
    up to `inputs` and `time_ms` are required; `external`, `in_flight` and `clock_ms` default (empty, empty, 0.0);
    `stdp` is an Option, None when absent by name (serde's missing Option) but required in the 10-entry sequence
    form; unknown keys, `spiked` among them, are ignored. The heap is rebuilt by pushing each event in document
    order (serde's BinaryHeap reader). The clock is 1.3.0's resync at its next tick: `clock_ms` when its f32
    rounding equals time_ms's, else time_ms (as the nearest f64 of its text, ADR 002 row 11)."""
    def vec(rd):
        def go(x):
            if not isinstance(_req(x), list):
                raise ValueError("not a sequence")
            return [rd(e) for e in x]
        return go

    def dflt(rd, d):
        return lambda x: d if x is MISSING else rd(x)

    def opt_rule(x):
        if x is MISSING or x is None:
            return None
        return tuple(serde_defaulted(x, [(k, serde_f64, MISSING) for k in STDP_FIELDS], "StdpRule"))
    got = serde_mixed(v, [("neurons", vec(serde_sn)), ("synapses", vec(serde_syn5)),
                          ("spike_times", vec(lambda e: None if e is None else serde_f64(e))),
                          ("last_spiked", vec(lambda e: serde_int(e, 0, USIZE_MAX_I64))),
                          ("inputs", vec(serde_f64)), ("external", dflt(vec(serde_f64), [])),
                          ("in_flight", dflt(vec(serde_event), [])), ("clock_ms", dflt(serde_f64, 0.0)),
                          ("time_ms", lambda x: serde_f64(_req(x))), ("stdp", opt_rule)])
    neurons, syns, times, last, inputs, external, events, clock, time, rule = got
    net = net_new()
    net.update({"neurons": neurons, "synapses": [list(x) for x in syns], "spike_times": times, "last": last,
                "inputs": inputs, "external": external, "stdp": rule})
    for a, k in events:
        sh_push(net["heap"], (a, k))
    net["time"] = clock if f32_of(clock) == f32_of(time) else time
    return net


def net_value(net):
    """Rust's derived Debug of the port's network: every field (`spiked` included) in 1.3.0's order, the heap as its
    backing array of SpikeEvents, and the one clock as both `clock_ms` and `time_ms`, as the JSON writes it."""
    t = net["time"]
    times = [("unit", "None") if x is None else ("tuple", "Some", [("f64", x)]) for x in net["spike_times"]]
    events = [("struct", "SpikeEvent", [("arrival_ms", ("f64", a)), ("synapse", ("int", k % U64))])
              for a, k in net["heap"]]
    rule = ("unit", "None") if net["stdp"] is None else \
        ("tuple", "Some", [spk_value("StdpRule", STDP_FIELDS, net["stdp"])])
    vals = [("list", [sn_value(sn) for sn in net["neurons"]]), ("list", [syn_value(x) for x in net["synapses"]]),
            ("list", times), ("list", [("int", k % U64) for k in net["last"]]),
            ("list", [("f64", x) for x in net["inputs"]]), ("list", [("f64", x) for x in net["external"]]),
            ("list", events), ("list", [("bool", b) for b in net["spiked"]]), ("f64", t), ("f64", t), rule]
    return ("struct", "SpikingNetwork", list(zip(NET_FIELDS, vals)))


def spiking_rows():
    """spiking.rs, M5a: the neurons' presets and Defaults (class A); euler_step (class B); IzhikevichNeuron::tick
    across its fast path and sub-step counts (class B, with the steps taken); LifNeuron::tick over the refractory
    split's boundaries and the τ floor (class C: the `exp` by MPFR); BcmRule's update_threshold (class C) and
    weight_change (class B); firing runs (class T: the plan's RS, FS and LIF firing rates at fixed inputs, and every
    Rust test's run); serde documents and Debug text for the five types and SpikingNeuron."""
    spk_check()
    m = g.Module("spiking")
    rng = Rng(0x73706B31)  # "spk1"
    for p in IZ_PRESETS:
        m.row(f"spiking::IzhikevichNeuron::{p}", "A", [], [f(x) for x in iz_preset(p)])
    m.row("spiking::LifNeuron::default_params", "A", [], [f(x) for x in lif_default()])
    m.row("spiking::StdpRule::default", "A", [], [f(x) for x in stdp_default()])
    m.row("spiking::BcmRule::default", "A", [], [f(x) for x in bcm_default()])
    RS = list(iz_preset("regular_spiking"))
    izs = [list(iz_preset(p)) for p in IZ_PRESETS]
    izs += [RS[:0] + [29.0] + RS[1:], [30.0] + RS[1:], [next_down(30.0)] + RS[1:], [-80.0, -10.0] + RS[2:],
            [NAN] + RS[1:], [INF] + RS[1:], [1e154] + RS[1:], [-0.0, -0.0] + RS[2:]]
    izs += [[rng.uniform(-80.0, 30.0), rng.uniform(-20.0, 10.0), rng.uniform(0.01, 0.1), rng.uniform(0.15, 0.3),
             rng.uniform(-70.0, -45.0), rng.uniform(0.0, 9.0)] for _ in range(12)]
    for n in izs:
        for inp in [0.0, 5.0, 14.0, -10.0, 1e3, NAN]:
            for step in [0.5, 0.25, 0.016, 0.3, 1.0]:
                out, s = iz_euler(n, inp, step)
                m.row("spiking::IzhikevichNeuron::euler_step", "B", [f(x) for x in n] + [f(inp), f(step)],
                      [f(x) for x in out] + [g.b(s)])
    dts = [0.5, next_up(0.5), next_down(0.5), 0.016, 0.25, 1.0, 1.3, 1.5, 2.0, 10.0, 0.0, -0.0, -1.0, SUB, NAN, INF,
           -INF, 7.25, 50.0, 100.0]
    for n in izs[:12]:
        for inp in [0.0, 10.0, 14.0, 40.0]:
            for dt in dts:
                out, s, steps = iz_tick(n, inp, dt)
                m.row("spiking::IzhikevichNeuron::tick", "B", [f(x) for x in n] + [f(inp), f(dt)],
                      [f(x) for x in out] + [g.b(s), i(steps)])
    LD = list(lif_default())
    lifs = [LD, LD[:6] + [2.0, 0.5], LD[:6] + [2.0, 1.5], LD[:6] + [2.0, 2.0], LD[:6] + [0.0, 0.0],
            LD[:6] + [NAN, 0.0], LD[:6] + [INF, 0.0], LD[:6] + [-1.0, 0.0], LD[:4] + [0.0] + LD[5:],
            LD[:4] + [-3.0] + LD[5:], LD[:4] + [NAN] + LD[5:], LD[:4] + [2.0 ** -24] + LD[5:],
            [-55.0] + LD[1:], [next_down(-55.0)] + LD[1:], [NAN] + LD[1:], LD[:6] + [2.0, NAN]]
    lifs += [[rng.uniform(-75.0, -50.0), -65.0, -55.0, -70.0, rng.uniform(5.0, 25.0), rng.uniform(5.0, 15.0),
              rng.uniform(0.0, 4.0), rng.uniform(0.0, 1.0) if rng.int(0, 1) else 0.0] for _ in range(12)]
    ldts = [0.5, 0.1, 1.0, 1.5, 2.0, 1000.0, 0.0, -0.0, -1.0, SUB, NAN, INF, 1e30, next_up(0.5), next_down(1.5),
            next_up(1.5), next_up(2.0)]
    for n in lifs:
        for inp in [0.0, 0.5, 2.0, 100.0, -3.0, NAN]:
            for dt in ldts:
                out, s = lif_tick(n, inp, dt)
                m.row("spiking::LifNeuron::tick", "C", [f(x) for x in n] + [f(inp), f(dt)],
                      [f(x) for x in out] + [g.b(s)])
    BD = list(bcm_default())
    bcms = [BD, [0.81, 1000.0], [0.5, 0.0], [0.5, -5.0], [0.5, NAN], [NAN, 1000.0], [0.2, INF], [-0.0, 1.0]]
    for r in bcms:
        for post in [0.9, 0.0, 1.5, -0.5, NAN]:
            for dt in [1000.0, 1.0, 0.016, 0.0, -1.0, NAN, INF, 1e30]:
                m.row("spiking::BcmRule::update_threshold", "C", [f(x) for x in r] + [f(post), f(dt)],
                      [f(x) for x in bcm_update(r, post, dt)])
        for pre, post, lr in [(1.0, 0.8, 0.1), (1.0, 0.2, 0.1), (0.5, 0.5, 0.01), (0.0, 1.0, 1.0), (NAN, 1.0, 1.0),
                              (1.0, -0.4, 0.2), (2.0, 3.0, -0.1)]:
            m.row("spiking::BcmRule::weight_change", "B", [f(x) for x in r] + [f(pre), f(post), f(lr)],
                  [f(bcm_change(r, pre, post, lr))])
    # Firing runs (class T): the plan's firing rates at fixed inputs, the Rust tests' runs.
    runs = []
    for p in IZ_PRESETS:
        for inp in [0.0, 5.0, 10.0, 14.0, 20.0]:
            runs.append((0, list(iz_preset(p)), inp, 0.5, 2000))
    runs += [(0, RS, 14.0, 0.5, 1000), (0, RS, 0.0, 0.5, 1000), (0, RS, 10.0, 0.016, 6250), (0, RS, 10.0, 5.0, 200),
             (0, RS, 10.0, 1.3, 100), (0, RS, 5.0, 1.3, 1)]
    for inp in [0.0, 1.0, 1.5, 2.0, 5.0, 100.0]:
        runs.append((1, LD, inp, 0.5, 2000))
    runs += [(1, LD, 100.0, 0.1, 2000), (1, LD[:6] + [0.0, 0.0], 100.0, 0.1, 2000), (1, LD, 2.0, 0.5, 1000),
             (1, LD, 0.5, 1000.0, 1), (1, LD, 2.0, 0.016, 62500), (1, LD, 3.0, 7.0, 100)]
    for kind, start, inp, dt, n in runs:
        out, count, first, last = spk_fire_run(kind, start, inp, dt, n)
        m.row("spiking::fire", "T", [i(kind)] + [f(x) for x in start] + [f(inp), f(dt), i(n)],
              [f(x) for x in out] + [i(count), i(first), i(last)])
    # serde and Debug.
    shown_iz = izs[:6] + [izs[10], izs[11]]
    for n in shown_iz:
        m.row("spiking::IzhikevichNeuron::to_json", "A", [f(x) for x in n], [g.s(iz_json(n))])
        v = spk_value("IzhikevichNeuron", IZ_FIELDS, n)
        m.row("spiking::IzhikevichNeuron::debug", "A", [f(x) for x in n],
              [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    shown_lif = lifs[:8]
    for n in shown_lif:
        m.row("spiking::LifNeuron::to_json", "A", [f(x) for x in n], [g.s(lif_json(n))])
        v = spk_value("LifNeuron", LIF_FIELDS, n)
        m.row("spiking::LifNeuron::debug", "A", [f(x) for x in n],
              [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    for sn in [(0, RS, LD), (1, RS, LD), (0, izs[3], LD), (1, RS, lifs[2])]:
        toks = [i(sn[0])] + [f(x) for x in sn[1]] + [f(x) for x in sn[2]]
        m.row("spiking::SpikingNeuron::to_json", "A", toks, [g.s(sn_json(sn))])
        v = sn_value(sn)
        m.row("spiking::SpikingNeuron::debug", "A", toks, [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    for s in [[0, 1, 5.0, 1.0], [3, 2, -2.0, 0.5], [7, 7, 0.0, -0.0], [2 ** 40, 0, NAN, INF]]:
        toks = [i(s[0]), i(s[1]), f(s[2]), f(s[3])]
        m.row("spiking::SpikingSynapse::to_json", "A", toks,
              [g.s("{" + f'"from":{s[0]},"to":{s[1]},"weight":{rs.json_f64(s[2])},"delay_ms":{rs.json_f64(s[3])}' + "}")])
        v = syn_value(s)
        m.row("spiking::SpikingSynapse::debug", "A", toks, [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    for ty, fields, vals in [("StdpRule", STDP_FIELDS, list(stdp_default())), ("StdpRule", STDP_FIELDS, [0.5, -0.0, NAN, 1e30]),
                             ("BcmRule", BCM_FIELDS, BD), ("BcmRule", BCM_FIELDS, [0.81, INF])]:
        js = "{" + ",".join(f'"{k}":{rs.json_f64(x)}' for k, x in zip(fields, vals)) + "}"
        m.row(f"spiking::{ty}::to_json", "A", [f(x) for x in vals], [g.s(js)])
        v = spk_value(ty, fields, vals)
        m.row(f"spiking::{ty}::debug", "A", [f(x) for x in vals], [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    net_rows(m)
    readers = [("IzhikevichNeuron", lambda v: serde_iz(v), lambda o: [f(x) for x in o], spk_iz_docs()),
               ("LifNeuron", lambda v: serde_lif(v), lambda o: [f(x) for x in o], spk_lif_docs()),
               ("SpikingNeuron", lambda v: serde_sn(v), lambda o: [i(o[0])] + [f(x) for x in (o[1] if o[0] == 0 else o[2])],
                spk_sn_docs()),
               ("SpikingSynapse", lambda v: serde_syn5(v), lambda o: [i(o[0]), i(o[1]), f(o[2]), f(o[3])], spk_syn_docs()),
               ("StdpRule", lambda v: serde_defaulted(v, [(k, serde_f64, MISSING) for k in STDP_FIELDS], "StdpRule"),
                lambda o: [f(x) for x in o], spk_plain_docs(STDP_FIELDS, list(stdp_default()))),
               ("BcmRule", lambda v: serde_defaulted(v, [(k, serde_f64, MISSING) for k in BCM_FIELDS], "BcmRule"),
                lambda o: [f(x) for x in o], spk_plain_docs(BCM_FIELDS, BD))]
    for ty, rd, toks, docs in readers:
        for doc in docs:
            try:
                outs = toks(rd(py_json(doc)))
            except (ValueError, RecursionError):
                outs = [g.err("Deserialize")]
            m.row(f"spiking::{ty}::from_json", "A", [g.sb(doc)], outs)
    return m



def net_bench(active):
    """Rust's two bench networks (benches/benchmarks.rs): 100 neurons (every fifth fast-spiking, the other even ones
    regular-spiking, the odd ones LIF), three synapses each (+1, +13, +37, weight −2 from every fifth, else 3, delay
    1 ms), STDP on; the idle one kicks every tenth neuron (v 31), the active one drives each neuron (5, 6 or 1.1)."""
    RS, FS, LD = list(iz_preset("regular_spiking")), list(iz_preset("fast_spiking")), list(lif_default())
    ops = []
    for k in range(100):
        ops.append(("iz", FS) if k % 5 == 0 else (("iz", RS) if k % 2 == 0 else ("lif", LD)))
    for k in range(100):
        for j in (1, 13, 37):
            ops.append(("syn", k, (k + j) % 100, -2.0 if k % 5 == 0 else 3.0, 1.0))
    ops.append(("stdp", stdp_default()))
    if active:
        ops.append(("inputs", [5.0 if k % 5 == 0 else (6.0 if k % 2 == 0 else 1.1) for k in range(100)]))
    else:
        for k in range(0, 100, 10):
            ops.append(("set_iz", k, [31.0] + RS[1:]))
    return ops


def net_rows(m):
    """SpikingNetwork (M5b part 1): the refusals' reason texts (class A), and networks built and run (class T: every
    Rust test's, both Rust benches' networks for 10⁴ ticks, and the range edges)."""
    net_check()
    for fr, to, n in [(0, 99, 1), (99, 0, 1), (5, 5, 5), (0, 0, 0), (-1, 0, 2), (2 ** 63 - 1, 3, 7)]:
        m.row("spiking::SpikingNetwork::add_synapse_reason", "A", [i(fr), i(to), i(n)],
              [g.s(net_synapse_reason(fr, to, n))])
    for k, c, n in [(1, 1.0, 1), (0, NAN, 1), (0, INF, 1), (3, -INF, 4), (-1, 1.0, 2), (7, NAN, 2),
                    (0, -NAN, 3), (2 ** 40, 0.0, 0)]:
        m.row("spiking::SpikingNetwork::set_input_reason", "A", [i(k), f(c), i(n)],
              [g.s(net_input_reason(k, c, n))])
    for cs, n in [([1.0, 2.0], 1), ([], 3), ([NAN], 1), ([1.0, 2.0, -INF], 3), ([0.0, INF, NAN], 3)]:
        m.row("spiking::SpikingNetwork::set_inputs_reason", "A", [g.v(len(cs))] + [f(x) for x in cs] + [i(n)],
              [g.s(net_inputs_reason(cs, n))])
    RS, FS, LD, SD = list(iz_preset("regular_spiking")), list(iz_preset("fast_spiking")), list(lif_default()), \
        stdp_default()
    kick = [31.0] + RS[1:]
    ab = [("iz", RS), ("lif", LD)]
    scenarios = [
        # The Rust tests' networks.
        ab + [("syn", 0, 1, 5.0, 1.0), ("set_iz", 0, [29.0] + RS[1:]), ("tick", 0.5, 100)],
        [("iz", RS), ("iz", RS), ("syn", 0, 1, 0.5, 0.5), ("stdp", SD), ("set_iz", 0, kick), ("tick", 0.5, 1),
         ("set_iz", 1, kick), ("tick", 0.5, 1)],
        ab + [("syn", 0, 1, 100.0, 0.0), ("set_iz", 0, kick), ("tick", 0.5, 1), ("last",), ("tick", 0.5, 1),
              ("last",)],
        [("iz", RS)] * 3 + [("syn", 0, 1, 0.5, 0.5), ("stdp", SD), ("set_iz", 0, kick), ("tick", 0.5, 1),
                            ("set_iz", 1, kick), ("tick", 0.5, 1)] + [("set_iz", 2, kick), ("tick", 0.5, 1)] * 5,
        [("iz", RS), ("iz", RS), ("syn", 0, 1, 0.005, 0.5), ("stdp", (SD[0], 1.0, SD[2], SD[3])),
         ("set_iz", 1, kick), ("tick", 0.5, 1), ("set_iz", 0, kick), ("tick", 0.5, 1)],
        [("lif", LD), ("push_iz", kick), ("raw", 1, 9, 1.0, 1.0), ("stdp", SD), ("tick", 0.5, 10)],
        ab + [("syn", 0, 1, 100.0, 5.0), ("set_iz", 0, kick), ("tick", 0.5, 6), ("inflight",), ("set_iz", 0, kick),
              ("tick", 0.5, 1), ("inflight",), ("tick", 0.5, 33), ("inflight",)],
        ab + [("syn", 0, 1, 100.0, 1.0), ("time", 2.0e7), ("set_iz", 0, kick), ("tick", 0.25, 4), ("tick", 0.25, 1),
              ("last",), ("tick", 0.25, 11)],
        ab + [("tick", 0.5, 1000), ("input", 0, 10.0), ("input", 1, 1.2), ("tick", 0.5, 1000), ("tick", 0.5, 4000),
              ("read", 0), ("clear",), ("tick", 0.5, 1000), ("tick", 0.5, 2000), ("read", 1)],
        [("iz", FS), ("input", 0, 7.5), ("tick", 0.5, 4000)],
        ab + [("syn", 0, 1, 5.0, 0.5), ("input", 0, 10.0), ("tick", 0.5, 2000)],
        ab + [("syn", 0, 1, 5.0, 0.5), ("input", 1, 0.9), ("tick", 0.5, 1000), ("input", 0, 10.0),
              ("tick", 0.5, 2000)],
        [("lif", LD), ("input", 1, 1.0), ("input", 0, NAN), ("input", 0, INF), ("inputs", [1.0, 2.0]),
         ("inputs", [NAN]), ("read", 0), ("inputs", [1.5]), ("read", 0), ("read", 99)],
        [("lif", LD), ("input", 0, 1.2), ("push_lif", LD), ("tick", 0.5, 1), ("read", 1), ("input", 1, 1.2),
         ("tick", 0.5, 1000), ("tick", 0.5, 1000)],
        [("iz", FS if k % 5 == 0 else RS) for k in range(20)]
        + [("input", k, 5.0 if k % 5 == 0 else 6.0) for k in range(20)]
        + [("syn", k, (k + j) % 20, -2.0 if k % 5 == 0 else 3.0, 1.0) for k in range(20) for j in (1, 7)]
        + [("stdp", SD), ("tick", 0.5, 18000), ("tick", 0.5, 2000)],
        [("tick", -1.0, 1)],
        [("lif", LD), ("syn", 0, 99, 1.0, 1.0)],
        ab + [("syn", 0, 1, 3.0, 1.0), ("drive", 0, 5.0, 0.5, 2000)],
        # Rust's bench networks, 10⁴ ticks each (port plan §7, M5b).
        net_bench(False) + [("tick", 0.5, 10000)],
        net_bench(True) + [("tick", 0.5, 10000)],
        # The delivery tolerance: a 0.3 ms delay at dt 0.1 (the clock's 0.30000000000000004 passes it by 1e-9), and
        # delays just inside and outside one tick.
        ab + [("syn", 0, 1, 100.0, 0.3), ("set_iz", 0, kick), ("tick", 0.1, 1), ("inflight",), ("tick", 0.1, 2),
              ("inflight",), ("tick", 0.1, 1), ("inflight",), ("last",)],
        ab + [("syn", 0, 1, 100.0, 0.5 + 1e-9), ("syn", 0, 1, 100.0, 0.5 + 2e-9), ("syn", 0, 1, 100.0, 0.5 - 1e-12),
              ("set_iz", 0, kick), ("tick", 0.5, 1), ("tick", 0.5, 1), ("inflight",), ("tick", 0.5, 1),
              ("inflight",)],
        # Delays that are negative, NaN, −0, subnormal and +inf (max(0) makes the first three 0; +inf never arrives);
        # equal arrivals ordered by synapse index.
        [("iz", RS), ("lif", LD), ("lif", LD), ("lif", LD),
         ("syn", 0, 3, 1.0, INF), ("syn", 0, 1, 2.0, -1.0), ("syn", 0, 2, 3.0, NAN), ("syn", 0, 3, 4.0, -0.0),
         ("syn", 0, 1, 5.0, SUB), ("syn", 0, 2, 6.0, 1.0), ("syn", 0, 3, 7.0, 1.0), ("syn", 0, 1, 8.0, 1.0),
         ("set_iz", 0, kick), ("tick", 0.5, 1), ("inflight",), ("tick", 0.5, 1), ("inflight",), ("tick", 0.5, 2),
         ("inflight",)],
        [("iz", RS)] + [("lif", LD)] * 6 + [("syn", 0, 1 + (k * 5) % 6, 0.5 + k, 2.0) for k in range(12)]
        + [("set_iz", 0, kick), ("tick", 0.5, 1), ("set_iz", 0, kick), ("tick", 0.5, 1), ("set_iz", 0, kick),
           ("tick", 0.5, 1), ("inflight",), ("tick", 0.5, 2), ("inflight",), ("tick", 0.5, 3)],
        # The clock: NaN (every arrival compares as due) and +inf; dt 0 and −0 (accepted), NaN and +inf (refused).
        ab + [("syn", 0, 1, 100.0, 1.0), ("time", NAN), ("set_iz", 0, kick), ("tick", 0.5, 1), ("inflight",),
              ("tick", 0.5, 3)],
        ab + [("syn", 0, 1, 100.0, 1.0), ("stdp", SD), ("time", INF), ("set_iz", 0, kick), ("tick", 0.5, 3)],
        ab + [("syn", 0, 1, 100.0, 0.0), ("set_iz", 0, kick), ("tick", 0.0, 1), ("tick", -0.0, 1), ("last",),
              ("tick", 0.5, 2), ("tick", NAN, 1)],
        ab + [("time", -5.0), ("set_iz", 0, kick), ("tick", 0.5, 1), ("tick", INF, 1)],
        # STDP's window edges (Δt = 0 potentiates fully, Δt = 3τ is outside), NaN and non-positive time constants,
        # NaN and −0 weights, both sides' clamps, pre and post at once (no change), inhibitory weights.
        [("iz", RS), ("iz", RS), ("syn", 0, 1, 1.95, 0.0), ("syn", 1, 0, -1.95, 0.0), ("syn", 0, 1, -0.0, 0.0),
         ("syn", 1, 0, NAN, 0.0), ("stdp", (0.2, 0.3, 20.0, 20.0)), ("set_iz", 0, kick), ("tick", 0.5, 1),
         ("set_iz", 1, kick), ("tick", 0.5, 1), ("set_iz", 0, kick), ("set_iz", 1, kick), ("tick", 0.5, 1),
         ("set_iz", 1, kick), ("tick", 0.5, 1)],
        [("iz", RS), ("iz", RS), ("syn", 0, 1, 1.0, 0.0), ("stdp", (0.01, 0.012, 0.5, 0.5)), ("set_iz", 0, kick),
         ("tick", 0.5, 3), ("set_iz", 1, kick), ("tick", 0.5, 1), ("set_iz", 1, kick), ("tick", 0.5, 1),
         ("set_iz", 0, kick), ("tick", 0.5, 1)],
        [("iz", RS), ("iz", RS), ("syn", 0, 1, 1.0, 0.25), ("syn", 1, 0, 1.0, 0.25),
         ("stdp", (NAN, 0.012, NAN, 0.0)), ("set_iz", 0, kick), ("tick", 0.5, 1), ("set_iz", 1, kick),
         ("tick", 0.5, 1), ("stdp", (0.01, NAN, -20.0, NAN)), ("set_iz", 0, kick), ("tick", 0.5, 1),
         ("stdp", None), ("set_iz", 1, kick), ("tick", 0.5, 1)],
        # STDP when the clock stands still: set back (an older spike time equals `now`, so pre and post are both at
        # `now` and nothing changes), absorbed (2e7 + 1e-12 is 2e7), and NaN (no time equals it).
        [("iz", RS), ("iz", RS), ("syn", 0, 1, 0.5, 0.0), ("stdp", SD), ("set_iz", 0, kick), ("tick", 0.5, 1),
         ("time", 0.0), ("set_iz", 1, kick), ("tick", 0.5, 1), ("tick", 0.5, 2)],
        [("iz", RS), ("iz", RS), ("syn", 0, 1, 0.5, 0.0), ("syn", 1, 0, 0.5, 0.0), ("stdp", SD), ("time", 2.0e7),
         ("set_iz", 0, kick), ("tick", 1e-12, 1), ("set_iz", 1, kick), ("tick", 1e-12, 1), ("tick", 0.5, 3)],
        [("iz", RS), ("iz", RS), ("syn", 0, 1, 0.5, 0.0), ("syn", 1, 0, 0.5, 0.25), ("stdp", SD), ("time", NAN),
         ("set_iz", 0, kick), ("tick", 0.5, 1), ("set_iz", 1, kick), ("tick", 0.5, 1), ("tick", 0.5, 2)],
        # Directly pushed neurons and synapses out of range (negative indices too); inputs kept through clear and a
        # neuron added after a pushed one.
        [("lif", LD), ("push_lif", LD), ("push_iz", kick), ("raw", 2, 0, 50.0, 0.5), ("raw", 2, 9, 1.0, 0.5),
         ("raw", -1, 0, 1.0, 0.5), ("raw", 2, -2, 1.0, 0.5), ("raw", 7, 0, 1.0, 0.5), ("stdp", SD),
         ("input", 1, 1.5), ("tick", 0.5, 1), ("inflight",), ("iz", RS), ("tick", 0.5, 4), ("read", 3),
         ("clear",), ("iz", FS), ("read", 4), ("input", 4, 3.0), ("inputs", [0.0, 0.0, 0.0, 0.0, 9.0]),
         ("tick", 0.5, 20)],
        [("lif", LD), ("lif", LD), ("set_lif", 1, LD[:6] + [2.0, 1.25]), ("inputs", [100.0, 100.0]),
         ("tick", 0.5, 4), ("set_lif", 0, [-50.0] + LD[1:]), ("tick", 0.5, 1)],
    ]
    for ops in scenarios:
        ins, outs = net_run(ops)
        m.row("spiking::SpikingNetwork::run", "T", ins, outs)
    net_serde_rows(m, ab, kick, RS, FS, LD, SD)


def net_serde_rows(m, ab, kick, RS, FS, LD, SD):
    """SpikingNetwork's serde and Debug (M5b part 2): networks written as JSON and Debug (class A); runs that write
    the network out and read it back mid-run (class T: Rust's three serde tests, and a reload that must change
    nothing, which the model asserts against the same run without it); and documents read, each then ticked once
    (class T): the port's own, 1.x ones with the f32 mirror (equal, edited, absent), the defaults, both forms, the
    heap rebuilt from an unordered array, mismatched lengths, unknown keys and refusals."""
    driven = [("iz", FS if k % 5 == 0 else RS) for k in range(20)] \
        + [("input", k, 5.0 if k % 5 == 0 else 6.0) for k in range(20)] \
        + [("syn", k, (k + j) % 20, -2.0 if k % 5 == 0 else 3.0, 1.0) for k in range(20) for j in (1, 7)] \
        + [("stdp", SD)]
    spread = [("iz", RS)] + [("lif", LD)] * 3 + [("syn", 0, 1 + k % 3, 0.5 + k, 0.25 * k) for k in range(7)]
    shown = [
        [],
        ab + [("syn", 0, 1, 100.0, 3.0), ("set_iz", 0, kick), ("tick", 0.5, 1)],
        [("lif", LD), ("input", 0, 1.3)],
        spread + [("set_iz", 0, kick), ("tick", 0.5, 1), ("set_iz", 0, kick), ("tick", 0.5, 1)],
        driven + [("tick", 0.5, 200)],
        [("lif", LD), ("push_iz", kick), ("raw", 1, 0, -0.0, 0.5), ("raw", -1, 0, 1.0, 0.5), ("stdp", SD),
         ("input", 0, -0.0), ("tick", 0.5, 1)],
        ab + [("syn", 0, 1, NAN, INF), ("syn", 0, 1, 1.0, 1.0), ("time", 2.0e7 + 0.25), ("set_iz", 0, kick),
              ("tick", 0.5, 1)],
        ab + [("time", NAN), ("set_iz", 0, kick), ("tick", 0.5, 1)],
        ab + [("stdp", (0.5, -0.0, NAN, 1e30)), ("time", -0.0)],
    ]
    for ops in shown:
        ins, outs = net_run(ops + [("json",)], state=False)
        m.row("spiking::SpikingNetwork::to_json", "A", ins, outs)
        ins, outs = net_run(ops + [("debug",)], state=False)
        m.row("spiking::SpikingNetwork::debug", "A", ins, outs)
    # Reloads mid-run. The first three are Rust's serde tests; a reload that reads back must leave the run as it was.
    reloads = [
        ab + [("syn", 0, 1, 100.0, 3.0), ("set_iz", 0, kick), ("tick", 0.5, 1), ("inflight",), ("reload",),
              ("inflight",), ("tick", 0.5, 10)],
        [("lif", LD), ("input", 0, 1.3), ("reload",), ("read", 0)],
        ab + [("syn", 0, 1, 0.5, 1.0), ("reload",), ("last",)],
        driven + [("tick", 0.5, 1000), ("reload",), ("tick", 0.5, 1000)],
        spread + [("stdp", SD), ("set_iz", 0, kick), ("tick", 0.5, 1), ("set_iz", 0, kick), ("tick", 0.5, 1),
                  ("reload",), ("inflight",), ("tick", 0.5, 8)],
        [("lif", LD), ("push_lif", LD), ("push_iz", kick), ("raw", 2, 0, 50.0, 0.5), ("raw", 2, 9, 1.0, 0.5),
         ("input", 0, 1.5), ("reload",), ("tick", 0.5, 1), ("reload",), ("tick", 0.5, 4)],
        ab + [("syn", 0, 1, 100.0, 1.0), ("time", 2.0e7 + 0.25), ("set_iz", 0, kick), ("tick", 0.25, 1),
              ("reload",), ("tick", 0.25, 6)],
        # Refused: an +inf arrival and a NaN clock are written as null (the network is kept).
        ab + [("syn", 0, 1, 1.0, INF), ("set_iz", 0, kick), ("tick", 0.5, 1), ("reload",), ("tick", 0.5, 1)],
        ab + [("time", NAN), ("reload",), ("tick", 0.5, 1)],
    ]
    for ops in reloads:
        ins, outs = net_run(ops)
        m.row("spiking::SpikingNetwork::run", "T", ins, outs)
        refused = g.err("Deserialize").wire
        if all(o.wire != refused for o in outs):
            plain = [op for op in ops if op[0] != "reload"]
            if [t.wire for t in net_toks(net_final(plain))] != [t.wire for t in net_toks(net_final(ops))]:
                raise SystemExit(f"gen: a reload changed the run {ops[:3]}…")
    for doc in net_docs(driven, ab, kick, RS, LD, SD):
        try:
            net = serde_net(py_json(doc))
        except (ValueError, RecursionError):
            m.row("spiking::SpikingNetwork::from_json", "T", [g.sb(doc)], [g.err("Deserialize")])
            continue
        outs = net_toks(net)
        err = net_tick(net, 0.5)
        outs += [g.err(err)] if err else [i(len(net["last"]))] + [i(k) for k in net["last"]] + net_toks(net)
        m.row("spiking::SpikingNetwork::from_json", "T", [g.sb(doc)], outs)


def net_final(ops):
    """The network after running `ops` (net_run's semantics, the outputs dropped)."""
    keep = {}
    net_run(ops, False, keep)
    return keep["net"]


def net_docs(driven, ab, kick, RS, LD, SD):
    """SpikingNetwork documents to read: the port's own, then 1.x shapes and refusals."""
    def built(ops):
        return net_json(net_final(ops)).encode()
    docs = [built([]), built(ab + [("syn", 0, 1, 100.0, 3.0), ("set_iz", 0, kick), ("tick", 0.5, 1)]),
            built(driven + [("tick", 0.5, 300)])]
    iz = '{"Izhikevich":{"v":-65.0,"u":-13.0,"a":0.02,"b":0.2,"c":-65.0,"d":8.0}}'
    lf = '{"Lif":{"v":-65.0,"v_rest":-65.0,"v_thresh":-55.0,"v_reset":-70.0,"tau_m":20.0,"r_m":10.0}}'
    base = {"neurons": f"[{iz},{lf}]", "synapses": '[{"from":0,"to":1,"weight":100.0,"delay_ms":3.0}]',
            "spike_times": "[0.0,null]", "last_spiked": "[0]", "inputs": "[0.0,0.0]", "external": "[0.0,0.0]",
            "in_flight": '[{"arrival_ms":3.0,"synapse":0}]', "clock_ms": "0.5", "time_ms": "0.5", "stdp": "null"}

    def doc(**kw):
        d = dict(base)
        for k, v in kw.items():
            if v is None:
                d.pop(k, None)
            else:
                d[k] = v
        return ("{" + ",".join(f'"{k}":{v}' for k, v in d.items()) + "}").encode()
    docs += [
        doc(),
        # The clock: 1.3.0's f32 mirror equal (the f64 clock is kept), edited (a reset, so time_ms is taken), and
        # absent (pre-1.3: clock_ms defaults to 0.0, so a time_ms whose f32 is 0 gives +0.0).
        doc(clock_ms="1234.5", time_ms="0.0"), doc(clock_ms="20000000.25", time_ms="20000000.0"),
        doc(clock_ms="20000001.5", time_ms="20000000.0"), doc(clock_ms="0.30000000000000004", time_ms="0.3"),
        doc(clock_ms="0.1", time_ms="0.1"), doc(clock_ms=None, time_ms="12.5"), doc(clock_ms=None, time_ms="-0.0"),
        doc(clock_ms=None, time_ms="1e-50"), doc(clock_ms="5", time_ms="5"), doc(clock_ms="-0.0", time_ms="0.0"),
        doc(clock_ms="3.4028235677973366e+38", time_ms="3.4028235e38"),
        doc(clock_ms="3.4028235677973362e+38", time_ms="3.4028235e38"),
        # The defaults: no external currents, no spikes in flight (saves from before them); stdp absent or null.
        doc(external=None), doc(in_flight=None), doc(external=None, in_flight=None, clock_ms=None, stdp=None),
        doc(stdp='{"a_plus":0.01,"a_minus":0.012,"tau_plus":20.0,"tau_minus":20.0}'),
        doc(stdp="[0.5,0.25,10.0,5.0]"), doc(stdp="{}"), doc(stdp='{"a_plus":0.01}'),
        # The heap rebuilt by pushes from an unordered array; events in sequence form; mismatched lengths and
        # out-of-range indices (the tick brings the buffers into step and skips the bad events).
        doc(synapses='[{"from":0,"to":1,"weight":1.0,"delay_ms":1.0},{"from":0,"to":1,"weight":2.0,"delay_ms":1.0},'
                     '{"from":1,"to":0,"weight":3.0,"delay_ms":1.0}]',
            in_flight='[{"arrival_ms":5.0,"synapse":0},{"arrival_ms":1.0,"synapse":1},{"arrival_ms":3.0,"synapse":2},'
                      '{"arrival_ms":1.0,"synapse":0},{"arrival_ms":0.5,"synapse":2},{"arrival_ms":-0.0,"synapse":1}]'),
        doc(in_flight="[[2.5,0],[0.25,0]]"),
        doc(spike_times="[null]", inputs="[1.0,2.0,3.0]", external="[5.0]", last_spiked="[7,0,7]",
            in_flight='[{"arrival_ms":0.0,"synapse":9}]'),
        doc(synapses='[{"from":0,"to":5,"weight":1.0,"delay_ms":0.0}]', in_flight='[{"arrival_ms":0.5,"synapse":0}]'),
        doc(neurons="[]", synapses="[]", spike_times="[]", last_spiked="[]", inputs="[]", external="[]",
            in_flight="[]"),
        # Unknown keys, `spiked` among them, are ignored; integers read as f64s; insignificant whitespace.
        doc(spiked="[true,false]", x='{"deep":[1,[2,{"y":null}]]}'),
        doc(time_ms="7", clock_ms="7", inputs="[1,-2]"),
        b' { "neurons" : [ ] , "synapses" : [ ] , "spike_times" : [ ] , "last_spiked" : [ ] , "inputs" : [ ] ,'
        b' "time_ms" : 2.0 } ',
        # The 10-entry sequence form, and its wrong lengths.
        f'[[{iz}],[],[null],[],[0.0],[1.5],[],0.25,0.25,null]'.encode(),
        f'[[{iz}],[],[null],[],[0.0],[1.5],[[1.0,0]],0.25,0.25,[0.5,0.25,10.0,5.0]]'.encode(),
        f'[[{iz}],[],[null],[],[0.0],[1.5],[],0.25,0.25]'.encode(),
        f'[[{iz}],[],[null],[],[0.0],[1.5],[],0.25,0.25,null,null]'.encode(),
        # Refusals: required fields missing, null where an f64 or a vector is due, wrong types, a duplicate key, a
        # bare variant name, an out-of-range clock, an event without its synapse or with a float or negative one.
        doc(neurons=None), doc(spike_times=None), doc(time_ms=None), doc(time_ms="null"), doc(clock_ms="null"),
        doc(external="null"), doc(in_flight="null"), doc(neurons='["Izhikevich"]'), doc(spike_times='["1.0"]'),
        doc(last_spiked="[1.5]"), doc(last_spiked="[-1]"), doc(inputs="[null]"), doc(time_ms="1e999"),
        doc(in_flight='[{"arrival_ms":1.0}]'), doc(in_flight='[{"arrival_ms":null,"synapse":0}]'),
        doc(in_flight='[{"arrival_ms":1.0,"synapse":1.0}]'), doc(in_flight='[{"arrival_ms":1.0,"synapse":-1}]'),
        doc(in_flight='[[1.0]]'), doc(neurons="{}"),
        doc()[:-1] + b',"time_ms":1.0}', b"null", b"[]", b"{}", b"0",
    ]
    return docs


def spk_plain_docs(fields, vals):
    js = "{" + ",".join(f'"{k}":{rs.json_f64(x)}' for k, x in zip(fields, vals)) + "}"
    obj = json.loads(js)
    docs = [js.encode(), json.dumps(list(obj.values())).encode().replace(b" ", b""),
            json.dumps(list(obj.values())[:-1]).encode().replace(b" ", b"")]
    docs.append(json.dumps({k: v for k, v in obj.items() if k != fields[0]}, separators=(",", ":")).encode())
    docs.append(js.replace(f'"{fields[0]}":', f'"{fields[0]}":null,"x":', 1).encode())
    docs += [b"{}", b"null"]
    return docs


def spk_iz_docs():
    docs = spk_plain_docs(IZ_FIELDS, list(iz_preset("regular_spiking")))
    docs.append(b'{"v":-65.0,"u":-14.0,"a":0.02,"b":0.2,"c":-65.0,"d":8.0,"v":1.0}')
    docs.append(b'{"v":-65,"u":-14,"a":0.019999999,"b":0.2,"c":-65,"d":8}')
    return docs


def spk_lif_docs():
    docs = spk_plain_docs(LIF_FIELDS, list(lif_default()))
    docs.append(b'{"v":-65.0,"v_rest":-65.0,"v_thresh":-55.0,"v_reset":-70.0,"tau_m":15.0,"r_m":10.0}')
    docs.append(b'{"v":-65.0,"v_rest":-65.0,"v_thresh":-55.0,"v_reset":-70.0,"tau_m":15.0,"r_m":10.0,"refractory_ms":3.5}')
    docs.append(b'{"v":-65.0,"v_rest":-65.0,"v_thresh":-55.0,"v_reset":-70.0,"tau_m":15.0,"r_m":10.0,'
                b'"refractory_remaining_ms":0.25}')
    docs += [b"[-65.0,-65.0,-55.0,-70.0,15.0,10.0]", b"[-65.0,-65.0,-55.0,-70.0,15.0,10.0,3.0]",
             b"[-65.0,-65.0,-55.0,-70.0,15.0]"]
    return docs


def spk_sn_docs():
    iz = iz_json(list(iz_preset("fast_spiking")))
    lf = lif_json(list(lif_default()))
    return [('{"Izhikevich":' + iz + "}").encode(), ('{"Lif":' + lf + "}").encode(),
            b'{"Lif":{"v":-65.0,"v_rest":-65.0,"v_thresh":-55.0,"v_reset":-70.0,"tau_m":15.0,"r_m":10.0}}',
            b'"Izhikevich"', b'{"izhikevich":{}}', ('{"Izhikevich":' + iz + ',"Lif":' + lf + "}").encode(),
            b'{"Lif":null}', b'{"Izhikevich":[-65.0,-14.0,0.1,0.2,-65.0,2.0]}', b'{}', b'[]', b'null',
            ('{ "Lif" : ' + lf + " }").encode()]


def spk_syn_docs():
    return [b'{"from":0,"to":1,"weight":5.0,"delay_ms":1.0}', b"[0,1,5.0,1.0]", b"[0,1,5.0]",
            b'{"from":0,"to":1,"weight":5.0}', b'{"from":-1,"to":1,"weight":5.0,"delay_ms":1.0}',
            b'{"from":0.0,"to":1,"weight":5.0,"delay_ms":1.0}', b'{"to":1,"from":0,"delay_ms":0.5,"weight":-2.0}',
            b"{}"]


def spiking_data():
    """src/spiking_data.cyr: the seven structs' field names, SpikingNeuron's variant names, and the presets and
    Defaults, from the source."""
    spk_check()
    out = ["# mastishk — spiking data: field and variant names, the neuron presets and the rules' Defaults", "#",
           "# GENERATED by scripts/oracle/gen.py from mastishk 1.3.0's source (rust-old/, read as text). Do not edit.",
           f"# Regenerate: {REGENERATE}", "#",
           "# Name lists are NUL-separated in declaration order, as Debug and serde write them, packed as little-endian",
           "# words. The values are the struct literals of IzhikevichNeuron's four presets, LifNeuron::default_params()",
           "# (refractory_ms through its serde default function), and StdpRule's and BcmRule's Defaults. D1: every f32",
           "# literal is the nearest f64 of its decimal text. tests/golden/spiking.tsv pins every name and value.", ""]
    out += cyr_names("_MSK_IZHIKEVICH_NEURON_FIELDS", IZ_FIELDS, "Rust: spiking::IzhikevichNeuron's fields")
    out += cyr_names("_MSK_LIF_NEURON_FIELDS", LIF_FIELDS, "Rust: spiking::LifNeuron's fields")
    out += cyr_names("_MSK_SPIKING_SYNAPSE_FIELDS", SYN_FIELDS, "Rust: spiking::SpikingSynapse's fields")
    out += cyr_names("_MSK_STDP_RULE_FIELDS", STDP_FIELDS, "Rust: spiking::StdpRule's fields")
    out += cyr_names("_MSK_BCM_RULE_FIELDS", BCM_FIELDS, "Rust: spiking::BcmRule's fields")
    out += cyr_names("_MSK_SPIKING_NEURON_NAMES", ["Izhikevich", "Lif"], "Rust: SpikingNeuron's variants")
    net_check()
    out += cyr_names("_MSK_SPIKING_NETWORK_FIELDS", NET_FIELDS,
                     "Rust: spiking::SpikingNetwork's fields (Debug's list; serde skips `spiked`)")
    out += cyr_names("_MSK_SPIKE_EVENT_FIELDS", EVENT_FIELDS, "Rust: spiking::SpikeEvent's fields")
    for p in IZ_PRESETS:
        out.append(f"# Rust: IzhikevichNeuron::{p}()'s literal")
        for k, x in zip(IZ_FIELDS, iz_preset(p)):
            out.append(f"const MSK_IZHIKEVICH_NEURON_{p.upper()}_{k.upper()} = {cyr_value(x)};")
        out.append("")
    out.append("# Rust: LifNeuron::default_params()'s literal (refractory_ms through default_refractory_ms())")
    for k, x in zip(LIF_FIELDS, lif_default()):
        out.append(f"const MSK_LIF_NEURON_DEFAULT_{k.upper()} = {cyr_value(x)};")
    out += ["", "# Rust: StdpRule::default()'s literal"]
    for k, x in zip(STDP_FIELDS, stdp_default()):
        out.append(f"const MSK_STDP_RULE_DEFAULT_{k.upper()} = {cyr_value(x)};")
    out += ["", "# Rust: BcmRule::default()'s literal"]
    for k, x in zip(BCM_FIELDS, bcm_default()):
        out.append(f"const MSK_BCM_RULE_DEFAULT_{k.upper()} = {cyr_value(x)};")
    return "\n".join(out).rstrip("\n") + "\n"


# ── coupling (M6 part 1) ──
#
# coupling.rs read as text: three parameter structs (CircuitGainParams and RegionCouplingParams plain; CouplingParams
# nesting both, its `max_step_seconds` defaulted by a function), the sleep stage's transmitter targets, and the
# coupling functions, each transcribed in the source's operation order (`exp` by MPFR; `powi(2)` as `x * x`, plan
# §2.7). Each function reads only a few fields of the states it takes, so a row carries just those.

CG_FIELDS = ["k_ne", "k_glu", "k_interact", "k_gaba"]
RP_FIELDS = ["ne_amygdala_gain", "serotonin_amygdala_dampen", "pfc_amygdala_inhibit", "amygdala_hpa_gain",
             "ach_hippocampus_encoding", "bdnf_neurogenesis", "dopamine_bg_gain"]
CP_SCALARS = ["sleep_nt_smoothing", "circadian_hpa_smoothing", "dmn_hpa_threshold", "dmn_hpa_gain",
              "dmn_hpa_feedback_reduction", "dmn_hpa_feedback_default", "dmn_hpa_feedback_floor"]
CP_FIELDS = CP_SCALARS + ["circuit_gain", "region", "max_step_seconds"]
CP_TARGETS = ["acetylcholine", "serotonin", "norepinephrine", "histamine", "orexin"]
PLAIN.update({"CircuitGainParams": ("coupling", CG_FIELDS), "RegionCouplingParams": ("coupling", RP_FIELDS)})

# Each function's statements as the model transcribes them, flattened; cp_check finds every one in the source.
CP_TEXTS = [
    "let alpha = 1.0 - (-smoothing_rate * dt).exp();",
    "profile.acetylcholine.baseline += (ach_target - profile.acetylcholine.baseline) * alpha;",
    "profile.orexin.baseline += (ox_target - profile.orexin.baseline) * alpha;",
    "hpa.cortisol_baseline += (circadian.cortisol_circadian - hpa.cortisol_baseline) * alpha;",
    "if dmn.rumination > params.dmn_hpa_threshold {", "hpa.stress(dmn.rumination * params.dmn_hpa_gain * dt);",
    "hpa.feedback_gain = (hpa.feedback_gain - params.dmn_hpa_feedback_reduction * dmn.rumination * dt) "
    ".max(params.dmn_hpa_feedback_floor);",
    "let restore_alpha = 1.0 - (-0.05 * dt).exp();",
    "hpa.feedback_gain += (params.dmn_hpa_feedback_default - hpa.feedback_gain) * restore_alpha;",
    "(1.0 + params.k_ne * ne + params.k_glu * glutamate + params.k_interact * ne * glutamate - params.k_gaba * gaba "
    "* gaba_pam) .clamp(0.2, 3.0)",
    "circuit.tick_with_gain(gain, dt)",
    "if sleep.stage == SleepStage::Rem { 0.15 } else { 0.05 }",
    "(profile.arousal() * 0.4 + circadian.alertness() * 0.4 + (1.0 - sleep.sleep_pressure()) * 0.2) .clamp(0.0, 1.0)",
    "(hpa.cortisol * 0.5 + dmn.rumination * 0.3 + (sleep.sleep_debt / 12.0).min(1.0) * 0.2) .clamp(0.0, 1.0)",
    "apply_nt_pfc_coupling_with_maturation(profile, pfc, hpa, sleep, amygdala, 1.0, dt)",
    "let alpha = 1.0 - (-0.1 * dt).exp();",
    "let da_effect = 1.0 - 4.0 * (profile.dopamine.level - 0.5).powi(2);",
    "let wm_target = 0.7 * da_effect.clamp(0.0, 1.0) * maturation.clamp(0.0, 1.0);",
    "pfc.working_memory_capacity += (wm_target - pfc.working_memory_capacity) * alpha; "
    "pfc.working_memory_capacity = pfc.working_memory_capacity.clamp(0.3, 1.0);",
    "let serotonin_boost = (profile.serotonin.level - 0.5) * 0.2; "
    "pfc.executive_control = (pfc.executive_control + serotonin_boost * alpha).clamp(0.0, 1.0);",
    "let cortisol_impairment = (hpa.cortisol - 0.3).max(0.0) * 0.15; "
    "pfc.fatigue = (pfc.fatigue + cortisol_impairment * alpha).clamp(0.0, 1.0);",
    "let debt_penalty = (sleep.sleep_debt / 24.0).min(1.0) * 0.1; "
    "pfc.fatigue = (pfc.fatigue + debt_penalty * alpha).clamp(0.0, 1.0);",
    "let amygdala_impairment = (amygdala.activation - 0.3).max(0.0) * 0.2; "
    "pfc.executive_control = (pfc.executive_control - amygdala_impairment * alpha).clamp(0.0, 1.0);",
    "let threat_wm_penalty = amygdala.threat_response() * 0.15; pfc.working_memory_capacity = "
    "(pfc.working_memory_capacity - threat_wm_penalty * alpha).clamp(0.3, 1.0);",
    "let alpha = 1.0 - (-0.15 * dt).exp();",
    "let ne_boost = profile.norepinephrine.level * params.ne_amygdala_gain; "
    "amygdala.activation = (amygdala.activation + ne_boost * alpha).min(1.0);",
    "let serotonin_dampen = profile.serotonin.level * params.serotonin_amygdala_dampen; "
    "amygdala.activation = (amygdala.activation - serotonin_dampen * alpha).max(0.0);",
    "let gaba_dampen = profile.gaba.level * 0.15; "
    "amygdala.activation = (amygdala.activation - gaba_dampen * alpha).max(0.0);",
    "let pfc_inhibit = pfc.impulse_control() * params.pfc_amygdala_inhibit; "
    "amygdala.activation = (amygdala.activation - pfc_inhibit * alpha).max(0.0);",
    "let ach_boost = profile.acetylcholine.level * params.ach_hippocampus_encoding; "
    "hippocampus.encoding_strength = (hippocampus.encoding_strength + ach_boost * alpha).min(1.0);",
    "let bdnf_target = profile.bdnf.level; hippocampus.neurogenesis += (bdnf_target - hippocampus.neurogenesis) * "
    "(1.0 - (-params.bdnf_neurogenesis * dt).exp());",
    "let salience_boost = amygdala.emotional_salience() * 0.15; hippocampus.encoding_strength = "
    "(hippocampus.encoding_strength + salience_boost * alpha).min(1.0);",
    "let sleep_boost = sleep.consolidation_rate() * 0.3; hippocampus.consolidation_rate = "
    "(hippocampus.consolidation_rate + sleep_boost * alpha).min(1.0);",
    "let threat = amygdala.threat_response(); if threat > 0.05 { hpa.stress(threat * gain * dt);",
    "let tonic_da = profile.dopamine.level; let go_boost = tonic_da * params.dopamine_bg_gain; "
    "bg.go_signal = (bg.go_signal + go_boost * alpha).min(1.0); "
    "let nogo_boost = (1.0 - tonic_da) * params.dopamine_bg_gain * 0.5; "
    "bg.nogo_signal = (bg.nogo_signal + nogo_boost * alpha).min(1.0);",
    "if profile.dopamine_phasic > 0.0 { bg.habit_strength = "
    "(bg.habit_strength + profile.dopamine_phasic * 0.01 * dt).min(1.0); }",
    "let goal_bias = pfc.goal_maintenance * 0.1; bg.go_signal = (bg.go_signal + goal_bias * alpha).min(1.0);",
    "let context_mod = hippocampus.context_quality() * 0.1; "
    "bg.reward_prediction = (bg.reward_prediction + context_mod * alpha).min(1.0);",
    "let bdnf_target = profile.bdnf.level; "
    "cerebellum.adaptation_rate += (bdnf_target - cerebellum.adaptation_rate) * alpha;",
    "cerebellum.motor_precision = (cerebellum.motor_precision - debt_penalty * alpha).max(0.0);",
    "let ne_mod = profile.norepinephrine.level * 0.1; "
    "cerebellum.adaptation_rate = (cerebellum.adaptation_rate + ne_mod * alpha).min(1.0);",
]


def cp_src():
    return rs.module_src("coupling")


@functools.lru_cache(maxsize=None)
def cp_check():
    """The three structs' fields (all f32, the two nested) and serde attributes (only max_step_seconds's default
    function), and every statement the model transcribes, in the source."""
    src = cp_src()
    want = {"CircuitGainParams": (CG_FIELDS, [""] * 4), "RegionCouplingParams": (RP_FIELDS, [""] * 7),
            "CouplingParams": (CP_FIELDS, [""] * 9 + ['default = "default_max_step_seconds",'])}
    for ty, (names, attrs) in want.items():
        cont, got = struct_serde("coupling", ty)
        body = rs.block(src, rf"pub struct {ty}\b[^{{;]*\{{")
        types = re.findall(r"^\s*pub \w+: (\w+),", body, re.M)
        want_types = ["f32"] * len(names) if ty != "CouplingParams" else \
            ["f32"] * 7 + ["CircuitGainParams", "RegionCouplingParams", "f32"]
        if rs.struct_names(src, ty) != names or cont or [a for _, a in got] != attrs or types != want_types:
            raise SystemExit(f"gen: coupling.rs's {ty} changed: {got} {types}")
    flat = " ".join(src[: src.find("#[cfg(test)]")].split())
    for text in CP_TEXTS:
        if text not in flat:
            raise SystemExit(f"gen: coupling.rs changed: {text}")
    return True


@functools.lru_cache(maxsize=None)
def cp_default():
    """CouplingParams::default(): the seven scalars, the two nested Defaults (CircuitGainParams's, then
    RegionCouplingParams's), max_step_seconds through default_max_step_seconds()'s body: 19 values."""
    cp_check()
    src = cp_src()
    out, nested = [], {}
    for name, text in rs.default_fields(src, "CouplingParams", CP_FIELDS):
        if name == "circuit_gain":
            if text != "CircuitGainParams::default()":
                raise SystemExit(f"gen: CouplingParams::default's circuit_gain is {text}")
            nested[name] = list(plain_default("CircuitGainParams"))
            continue
        if name == "region":
            if text != "RegionCouplingParams::default()":
                raise SystemExit(f"gen: CouplingParams::default's region is {text}")
            nested[name] = list(plain_default("RegionCouplingParams"))
            continue
        m = re.fullmatch(r"(\w+)\(\)", text)
        if m:
            if m.group(1) != "default_max_step_seconds":
                raise SystemExit(f"gen: CouplingParams::default's {name} is {text}")
            text = " ".join(rs.fn_body(src, m.group(1))[1:-1].split())
        out.append(float(rs.eval_const(text, {})))
    return tuple(out[:7] + nested["circuit_gain"] + nested["region"] + out[7:])


@functools.lru_cache(maxsize=None)
def cp_targets():
    """sleep_neurotransmitter_targets's arms: each stage's five targets, in stage order (an `|` arm serves both)."""
    cp_check()
    body = " ".join(rs.fn_body(cp_src(), "sleep_neurotransmitter_targets").split())
    arms = {}
    for pats, tup in re.findall(r"((?:SleepStage::\w+ \| )*SleepStage::\w+) => \(([^)]*)\)", body):
        vals = tuple(float(rs.eval_const(t.strip(), {})) for t in tup.split(","))
        for st in re.findall(r"SleepStage::(\w+)", pats):
            arms[st] = vals
    if sorted(arms) != sorted(sl_stages()) or any(len(v) != 5 for v in arms.values()):
        raise SystemExit(f"gen: sleep_neurotransmitter_targets's arms changed: {arms}")
    return [arms[n] for n in sl_stages()]


def cp_stage_targets(stage):
    """The targets of `stage`, or five 0.0 for an integer that is no SleepStage (the `_` arm, ADR 002 row 9)."""
    return cp_targets()[stage] if 0 <= stage < 5 else (0.0,) * 5


def cp_alpha(x):
    return 1.0 - hpa_exp(x)


def region_reading(ty, name):
    for nm, fn, _ in STATE_OPS[ty][2]:
        if nm == name:
            return fn
    raise SystemExit(f"gen: no reading {ty}::{name}")


def cp_sleep_nt(stage, base, rate, dt):
    """apply_sleep_neurotransmitter_coupling on the five baselines (ACh, 5-HT, NE, HA, OX)."""
    err = validate_dt(dt)
    if err:
        return err
    alpha = cp_alpha(-rate * dt)
    return [b + (t - b) * alpha for b, t in zip(base, cp_stage_targets(stage))]


def cp_circadian_hpa(cort_circ, base, rate, dt):
    err = validate_dt(dt)
    if err:
        return err
    return base + (cort_circ - base) * cp_alpha(-rate * dt)


def cp_dmn_hpa(rum, hpa, prm, dt):
    """apply_dmn_hpa_coupling on HpaState's seven fields; prm the five DMN scalars (threshold, gain, reduction,
    default, floor)."""
    err = validate_dt(dt)
    if err:
        return err
    thr, gain, red, dflt, floor = prm
    hpa = list(hpa)
    if rum > thr:
        hpa, _ = hs_stress(hpa, rum * gain * dt)
        hpa[5] = rmax(hpa[5] - red * rum * dt, floor)
    else:
        ra = cp_alpha(-0.05 * dt)
        hpa[5] = hpa[5] + (dflt - hpa[5]) * ra
    return hpa


def cp_gain(ne, glu, gaba, pam, k):
    return rclamp(1.0 + k[0] * ne + k[1] * glu + k[2] * ne * glu - k[3] * gaba * pam, 0.2, 3.0)


def cp_arousal(ne, glu, gaba, mel, temp, stage, aden, debt):
    if stage != SL_WAKE:
        return 0.15 if stage == SL_REM else 0.05
    return rclamp(nt_arousal(ne, glu, gaba) * 0.4 + cs_alertness(mel, temp) * 0.4
                  + (1.0 - sl_pressure(aden, debt)) * 0.2, 0.0, 1.0)


def cp_stress(cort, rum, debt):
    return rclamp(cort * 0.5 + rum * 0.3 + rmin(debt / 12.0, 1.0) * 0.2, 0.0, 1.0)


def cp_pfc(da, ser, pfc, cort, debt, amy, mat, dt):
    err = validate_dt(dt)
    if err:
        return err
    ec, wl, wc, gm, fa = pfc
    alpha = cp_alpha(-0.1 * dt)
    d = da - 0.5
    da_effect = 1.0 - 4.0 * (d * d)
    wm_target = 0.7 * rclamp(da_effect, 0.0, 1.0) * rclamp(mat, 0.0, 1.0)
    wc = wc + (wm_target - wc) * alpha
    wc = rclamp(wc, 0.3, 1.0)
    ec = rclamp(ec + (ser - 0.5) * 0.2 * alpha, 0.0, 1.0)
    fa = rclamp(fa + rmax(cort - 0.3, 0.0) * 0.15 * alpha, 0.0, 1.0)
    fa = rclamp(fa + rmin(debt / 24.0, 1.0) * 0.1 * alpha, 0.0, 1.0)
    ec = rclamp(ec - rmax(amy[0] - 0.3, 0.0) * 0.2 * alpha, 0.0, 1.0)
    wc = rclamp(wc - region_reading("AmygdalaState", "threat_response")(amy) * 0.15 * alpha, 0.3, 1.0)
    return [ec, wl, wc, gm, fa]


def cp_amygdala(ne, ser, gaba, amy, pfc, rp, dt):
    err = validate_dt(dt)
    if err:
        return err
    amy = list(amy)
    alpha = cp_alpha(-0.15 * dt)
    amy[0] = rmin(amy[0] + ne * rp[0] * alpha, 1.0)
    amy[0] = rmax(amy[0] - ser * rp[1] * alpha, 0.0)
    amy[0] = rmax(amy[0] - gaba * 0.15 * alpha, 0.0)
    amy[0] = rmax(amy[0] - region_reading("PfcState", "impulse_control")(pfc) * rp[2] * alpha, 0.0)
    return amy


def cp_hippocampus(ach, bdnf, hip, amy, stage, rp, dt):
    err = validate_dt(dt)
    if err:
        return err
    hip = list(hip)
    alpha = cp_alpha(-0.1 * dt)
    hip[0] = rmin(hip[0] + ach * rp[4] * alpha, 1.0)
    hip[4] = hip[4] + (bdnf - hip[4]) * cp_alpha(-rp[5] * dt)
    hip[0] = rmin(hip[0] + region_reading("AmygdalaState", "emotional_salience")(amy) * 0.15 * alpha, 1.0)
    rate = sl_rate("consolidation_rate")[stage] if 0 <= stage < 5 else 0.0
    hip[1] = rmin(hip[1] + rate * 0.3 * alpha, 1.0)
    return hip


def cp_amygdala_hpa(amy, hpa, gain, dt):
    err = validate_dt(dt)
    if err:
        return err
    threat = region_reading("AmygdalaState", "threat_response")(amy)
    if threat > 0.05:
        hpa, _ = hs_stress(hpa, threat * gain * dt)
    return list(hpa)


def cp_bg(da, phasic, bg, pfc, hip, rp, dt):
    err = validate_dt(dt)
    if err:
        return err
    bg = list(bg)
    alpha = cp_alpha(-0.1 * dt)
    bg[0] = rmin(bg[0] + da * rp[6] * alpha, 1.0)
    bg[1] = rmin(bg[1] + (1.0 - da) * rp[6] * 0.5 * alpha, 1.0)
    if phasic > 0.0:
        bg[4] = rmin(bg[4] + phasic * 0.01 * dt, 1.0)
    bg[0] = rmin(bg[0] + pfc[3] * 0.1 * alpha, 1.0)
    bg[2] = rmin(bg[2] + region_reading("HippocampusState", "context_quality")(hip) * 0.1 * alpha, 1.0)
    return bg


def cp_cerebellum(bdnf, ne, cb, debt, dt):
    err = validate_dt(dt)
    if err:
        return err
    cb = list(cb)
    alpha = cp_alpha(-0.1 * dt)
    cb[3] = cb[3] + (bdnf - cb[3]) * alpha
    cb[0] = rmax(cb[0] - rmin(debt / 24.0, 1.0) * 0.1 * alpha, 0.0)
    cb[3] = rmin(cb[3] + ne * 0.1 * alpha, 1.0)
    return cb


def cp_json(c):
    """serde_json's text of CouplingParams (19 values: the scalars, the two nested structs, max_step_seconds)."""
    sc = ",".join(f'"{n}":{rs.json_f64(x)}' for n, x in zip(CP_SCALARS, c[:7]))
    return ("{" + sc + ',"circuit_gain":' + plain_json("CircuitGainParams", c[7:11]) + ',"region":'
            + plain_json("RegionCouplingParams", c[11:18]) + f',"max_step_seconds":{rs.json_f64(c[18])}' + "}")


def cp_value(c):
    return ("struct", "CouplingParams", [(n, ("f64", x)) for n, x in zip(CP_SCALARS, c[:7])]
            + [("circuit_gain", plain_value("CircuitGainParams", c[7:11])),
               ("region", plain_value("RegionCouplingParams", c[11:18])), ("max_step_seconds", ("f64", c[18]))])


def serde_cp(v):
    """serde's derive on CouplingParams: the scalars and both nested structs required, max_step_seconds defaulted
    to default_max_step_seconds() (1.0); by name, or a sequence of 9 or 10 entries."""
    nested = lambda ty: (lambda x: serde_plain(ty, _req(x)))  # noqa: E731
    specs = [(n, lambda x: serde_f64(_req(x)), MISSING) for n in CP_SCALARS]
    specs += [("circuit_gain", nested("CircuitGainParams"), MISSING),
              ("region", nested("RegionCouplingParams"), MISSING),
              ("max_step_seconds", lambda x: serde_f64(_req(x)), cp_default()[18])]
    got = serde_defaulted(v, specs, "CouplingParams")
    return got[:7] + list(got[7]) + list(got[8]) + [got[9]]


def cp_docs(params):
    """CouplingParams documents: 2.0's own, a 1.x save without max_step_seconds (from before 1.2), each scalar and
    nested struct missing, sequences of 9 to 11 entries, nested sequence forms, and refusals."""
    docs = [cp_json(c).encode() for c in params]
    obj = json.loads(cp_json(params[0]))
    for k in CP_FIELDS:
        docs.append(json.dumps({a: b for a, b in obj.items() if a != k}, separators=(",", ":")).encode())
    seq = [obj[k] for k in CP_FIELDS]
    for n in (9, 10, 11):
        docs.append(json.dumps((seq + [0.5])[:n], separators=(",", ":")).encode())
    nested_seq = dict(obj, circuit_gain=list(obj["circuit_gain"].values()), region=list(obj["region"].values()))
    docs.append(json.dumps(nested_seq, separators=(",", ":")).encode())
    full = cp_json(params[0])
    first = f'"sleep_nt_smoothing":{rs.json_f64(params[0][0])}'
    for new in ('"sleep_nt_smoothing":null', first + "," + first, first + ',"extra":[{"y":1}]',
                '"sleep_nt_smoothing":0.2,"max_step_seconds":null', '"sleep_nt_smoothing":2'):
        docs.append(full.replace(first, new, 1).encode())
    docs.append(full.replace('"circuit_gain":{', '"circuit_gain":{"k_ne":1.0,', 1).encode())
    docs.append(full.replace('"region":{', '"region":[0.1],"x":{', 1).encode())
    docs += [b"{}", b"[]", b"null"]
    return docs


def cp_grid(rng, lists, cap):
    """The product of `lists` in order, or, past `cap` combinations, its first combination and the ones at `cap` - 1
    distinct indices drawn by `rng`, in product order: every factor's edge values still appear, in fewer pairings."""
    full = list(itertools.product(*lists))
    if len(full) <= cap:
        return full
    picked = {0}
    while len(picked) < cap:
        picked.add(rng.int(0, len(full) - 1))
    return [full[k] for k in sorted(picked)]


def cp_tests_check():
    """coupling.rs's 20 tests' assertions, on the model at f64."""
    eps = 2.0 ** -23
    nd = nt_defaults()
    lv = {k: nd[k][0] for k in ("norepinephrine", "glutamate", "gaba")}
    t = cp_stage_targets(SL_WAKE)
    ok = [abs(t[0] - 0.4) < eps and abs(t[1] - 0.8) < eps and abs(t[2] - 0.8) < eps and t[3] > 0.5 and t[4] > 0.5]
    t = cp_stage_targets(SL_REM)
    ok.append(t[0] > 0.8 and all(x < 0.1 for x in t[1:]))
    t = cp_stage_targets(SL_NREM3)
    ok.append(t[0] < 0.2 and t[1] < 0.3 and t[2] < 0.2 and t[3] < 0.1 and t[4] < 0.1)
    b = [nd[k][0] for k in CP_TARGETS]
    for _ in range(100):
        b = cp_sleep_nt(SL_REM, b, 0.2, 1.0)
    ok.append(abs(b[0] - 0.9) < 0.05 and abs(b[1] - 0.05) < 0.05 and abs(b[2] - 0.05) < 0.05)
    ok.append(isinstance(cp_sleep_nt(SL_WAKE, b, 0.2, -1.0), str))
    hs0 = list(hpa_state_default()[:7])
    for ph, n in [(8.0, 50), (0.0, 100)]:
        cc = cs_tick(cs_with(phase_hours=ph), 0.0)[CS_FIELDS.index("cortisol_circadian")]
        base = hs0[3]
        for _ in range(n):
            base = cp_circadian_hpa(cc, base, 0.1, 1.0)
        ok.append(abs(base - cc) < abs(hs0[3] - cc) if ph == 8.0 else abs(base - cc) < 0.05)
    prm = cp_default()[2:7]
    ok.append(cp_dmn_hpa(0.1, hs0, prm, 1.0)[0] <= hs0[0] + eps)
    ok.append(cp_dmn_hpa(0.7, hs0, prm, 1.0)[0] > hs0[0])
    h = hs0
    for _ in range(10):
        h = cp_dmn_hpa(0.8, h, prm, 1.0)
    ok.append(h[5] < hs0[5] and h[5] >= 0.1)
    h = hs0[:5] + [0.2, hs0[6]]
    for _ in range(100):
        h = cp_dmn_hpa(0.0, h, prm, 1.0)
    ok.append(abs(h[5] - 0.5) < 0.1)
    cg = plain_default("CircuitGainParams")
    ok.append(abs(cp_gain(0.3, 0.5, 0.5, 1.0, cg) - 1.005) < 0.01)
    ok.append(abs(cp_gain(0.0, 0.0, 1.0, 1.0, [0.0, 0.0, 0.0, 10.0]) - 0.2) < eps)
    ok.append(abs(cp_gain(1.0, 1.0, 0.0, 1.0, [10.0, 10.0, 10.0, 0.0]) - 3.0) < eps)
    pops = [pop_new("A", 0.5, 0.1, True), pop_new("B", 0.1, 0.1, True)]
    pops = ci_propagate(pops, [[0, 1, 0.5]], cp_gain(lv["norepinephrine"], lv["glutamate"], lv["gaba"], 1.0, cg), 0.5)
    ok.append(pops[1][1] > 0.1)
    cs = cs_default()
    mel, temp = cs[CS_FIELDS.index("melatonin")], cs[CS_FIELDS.index("temperature_deviation")]
    a = cp_arousal(lv["norepinephrine"], lv["glutamate"], lv["gaba"], mel, temp, SL_WAKE, 0.3, 0.0)
    ok.append(0.0 <= a <= 1.0 and a > 0.2)
    ok.append(abs(cp_arousal(0.3, 0.5, 0.5, mel, temp, SL_NREM3, 0.3, 0.0) - 0.05) < eps)
    ok.append(abs(cp_arousal(0.3, 0.5, 0.5, mel, temp, SL_REM, 0.3, 0.0) - 0.15) < eps)
    st = cp_stress(hs0[2], plain_default("DmnState")[3], 0.0)
    ok.append(0.0 <= st <= 1.0)
    ok.append(cp_stress(0.9, 0.8, 12.0) > 0.7)
    if not all(ok) or len(ok) != 20:
        raise SystemExit(f"gen: the model fails coupling.rs's tests: {ok}")
    return True


def coupling_rows():
    """coupling.rs (M6 part 1): the three Defaults and sleep_neurotransmitter_targets (class A); every coupling
    function over its inputs' edges, one step (class C where an `exp` is taken, else B); repeated steps (class T:
    the Rust tests' loops and longer runs); compute_circuit_gain and the composites (class B); the arousal-circuit
    coupling through circuit op streams; and the three structs' JSON, Debug and documents."""
    cp_check()
    cp_tests_check()
    m = g.Module("coupling")
    rng = Rng(0x63706C31)  # "cpl1"
    CG, RP, CP = list(plain_default("CircuitGainParams")), list(plain_default("RegionCouplingParams")), \
        list(cp_default())
    m.row("coupling::CircuitGainParams::default", "A", [], [f(x) for x in CG])
    m.row("coupling::RegionCouplingParams::default", "A", [], [f(x) for x in RP])
    m.row("coupling::CouplingParams::default", "A", [], [f(x) for x in CP])
    for st in list(range(5)) + [5, -1]:
        m.row("coupling::sleep_neurotransmitter_targets", "A", [i(st)], [f(x) for x in cp_stage_targets(st)])
    dts = [1.0, 0.016, 0.5, 60.0, 600.0, 0.0, -0.0, -1.0, SUB, 1e30, NAN, INF, -INF]
    xs = [0.0, -0.0, 0.3, 0.5, 0.9, 1.0, 1.5, -0.4, NAN, INF, 1e300]

    def u():
        return rng.uniform(0.0, 1.0)

    def emit(name, ins, out, cls):
        m.row(f"coupling::{name}", cls, ins, [g.err(out)] if isinstance(out, str) else
              ([f(x) for x in out] if isinstance(out, list) else [f(out)]))

    # Sleep → neurotransmitter.
    nd = nt_defaults()
    base0 = [nd[k][0] for k in CP_TARGETS]
    bases = [base0, [0.0] * 5, [1.0] * 5, [NAN, 0.5, INF, -0.0, 0.2]] + [[u() for _ in range(5)] for _ in range(4)]
    for st, b, rate, dt in cp_grid(rng, [list(range(5)) + [7], bases, [0.2, 0.0, 1.0, -0.5, NAN], dts], 1200):
        emit("apply_sleep_neurotransmitter_coupling", [i(st)] + [f(x) for x in b] + [f(rate), f(dt)],
             cp_sleep_nt(st, b, rate, dt), "C")
    # Circadian → HPA.
    for cc, base, rate, dt in cp_grid(rng, [xs[:8] + [NAN], [0.25, 0.0, 1.0, NAN], [0.1, 0.0, 2.0, -1.0], dts], 800):
        emit("apply_circadian_hpa_coupling", [f(cc), f(base), f(rate), f(dt)], cp_circadian_hpa(cc, base, rate, dt),
             "C")
    # DMN → HPA: rumination either side of the threshold, the floor, the restore.
    hs0 = list(hpa_state_default()[:7])
    hpas = [hs0, hs0[:5] + [0.2, 0.0], hs0[:5] + [0.1, 0.5], [0.99, 0.3, 0.8, 0.4, 0.2, 0.12, 1.0],
            hs0[:5] + [NAN, 0.0], [u() for _ in range(7)]]
    dprm = [CP[2:7], [0.3, 0.4, 0.15, 0.5, 0.1], [0.0, 1.0, 1.0, 0.5, 0.3], [NAN, 0.4, 0.15, 0.5, 0.1],
            [0.3, 0.4, 0.15, 0.5, NAN]]
    rums = [0.1, 0.3, next_up(0.3), 0.7, 0.8, 1.0, 0.0, NAN, -0.5, INF]
    for rum, h, pr, dt in cp_grid(rng, [rums, hpas, dprm, [1.0, 0.016, 60.0, 0.0, -1.0, NAN, INF]], 1400):
        emit("apply_dmn_hpa_coupling", [f(rum)] + [f(x) for x in h] + [f(x) for x in pr] + [f(dt)],
             cp_dmn_hpa(rum, h, pr, dt), "C")
    # The circuit gain.
    gks = [CG, [0.0, 0.0, 0.0, 10.0], [10.0, 10.0, 10.0, 0.0], [NAN, 0.2, 0.1, 0.4], [0.3, 0.2, 0.1, -1.0]]
    for k, ne, glu, gaba, pam in cp_grid(rng, [gks, [0.3, 0.0, 1.0, NAN], [0.5, 0.0, 1.0, -1.0], [0.5, 1.0, 0.0, INF],
                                               [1.0, 2.5, 0.0, NAN]], 1280):
        m.row("coupling::compute_circuit_gain", "B", [f(ne), f(glu), f(gaba), f(pam)] + [f(x) for x in k],
              [f(cp_gain(ne, glu, gaba, pam, k))])
    # The composites.
    for st in list(range(5)) + [9]:
        for ne, glu, gaba in [(0.3, 0.5, 0.5), (1.0, 1.0, 0.0), (0.0, 0.0, 1.0), (NAN, 0.5, 0.5)]:
            for mel, temp in [(0.1, 0.3), (0.9, -0.5), (NAN, 0.0)]:
                for aden, debt in [(0.3, 0.0), (0.9, 30.0), (0.0, NAN)]:
                    m.row("coupling::composite_arousal", "B",
                          [f(ne), f(glu), f(gaba), f(mel), f(temp), i(st), f(aden), f(debt)],
                          [f(cp_arousal(ne, glu, gaba, mel, temp, st, aden, debt))])
    for cort in [0.25, 0.9, 0.0, 2.0, NAN]:
        for rum in [0.0, 0.8, -1.0, NAN]:
            for debt in [0.0, 12.0, 6.0, 100.0, -5.0, NAN, INF]:
                m.row("coupling::composite_stress", "B", [f(cort), f(rum), f(debt)], [f(cp_stress(cort, rum, debt))])
    # The region couplings.
    pfc0, amy0, hip0, bg0, cb0 = (list(plain_default(t)) for t in
                                   ("PfcState", "AmygdalaState", "HippocampusState", "BasalGangliaState",
                                    "CerebellumState"))

    def states(d, extra):
        return [d] + extra + [[u() for _ in range(5)] for _ in range(3)]
    pfcs = states(pfc0, [[1.0, 0.0, 1.0, 1.0, 0.0], [0.0, 0.5, 0.3, 0.0, 1.0], [NAN, 0.0, 0.5, 0.3, NAN]])
    amys = states(amy0, [[0.9, 0.9, 0.5, 0.8, 0.0], [0.3, 0.0, 0.0, 0.0, 1.0], [NAN, 0.5, 0.0, 0.5, 0.0]])
    hips = states(hip0, [[1.0, 1.0, 1.0, 1.0, 1.0], [0.0, 0.0, 0.0, 0.0, 0.0], [NAN, 0.5, NAN, 0.5, 0.2]])
    bgs = states(bg0, [[1.0, 1.0, 1.0, 0.0, 1.0], [0.0, 0.0, 0.0, 0.0, 0.0], [NAN, 0.5, 0.5, 0.0, NAN]])
    cbs = states(cb0, [[1.0, 1.0, 0.0, 1.0, 1.0], [0.0, 0.0, 0.0, 0.0, 0.0], [NAN, 0.5, 0.5, NAN, 0.5]])
    rps = [RP, [1.0] * 7, [0.0] * 7, [NAN, 0.2, 0.25, 0.3, NAN, 0.1, NAN]]
    rdts = [1.0, 0.016, 60.0, 0.0, -1.0, NAN, INF, SUB]
    das = [(0.5, 0.5), (0.0, 1.0), (1.0, 0.0), (0.25, 0.8), (NAN, 0.5), (0.5, NAN)]
    for (da, ser), p, (cort, debt), a, mat, dt in cp_grid(
            rng, [das, pfcs, [(0.25, 0.0), (0.9, 30.0), (NAN, 12.0)], amys[:4], [1.0, 0.4, 0.0, 1.5, NAN], rdts],
            2000):
        ins = [f(da), f(ser)] + [f(x) for x in p] + [f(cort), f(debt)] + [f(x) for x in a] + [f(mat), f(dt)]
        emit("apply_nt_pfc_coupling_with_maturation", ins, cp_pfc(da, ser, p, cort, debt, a, mat, dt), "C")
    for p, a, dt in cp_grid(rng, [pfcs[:4], amys[:3], rdts], 200):
        ins = [f(0.5), f(0.5)] + [f(x) for x in p] + [f(0.25), f(0.0)] + [f(x) for x in a] + [f(dt)]
        emit("apply_nt_pfc_coupling", ins, cp_pfc(0.5, 0.5, p, 0.25, 0.0, a, 1.0, dt), "C")
    nsg = [(0.3, 0.5, 0.5), (1.0, 0.0, 0.0), (0.0, 1.0, 1.0), (NAN, 0.5, 0.5), (0.5, 0.5, INF)]
    for (ne, ser, gaba), a, p, rp, dt in cp_grid(rng, [nsg, amys, pfcs[:4], rps, rdts], 2000):
        emit("apply_nt_amygdala_coupling", [f(ne), f(ser), f(gaba)] + [f(x) for x in a] + [f(x) for x in p]
             + [f(x) for x in rp] + [f(dt)], cp_amygdala(ne, ser, gaba, a, p, rp, dt), "C")
    abd = [(0.5, 0.5), (1.0, 0.0), (0.0, 1.0), (NAN, 0.5), (0.5, NAN)]
    for (ach, bdnf), h, a, st, rp, dt in cp_grid(rng, [abd, hips, amys[:4], [0, 3, 4, 2, 6], rps, rdts], 2000):
        emit("apply_nt_hippocampus_coupling", [f(ach), f(bdnf)] + [f(x) for x in h] + [f(x) for x in a] + [i(st)]
             + [f(x) for x in rp] + [f(dt)], cp_hippocampus(ach, bdnf, h, a, st, rp, dt), "C")
    for a, h, gain, dt in cp_grid(rng, [amys, hpas[:4], [0.3, 0.0, 2.0, NAN], rdts], 900):
        emit("apply_amygdala_hpa_coupling", [f(x) for x in a] + [f(x) for x in h] + [f(gain), f(dt)],
             cp_amygdala_hpa(a, h, gain, dt), "B")
    dph = [(0.5, 0.0), (0.9, 0.5), (0.0, -0.3), (1.0, 2.0), (NAN, NAN), (0.5, INF)]
    for (da, phasic), b, p, h, rp, dt in cp_grid(rng, [dph, bgs, pfcs[:3], hips[:3], rps[:3], rdts], 2000):
        emit("apply_nt_basal_ganglia_coupling", [f(da), f(phasic)] + [f(x) for x in b] + [f(x) for x in p]
             + [f(x) for x in h] + [f(x) for x in rp] + [f(dt)], cp_bg(da, phasic, b, p, h, rp, dt), "C")
    for (bdnf, ne), c, debt, dt in cp_grid(rng, [[(0.5, 0.3), (1.0, 1.0), (0.0, 0.0), (NAN, 0.3), (0.5, INF)], cbs,
                                                 [0.0, 12.0, 48.0, NAN, -1.0], rdts], 1400):
        emit("apply_nt_cerebellum_coupling", [f(bdnf), f(ne)] + [f(x) for x in c] + [f(debt), f(dt)],
             cp_cerebellum(bdnf, ne, c, debt, dt), "C")
    # Repeated steps (class T): the Rust tests' loops, and longer runs at the brain's 1 s and 16 ms steps.
    runs = [("sleep", (4, base0, 0.2, 1.0), 100), ("sleep", (0, base0, 0.2, 0.016), 3750),
            ("sleep", (3, [0.9, 0.05, 0.05, 0.02, 0.02], 0.2, 60.0), 50)]
    for kind, args, n in runs:
        st, b, rate, dt = args
        for _ in range(n):
            b = cp_sleep_nt(st, b, rate, dt)
        emit("apply_sleep_neurotransmitter_coupling::run", [i(st)] + [f(x) for x in args[1]] + [f(rate), f(dt), i(n)],
             b, "T")
    for ph, n in [(8.0, 50), (0.0, 100), (14.5, 600)]:
        cs = cs_tick(cs_with(phase_hours=ph), 0.0)
        cc, base = cs[CS_FIELDS.index("cortisol_circadian")], hs0[3]
        for _ in range(n):
            base = cp_circadian_hpa(cc, base, 0.1, 1.0)
        emit("apply_circadian_hpa_coupling::run", [f(cc), f(hs0[3]), f(0.1), f(1.0), i(n)], [base], "T")
    for rum, h, n in [(0.8, hs0, 10), (0.0, hs0[:5] + [0.2, 0.0], 100), (0.7, hs0, 1), (0.1, hs0, 1),
                      (0.9, hs0, 600)]:
        out = h
        for _ in range(n):
            out = cp_dmn_hpa(rum, out, CP[2:7], 1.0)
        emit("apply_dmn_hpa_coupling::run", [f(rum)] + [f(x) for x in h] + [f(x) for x in CP[2:7]] + [f(1.0), i(n)],
             out, "T")
    for x0, dt, n in [(pfc0, 1.0, 600), (pfc0, 0.016, 2000)]:
        out = x0
        for _ in range(n):
            out = cp_pfc(0.8, 0.3, out, 0.6, 10.0, amys[1], 0.7, dt)
        emit("apply_nt_pfc_coupling_with_maturation::run", [f(0.8), f(0.3)] + [f(x) for x in x0] + [f(0.6), f(10.0)]
             + [f(x) for x in amys[1]] + [f(0.7), f(dt), i(n)], out, "T")
    # The arousal-circuit coupling, through circuit op streams (the Rust test's circuit, and a recurrent one).
    ab = [("pop", "A", 0.5, 0.1, True), ("pop", "B", 0.1, 0.1, True), ("syn", 0, 1, 0.5)]
    for prof, k, pam, dt, n in [((0.3, 0.5, 0.5), CG, 1.0, 0.5, 1), ((0.9, 0.9, 0.1), CG, 1.0, 0.1, 50),
                                ((0.3, 0.5, 0.5), CG, 3.0, 1.0, 20), ((0.3, 0.5, 0.5), gks[1], 1.0, 0.5, 5),
                                ((NAN, 0.5, 0.5), CG, 1.0, 0.5, 3), ((0.3, 0.5, 0.5), CG, 1.0, -1.0, 1),
                                ((0.3, 0.5, 0.5), CG, 1.0, NAN, 1)]:
        ins, outs = ci_run(ab + [("arousal",) + tuple(prof) + (pam,) + tuple(k) + (dt, n)])
        m.row("coupling::apply_arousal_circuit_coupling", "C" if n == 1 else "T", ins, outs)
    ins, outs = ci_run(ci_bench_4() + [("arousal", 0.6, 0.7, 0.2, 1.5) + tuple(CG) + (0.016, 300)])
    m.row("coupling::apply_arousal_circuit_coupling", "T", ins, outs)
    # serde and Debug.
    cgs = [CG, gks[1], [0.5, -0.0, 1e-7, 1e30]]
    rpsx = [RP, [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7], [-0.0, 1e-300, 2.5, 0.0, 1e15, 3.0, 7.0]]
    for ty, vals in [("CircuitGainParams", cgs), ("RegionCouplingParams", rpsx)]:
        for v in vals:
            m.row(f"coupling::{ty}::to_json", "A", [f(x) for x in v], [g.s(plain_json(ty, v))])
            dv = plain_value(ty, v)
            m.row(f"coupling::{ty}::debug", "A", [f(x) for x in v],
                  [g.s(rs.debug_render(dv, False)), g.s(rs.debug_render(dv, True))])
        for doc in plain_docs(ty, vals):
            try:
                outs = [f(x) for x in serde_plain(ty, py_json(doc))]
            except (ValueError, RecursionError):
                outs = [g.err("Deserialize")]
            m.row(f"coupling::{ty}::from_json", "A", [g.sb(doc)], outs)
    cps = [CP, CP[:7] + cgs[2] + rpsx[1] + [0.0], [0.5] * 18 + [NAN]]
    for c in cps[:2] + [CP[:18] + [-0.25]]:
        m.row("coupling::CouplingParams::to_json", "A", [f(x) for x in c], [g.s(cp_json(c))])
        dv = cp_value(c)
        m.row("coupling::CouplingParams::debug", "A", [f(x) for x in c],
              [g.s(rs.debug_render(dv, False)), g.s(rs.debug_render(dv, True))])
    m.row("coupling::CouplingParams::to_json", "A", [f(x) for x in cps[2]], [g.s(cp_json(cps[2]))])
    for doc in cp_docs(cps[:2]):
        try:
            outs = [f(x) for x in serde_cp(py_json(doc))]
        except (ValueError, RecursionError):
            outs = [g.err("Deserialize")]
        m.row("coupling::CouplingParams::from_json", "A", [g.sb(doc)], outs)
    return m


def coupling_data():
    """src/coupling_data.cyr: the three structs' field names, their Defaults' literals and
    sleep_neurotransmitter_targets's arms."""
    cp_check()
    out = ["# mastishk — coupling data: the parameter structs' field names and Defaults, the sleep stage's targets", "#",
           "# GENERATED by scripts/oracle/gen.py from mastishk 1.3.0's source (rust-old/, read as text). Do not edit.",
           f"# Regenerate: {REGENERATE}", "#",
           "# Name lists are NUL-separated in declaration order, as Debug and serde write them, packed as little-endian",
           "# words. The values are CircuitGainParams's, RegionCouplingParams's and CouplingParams's Default literals",
           "# (max_step_seconds through default_max_step_seconds()) and sleep_neurotransmitter_targets's arms, one",
           "# const per stage and transmitter. D1: every f32 literal is the nearest f64 of its decimal text.",
           "# tests/golden/coupling.tsv pins every name and value.", ""]
    out += cyr_names("_MSK_CIRCUIT_GAIN_PARAMS_FIELDS", CG_FIELDS, "Rust: coupling::CircuitGainParams's fields")
    out += cyr_names("_MSK_REGION_COUPLING_PARAMS_FIELDS", RP_FIELDS,
                     "Rust: coupling::RegionCouplingParams's fields")
    out += cyr_names("_MSK_COUPLING_PARAMS_FIELDS", CP_FIELDS, "Rust: coupling::CouplingParams's fields")
    for ty, prefix in [("CircuitGainParams", "CIRCUIT_GAIN_PARAMS"), ("RegionCouplingParams", "REGION_COUPLING_PARAMS")]:
        out.append(f"# Rust: {ty}::default()'s literal")
        for n, x in zip(PLAIN[ty][1], plain_default(ty)):
            out.append(f"const MSK_{prefix}_DEFAULT_{n.upper()} = {cyr_value(x)};")
        out.append("")
    cp = cp_default()
    out.append("# Rust: CouplingParams::default()'s literal (its scalars; the nested structs are their own Defaults)")
    for n, x in zip(CP_SCALARS + ["max_step_seconds"], list(cp[:7]) + [cp[18]]):
        out.append(f"const MSK_COUPLING_PARAMS_DEFAULT_{n.upper()} = {cyr_value(x)};")
    out += ["", "# Rust: sleep_neurotransmitter_targets's arms, (ACh, 5-HT, NE, histamine, orexin) per stage"]
    for st, vals in zip(sl_stages(), cp_targets()):
        for n, x in zip(["ACH", "SEROTONIN", "NE", "HISTAMINE", "OREXIN"], vals):
            out.append(f"const _MSK_COUPLING_TARGET_{st.upper()}_{n} = {cyr_value(x)};")
    return "\n".join(out).rstrip("\n") + "\n"


# ── brain (M6 part 2: the leaf types) ──
#
# brain.rs's six leaf types are plain states of f32 fields (f64 here, D1): SexHormoneState, InteroceptiveState,
# AgeProfile, TdLearner and OpponentProcess, every field public and required by serde; and AppliedModulation, the
# tick's record of the modulation it layered on the profile, whose fields are private and whose last carries
# `#[serde(default)]`. With them come the file's two private helpers, scale_odds and lc_resting_tonic, which
# BrainState's tick (M6 part 3) calls.

SH_FIELDS = ["estradiol", "testosterone"]
IS_FIELDS = ["body_prediction", "prediction_error", "interoceptive_accuracy"]
AG_FIELDS = ["age_years"]
TD_FIELDS = ["value_estimate", "learning_rate", "discount"]
OP_FIELDS = ["a_process", "b_process", "b_strength"]
AM_FIELDS = ["serotonin_synthesis_multiplier", "serotonin_synthesis_applied", "dopamine_baseline_offset",
             "serotonin_baseline_offset"]
# (type, fields, the Cyrius constants' prefix), in the source's declaration order.
BR_LEAVES = [("AppliedModulation", AM_FIELDS, "APPLIED_MODULATION"),
             ("SexHormoneState", SH_FIELDS, "SEX_HORMONE_STATE"),
             ("InteroceptiveState", IS_FIELDS, "INTEROCEPTIVE_STATE"), ("AgeProfile", AG_FIELDS, "AGE_PROFILE"),
             ("TdLearner", TD_FIELDS, "TD_LEARNER"), ("OpponentProcess", OP_FIELDS, "OPPONENT_PROCESS")]
PLAIN.update({ty: ("brain", fields) for ty, fields, _ in BR_LEAVES})
PLAIN_SERDE["AppliedModulation"] = {"serotonin_baseline_offset": ("default,", 0.0)}

# Every statement the model transcribes, as brain.rs writes it (whitespace folded), the operators in its order.
BR_TEXTS = [
    "let l = level.clamp(0.0, 1.0); let f = factor.max(0.0); if f == 0.0 {", "return 0.0; }",
    "(f * l / (f * l + (1.0 - l))).clamp(0.0, 1.0)",
    "let actual = autonomic_balance; "
    "let raw_error = (self.body_prediction - actual).abs() * self.interoceptive_accuracy; "
    "let alpha = 1.0 - (-0.2 * dt).exp(); self.prediction_error += (raw_error - self.prediction_error) * alpha; "
    "self.prediction_error = self.prediction_error.clamp(0.0, 1.0);",
    "let learn_alpha = 1.0 - (-0.05 * dt).exp(); self.body_prediction += (actual - self.body_prediction) * learn_alpha;",
    "(self.prediction_error * 1.5).clamp(0.0, 1.0)",
    "let rising = 1.0 / (1.0 + (-0.3 * (self.age_years - 18.0)).exp()); let decline = if self.age_years > 60.0 { "
    "1.0 - (self.age_years - 60.0) * 0.005 } else { 1.0 }; (rising * decline).clamp(0.0, 1.0)",
    "if self.age_years <= 40.0 { 1.0 } else { (1.0 - 0.01 * (self.age_years - 40.0)).clamp(0.5, 1.0) }",
    "(1.0 - 0.008 * (self.age_years - 20.0).max(0.0)).clamp(0.3, 1.0)",
    "self.value_estimate += self.learning_rate * dopamine_phasic; "
    "self.value_estimate = self.value_estimate.clamp(0.0, 1.0);",
    "(reward + self.discount * next_value - self.value_estimate).clamp(-1.0, 1.0)",
    "self.a_process *= (-dt / 0.5).exp();", "self.b_process *= (-dt / 5.0).exp();",
    "self.a_process = (self.a_process + magnitude).min(1.0);",
    "self.b_process = (self.b_process + magnitude * self.b_strength).min(1.0);",
    "self.b_strength = (self.b_strength + magnitude * 0.01).min(1.0);",
    "(self.a_process - self.b_process).clamp(-1.0, 1.0)",
]


def br_src():
    return rs.module_src("brain")


@functools.lru_cache(maxsize=None)
def br_check():
    """The six leaf types' fields and serde attributes (plain_default checks them), and every statement the model
    transcribes, in brain.rs's text."""
    for ty, _, _ in BR_LEAVES:
        plain_default(ty)
    src = br_src()
    flat = " ".join(src[: src.find("#[cfg(test)]")].split())
    for text in BR_TEXTS:
        if text not in flat:
            raise SystemExit(f"gen: brain.rs changed: {text}")
    return True


@functools.lru_cache(maxsize=None)
def br_lc_arms():
    """lc_resting_tonic's arms in stage order, as (text, value): Wake's LocusCoeruleusState::WAKE_RESTING_TONIC, the
    sleep stages' literals (an `|` arm serves both)."""
    body = " ".join(rs.fn_body(br_src(), "lc_resting_tonic").split())
    wake = "LocusCoeruleusState::WAKE_RESTING_TONIC"
    arms = {}
    for pats, text in re.findall(r"((?:SleepStage::\w+ \| )*SleepStage::\w+) => ([^,]+),", body):
        v = module_consts("regions")["LOCUS_COERULEUS_STATE_WAKE_RESTING_TONIC"] if text == wake else \
            float(rs.eval_const(text, {}))
        for st in re.findall(r"SleepStage::(\w+)", pats):
            arms[st] = (text, v)
    if sorted(arms) != sorted(sl_stages()) or arms["Wake"][0] != wake or "_ =>" in body:
        raise SystemExit(f"gen: lc_resting_tonic's arms changed: {arms}")
    return [arms[n] for n in sl_stages()]


def br_lc(stage):
    """lc_resting_tonic(stage); 0.0 for an integer that is no SleepStage (the `_` arm, ADR 002 row 9)."""
    return br_lc_arms()[stage][1] if 0 <= stage < 5 else 0.0


def br_scale_odds(level, factor):
    lv = rclamp(level, 0.0, 1.0)
    fa = rmax(factor, 0.0)
    if fa == 0.0:
        return 0.0
    fl = fa * lv
    return rclamp(fdiv(fl, fl + (1.0 - lv)), 0.0, 1.0)


def is_update(s, balance, dt):
    """InteroceptiveState::update_from_autonomic (no dt check: it returns nothing)."""
    bp, pe, acc = s
    actual = balance
    raw = abs(bp - actual) * acc
    alpha = 1.0 - hpa_exp(-0.2 * dt)
    pe = pe + (raw - pe) * alpha
    pe = rclamp(pe, 0.0, 1.0)
    la = 1.0 - hpa_exp(-0.05 * dt)
    bp = bp + (actual - bp) * la
    return [bp, pe, acc]


def ag_pfc(s):
    a = s[0]
    rising = 1.0 / (1.0 + hpa_exp(-0.3 * (a - 18.0)))
    decline = 1.0 - (a - 60.0) * 0.005 if a > 60.0 else 1.0
    return rclamp(rising * decline, 0.0, 1.0)


def ag_dopamine(s):
    a = s[0]
    return 1.0 if a <= 40.0 else rclamp(1.0 - 0.01 * (a - 40.0), 0.5, 1.0)


def ag_deep(s):
    return rclamp(1.0 - 0.008 * rmax(s[0] - 20.0, 0.0), 0.3, 1.0)


def td_update(s, rpe):
    v, lr, d = s
    v = v + lr * rpe
    return [rclamp(v, 0.0, 1.0), lr, d]


def td_error(s, reward, next_value):
    v, _, d = s
    return rclamp(reward + d * next_value - v, -1.0, 1.0)


def op_tick(s, dt):
    """OpponentProcess::tick (no dt check: it returns nothing)."""
    a, b, k = s
    return [a * hpa_exp(-dt / 0.5), b * hpa_exp(-dt / 5.0), k]


def op_trigger(s, m):
    a, b, k = s
    a = rmin(a + m, 1.0)
    b = rmin(b + m * k, 1.0)
    k = rmin(k + m * 0.01, 1.0)
    return [a, b, k]


IS_ARGS = [(bal, dt) for bal in (0.5, 0.0, -0.0, 1.0, 0.7, 0.2, 2.0, -1.0, NAN, INF)
           for dt in (0.0, -0.0, 0.016, 1.0, 60.0, 3600.0, 1e30, SUB, -1.0, NAN, INF, -INF)]

STATE_OPS.update({
    "AppliedModulation": (None, [], [], (), []),
    "SexHormoneState": (None, [], [], (), []),
    "InteroceptiveState": (None, [], [("anxiety_contribution", lambda s: rclamp(s[1] * 1.5, 0.0, 1.0), "f")], (1,),
                           [("update_from_autonomic", is_update, IS_ARGS)]),
    "AgeProfile": (None, [], [("pfc_maturation", ag_pfc, "c"), ("dopamine_capacity", ag_dopamine, "f"),
                              ("deep_sleep_capacity", ag_deep, "f")], (), []),
    "TdLearner": (None, [("update", td_update)], [], (0,), []),
    "OpponentProcess": (op_tick, [("trigger", op_trigger)],
                        [("net_hedonic", lambda s: rclamp(s[0] - s[1], -1.0, 1.0), "f")], (0, 1, 2), []),
})


def brain_rows():
    """brain.rs (M6 part 2): the six leaf types — each Default, serde documents and Debug text; InteroceptiveState's
    update_from_autonomic (class C) and anxiety_contribution; AgeProfile's three readings (pfc_maturation class C);
    TdLearner's update and td_error; OpponentProcess's tick (class C), trigger and net_hedonic; scenarios (class T);
    the private scale_odds (class B) and lc_resting_tonic (class A); and BrainState's rows (M6 part 3a, bs_rows)."""
    br_check()
    m = g.Module("brain")
    rng = Rng(0x62726E31)  # "brn1"
    am = lambda *v: list(v)  # noqa: E731
    region_rows(m, "AppliedModulation", rng, [
        am(1.2, 1.1, -0.05, 0.03), am(0.0, 0.0, 0.0, 0.0), am(-0.0, -0.0, -0.0, -0.0), am(0.5, 2.0, -0.3, -0.2),
        am(NAN, 1.0, 0.0, 0.0), am(1.0, INF, 0.0, 0.0), am(MAX, SUB, -MAX, -SUB)], [])
    region_rows(m, "SexHormoneState", rng, [[0.9, 0.1], [0.0, 1.0], [-0.0, -0.0], [1.5, -0.5], [NAN, INF]], [])
    D = list(plain_default("InteroceptiveState"))
    region_rows(m, "InteroceptiveState", rng, [
        [0.9, 0.5, 1.0], [0.1, 1.0, 0.0], [0.5, 2.0 / 3.0, 0.5], [0.5, next_up(2.0 / 3.0), 0.5],
        [0.5, next_down(2.0 / 3.0), 0.5], [NAN, 0.0, 0.5], [0.5, NAN, 0.5], [0.5, 0.0, NAN], [INF, 0.0, 0.5],
        [-0.0, -0.0, -0.0], [0.5, 2.0, 0.5], [0.5, -1.0, 0.5]], [
        (D, [("call", 0, (0.7, 1.0), 120)]),
        (D, [("call", 0, (0.2, 0.016), 3750)]),
        (D, [("call", 0, (0.9, 60.0), 60)]),
        ([0.5, 0.0, 1.0], [("call", 0, (1.0, 1.0), 10), ("call", 0, (0.0, 1.0), 10), ("call", 0, (0.5, 1.0), 600)]),
        (D, [("call", 0, (0.7, 1.0), 5), ("call", 0, (0.7, NAN), 1), ("call", 0, (0.7, 1.0), 5)]),
        (D, [("call", 0, (0.7, -1.0), 3)]),
    ])
    ages = [0.0, -0.0, 1.0, 10.0, 15.0, 17.5, 18.0, 18.5, 20.0, next_up(20.0), next_down(20.0), 25.0, 30.0, 39.0,
            40.0, next_down(40.0), next_up(40.0), 45.0, 60.0, next_up(60.0), next_down(60.0), 70.0, 80.0, 90.0, 100.0,
            107.5, 120.0, 150.0, 260.0, 1000.0, -5.0, -100.0, -1e300, 1e300, MAX, -MAX, SUB, NAN, INF, -INF]
    region_rows(m, "AgeProfile", rng, [[a] for a in ages] + [[rng.uniform(0.0, 120.0)] for _ in range(40)], [])
    T = list(plain_default("TdLearner"))
    tds = [[0.0, 0.1, 0.95], [1.0, 0.1, 0.95], [0.3, 1.0, 0.0], [0.3, 0.0, 1.0], [0.5, 2.0, 0.95], [NAN, 0.1, 0.95],
           [0.3, NAN, 0.95], [0.3, 0.1, NAN], [0.3, INF, 0.95], [-0.0, 0.1, 0.95], [0.3, -0.1, 0.95]]
    region_rows(m, "TdLearner", rng, tds, [
        (T, [("act", 0.5)] * 3 + [("act", -0.5)] * 10 + [("act", 0.0)]),
        (T, [("act", 0.05)] * 20),
        (T, [("act", 1e-4)] * 30 + [("act", -2.0), ("act", 3.0), ("act", NAN), ("act", 0.5)]),
    ])
    states = [T] + tds + [[rng.unit(), rng.unit(), rng.unit()] for _ in range(8)]
    pairs = [(0.0, 0.0), (1.0, 1.0), (1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.5, 0.3), (0.3, 0.0), (2.0, 2.0),
             (-2.0, -2.0), (-0.0, -0.0), (NAN, 0.0), (0.0, NAN), (INF, 0.0), (0.0, INF), (INF, -INF), (MAX, MAX)]
    pairs += [(rng.unit(), rng.unit()) for _ in range(8)]
    for s in states:
        for r, nv in pairs:
            m.row("brain::TdLearner::td_error", "B", [f(x) for x in s] + [f(r), f(nv)], [f(td_error(s, r, nv))])
    O = list(plain_default("OpponentProcess"))
    region_rows(m, "OpponentProcess", rng, [
        [0.5, 0.05, 0.1], [1.0, 1.0, 1.0], [0.0, 0.0, 0.0], [0.8, 0.2, 0.5], [NAN, 0.1, 0.1], [0.1, INF, 0.1],
        [-0.0, -0.0, 0.1], [2.0, -1.0, 0.1], [0.3, 0.3, NAN], [SUB, SUB, SUB]], [
        (O, [("act", 0.5), ("scan", 0.016, 625)]),
        (O, [("act", 0.8), ("tick", 1.0, 10)] * 20 + [("scan", 1.0, 60)]),
        (O, [("act", 1.0), ("scan", 0.5, 40)]),
        (O, [("act", 0.3), ("tick", 0.016, 3), ("act", 0.3), ("tick", 0.016, 3), ("scan", 60.0, 5)]),
        (O, [("act", 0.5), ("tick", NAN, 1), ("tick", 1.0, 2)]),
        (O, [("act", 0.5), ("tick", -1.0, 2)]),
    ])
    levels = [0.0, -0.0, 0.5, 0.8, 1.0, 0.25, 0.75, SUB, next_down(1.0), 1e-300, -0.5, 1.5, NAN, INF, -INF]
    factors = [1.0, 3.0, 0.5, 0.0, -0.0, -1.0, 10.0, SUB, 1e300, MAX, INF, NAN, -INF, 0.02, 1.4, 0.8]
    grid = [(lv, fa) for lv in levels for fa in factors] + [(rng.unit(), rng.uniform(0.0, 3.0)) for _ in range(60)]
    for lv, fa in grid:
        m.row("brain::scale_odds", "B", [f(lv), f(fa)], [f(br_scale_odds(lv, fa))])
    for st in list(range(5)) + [5, 6, -1, 99, 1 << 62]:
        m.row("brain::lc_resting_tonic", "A", [i(st)], [f(br_lc(st))])
    bs_rows(m)
    return m


def brain_data():
    """src/brain_data.cyr: the six leaf types' field names and Defaults' literals, and lc_resting_tonic's sleep-stage
    arms."""
    br_check()
    extra = ["# Rust: lc_resting_tonic's sleep-stage arms (Wake's is LocusCoeruleusState::WAKE_RESTING_TONIC,",
             "# MSK_REGIONS_LOCUS_COERULEUS_STATE_WAKE_RESTING_TONIC)"]
    for st, (_, v) in zip(sl_stages()[1:], br_lc_arms()[1:]):
        extra.append(f"const _MSK_BRAIN_LC_RESTING_TONIC_{st.upper()} = {cyr_value(v)};")
    extra += [""] + cyr_names("_MSK_BRAIN_STATE_FIELDS", BS_FIELDS, "Rust: brain::BrainState's fields")
    extra += ["# Rust: BrainState::step's EEG targets for the four sleep stages (Wake's is computed from the PFC, DMN",
              "# and amygdala)"]
    for st, vals in zip(sl_stages()[1:], bs_eeg_targets()):
        for band, v in zip(("DELTA", "THETA", "ALPHA", "BETA", "GAMMA"), vals):
            extra.append(f"const _MSK_BRAIN_EEG_{st.upper()}_{band} = {cyr_value(v)};")
    return plain_data("brain", [(ty, prefix) for ty, _, prefix in BR_LEAVES], what="the six leaf types",
                      extra=extra)


# ── brain (M6 part 3a: BrainState's struct, Default and small methods) ──
#
# The model holds a BrainState as a dict of its 28 fields' model states, in declaration order: the profile as its 49
# flat words, the circuit as [populations, synapses], the pharmacology as a PState, and every other field as its list
# of words (the sleep state's stage, cycles and flag as integers). A row writes it whole, in that order (bs_toks).

# (field, Rust type, the model's kind): "nt", "circuit", "sleep", "hpa", "circadian", "coupling", "pharm", or a plain
# state's type for its list of words.
BS_LAYOUT = [
    ("neurotransmitter", "NeurotransmitterProfile", "nt"), ("circuit", "Circuit", "circuit"),
    ("sleep", "SleepState", "sleep"), ("hpa", "HpaState", "hpa"), ("dmn", "DmnState", "DmnState"),
    ("circadian", "CircadianState", "circadian"), ("coupling", "CouplingParams", "coupling"),
    ("pharmacology", "PharmacologyState", "pharm"), ("pfc", "PfcState", "PfcState"),
    ("amygdala", "AmygdalaState", "AmygdalaState"), ("hippocampus", "HippocampusState", "HippocampusState"),
    ("basal_ganglia", "BasalGangliaState", "BasalGangliaState"),
    ("cerebellum", "CerebellumState", "CerebellumState"),
    ("reward_circuit", "RewardCircuitState", "RewardCircuitState"), ("td_learner", "TdLearner", "TdLearner"),
    ("opponent_process", "OpponentProcess", "OpponentProcess"), ("acc", "AccState", "AccState"),
    ("insula", "InsulaState", "InsulaState"),
    ("locus_coeruleus", "LocusCoeruleusState", "LocusCoeruleusState"), ("raphe", "RapheState", "RapheState"),
    ("hormones", "SexHormoneState", "SexHormoneState"), ("inflammation", "InflammationState", "InflammationState"),
    ("gut_brain", "GutBrainState", "GutBrainState"), ("autonomic", "AutonomicState", "AutonomicState"),
    ("interoception", "InteroceptiveState", "InteroceptiveState"), ("eeg", "EegState", "EegState"),
    ("age", "AgeProfile", "AgeProfile"), ("modulation", "AppliedModulation", "AppliedModulation"),
]
BS_FIELDS = [n for n, _, _ in BS_LAYOUT]
BS_K = {n: k for k, n in enumerate(BS_FIELDS)}

# The statements of BrainState's small methods, as brain.rs writes them (whitespace folded).
BS_TEXTS = [
    "pub fn wake_up(&mut self) { if self.sleep.is_asleep() { self.sleep.wake_up(); self.circadian.signal_wake(); } }",
    "pub fn fall_asleep(&mut self) { self.sleep.fall_asleep(); }",
    "pub fn administer_drug(&mut self, profile: DrugProfile, dose: f32) { self.pharmacology.administer(profile, dose); }",
    "composite_arousal(&self.neurotransmitter, &self.circadian, &self.sleep)",
    "composite_stress(&self.hpa, &self.dmn, &self.sleep)",
]


@functools.lru_cache(maxsize=None)
def bs_check():
    """BrainState's fields, types and serde attributes as the model and src/brain.cyr are written (the first seven
    without attributes, the other 21 `#[serde(default)]`), its derived Default, and its small methods' text."""
    src = br_src()
    body = rs.block(src, r"pub struct BrainState\b[^{;]*\{")
    types = [t.split("::")[-1] for t in re.findall(r"^\s*pub \w+: ([\w:]+),", body, re.M)]
    cont, attrs = struct_serde("brain", "BrainState")
    derive = re.search(r"#\[derive\(([^)]*)\)\]\s*pub struct BrainState\b", src)
    if (rs.struct_names(src, "BrainState") != BS_FIELDS or types != [t for _, t, _ in BS_LAYOUT] or cont
            or [a for _, a in attrs] != [""] * 7 + ["default,"] * 21 or not derive
            or "Default" not in [d.strip() for d in derive.group(1).split(",")]):
        raise SystemExit(f"gen: brain.rs's BrainState changed: {types} {attrs}")
    flat = " ".join(src[: src.find("#[cfg(test)]")].split())
    for text in BS_TEXTS:
        if text not in flat:
            raise SystemExit(f"gen: brain.rs changed: {text}")
    return True


def bs_default():
    """BrainState::default(): each field's Default (the derive)."""
    bs_check()
    st = {}
    for name, _, kind in BS_LAYOUT:
        st[name] = {"nt": lambda: list(nt_default_flat()), "circuit": lambda: [[], []],
                    "sleep": lambda: list(sl_literal()), "hpa": lambda: list(hpa_state_default()),
                    "circadian": lambda: list(cs_default()), "coupling": lambda: list(cp_default()),
                    "pharm": PState}.get(kind, lambda: list(plain_default(kind)))()
    return st


def bs_toks(st):
    """A BrainState as row tokens, its fields in declaration order: the profile's 49 words, the circuit (named
    populations, synapses), the sleep state, the pharmacology as its reader rows write it (receptors, ledger,
    snapshot, PAM multiplier, each drug whole), every other field's words."""
    out = []
    for name, _, kind in BS_LAYOUT:
        v = st[name]
        if kind == "circuit":
            out += ci_state_toks(v[0], v[1], named=True)
        elif kind == "sleep":
            out += sl_toks(v)
        elif kind == "pharm":
            out += ps_read_out(v)
        else:
            out += [f(x) for x in v]
    return out


def bs_arousal(st):
    """composite_arousal of the profile (NE, glutamate and GABA levels: words 9, 17 and 13), the circadian state
    (melatonin, temperature deviation) and the sleep state (stage, adenosine, debt)."""
    nt, cs, sl = st["neurotransmitter"], st["circadian"], st["sleep"]
    return cp_arousal(nt[9], nt[17], nt[13], cs[1], cs[3], sl[0], sl[1], sl[2])


def bs_stress(st):
    return cp_stress(st["hpa"][2], st["dmn"][3], st["sleep"][2])


BS_OPS = {"set": 1, "pop": 2, "syn": 3, "drug": 4, "sleep": 5, "wake": 6, "tick": 7, "infect": 8, "threat": 9,
          "burst": 10, "photo": 11, "reload": 12, "snap": 13, "mood": 14}

# A session's snapshot (op 13, M6 part 3d): arousal, stress, then these words, (field, word) with the sleep stage an
# integer: the serotonin, dopamine, NE and ACh levels, the NE baseline and the serotonin synthesis rate; the stage,
# adenosine and sleep debt; cortisol and allostatic load; the circadian phase and melatonin; the amygdala's
# activation, the sympathetic tone, the EEG's delta, the TD value, sickness behavior, the modulation's multiplier; and
# the 5-HT1A availability (the pharmacology's first word).
BS_SNAP = [("neurotransmitter", 0), ("neurotransmitter", 4), ("neurotransmitter", 9), ("neurotransmitter", 29),
           ("neurotransmitter", 10), ("neurotransmitter", 2), ("sleep", 0), ("sleep", 1), ("sleep", 2), ("hpa", 2),
           ("hpa", 4), ("circadian", 0), ("circadian", 1), ("amygdala", 0), ("autonomic", 0), ("eeg", 0),
           ("td_learner", 0), ("inflammation", 3), ("modulation", 0), ("pharmacology", 0)]


def bs_snap(st):
    out = [f(bs_arousal(st)), f(bs_stress(st))]
    for name, k in BS_SNAP:
        if name == "pharmacology":
            out.append(f(st[name].rc[k]))
        elif name == "sleep" and k == 0:
            out.append(i(st[name][0]))
        else:
            out.append(f(st[name][k]))
    return out


def bs_run(ops, keep=False):
    """A BrainState from its Default through `ops`: ("set", field, word, x) one word of a field held as words (an int
    for the sleep state's integer words); ("pop", name, resting, tau, exc) a population added to the circuit; ("syn",
    from, to, w) a synapse added (a refusal ends the row); ("drug", profile, dose) administer_drug; ("sleep",)
    fall_asleep; ("wake",) wake_up; ("tick", dt, n) n ticks (part 3b; a refusal ends the row); ("infect", x)
    inflammation.infect; ("threat", x) amygdala.perceive_threat; ("burst", x) neurotransmitter.fire_dopamine_burst;
    ("photo", x) circadian.set_photoperiod; ("reload",) written as JSON and read back (part 3c). Returns (input
    tokens, output tokens): each ("snap",)'s digest (bs_snap; part 3d), then arousal, stress and the whole state;
    with `keep`, the state too."""
    st = bs_default()
    ins = []
    snaps = []
    for op in ops:
        ins.append(i(BS_OPS[op[0]]))
        if op[0] == "snap":
            snaps += bs_snap(st)
            continue
        if op[0] == "mood":
            snaps += [f(x) for x in bme(st)]
            continue
        if op[0] == "reload":
            st = serde_bs(py_json(bs_json(st).encode()))
            continue
        if op[0] == "tick":
            ins += [f(op[1]), i(op[2])]
            for _ in range(op[2]):
                err = bs_tick(st, op[1])
                if err:
                    return (ins, snaps + [g.err(err)], st) if keep else (ins, snaps + [g.err(err)])
            continue
        if op[0] in ("infect", "threat", "burst", "photo"):
            x = op[1]
            ins.append(f(x))
            if op[0] == "infect":
                st["inflammation"] = if_infect(st["inflammation"], x)
            elif op[0] == "threat":
                st["amygdala"] = amy_threat(st["amygdala"], x)
            elif op[0] == "burst":
                k = NTW["phasic"]
                st["neurotransmitter"][k] = rclamp(st["neurotransmitter"][k] + x, -1.0, 1.0)
            else:
                st["circadian"][5] = rclamp(x, 6.0, 18.0)
            continue
        if op[0] == "set":
            name, _, kind = BS_LAYOUT[op[1]]
            if kind in ("circuit", "pharm"):
                raise SystemExit("gen: bs_run sets words only")
            x = op[3]
            ins += [i(op[1]), i(op[2]), i(x) if isinstance(x, int) else f(x)]
            st[name][op[2]] = x
        elif op[0] == "pop":
            ins += [g.s(op[1]), f(op[2]), f(op[3]), g.b(op[4])]
            st["circuit"][0].append(pop_new(*op[1:]))
        elif op[0] == "syn":
            ins += [i(op[1]), i(op[2]), f(op[3])]
            n = len(st["circuit"][0])
            if not (ci_valid(op[1], n) and ci_valid(op[2], n)):
                return (ins, [g.err("InvalidCircuit")], st) if keep else (ins, [g.err("InvalidCircuit")])
            st["circuit"][1].append([op[1], op[2], op[3]])
        elif op[0] == "drug":
            ins += ph_dp_out(op[1]) + [f(op[2])]
            ps_administer(st["pharmacology"], op[1], op[2])
        elif op[0] == "sleep":
            st["sleep"] = sl_fall_asleep(st["sleep"])
        elif st["sleep"][0] != SL_WAKE:
            st["sleep"] = sl_wake_up(st["sleep"])
            st["circadian"][6] = st["circadian"][0]
    outs = snaps + [f(bs_arousal(st)), f(bs_stress(st))] + bs_toks(st)
    return (ins, outs, st) if keep else (ins, outs)


def bs_rows(m):
    """BrainState (M6 part 3a): its Default whole (class A), and states built by the small methods and word sets, each
    with its arousal and stress (class B): the three Rust tests that need no tick, every stage and one outside the
    enum, Rust's test and bench circuits, its bench drugs and doses outside 0–1, and seeded states."""
    bs_check()
    m.row("brain::BrainState::default", "A", [], bs_toks(bs_default()))
    pre = dict(ph_presets())
    K, S, C = BS_K, BS_K["sleep"], BS_K["circadian"]
    circuit = [("pop", "excitatory", 0.5, 0.1, True), ("pop", "inhibitory", 0.2, 0.2, False), ("syn", 0, 1, 0.5),
               ("syn", 1, 0, -0.3)]
    scenarios = [
        [], [("set", S, 0, SL_NREM3)], [("set", C, 0, 5.25), ("sleep",), ("wake",)],
        [("set", C, 0, 5.25), ("wake",)], [("sleep",), ("sleep",)], [("set", S, 0, SL_REM)],
        [("set", S, 0, SL_NREM1)], [("set", S, 0, SL_NREM2)], [("set", S, 0, 7)], [("set", S, 0, 7), ("sleep",)],
        [("set", S, 0, 7), ("set", C, 0, 3.0), ("wake",)], [("set", S, 0, -1)],
        [("set", S, 0, SL_REM), ("set", S, 5, 3), ("set", C, 0, 6.5), ("wake",)],
        circuit, [("pop", "exc", 0.5, 0.1, True), ("pop", "inh", 0.2, 0.2, False), ("syn", 0, 1, 0.5),
                  ("drug", pre["ssri_fluoxetine"], 0.5), ("drug", pre["benzodiazepine_diazepam"], 0.3)],
        [("drug", pre["stimulant_amphetamine"], 2.0), ("drug", pre["ssri_sertraline"], NAN),
         ("drug", pre["ssri_fluoxetine"], -1.0)],
        [("set", K["hpa"], 2, 0.9), ("set", K["dmn"], 3, 0.8), ("set", S, 2, 30.0)],
        [("set", K["hpa"], 2, NAN)], [("set", S, 2, INF)], [("set", S, 2, -0.0), ("set", K["hpa"], 2, -0.0)],
        [("set", K["neurotransmitter"], 9, 1.0), ("set", K["neurotransmitter"], 17, 1.0),
         ("set", K["neurotransmitter"], 13, 0.0)],
        [("set", K["neurotransmitter"], 9, NAN)], [("set", C, 1, 1.0), ("set", C, 3, -1.0)],
        [("set", S, 1, 1.0), ("set", S, 2, 24.0)], [("syn", 0, 1, 0.5)],
        [("pop", 'odd "name"\n', 0.3, 0.0, False), ("syn", 0, 0, -0.0), ("syn", 0, 1, 1.0)],
    ]
    rng = Rng(0x62726E33)  # "brn3"
    words = [(k, len(bs_default()[n])) for k, (n, _, kind) in enumerate(BS_LAYOUT) if kind not in ("circuit", "pharm")]
    for _ in range(30):
        ops = []
        for _ in range(8):
            k, n = words[rng.int(0, len(words) - 1)]
            j = rng.int(0, n - 1)
            if k == S and j in (0, 5, 6):
                x = rng.int(0, {0: 4, 5: 9, 6: 1}[j])
            else:
                x = rng.unit()
            ops.append(("set", k, j, x))
        if rng.int(0, 2) == 0:
            ops.append(("sleep",) if rng.int(0, 1) == 0 else ("wake",))
        scenarios.append(ops)
    for ops in scenarios:
        ins, outs = bs_run(ops)
        m.row("brain::BrainState::run", "B", ins or [g.v(0)], outs)
    bs_tick_rows(m)
    bs_serde_rows(m)
    bs_session_rows(m)


def bs_tick_rows(m):
    """BrainState's tick (M6 part 3b), class T: single ticks over states × dts, with the sub-step split either side of
    max_step_seconds and with sub-stepping disabled; the Rust tests' runs of up to an hour; and the dt-independence
    scenario (rumination, infection, threat and methylphenidate) over 600 s at 0.1, 1, 60 and 600 s steps."""
    pre = dict(ph_presets())
    K, S, C, CP = BS_K, BS_K["sleep"], BS_K["circadian"], BS_K["coupling"]
    circuit = [("pop", "excitatory", 0.5, 0.1, True), ("pop", "inhibitory", 0.2, 0.2, False), ("syn", 0, 1, 0.5),
               ("syn", 1, 0, -0.3)]
    drugs = [("pop", "exc", 0.5, 0.1, True), ("pop", "inh", 0.2, 0.2, False), ("syn", 0, 1, 0.5),
             ("drug", pre["ssri_fluoxetine"], 0.5), ("drug", pre["benzodiazepine_diazepam"], 0.3)]
    states = [
        [], circuit, drugs, [("set", S, 0, SL_REM), ("set", S, 5, 3)], [("set", S, 0, SL_NREM3)],
        [("set", S, 0, SL_NREM1)], [("set", S, 0, SL_NREM2)], [("set", S, 0, 7)],
        [("set", K["hpa"], 2, 0.9), ("set", K["dmn"], 3, 0.8), ("set", S, 2, 30.0)], [("infect", 0.8)],
        [("set", K["hormones"], 0, 0.9), ("set", K["hormones"], 1, 0.1)],
        [("set", K["inflammation"], 3, 0.7), ("set", K["inflammation"], 1, 0.5), ("set", K["gut_brain"], 2, 0.9)],
        [("burst", 0.5), ("threat", 0.9)], [("set", K["amygdala"], 0, NAN)],
        [("set", K["neurotransmitter"], NTW["serotonin"] + 2, 0.0)], [("photo", 8.0), ("set", C, 0, 23.9)],
        [("set", K["modulation"], 1, 2.0), ("set", K["modulation"], 2, -0.1), ("set", K["modulation"], 3, 0.05)],
        [("set", K["modulation"], 1, -1.0), ("set", K["modulation"], 2, NAN)], [("set", K["age"], 0, 75.0)],
        [("set", K["eeg"], 0, NAN)],
    ]
    dts = [0.0, -0.0, 0.016, 1.0, 2.5, -1.0, NAN, INF, SUB]
    for pre_ops in states:
        for dt in dts:
            ins, outs = bs_run(pre_ops + [("tick", dt, 1)])
            m.row("brain::BrainState::run", "T", ins, outs)
    # The sub-step split: dt at max_step and one ulp past it, sub-stepping disabled (0, −1, NaN, inf), a fractional
    # max_step, and a huge dt with sub-stepping off.
    for mx, dt in [(1.0, 1.0), (1.0, next_up(1.0)), (1.0, 60.0), (0.0, 60.0), (-1.0, 60.0), (NAN, 60.0),
                   (INF, 60.0), (0.75, 3.0), (0.3, 1.0), (10.0, 25.0), (0.0, MAX), (0.0, 1e7), (1e6, 1e7),
                   (SUB, 0.0), (1.0, 1.0 + 2 ** -40)]:
        ins, outs = bs_run(circuit + [("set", CP, 18, mx), ("tick", dt, 1)])
        m.row("brain::BrainState::run", "T", ins, outs)
    runs = [
        circuit + [("tick", 1.0, 1), ("tick", 0.016, 1), ("tick", 60.0, 1)],
        circuit + [("tick", 0.0, 1)], [("tick", -1.0, 1)], [("tick", NAN, 1)], [("tick", INF, 1)],
        [("set", C, 0, 8.0), ("tick", 1.0, 100)], [("set", S, 0, SL_REM), ("tick", 1.0, 100)],
        [("set", K["dmn"], 3, 0.8), ("tick", 1.0, 50)],
        [("set", S, 0, SL_REM), ("set", S, 5, 3), ("tick", 1.0, 120)],
        [("threat", 0.9), ("tick", 60.0, 1)], [("set", CP, 18, 0.0), ("threat", 0.9), ("tick", 60.0, 1)],
        [("threat", 0.9), ("tick", 1.0, 60)],
        [("burst", 0.5), ("tick", 0.016, 625)], [("burst", 0.5), ("tick", 0.25, 40)], [("burst", 0.5), ("tick", 1.0, 10)],
        circuit + [("drug", pre["ssri_fluoxetine"], 0.5), ("set", K["dmn"], 3, 0.6), ("set", S, 0, SL_REM),
                   ("tick", 1.0, 3600)],
        [("set", C, 0, 5.25), ("sleep",), ("tick", 1.0, 30), ("wake",), ("tick", 60.0, 10)],
        [("tick", 1.0, 3), ("tick", -1.0, 1)],
    ]
    for ops in runs:
        ins, outs = bs_run(ops)
        m.row("brain::BrainState::run", "T", ins, outs)
    for dt in (0.1, 1.0, 60.0, 600.0):
        ops = circuit + [("set", K["dmn"], 3, 0.5), ("infect", 0.5), ("threat", 0.8),
                         ("drug", pre["stimulant_methylphenidate"], 0.5), ("tick", dt, round(600.0 / dt))]
        ins, outs = bs_run(ops)
        m.row("brain::BrainState::run", "T", ins, outs)


# ── brain (M6 part 3b: BrainState's tick) ──
#
# The tick composes every module's model in the source's causal order (BS_TICK_TEXTS pins the statements the brain
# itself computes), with the modulation ledger removed first and reapplied before the profile's tick, and splits a
# long dt into equal sub-steps by max_step_seconds, capped at MAX_SUBSTEPS.

BS_TICK_TEXTS = [
    "validate_dt(dt)?; let max_step = self.coupling.max_step_seconds; if max_step.is_finite() && max_step > 0.0 && "
    "dt > max_step {",
    "let steps = ((dt / max_step).ceil() as u64).clamp(1, MAX_SUBSTEPS); let step = dt / steps as f32;",
    "for _ in 0..steps { self.step(step)?; } Ok(()) } else { self.step(dt) }",
    "let dt_hours = dt / 3600.0;",
    "self.remove_modulation(); self.pharmacology.remove_effects(&mut self.neurotransmitter);",
    "self.circadian.tick(dt_hours)?;",
    "apply_circadian_hpa_coupling( &self.circadian, &mut self.hpa, self.coupling.circadian_hpa_smoothing, dt, )?;",
    "apply_sleep_neurotransmitter_coupling( self.sleep.stage, &mut self.neurotransmitter, "
    "self.coupling.sleep_nt_smoothing, dt, )?;",
    "self.locus_coeruleus .tick_toward(lc_resting_tonic(self.sleep.stage), dt)?; "
    "self.neurotransmitter.norepinephrine.baseline = self.locus_coeruleus.ne_output().clamp(0.02, 0.9);",
    "self.raphe.tick_with_autoreceptor( self.neurotransmitter.serotonin.level, "
    "self.pharmacology.receptors.ht1a.availability, dt, )?;",
    "self.pharmacology.tick(dt, &mut self.neurotransmitter)?;", "self.apply_modulation(dt);",
    "let phasic_before = self.neurotransmitter.dopamine_phasic; self.neurotransmitter.tick_all(dt)?; "
    "let rpe_delivered = phasic_before - self.neurotransmitter.dopamine_phasic;",
    "let alpha = 1.0 - (-0.01 * dt).exp(); let testosterone_boost = (self.hormones.testosterone - 0.5) * 0.05; "
    "self.amygdala.activation = (self.amygdala.activation + testosterone_boost * alpha).clamp(0.0, 1.0);",
    "apply_nt_amygdala_coupling( &self.neurotransmitter, &mut self.amygdala, &self.pfc, &self.coupling.region, dt, )?;",
    "apply_nt_hippocampus_coupling( &self.neurotransmitter, &mut self.hippocampus, &self.amygdala, &self.sleep, "
    "&self.coupling.region, dt, )?;",
    "apply_nt_pfc_coupling_with_maturation( &self.neurotransmitter, &mut self.pfc, &self.hpa, &self.sleep, "
    "&self.amygdala, self.age.pfc_maturation(), dt, )?;",
    "apply_amygdala_hpa_coupling( &self.amygdala, &mut self.hpa, self.coupling.region.amygdala_hpa_gain, dt, )?;",
    "apply_dmn_hpa_coupling(&self.dmn, &mut self.hpa, &self.coupling, dt)?;",
    "if self.inflammation.cytokine_level > 0.1 { self.hpa .stress(self.inflammation.cytokine_level * "
    "CYTOKINE_HPA_GAIN * dt); }",
    "self.hpa.tick(dt)?;",
    "let rate = self.gut_brain.microbiome_diversity.max(0.0) / GUT_DAMPENING_TAU; "
    "let mg = &mut self.inflammation.microglial_activation; "
    "*mg = RESTING_ACTIVATION + (*mg - RESTING_ACTIVATION) * (-rate * dt).exp();",
    "self.inflammation.tick(dt)?; self.gut_brain.tick(dt)?;",
    "apply_nt_basal_ganglia_coupling( &self.neurotransmitter, &mut self.basal_ganglia, &self.pfc, "
    "&self.hippocampus, &self.coupling.region, dt, )?;",
    "apply_nt_cerebellum_coupling( &self.neurotransmitter, &mut self.cerebellum, &self.sleep, dt, )?;",
    "self.amygdala.tick(dt)?; self.hippocampus.tick(dt)?; self.pfc.tick(dt)?; self.basal_ganglia.tick(dt)?; "
    "self.cerebellum.tick(dt)?; self.reward_circuit.tick(dt)?; self.dmn.tick(dt)?;",
    "self.td_learner.update(rpe_delivered);", "self.opponent_process.tick(dt); self.acc.tick(dt)?;",
    "self.insula.update_from_body( self.autonomic.sympathetic, self.inflammation.sickness_behavior, dt, ); "
    "self.insula.tick(dt)?;",
    "let alpha = 1.0 - (-0.1 * dt).exp();",
    "let sym_drive = self.neurotransmitter.norepinephrine.level * 0.3 + self.hpa.cortisol * 0.2 + "
    "self.amygdala.threat_response() * 0.25; "
    "self.autonomic.sympathetic = (self.autonomic.sympathetic + sym_drive * alpha).min(1.0);",
    "let para_drive = self.gut_brain.vagal_tone * 0.3; self.autonomic.parasympathetic = "
    "(self.autonomic.parasympathetic + para_drive * alpha).min(1.0);",
    "self.autonomic.tick(dt)?;", "self.interoception .update_from_autonomic(self.autonomic.balance(), dt);",
    "apply_arousal_circuit_coupling( &self.neurotransmitter, &mut self.circuit, &self.coupling.circuit_gain, "
    "self.pharmacology.gaba_pam_multiplier(), dt, )?;",
    "self.sleep.tick_adenosine(dt_hours)?; self.sleep.tick_stage_transitions(dt_hours);",
    "SleepStage::Wake => { let focus = self.pfc.executive_control; let meditation = self.dmn.meditation_depth; "
    "EegState { delta: 0.05, theta: 0.1 + meditation * 0.3, alpha: 0.4 * (1.0 - focus) + meditation * 0.2, "
    "beta: 0.3 * focus + 0.1, gamma: 0.1 + self.amygdala.activation * 0.2, } } }; "
    "self.eeg.tick_toward(&target, dt)?;",
    "if m.serotonin_synthesis_applied > 0.0 && m.serotonin_synthesis_applied != 1.0 { "
    "nt.serotonin.synthesis_rate /= m.serotonin_synthesis_applied; } m.serotonin_synthesis_applied = 1.0; "
    "if m.dopamine_baseline_offset != 0.0 { nt.dopamine.baseline = (nt.dopamine.baseline - "
    "m.dopamine_baseline_offset).clamp(0.0, 1.0); } m.dopamine_baseline_offset = 0.0; "
    "if m.serotonin_baseline_offset != 0.0 { nt.serotonin.baseline = (nt.serotonin.baseline - "
    "m.serotonin_baseline_offset).clamp(0.0, 1.0); } m.serotonin_baseline_offset = 0.0;",
    "let target = self.raphe.serotonin_synthesis_modifier() * self.gut_brain.central_serotonin_modifier() * "
    "self.circadian.serotonin_photoperiod_modifier() * (1.0 - self.inflammation.tryptophan_depletion()) * "
    "(1.0 + (self.hormones.estradiol - 0.5) * ESTRADIOL_SEROTONIN_GAIN);",
    "let alpha = 1.0 - (-SEROTONIN_MODULATION_RATE * dt).exp(); m.serotonin_synthesis_multiplier += "
    "(target.max(0.0) - m.serotonin_synthesis_multiplier) * alpha;",
    "let underlying = serotonin.synthesis_rate; if underlying > 0.0 { let (lo, hi) = SEROTONIN_SYNTHESIS_RANGE; "
    "let modulated = (underlying * m.serotonin_synthesis_multiplier).clamp(lo, hi); "
    "m.serotonin_synthesis_applied = modulated / underlying; serotonin.synthesis_rate = modulated; }",
    "let underlying = serotonin.baseline; let shifted = scale_odds(underlying, m.serotonin_synthesis_multiplier); "
    "m.serotonin_baseline_offset = shifted - underlying; serotonin.baseline = shifted;",
    "let sickness = self.inflammation.sickness_behavior.clamp(0.0, 1.0); let underlying = dopamine.baseline; "
    "let reduced = (underlying * (1.0 - SICKNESS_DOPAMINE_REDUCTION * sickness)).clamp(0.0, 1.0); "
    "m.dopamine_baseline_offset = reduced - underlying; dopamine.baseline = reduced;",
]


@functools.lru_cache(maxsize=None)
def bs_tick_check():
    src = br_src()
    flat = " ".join(src[: src.find("#[cfg(test)]")].split())
    for text in BS_TICK_TEXTS:
        if text not in flat:
            raise SystemExit(f"gen: brain.rs's tick changed: {text}")
    return True


@functools.lru_cache(maxsize=None)
def bs_eeg_targets():
    """The step's EEG target arms for the four sleep stages, in stage order (NREM1, NREM2, NREM3, REM): each an
    `EegState { delta, theta, alpha, beta, gamma }` literal."""
    body = " ".join(rs.fn_body(br_src(), "step").split())
    arms = {}
    for st, lit in re.findall(r"SleepStage::(\w+) => EegState \{ ([^}]*) \}", body):
        vals = dict((k.strip(), float(rs.eval_const(v.strip(), {}))) for k, v in
                    (kv.split(":") for kv in lit.strip(" ,").split(",")))
        if list(vals) != ["delta", "theta", "alpha", "beta", "gamma"]:
            raise SystemExit(f"gen: brain.rs's EEG target for {st} changed")
        arms[st] = [vals[b] for b in ("delta", "theta", "alpha", "beta", "gamma")]
    if sorted(arms) != ["Nrem1", "Nrem2", "Nrem3", "Rem"]:
        raise SystemExit(f"gen: brain.rs's EEG targets changed: {sorted(arms)}")
    return [arms[n] for n in ("Nrem1", "Nrem2", "Nrem3", "Rem")]


def bs_k(name):
    return module_consts("brain")[name]


def bs_ntw():
    """The flat profile's word index of each transmitter's level (its baseline the next word, its synthesis rate the
    one after), and of the phasic burst, from the profile's field list."""
    out, k = {}, 0
    for name, kind in nt_profile_fields():
        out["phasic" if kind == "f64" else name] = k
        k += 1 if kind == "f64" else 4
    return out


NTW = bs_ntw()


def bs_remove_modulation(st):
    m, nt = st["modulation"], st["neurotransmitter"]
    s5, d5 = NTW["serotonin"], NTW["dopamine"]
    if m[1] > 0.0 and m[1] != 1.0:
        nt[s5 + 2] = nt[s5 + 2] / m[1]
    m[1] = 1.0
    if m[2] != 0.0:
        nt[d5 + 1] = rclamp(nt[d5 + 1] - m[2], 0.0, 1.0)
    m[2] = 0.0
    if m[3] != 0.0:
        nt[s5 + 1] = rclamp(nt[s5 + 1] - m[3], 0.0, 1.0)
    m[3] = 0.0


def bs_apply_modulation(st, dt):
    m, nt = st["modulation"], st["neurotransmitter"]
    s5, d5 = NTW["serotonin"], NTW["dopamine"]
    target = ((0.5 + st["raphe"][0]) * (0.8 + st["gut_brain"][0] * 0.4) * cs_photoperiod_modifier(st["circadian"][5])
              * (1.0 - if_tryptophan(st["inflammation"][2]))
              * (1.0 + (st["hormones"][0] - 0.5) * bs_k("ESTRADIOL_SEROTONIN_GAIN")))
    alpha = 1.0 - hpa_exp(-bs_k("SEROTONIN_MODULATION_RATE") * dt)
    m[0] = m[0] + (rmax(target, 0.0) - m[0]) * alpha
    underlying = nt[s5 + 2]
    if underlying > 0.0:
        lo, hi = bs_k("SEROTONIN_SYNTHESIS_RANGE")
        modulated = rclamp(underlying * m[0], lo, hi)
        m[1] = modulated / underlying
        nt[s5 + 2] = modulated
    underlying = nt[s5 + 1]
    shifted = br_scale_odds(underlying, m[0])
    m[3] = shifted - underlying
    nt[s5 + 1] = shifted
    sickness = rclamp(st["inflammation"][3], 0.0, 1.0)
    underlying = nt[d5 + 1]
    reduced = rclamp(underlying * (1.0 - bs_k("SICKNESS_DOPAMINE_REDUCTION") * sickness), 0.0, 1.0)
    m[2] = reduced - underlying
    nt[d5 + 1] = reduced


@functools.lru_cache(maxsize=None)
def bs_ht1a():
    return 6 * rc_map_fields().index("ht1a")


def bs_step(st, dt):
    """One integration step of `dt` seconds (already validated), in the source's order. Every nested tick takes this
    valid dt (or dt / 3600), so none refuses."""
    dt_hours = dt / 3600.0
    nt = st["neurotransmitter"]
    bs_remove_modulation(st)
    prof = nt_split(nt)
    ps_remove_effects(st["pharmacology"], prof)
    nt[:] = nt_join(prof)
    st["circadian"] = cs_tick(st["circadian"], dt_hours)
    cp = st["coupling"]
    rp = cp[11:18]
    st["hpa"][3] = cp_circadian_hpa(st["circadian"][2], st["hpa"][3], cp[1], dt)
    idx = [NTW[n] + 1 for n in ("acetylcholine", "serotonin", "norepinephrine", "histamine", "orexin")]
    base = cp_sleep_nt(st["sleep"][0], [nt[k] for k in idx], cp[0], dt)
    for k, x in zip(idx, base):
        nt[k] = x
    st["locus_coeruleus"] = lc_tick_toward(st["locus_coeruleus"], br_lc(st["sleep"][0]), dt)
    lc = st["locus_coeruleus"]
    nt[NTW["norepinephrine"] + 1] = rclamp(rclamp(lc[0] + lc[1] * 0.5, 0.0, 1.0), 0.02, 0.9)
    st["raphe"] = raphe_twa(st["raphe"], nt[NTW["serotonin"]], st["pharmacology"].rc[bs_ht1a()], dt)
    prof = nt_split(nt)
    ps_tick(st["pharmacology"], dt, prof)
    nt[:] = nt_join(prof)
    bs_apply_modulation(st, dt)
    phasic_before = nt[NTW["phasic"]]
    nt[:] = nt_tick_all(nt, dt)
    rpe = phasic_before - nt[NTW["phasic"]]
    amy = st["amygdala"]
    alpha = 1.0 - hpa_exp(-0.01 * dt)
    boost = (st["hormones"][1] - 0.5) * 0.05
    amy[0] = rclamp(amy[0] + boost * alpha, 0.0, 1.0)
    lv = lambda n: nt[NTW[n]]  # noqa: E731
    st["amygdala"] = cp_amygdala(lv("norepinephrine"), lv("serotonin"), lv("gaba"), st["amygdala"], st["pfc"], rp, dt)
    st["hippocampus"] = cp_hippocampus(lv("acetylcholine"), lv("bdnf"), st["hippocampus"], st["amygdala"],
                                       st["sleep"][0], rp, dt)
    st["pfc"] = cp_pfc(lv("dopamine"), lv("serotonin"), st["pfc"], st["hpa"][2], st["sleep"][2], st["amygdala"],
                       ag_pfc(st["age"]), dt)
    st["hpa"] = cp_amygdala_hpa(st["amygdala"], st["hpa"], rp[3], dt)
    st["hpa"] = cp_dmn_hpa(st["dmn"][3], st["hpa"], cp[2:7], dt)
    if st["inflammation"][1] > 0.1:
        st["hpa"], _ = hs_stress(st["hpa"], st["inflammation"][1] * bs_k("CYTOKINE_HPA_GAIN") * dt)
    st["hpa"] = hs_tick(st["hpa"], dt)
    rest = module_consts("inflammation")["RESTING_ACTIVATION"]
    rate = rmax(st["gut_brain"][2], 0.0) / bs_k("GUT_DAMPENING_TAU")
    inf = st["inflammation"]
    inf[0] = rest + (inf[0] - rest) * hpa_exp(-rate * dt)
    st["inflammation"] = if_tick(inf, dt)
    st["gut_brain"] = gb_tick(st["gut_brain"], dt)
    st["basal_ganglia"] = cp_bg(lv("dopamine"), nt[NTW["phasic"]], st["basal_ganglia"], st["pfc"], st["hippocampus"], rp, dt)
    st["cerebellum"] = cp_cerebellum(lv("bdnf"), lv("norepinephrine"), st["cerebellum"], st["sleep"][2], dt)
    st["amygdala"] = amy_tick(st["amygdala"], dt)
    st["hippocampus"] = hip_tick(st["hippocampus"], dt)
    st["pfc"] = pfc_tick(st["pfc"], dt)
    st["basal_ganglia"] = bg_tick(st["basal_ganglia"], dt)
    st["cerebellum"] = cb_tick(st["cerebellum"], dt)
    st["reward_circuit"] = rwd_tick(st["reward_circuit"], dt)
    st["dmn"] = dmn_tick(st["dmn"], dt)
    st["td_learner"] = td_update(st["td_learner"], rpe)
    st["opponent_process"] = op_tick(st["opponent_process"], dt)
    st["acc"] = acc_tick(st["acc"], dt)
    st["insula"] = ins_update_from_body(st["insula"], st["autonomic"][0], st["inflammation"][3], dt)
    st["insula"] = ins_tick(st["insula"], dt)
    au = st["autonomic"]
    alpha = 1.0 - hpa_exp(-0.1 * dt)
    sym = lv("norepinephrine") * 0.3 + st["hpa"][2] * 0.2 + region_reading("AmygdalaState", "threat_response")(
        st["amygdala"]) * 0.25
    au[0] = rmin(au[0] + sym * alpha, 1.0)
    para = st["gut_brain"][1] * 0.3
    au[1] = rmin(au[1] + para * alpha, 1.0)
    st["autonomic"] = au_tick(au, dt)
    au = st["autonomic"]
    st["interoception"] = is_update(st["interoception"], au_balance(au[0], au[1]), dt)
    gain = cp_gain(lv("norepinephrine"), lv("glutamate"), lv("gaba"), st["pharmacology"].pam, cp[7:11])
    st["circuit"] = [ci_propagate(st["circuit"][0], st["circuit"][1], gain, dt), st["circuit"][1]]
    st["sleep"] = sl_tick_adenosine(st["sleep"], dt_hours)
    st["sleep"], _ = sl_transitions(st["sleep"], dt_hours)
    stage = st["sleep"][0]
    if stage == SL_WAKE:
        focus, med = st["pfc"][0], st["dmn"][2]
        target = [0.05, 0.1 + med * 0.3, 0.4 * (1.0 - focus) + med * 0.2, 0.3 * focus + 0.1,
                  0.1 + st["amygdala"][0] * 0.2]
    elif 1 <= stage <= 4:
        target = bs_eeg_targets()[stage - 1]
    else:
        target = [0.0] * 5
    st["eeg"] = eeg_toward(st["eeg"], *target, dt)


def bs_substeps(dt, max_step):
    """BrainState::tick's split: (steps, step) when it sub-steps, else None."""
    if math.isfinite(max_step) and max_step > 0.0 and dt > max_step:
        c = rceil(dt / max_step)
        n = 0 if c != c else (2 ** 63 - 1 if c >= 2.0 ** 63 else max(int(c), 0))
        n = min(max(n, 1), int(module_consts("brain")["MAX_SUBSTEPS"]))
        return n, dt / float(n)
    return None


def bs_tick(st, dt):
    """BrainState::tick: None, or the refusal's variant name (the state untouched)."""
    bs_tick_check()
    err = validate_dt(dt)
    if err:
        return err
    sub = bs_substeps(dt, st["coupling"][18])
    if sub:
        for _ in range(sub[0]):
            bs_step(st, sub[1])
    else:
        bs_step(st, dt)
    return None


# ── brain (M6 part 3c: BrainState's serde and Debug) ──
#
# BrainState's JSON is each field's own, under its name in declaration order; its Debug nests each field's. serde reads
# the first seven fields as required and the other 21 with `#[serde(default)]` (the type's Default when absent, or past
# a short sequence of 7 to 28 entries); unknown keys are ignored.

def bs_field_text(kind, v):
    return {"nt": nt_profile_json, "circuit": lambda c: ci_json(c[0], c[1]), "sleep": sl_json, "hpa": hs_json,
            "circadian": cs_json, "coupling": cp_json, "pharm": ps_json}.get(kind, lambda s: plain_json(kind, s))(v)


def bs_json(st):
    """serde_json's text of a BrainState: each field's own text under its name, in declaration order."""
    return "{" + ",".join(f'"{n}":{bs_field_text(kind, st[n])}' for n, _, kind in BS_LAYOUT) + "}"


def bs_value(st):
    vals = []
    for name, _, kind in BS_LAYOUT:
        v = st[name]
        vals.append((name, {"nt": nt_profile_value, "circuit": lambda c: ci_value(c[0], c[1]), "sleep": sl_value,
                            "hpa": hs_value, "circadian": cs_value, "coupling": cp_value, "pharm": ps_value}
                     .get(kind, lambda s, kind=kind: plain_value(kind, s))(v)))
    return ("struct", "BrainState", vals)


def serde_bs(v):
    """serde's derive on BrainState: the first seven fields required, the other 21 their type's Default when absent;
    by name, or a sequence of 7 to 28 entries. Each field by its own type's reader (the pharmacology's cache not
    read)."""
    readers = {"nt": serde_profile, "circuit": lambda x: [list(y) for y in serde_circuit(x)], "sleep": serde_sl,
               "hpa": serde_hs, "circadian": serde_cs, "coupling": serde_cp, "pharm": serde_ps}
    d = bs_default()
    specs = []
    for k, (name, _, kind) in enumerate(BS_LAYOUT):
        rd = readers.get(kind, lambda x, kind=kind: serde_plain(kind, x))
        specs.append((name, rd, MISSING if k < 7 else d[name]))
    vals = serde_defaulted(v, specs, "BrainState")
    st = {}
    for (name, _, kind), x in zip(BS_LAYOUT, vals):
        st[name] = x if kind in ("pharm", "circuit") else list(x)
    return st


def bs_docs(states):
    """BrainState documents: 2.0's own; each field missing (seven refuse, 21 default); a save from before
    `modulation` and `max_step_seconds` (Rust's test) and one of the first seven fields only; the sequence form of 6,
    7, 28 and 29 entries; an unknown key; serde's refusals, a nested one among them."""
    docs = [bs_json(st).encode() for st in states]
    obj = json.loads(bs_json(states[0]))
    for k in BS_FIELDS:
        docs.append(json.dumps({a: b for a, b in obj.items() if a != k}, separators=(",", ":")).encode())
    old = {a: b for a, b in obj.items() if a != "modulation"}
    old["coupling"] = {a: b for a, b in old["coupling"].items() if a != "max_step_seconds"}
    docs.append(json.dumps(old, separators=(",", ":")).encode())
    first7 = {a: obj[a] for a in BS_FIELDS[:7]}
    docs.append(json.dumps(first7, separators=(",", ":")).encode())
    seq = [obj[k] for k in BS_FIELDS]
    for n in (6, 7, 28, 29):
        docs.append(json.dumps((seq + [0.5])[:n], separators=(",", ":")).encode())
    full = bs_json(states[0])
    head = '{"neurotransmitter":'
    for new in ('{"brain":{"version":2},"neurotransmitter":', '{"neurotransmitter":null,"x":', '{"neurotransmitter":"x",'
                '"y":'):
        docs.append(full.replace(head, new, 1).encode())
    docs.append(full.replace('"circuit":{"populations":[]', '"circuit":{"populations":{}', 1).encode())
    docs.append(full.replace('"sleep":{"stage":"Wake"', '"sleep":{"stage":"Dreaming"', 1).encode())
    docs.append(full.replace('"age":{"age_years":30.0}', '"age":{"age_years":null}', 1).encode())
    docs.append(full.replace('"pharmacology":{"receptors":', '"pharmacology":{"active_drugs":[],"receptors":', 1)
                .encode())
    docs += [b"{}", b"[]", b"null", b'"x"', b"[[0.5]]"]
    return docs


def bs_serde_rows(m):
    """BrainState's serde and Debug (M6 part 3c): to_json and Debug of states built by runs (class A), documents read
    (class A: the whole state, or the refusal), and runs with mid-run reloads (class T)."""
    pre = dict(ph_presets())
    K, S = BS_K, BS_K["sleep"]
    circuit = [("pop", "excitatory", 0.5, 0.1, True), ("pop", "inhibitory", 0.2, 0.2, False), ("syn", 0, 1, 0.5),
               ("syn", 1, 0, -0.3)]
    drugs = [("pop", "exc", 0.5, 0.1, True), ("pop", "inh", 0.2, 0.2, False), ("syn", 0, 1, 0.5),
             ("drug", pre["ssri_fluoxetine"], 0.5), ("drug", pre["benzodiazepine_diazepam"], 0.3)]
    builds = [[], circuit, drugs + [("tick", 60.0, 2)], [("set", S, 0, SL_REM), ("tick", 1.0, 30)],
              [("set", K["amygdala"], 0, NAN), ("set", K["hpa"], 2, INF), ("set", K["dmn"], 3, -0.0)],
              [("pop", 'odd "name"\né', 0.3, 0.0, False), ("syn", 0, 0, -0.0)],
              [("set", S, 0, SL_NREM2), ("set", S, 5, 4), ("set", S, 6, 1), ("tick", 0.016, 3)]]
    states = []
    for ops in builds:
        ins, outs, st = bs_run(ops, keep=True)
        states.append(st)
        m.row("brain::BrainState::to_json", "A", ins or [g.v(0)], [g.s(bs_json(st))])
        val = bs_value(st)
        m.row("brain::BrainState::debug", "A", ins or [g.v(0)],
              [g.s(rs.debug_render(val, False)), g.s(rs.debug_render(val, True))])
    good = [states[k] for k in (0, 1, 2, 3, 5, 6)]
    for doc in bs_docs(good):
        try:
            outs = bs_toks(serde_bs(py_json(doc)))
        except (ValueError, RecursionError):
            outs = [g.err("Deserialize")]
        m.row("brain::BrainState::from_json", "A", [g.sb(doc)], outs)
    runs = [
        [("reload",)], circuit + [("reload",), ("tick", 1.0, 5)],
        drugs + [("tick", 1.0, 30), ("reload",), ("tick", 1.0, 30)],
        drugs + [("tick", 60.0, 3), ("reload",), ("reload",), ("tick", 60.0, 3)],
        [("set", S, 0, SL_REM), ("set", K["modulation"], 1, 1.5), ("tick", 1.0, 10), ("reload",), ("tick", 1.0, 10)],
        [("burst", 0.5), ("tick", 0.25, 4), ("reload",), ("tick", 0.25, 36)],
    ]
    for ops in runs:
        ins, outs = bs_run(ops)
        m.row("brain::BrainState::run", "T", ins, outs)


def bs_session_rows(m):
    """The reference sessions (M6 part 3d; plan §6.2), class T, each a snapshot digest along the way and the whole
    state at its end: a day and night at the consumer's defaults (sub-stepped 1 s), stress and recovery, an
    infection, the 21-day SSRI course, an amphetamine dose and its washout, and dt-independence at 16 ms."""
    pre = dict(ph_presets())
    K, S, C, CP = BS_K, BS_K["sleep"], BS_K["circadian"], BS_K["coupling"]
    circuit = [("pop", "excitatory", 0.5, 0.1, True), ("pop", "inhibitory", 0.2, 0.2, False), ("syn", 0, 1, 0.5),
               ("syn", 1, 0, -0.3)]
    hourly = lambda dt, hours: [("tick", dt, round(3600.0 / dt)), ("snap",)] * hours  # noqa: E731
    day = circuit + [("set", C, 0, 7.0), ("snap",)] + hourly(60.0, 16) + [("sleep",)] + hourly(60.0, 8) + [("wake",),
                                                                                                         ("snap",)]
    stress = [("set", CP, 18, 60.0), ("set", K["dmn"], 3, 0.8), ("threat", 0.9)] + \
        [("tick", 600.0, 72), ("snap",)] * 6 + [("set", K["dmn"], 3, 0.0)] + [("tick", 600.0, 72), ("snap",)] * 6
    infection = [("set", CP, 18, 60.0), ("infect", 0.9)] + [("tick", 600.0, 36), ("snap",)] * 8
    ssri = [("set", CP, 18, 60.0)] + [("drug", pre["ssri_sertraline"], 0.6), ("tick", 600.0, 144), ("snap",)] * 21
    amph = [("set", CP, 18, 60.0), ("drug", pre["stimulant_amphetamine"], 0.5)] + [("tick", 600.0, 6), ("snap",)] * 12 + \
        [("set", CP, 18, 600.0)] + [("tick", 600.0, 144), ("snap",)] * 7
    dt16 = circuit + [("set", K["dmn"], 3, 0.5), ("infect", 0.5), ("threat", 0.8),
                      ("drug", pre["stimulant_methylphenidate"], 0.5), ("tick", 0.016, 37500)]
    for ops in (day, stress, infection, ssri, amph, dt16):
        ins, outs = bs_run(ops)
        m.row("brain::BrainState::run", "T", ins, outs)


# ── bridge (M7 part 1) ──
#
# bridge.rs: 30 pure functions mapping one state each to a bhava-consumable f64 (or, for eeg_dominant_band, an
# EegBand), `BrainMoodEffect` (28 f64 fields, each required by serde; no Default) and `brain_mood_modifiers`, which
# fills one from a BrainState. `f64::from` of an f32 is the identity under D1. Each function's body is checked against
# the source text (BRIDGE_FNS), and brain_mood_modifiers' struct literal field by field.

BME_FIELDS = ["mood_offset", "reward_sensitivity", "arousal", "anxiety", "focus", "pain_dampening",
              "stress_multiplier", "burnout", "energy_penalty", "recovery_rate", "drowsiness", "rumination_stress",
              "regulation_boost", "growth_plasticity", "executive_control", "working_memory", "fear_level",
              "emotional_salience", "learning_rate", "action_drive", "habit_level", "motor_quality",
              "sickness_behavior", "sympathetic", "parasympathetic", "hrv", "interoceptive_anxiety",
              "seasonal_modifier"]
PLAIN["BrainMoodEffect"] = ("bridge", BME_FIELDS)


def _brg_rd(ty, name):
    return lambda s: region_reading(ty, name)(s)


def _brg_anx(nt):
    ratio = nt_inhibition_ratio(nt[NTW["gaba"]], nt[NTW["glutamate"]])
    return rclamp(1.0 - (ratio - 0.5) / 1.5, 0.0, 1.0)


# (function, the state it reads (BrainState's field), its body as bridge.rs writes it (comments stripped, whitespace
# folded), the model on that state's words).
BRIDGE_FNS = [
    ("serotonin_mood_effect", "neurotransmitter",
     "((f64::from(state.serotonin.level) - 0.5) * 2.0).clamp(-1.0, 1.0)",
     lambda nt: rclamp((nt[NTW["serotonin"]] - 0.5) * 2.0, -1.0, 1.0)),
    ("dopamine_reward_sensitivity", "neurotransmitter", "f64::from(state.dopamine.level).clamp(0.0, 1.0)",
     lambda nt: rclamp(nt[NTW["dopamine"]], 0.0, 1.0)),
    ("norepinephrine_arousal", "neurotransmitter", "f64::from(state.norepinephrine.level).clamp(0.0, 1.0)",
     lambda nt: rclamp(nt[NTW["norepinephrine"]], 0.0, 1.0)),
    ("gaba_glutamate_anxiety", "neurotransmitter",
     "let ratio = f64::from(state.inhibition_ratio()); (1.0 - (ratio - 0.5) / 1.5).clamp(0.0, 1.0)", _brg_anx),
    ("acetylcholine_focus", "neurotransmitter", "f64::from(state.acetylcholine.level).clamp(0.0, 1.0)",
     lambda nt: rclamp(nt[NTW["acetylcholine"]], 0.0, 1.0)),
    ("endorphin_pain_dampening", "neurotransmitter", "1.0 + f64::from(state.endorphins.level).clamp(0.0, 1.0)",
     lambda nt: 1.0 + rclamp(nt[NTW["endorphins"]], 0.0, 1.0)),
    ("cortisol_stress_amplifier", "hpa", "1.0 + f64::from(hpa.cortisol).clamp(0.0, 1.0) * 2.0",
     lambda h: 1.0 + rclamp(h[2], 0.0, 1.0) * 2.0),
    ("allostatic_load_fraction", "hpa", "(f64::from(hpa.allostatic_load) / 5.0).clamp(0.0, 1.0)",
     lambda h: rclamp(h[4] / 5.0, 0.0, 1.0)),
    ("sleep_debt_energy_penalty", "sleep", "(f64::from(sleep.sleep_debt) / 24.0).clamp(0.0, 1.0)",
     lambda s: rclamp(s[2] / 24.0, 0.0, 1.0)),
    ("sleep_stage_recovery_rate", "sleep", "f64::from(sleep.recovery_multiplier())",
     lambda s: sl_rate("recovery_multiplier")[s[0]] if 0 <= s[0] < 5 else 0.0),
    ("melatonin_sleep_pressure", "circadian", "f64::from(circadian.melatonin).clamp(0.0, 1.0)",
     lambda c: rclamp(c[1], 0.0, 1.0)),
    ("rumination_stress_input", "dmn", "f64::from(dmn.rumination).clamp(0.0, 1.0)", lambda d: rclamp(d[3], 0.0, 1.0)),
    ("meditation_regulation_boost", "dmn", "1.0 + f64::from(dmn.meditation_depth).clamp(0.0, 1.0)",
     lambda d: 1.0 + rclamp(d[2], 0.0, 1.0)),
    ("pfc_executive_function", "pfc", "f64::from(pfc.impulse_control())", _brg_rd("PfcState", "impulse_control")),
    ("pfc_working_memory", "pfc", "f64::from(pfc.available_capacity())", _brg_rd("PfcState", "available_capacity")),
    ("amygdala_fear_level", "amygdala", "f64::from(amygdala.threat_response())",
     _brg_rd("AmygdalaState", "threat_response")),
    ("amygdala_emotional_salience", "amygdala", "f64::from(amygdala.emotional_salience())",
     _brg_rd("AmygdalaState", "emotional_salience")),
    ("hippocampus_learning_rate", "hippocampus", "f64::from(hippocampus.memory_formation_rate())",
     _brg_rd("HippocampusState", "memory_formation_rate")),
    ("hippocampus_context", "hippocampus", "f64::from(hippocampus.context_quality())",
     _brg_rd("HippocampusState", "context_quality")),
    ("basal_ganglia_action_drive", "basal_ganglia", "f64::from(bg.action_selection())",
     _brg_rd("BasalGangliaState", "action_selection")),
    ("basal_ganglia_habit_level", "basal_ganglia", "f64::from(bg.habit_strength)", lambda b: b[4]),
    ("cerebellum_motor_quality", "cerebellum", "f64::from(cerebellum.motor_output_quality())",
     _brg_rd("CerebellumState", "motor_output_quality")),
    ("cerebellum_timing", "cerebellum", "f64::from(cerebellum.timing_quality())",
     _brg_rd("CerebellumState", "timing_quality")),
    ("inflammation_sickness", "inflammation", "f64::from(inflammation.sickness_behavior)", lambda x: x[3]),
    ("sympathetic_activation", "autonomic", "f64::from(autonomic.sympathetic)", lambda a: a[0]),
    ("parasympathetic_activation", "autonomic", "f64::from(autonomic.parasympathetic)", lambda a: a[1]),
    ("heart_rate_variability", "autonomic", "f64::from(autonomic.hrv)", lambda a: a[2]),
    ("interoceptive_anxiety", "interoception", "f64::from(interoception.anxiety_contribution())",
     lambda s: rclamp(s[1] * 1.5, 0.0, 1.0)),
    ("eeg_dominant_band", "eeg", "eeg.dominant_band()", eeg_dominant),
    ("seasonal_serotonin_modifier", "circadian", "f64::from(circadian.serotonin_photoperiod_modifier())",
     lambda c: cs_photoperiod_modifier(c[5])),
]
BRIDGE_FN = {n: (fld, fn) for n, fld, _, fn in BRIDGE_FNS}

# brain_mood_modifiers' literal: each BrainMoodEffect field's expression, in BME_FIELDS' order.
BME_LITERAL = [
    "serotonin_mood_effect(&state.neurotransmitter)", "dopamine_reward_sensitivity(&state.neurotransmitter)",
    "norepinephrine_arousal(&state.neurotransmitter)", "gaba_glutamate_anxiety(&state.neurotransmitter)",
    "acetylcholine_focus(&state.neurotransmitter)", "endorphin_pain_dampening(&state.neurotransmitter)",
    "cortisol_stress_amplifier(&state.hpa)", "allostatic_load_fraction(&state.hpa)",
    "sleep_debt_energy_penalty(&state.sleep)", "sleep_stage_recovery_rate(&state.sleep)",
    "melatonin_sleep_pressure(&state.circadian)", "rumination_stress_input(&state.dmn)",
    "meditation_regulation_boost(&state.dmn)",
    "f64::from(state.neurotransmitter.plasticity_rate()).clamp(0.0, 1.0)",
    "pfc_executive_function(&state.pfc)", "pfc_working_memory(&state.pfc)", "amygdala_fear_level(&state.amygdala)",
    "amygdala_emotional_salience(&state.amygdala)", "hippocampus_learning_rate(&state.hippocampus)",
    "basal_ganglia_action_drive(&state.basal_ganglia)", "basal_ganglia_habit_level(&state.basal_ganglia)",
    "cerebellum_motor_quality(&state.cerebellum)", "inflammation_sickness(&state.inflammation)",
    "sympathetic_activation(&state.autonomic)", "parasympathetic_activation(&state.autonomic)",
    "heart_rate_variability(&state.autonomic)", "interoceptive_anxiety(&state.interoception)",
    "seasonal_serotonin_modifier(&state.circadian)",
]


def brg_src():
    return rs.module_src("bridge")


@functools.lru_cache(maxsize=None)
def brg_check():
    """Every bridge function's body, BrainMoodEffect's fields (all f64, no serde attribute, no Default) and
    brain_mood_modifiers' literal, against bridge.rs's text."""
    src = brg_src()
    for name, _, body, _ in BRIDGE_FNS:
        got = " ".join(rs.fn_body(src, name).split())
        if got != "{ " + body + " }":
            raise SystemExit(f"gen: bridge.rs's {name} changed: {got}")
    struct = rs.block(src, r"pub struct BrainMoodEffect\b[^{;]*\{")
    types = re.findall(r"^\s*pub \w+: (\w+),", struct, re.M)
    cont, attrs = struct_serde("bridge", "BrainMoodEffect")
    derive = re.search(r"#\[derive\(([^)]*)\)\]\s*pub struct BrainMoodEffect\b", src)
    if (rs.struct_names(src, "BrainMoodEffect") != BME_FIELDS or types != ["f64"] * 28 or cont
            or any(a for _, a in attrs) or "Default" in derive.group(1)):
        raise SystemExit("gen: bridge.rs's BrainMoodEffect changed")
    lit = rs.struct_fields(rs.block(rs.fn_body(src, "brain_mood_modifiers")[1:], r"BrainMoodEffect \{"))
    if [k for k, _ in lit] != BME_FIELDS or [" ".join(v.split()) for _, v in lit] != BME_LITERAL:
        raise SystemExit("gen: bridge.rs's brain_mood_modifiers changed")
    if len(BRIDGE_FNS) + 1 != len(re.findall(r"^pub fn \w+", src[: src.find("#[cfg(test)]")], re.M)):
        raise SystemExit("gen: bridge.rs's public functions changed")
    return True


def bme(st):
    """brain_mood_modifiers of a BrainState model state: the 28 values in BME_FIELDS' order."""
    out = []
    for text in BME_LITERAL:
        m = re.fullmatch(r"(\w+)\(&state\.(\w+)\)", text)
        if m:
            fld, fn = BRIDGE_FN[m.group(1)]
            out.append(fn(st[fld]))
        else:
            out.append(rclamp(st["neurotransmitter"][NTW["bdnf"]], 0.0, 1.0))
    return out


# The row form of each state the bridge reads: its words (the sleep state's with its integers).
def brg_toks(fld, s):
    return sl_toks(s) if fld == "sleep" else [f(x) for x in s]


BRG_EDGES = [0.0, -0.0, 0.25, 0.5, 0.75, 1.0, 1.5, -0.5, 2.0, 5.0, 10.0, 12.0, 24.0, 48.0, NAN, INF, -INF, SUB,
             MAX, next_up(1.0), next_down(1.0), next_up(0.5)]


def bridge_rows():
    """bridge.rs (M7 part 1): each of the 30 single-state functions over its state's edges (class B; class A for the
    EEG band), brain_mood_modifiers over brain states (class B), bhava's call shape as sessions (class T), and
    BrainMoodEffect's JSON, Debug and documents (class A)."""
    brg_check()
    m = g.Module("bridge")
    rng = Rng(0x62726731)  # "brg1"
    D = bs_default()
    varies = {"serotonin_mood_effect": [NTW["serotonin"]], "dopamine_reward_sensitivity": [NTW["dopamine"]],
              "norepinephrine_arousal": [NTW["norepinephrine"]], "acetylcholine_focus": [NTW["acetylcholine"]],
              "endorphin_pain_dampening": [NTW["endorphins"]], "cortisol_stress_amplifier": [2],
              "allostatic_load_fraction": [4], "sleep_debt_energy_penalty": [2], "melatonin_sleep_pressure": [1],
              "rumination_stress_input": [3], "meditation_regulation_boost": [2], "basal_ganglia_habit_level": [4],
              "inflammation_sickness": [3], "sympathetic_activation": [0], "parasympathetic_activation": [1],
              "heart_rate_variability": [2], "interoceptive_anxiety": [1], "seasonal_serotonin_modifier": [5]}
    regions = {"pfc": "PfcState", "amygdala": "AmygdalaState", "hippocampus": "HippocampusState",
               "basal_ganglia": "BasalGangliaState", "cerebellum": "CerebellumState"}
    for name, fld, _, fn in BRIDGE_FNS:
        base = list(D[fld])
        states = []
        if name in varies:
            for x in BRG_EDGES + ([6.0, 8.0, 18.0, 16.0] if name == "seasonal_serotonin_modifier" else []):
                s = list(base)
                s[varies[name][0]] = x
                states.append(s)
        elif name == "gaba_glutamate_anxiety":
            for gb in (0.0, 0.2, 0.5, 0.9, 1.0, NAN, -0.5, 2.0):
                for gl in (0.0, 0.3, 0.5, 0.8, 1.0, NAN, rs.GUARD_EPSILON, INF):
                    s = list(base)
                    s[NTW["gaba"]], s[NTW["glutamate"]] = gb, gl
                    states.append(s)
        elif name == "sleep_stage_recovery_rate":
            for st in (0, 1, 2, 3, 4, 7, -1):
                s = list(base)
                s[0] = st
                states.append(s)
        elif fld in regions:
            states = plain_states(regions[fld], rng, [[NAN] * 5, [-0.0] * 5, [1.5, 0.5, 2.0, -1.0, 1.0],
                                                      [1.0] * 5, [0.0] * 5])
        else:
            states = [list(base), [0.2] * 5, [0.3, 0.3, 0.1, 0.0, 0.0], [NAN, 0.5, 0.5, 0.5, 0.5],
                      [0.1, 0.1, 0.1, 0.1, 0.9], [0.0] * 5]
        for s in states:
            out = fn(s)
            m.row(f"bridge::{name}", "A" if name == "eeg_dominant_band" else "B", brg_toks(fld, s),
                  [i(out)] if name == "eeg_dominant_band" else [f(out)])
    pre = dict(ph_presets())
    K, S = BS_K, BS_K["sleep"]
    circuit = [("pop", "excitatory", 0.5, 0.1, True), ("pop", "inhibitory", 0.2, 0.2, False), ("syn", 0, 1, 0.5),
               ("syn", 1, 0, -0.3)]
    drugs = [("pop", "exc", 0.5, 0.1, True), ("pop", "inh", 0.2, 0.2, False), ("syn", 0, 1, 0.5),
             ("drug", pre["ssri_fluoxetine"], 0.5), ("drug", pre["benzodiazepine_diazepam"], 0.3)]
    builds = [[], circuit, drugs + [("set", K["coupling"], 18, 60.0), ("tick", 60.0, 120), ("set", K["coupling"], 18,
                                                                                               1.0)],
              [("infect", 0.3), ("threat", 0.5), ("set", K["dmn"], 3, 0.4), ("tick", 60.0, 60)],
              [("set", S, 0, SL_REM), ("tick", 1.0, 30)], [("set", S, 0, 7)], [("set", S, 0, SL_NREM3)],
              [("set", K["amygdala"], 0, NAN), ("set", K["hpa"], 4, INF), ("set", K["dmn"], 2, -0.0)],
              [("set", K["neurotransmitter"], NTW["gaba"], 0.0), ("set", K["neurotransmitter"], NTW["glutamate"], 0.0)],
              [("photo", 6.0), ("burst", 0.5), ("tick", 0.016, 60)]]
    effects = []
    for ops in builds:
        ins, outs, st = bs_run(ops, keep=True)
        e = bme(st)
        effects.append(e)
        m.row("bridge::brain_mood_modifiers", "B", ins or [g.v(0)], [f(x) for x in e])
    # bhava's call shape: BrainState::default(), ticked, then brain_mood_modifiers: frames at 60 per second for a
    # minute, a 1 s session over an hour with a threat and a drug, and the dt-independence scenario at 1 s.
    sessions = [
        [("mood",)] + [("tick", 0.016, 625), ("mood",)] * 6,
        [("tick", 1.0, 600), ("mood",), ("threat", 0.9), ("tick", 1.0, 600), ("mood",),
         ("drug", pre["ssri_fluoxetine"], 0.5)] + [("tick", 1.0, 600), ("mood",)] * 4,
        circuit + [("set", K["dmn"], 3, 0.5), ("infect", 0.5), ("threat", 0.8),
                   ("drug", pre["stimulant_methylphenidate"], 0.5), ("tick", 1.0, 1800), ("mood",)],
    ]
    for ops in sessions:
        ins, outs = bs_run(ops)
        m.row("bridge::brain_mood_modifiers::run", "T", ins, outs)
    for e in effects:
        m.row("bridge::BrainMoodEffect::to_json", "A", [f(x) for x in e], [g.s(plain_json("BrainMoodEffect", e))])
        v = plain_value("BrainMoodEffect", e)
        m.row("bridge::BrainMoodEffect::debug", "A", [f(x) for x in e],
              [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    for doc in plain_docs("BrainMoodEffect", effects[:3]):
        try:
            outs = [f(x) for x in serde_plain("BrainMoodEffect", py_json(doc))]
        except (ValueError, RecursionError):
            outs = [g.err("Deserialize")]
        m.row("bridge::BrainMoodEffect::from_json", "A", [g.sb(doc)], outs)
    return m


def bridge_data():
    brg_check()
    out = ["# mastishk — bridge data: BrainMoodEffect's field names", "#",
           "# GENERATED by scripts/oracle/gen.py from mastishk 1.3.0's source (rust-old/, read as text). Do not edit.",
           f"# Regenerate: {REGENERATE}", "#",
           "# The name list is NUL-separated in declaration order, as Debug and serde write the fields, packed as",
           "# little-endian words. tests/golden/bridge.tsv pins every name.", ""]
    out += cyr_names("_MSK_BRAIN_MOOD_EFFECT_FIELDS", BME_FIELDS, "Rust: bridge::BrainMoodEffect's fields")
    return "\n".join(out).rstrip("\n") + "\n"


# ── biochemistry (M7 part 2) ──
#
# biochemistry.rs (`[lib.biochemistry]`): PrecursorState (7 f32 fields, a Default), BiochemFlux (6 f32 fields, no
# Default), compute_biochem_flux over six of rasayan's bridges, apply_biochem_flux, and two wrappers over its hormonal
# bridges. Under D1 the `f64::from` widenings and `as f32` narrowings vanish: the flux is rasayan's f64 values. The
# rasayan bridges are modelled from rasayan 2.0.1's own Cyrius (lib/rasayan.cyr, tag-pinned and tracked), read as
# text: RY_TEXTS pins every function the model transcribes, comments stripped and whitespace folded.

PR_FIELDS = ["tryptophan", "tyrosine", "choline", "acetyl_coa", "glutamine", "pomc_activity", "enzyme_activity"]
BF_FIELDS = ["serotonin_synthesis", "dopamine_level", "norepinephrine_level", "gaba_glutamate_ratio",
             "acetylcholine_level", "endorphin_level"]
PLAIN["PrecursorState"] = ("biochemistry", PR_FIELDS)
PLAIN["BiochemFlux"] = ("biochemistry", BF_FIELDS)
STATE_OPS["PrecursorState"] = (None, [], [], (), [])

RY_TEXTS = [
    "const RY_NEUROTRANSMITTER_MIN_CLEARANCE_RATE = 0.01;",
    "fn _ry_max(a: f64, b: f64): f64 { if (b != b) { return a; } if (a > b) { return a; } return b; }",
    "fn _ry_guard_conc(x: f64): f64 { if (_ry_is_finite(x) == 1 && x > 0.0) { return x; } return 0.0; }",
    "fn _ry_guard_unit(x: f64): f64 { if (x != x) { return 0.0; } if (x < 0.0) { return 0.0; } if (x > 1.0) { "
    "return 1.0; } return x; }",
    "fn ry_michaelis_menten(substrate: f64, vmax: f64, km: f64): f64 { var s: f64 = _ry_guard_conc(substrate); "
    "var denom: f64 = km + s; if (denom > 0.0) { var r: f64 = vmax * s / denom; return r; } return 0.0; }",
    "fn _ry_neurotransmitter_steady_state_level(synthesis: f64, clearance_rate: f64): f64 { var rate: f64 = "
    "_ry_max(clearance_rate, RY_NEUROTRANSMITTER_MIN_CLEARANCE_RATE); var r: f64 = synthesis / rate; return r; }",
    "fn ry_serotonin_synthesis_rate(tryptophan: f64, enzyme_activity: f64): f64 { var trp: f64 = "
    "_ry_guard_conc(tryptophan); var act: f64 = _ry_guard_conc(enzyme_activity); var r: f64 = "
    "ry_michaelis_menten(trp, 0.05 * act, 2.0); return r; }",
    "fn ry_dopamine_level(tyrosine: f64, th_activity: f64, reuptake_rate: f64): f64 { var tyr: f64 = "
    "_ry_guard_conc(tyrosine); var act: f64 = _ry_guard_conc(th_activity); var synthesis: f64 = "
    "ry_michaelis_menten(tyr, 0.08 * act, 2.0); var r: f64 = _ry_neurotransmitter_steady_state_level(synthesis, "
    "reuptake_rate); return r; }",
    "fn ry_gaba_glutamate_ratio(gaba_synthesis: f64, glutamate_level: f64): f64 { var glu: f64 = "
    "_ry_guard_conc(glutamate_level); var eps: f64 = 0x3CB0000000000000; if (glu > eps) { var gaba: f64 = "
    "_ry_guard_conc(gaba_synthesis); var r: f64 = gaba / glu; return r; } return 0.0; }",
    "fn ry_norepinephrine_level(dopamine: f64, dbh_activity: f64, degradation_rate: f64): f64 { var da: f64 = "
    "_ry_guard_conc(dopamine); var act: f64 = _ry_guard_conc(dbh_activity); var synthesis: f64 = "
    "ry_michaelis_menten(da, 0.04 * act, 0.5); var r: f64 = _ry_neurotransmitter_steady_state_level(synthesis, "
    "degradation_rate); return r; }",
    "fn ry_acetylcholine_level(choline: f64, acetyl_coa: f64, ache_rate: f64): f64 { var cho: f64 = "
    "_ry_guard_conc(choline); var choline_sat: f64 = ry_michaelis_menten(cho, 1.0, 1.0); var accoa_sat: f64 = "
    "_ry_guard_unit(acetyl_coa); var synthesis: f64 = 0.1 * choline_sat * accoa_sat; var r: f64 = "
    "_ry_neurotransmitter_steady_state_level(synthesis, ache_rate); return r; }",
    "fn ry_endorphin_level(pomc_activity: f64, degradation_rate: f64): f64 { var act: f64 = "
    "_ry_guard_conc(pomc_activity); var synthesis: f64 = 0.01 * act; var r: f64 = "
    "_ry_neurotransmitter_steady_state_level(synthesis, degradation_rate); return r; }",
    "fn ry_cortisol_from_hpa(crh: f64, acth: f64, feedback: f64): f64 { var crh_c: f64 = _ry_guard_conc(crh); "
    "var acth_drive: f64 = ry_michaelis_menten(crh_c, 0.1, 0.5); var acth_c: f64 = _ry_guard_conc(acth); var "
    "effective_acth: f64 = acth_drive + acth_c; var cortisol_drive: f64 = ry_michaelis_menten(effective_acth, 0.08, "
    "0.5); var fb: f64 = _ry_guard_conc(feedback); var r: f64 = cortisol_drive / (1.0 + fb / 2.0); return r; }",
    "fn ry_melatonin_from_serotonin(serotonin: f64, nat_activity: f64, light_suppression: f64): f64 { var light: "
    "f64 = _ry_guard_unit(light_suppression); var light_factor: f64 = 1.0 / (1.0 + light * 5.0); var sero: f64 = "
    "_ry_guard_conc(serotonin); var act: f64 = _ry_guard_conc(nat_activity); var vmax: f64 = 0.05 * act * "
    "light_factor; var r: f64 = ry_michaelis_menten(sero, vmax, 0.5); return r; }",
]

# biochemistry.rs's statements the model transcribes (comments stripped, whitespace folded).
BIO_TEXTS = [
    "let ea = f64::from(precursors.enzyme_activity);",
    "serotonin_synthesis: rasayan::neurotransmitter::serotonin_synthesis_rate( f64::from(precursors.tryptophan), "
    "ea, ) as f32,",
    "dopamine_level: rasayan::neurotransmitter::dopamine_level( f64::from(precursors.tyrosine), ea, 0.05, ) as f32,",
    "norepinephrine_level: rasayan::neurotransmitter::norepinephrine_level( f64::from(precursors.tyrosine) * 0.5, "
    "ea, 0.03, ) as f32,",
    "gaba_glutamate_ratio: rasayan::neurotransmitter::gaba_glutamate_ratio( f64::from(precursors.glutamine) * 0.4, "
    "f64::from(precursors.glutamine) * 0.6, ) as f32,",
    "acetylcholine_level: rasayan::neurotransmitter::acetylcholine_level( f64::from(precursors.choline), "
    "f64::from(precursors.acetyl_coa), 0.2, ) as f32,",
    "endorphin_level: rasayan::neurotransmitter::endorphin_level( f64::from(precursors.pomc_activity), 0.03, ) as "
    "f32,",
    "let b = blend.clamp(0.0, 1.0); let inv = 1.0 - b;",
    "profile.serotonin.synthesis_rate = inv * profile.serotonin.synthesis_rate + b * "
    "flux.serotonin_synthesis.max(0.005);",
    "profile.dopamine.synthesis_rate = inv * profile.dopamine.synthesis_rate + b * flux.dopamine_level.max(0.005);",
    "profile.norepinephrine.synthesis_rate = inv * profile.norepinephrine.synthesis_rate + b * "
    "flux.norepinephrine_level.max(0.005);",
    "profile.acetylcholine.synthesis_rate = inv * profile.acetylcholine.synthesis_rate + b * "
    "flux.acetylcholine_level.max(0.005);",
    "profile.endorphins.synthesis_rate = inv * profile.endorphins.synthesis_rate + b * "
    "flux.endorphin_level.max(0.001);",
    "let ratio = flux.gaba_glutamate_ratio; if ratio > 0.5 {",
    "profile.gaba.baseline = (inv * profile.gaba.baseline + b * 0.55).clamp(0.2, 0.8); "
    "profile.glutamate.baseline = (inv * profile.glutamate.baseline + b * 0.45).clamp(0.2, 0.8); } else {",
    "profile.gaba.baseline = (inv * profile.gaba.baseline + b * 0.45).clamp(0.2, 0.8); "
    "profile.glutamate.baseline = (inv * profile.glutamate.baseline + b * 0.55).clamp(0.2, 0.8); }",
    "rasayan::hormonal::cortisol_from_hpa(crh, acth, feedback)",
    "rasayan::hormonal::melatonin_from_serotonin(serotonin, nat_activity, light_suppression)",
]


def _fold_cyr(text):
    """Cyrius text with its `#` comments (outside strings) dropped and whitespace folded."""
    lines = []
    for line in text.split("\n"):
        if line.lstrip().startswith("#"):
            continue
        k = line.find(" #")
        lines.append(line if k < 0 else line[:k])
    return " ".join(" ".join(lines).split())


@functools.lru_cache(maxsize=None)
def bio_check():
    """rasayan 2.0.1's bridges and helpers as lib/rasayan.cyr writes them; biochemistry.rs's structs (f32 fields, no
    serde attribute; PrecursorState's Default, none for BiochemFlux) and statements."""
    ras = _fold_cyr((ROOT / "lib" / "rasayan.cyr").read_text())
    for text in RY_TEXTS:
        if text not in ras:
            raise SystemExit(f"gen: lib/rasayan.cyr changed (rasayan's tag moved?): {text[:80]}")
    src = rs.module_src("biochemistry")
    flat = " ".join(src[: src.find("#[cfg(test)]")].split())
    for text in BIO_TEXTS:
        if text not in flat:
            raise SystemExit(f"gen: biochemistry.rs changed: {text}")
    plain_default("PrecursorState")
    body = rs.block(src, r"pub struct BiochemFlux\b[^{;]*\{")
    types = re.findall(r"^\s*pub \w+: (\w+),", body, re.M)
    cont, attrs = struct_serde("biochemistry", "BiochemFlux")
    if rs.struct_names(src, "BiochemFlux") != BF_FIELDS or types != ["f32"] * 6 or cont or any(a for _, a in attrs):
        raise SystemExit("gen: biochemistry.rs's BiochemFlux changed")
    return True


RY_MIN_CLEAR = 0.01
F64_EPSILON = 2.0 ** -52


def ry_conc(x):
    return x if math.isfinite(x) and x > 0.0 else 0.0


def ry_unit(x):
    if x != x or x < 0.0:
        return 0.0
    return 1.0 if x > 1.0 else x


def ry_mm(s, vmax, km):
    s = ry_conc(s)
    d = km + s
    return vmax * s / d if d > 0.0 else 0.0


def ry_ss(synth, rate):
    return synth / rmax(rate, RY_MIN_CLEAR)


def ry_sero(trp, act):
    return ry_mm(ry_conc(trp), 0.05 * ry_conc(act), 2.0)


def ry_da(tyr, act, reup):
    return ry_ss(ry_mm(ry_conc(tyr), 0.08 * ry_conc(act), 2.0), reup)


def ry_gg(gaba, glu):
    g_ = ry_conc(glu)
    return ry_conc(gaba) / g_ if g_ > F64_EPSILON else 0.0


def ry_ne(da, act, deg):
    return ry_ss(ry_mm(ry_conc(da), 0.04 * ry_conc(act), 0.5), deg)


def ry_ach(cho, accoa, ache):
    return ry_ss(0.1 * ry_mm(ry_conc(cho), 1.0, 1.0) * ry_unit(accoa), ache)


def ry_endo(pomc, deg):
    return ry_ss(0.01 * ry_conc(pomc), deg)


def ry_cortisol(crh, acth, fb):
    eff = ry_mm(ry_conc(crh), 0.1, 0.5) + ry_conc(acth)
    return ry_mm(eff, 0.08, 0.5) / (1.0 + ry_conc(fb) / 2.0)


def ry_melatonin(ser, nat, light):
    lf = 1.0 / (1.0 + ry_unit(light) * 5.0)
    return ry_mm(ry_conc(ser), 0.05 * ry_conc(nat) * lf, 0.5)


def bio_flux(p):
    trp, tyr, cho, accoa, gln, pomc, ea = p
    return [ry_sero(trp, ea), ry_da(tyr, ea, 0.05), ry_ne(tyr * 0.5, ea, 0.03), ry_gg(gln * 0.4, gln * 0.6),
            ry_ach(cho, accoa, 0.2), ry_endo(pomc, 0.03)]


def bio_apply(nt, flux, blend):
    nt = list(nt)
    b = rclamp(blend, 0.0, 1.0)
    inv = 1.0 - b
    for name, fx, floor in (("serotonin", 0, 0.005), ("dopamine", 1, 0.005), ("norepinephrine", 2, 0.005),
                            ("acetylcholine", 4, 0.005), ("endorphins", 5, 0.001)):
        k = NTW[name] + 2
        nt[k] = inv * nt[k] + b * rmax(flux[fx], floor)
    hi, lo = (0.55, 0.45) if flux[3] > 0.5 else (0.45, 0.55)
    gb, gl = NTW["gaba"] + 1, NTW["glutamate"] + 1
    nt[gb] = rclamp(inv * nt[gb] + b * hi, 0.2, 0.8)
    nt[gl] = rclamp(inv * nt[gl] + b * lo, 0.2, 0.8)
    return nt


BIO_EDGES = [0.0, -0.0, 0.1, 0.5, 0.8, 1.0, 2.0, 100.0, -1.0, NAN, INF, -INF, SUB, MAX]


def biochemistry_rows():
    """biochemistry.rs (M7 part 2): PrecursorState's Default, JSON, Debug and documents; compute_biochem_flux over the
    default and seeded precursors and each field's edges (class B); BiochemFlux's JSON, Debug and documents;
    apply_biochem_flux over profiles × fluxes × blends (class B); cortisol_kinetic and melatonin_kinetic over their
    inputs' edges (class B)."""
    bio_check()
    m = g.Module("biochemistry")
    rng = Rng(0x62696F31)  # "bio1"
    D = list(plain_default("PrecursorState"))
    states = plain_states("PrecursorState", rng, [[0.1] + D[1:], [0.0] * 7, [1.0] * 7, [NAN] * 7, [-0.0] * 7,
                                                  D[:6] + [0.0], D[:6] + [3.0]])
    plain_rows(m, "PrecursorState", states, [], None)
    fluxes = []
    for s in states:
        fx = bio_flux(s)
        fluxes.append(fx)
        m.row("biochemistry::compute_biochem_flux", "B", [f(x) for x in s], [f(x) for x in fx])
    for k in range(7):
        for x in BIO_EDGES:
            s = list(D)
            s[k] = x
            m.row("biochemistry::compute_biochem_flux", "B", [f(v) for v in s], [f(v) for v in bio_flux(s)])
    for fx in fluxes[:10]:
        m.row("biochemistry::BiochemFlux::to_json", "A", [f(x) for x in fx], [g.s(plain_json("BiochemFlux", fx))])
        v = plain_value("BiochemFlux", fx)
        m.row("biochemistry::BiochemFlux::debug", "A", [f(x) for x in fx],
              [g.s(rs.debug_render(v, False)), g.s(rs.debug_render(v, True))])
    for doc in plain_docs("BiochemFlux", [f for f in fluxes if all(math.isfinite(x) for x in f)][:3]):
        try:
            outs = [f(x) for x in serde_plain("BiochemFlux", py_json(doc))]
        except (ValueError, RecursionError):
            outs = [g.err("Deserialize")]
        m.row("biochemistry::BiochemFlux::from_json", "A", [g.sb(doc)], outs)
    nt0 = list(nt_default_flat())
    profiles = [nt0, [rng.unit() for _ in range(49)], [NAN if k % 4 == 2 else x for k, x in enumerate(nt0)]]
    edge_fluxes = fluxes[:6] + [[0.0, 0.0, 0.0, 0.5, 0.0, 0.0], [0.0, 0.0, 0.0, next_up(0.5), 0.0, 0.0],
                                [NAN] * 6, [-1.0, 1.0, INF, -0.0, 0.004, 0.0009]]
    for nt in profiles:
        for fx in edge_fluxes:
            for blend in (0.0, -0.0, 0.25, 0.5, 1.0, 1.5, -1.0, NAN, INF):
                m.row("biochemistry::apply_biochem_flux", "B", [f(x) for x in nt] + [f(x) for x in fx] + [f(blend)],
                      [f(x) for x in bio_apply(nt, fx, blend)])
    trio = [0.0, 0.3, 0.5, 1.0, 5.0, -1.0, NAN, INF]
    for a in trio:
        for b in trio:
            for c in (0.0, 0.1, 1.0, -0.5, NAN, INF):
                m.row("biochemistry::cortisol_kinetic", "B", [f(a), f(b), f(c)], [f(ry_cortisol(a, b, c))])
                m.row("biochemistry::melatonin_kinetic", "B", [f(a), f(b), f(c)], [f(ry_melatonin(a, b, c))])
    return m


def biochemistry_data():
    bio_check()
    out = ["# mastishk — biochemistry data: PrecursorState's and BiochemFlux's field names, PrecursorState's default "
           "literal", "#",
           "# GENERATED by scripts/oracle/gen.py from mastishk 1.3.0's source (rust-old/, read as text). Do not edit.",
           f"# Regenerate: {REGENERATE}", "#",
           "# Each name list is NUL-separated in declaration order, as Debug and serde write the fields, packed as",
           "# little-endian words. The values are PrecursorState::default()'s literal. D1: every f32 literal is the",
           "# nearest f64 of its decimal text. tests/golden/biochemistry.tsv pins every name and value.", ""]
    out += cyr_names("_MSK_PRECURSOR_STATE_FIELDS", PR_FIELDS, "Rust: biochemistry::PrecursorState's fields")
    out.append("# Rust: PrecursorState::default()'s literal")
    for n, x in zip(PR_FIELDS, plain_default("PrecursorState")):
        out.append(f"const MSK_PRECURSOR_STATE_DEFAULT_{n.upper()} = {cyr_value(x)};")
    out.append("")
    out += cyr_names("_MSK_BIOCHEM_FLUX_FIELDS", BF_FIELDS, "Rust: biochemistry::BiochemFlux's fields")
    return "\n".join(out).rstrip("\n") + "\n"


# ── docs/examples/basic.expected: examples/basic.rs's output (M8 part 1) ─────────────────────────────────────

EXAMPLE_TIE_MARGIN = fractions.Fraction(1, 10 ** 9)
EXAMPLE_READINGS = {"arousal": lambda p: nt_arousal(p["norepinephrine"][0], p["glutamate"][0], p["gaba"][0]),
                    "reward_sensitivity": lambda p: p["dopamine"][0],
                    "plasticity_rate": lambda p: p["bdnf"][0],
                    "inhibition_ratio": lambda p: nt_inhibition_ratio(p["gaba"][0], p["glutamate"][0])}


def fixed3(x):
    """Rust's `{:.3}` of x: its exact value rounded to three decimals, as '%.3f' rounds it. A value whose exact
    thousandths lie within 10^-9 of a midpoint stops the generator: there the tie rule decides the digit, and the
    stdlib's fmt_float_buf, which rounds the product (x - floor(x)) * 1000 once (x - floor(x) is exact below 2^52,
    and the product's error under 2^-44) before rounding it to an integer, could print the other one. Away from a midpoint every formatter whose error is
    that small prints this text."""
    if not math.isfinite(x) or abs(x) >= 2.0 ** 52:
        raise SystemExit(f"gen: the example prints {x!r}, outside the range fixed3 checks")
    q = fractions.Fraction(x) * 1000
    if abs(q - math.floor(q) - fractions.Fraction(1, 2)) < EXAMPLE_TIE_MARGIN:
        raise SystemExit(f"gen: the example prints {x!r} within 10^-9 thousandths of a rounding tie")
    return "%.3f" % x


def rust_statements(body):
    """The `;`-separated statements of a block's inside, string literals kept whole."""
    out, cur, k = [], [], 0
    while k < len(body):
        c = body[k]
        if c == '"':
            j = k + 1
            while body[j] != '"':
                j += 2 if body[j] == "\\" else 1
            cur.append(body[k:j + 1])
            k = j + 1
            continue
        if c == ";":
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
        k += 1
    if "".join(cur).strip():
        raise SystemExit("gen: examples/basic.rs: text after main's last statement")
    return out


def example_basic():
    """docs/examples/basic.expected: what examples/basic.rs prints, evaluated on the f64 model (D1). main's body is
    read from the source text as statements of five forms: the profile's Default, `profile.<t>.stimulate(x)`,
    `profile.tick_all(dt).unwrap()`, and `println!` with no argument or a format string whose `{:.3}` takes a
    transmitter's level or a profile reading. Any other statement stops the generator."""
    src = rs.strip_comments((ROOT / "rust-old" / "examples" / "basic.rs").read_text())
    prof, lines = None, []
    for st in rust_statements(rs.fn_body(src, "main")[1:-1]):
        flat = " ".join(st.split())
        if flat == "let mut profile = NeurotransmitterProfile::default()":
            prof = nt_split(nt_default_flat())
            continue
        if prof is None:
            raise SystemExit(f"gen: examples/basic.rs: {flat!r} before the profile")
        m = re.fullmatch(r"profile\.(\w+)\.stimulate\(([^()]+)\)", flat)
        if m and m.group(1) in NT_TRANSMITTERS:
            ts = prof[m.group(1)]
            ts[0] = rclamp(ts[0] + rs.eval_const(m.group(2), {}), 0.0, 1.0)
            continue
        m = re.fullmatch(r"profile\.tick_all\(([^()]+)\)\.unwrap\(\)", flat)
        if m:
            after = nt_tick_all(nt_join(prof), rs.eval_const(m.group(1), {}))
            if isinstance(after, str):
                raise SystemExit(f"gen: examples/basic.rs: tick_all refuses its dt ({after})")
            prof = nt_split(after)
            continue
        m = re.fullmatch(r'println!\(\s*(?:"((?:[^"\\]|\\.)*)"\s*(?:,\s*(.*?)\s*,?\s*)?)?\)', st, re.S)
        if not m:
            raise SystemExit(f"gen: examples/basic.rs: no model for {flat!r}")
        text, arg = m.group(1) or "", m.group(2)
        if "\\" in text or text.replace("{:.3}", "").count("{") or text.count("{:.3}") != (arg is not None):
            raise SystemExit(f"gen: examples/basic.rs: no model for the format {text!r}")
        if arg is not None:
            a = " ".join(arg.split())
            lv = re.fullmatch(r"profile\.(\w+)\.level", a)
            rd = re.fullmatch(r"profile\.(\w+)\(\)", a)
            if lv and lv.group(1) in NT_TRANSMITTERS:
                x = prof[lv.group(1)][0]
            elif rd and rd.group(1) in EXAMPLE_READINGS:
                x = EXAMPLE_READINGS[rd.group(1)](prof)
            else:
                raise SystemExit(f"gen: examples/basic.rs: no model for the argument {a!r}")
            text = text.replace("{:.3}", fixed3(x))
        lines.append(text)
    return "\n".join(lines) + "\n"


MODULES = [("constants", constants), ("math", math_rows), ("error", error_rows), ("logging", logging_rows), ("json", lambda: json_rows()[0]), ("debug", debug_rows), ("neurotransmitter", neurotransmitter_rows),
           ("receptor", receptor_rows), ("pharmacology", pharmacology_rows), ("hpa", hpa_rows),
           ("chronobiology", chronobiology_rows), ("sleep", sleep_rows),
           ("inflammation", inflammation_rows), ("gut_brain", gut_brain_rows), ("autonomic", autonomic_rows),
           ("regions", regions_rows), ("dmn", dmn_rows), ("eeg", eeg_rows),
           ("circuit", circuit_rows), ("spiking", spiking_rows), ("coupling", coupling_rows),
           ("brain", brain_rows), ("bridge", bridge_rows), ("biochemistry", biochemistry_rows)]


def outputs():
    """{relative path: text} of every generated file."""
    out = {}
    for name, build in MODULES:
        mod = build()
        out[f"tests/golden/{name}.tsv"] = mod.render(MPFR, REGENERATE)
    out["src/constants.cyr"] = constants_data()
    out["src/neurotransmitter_data.cyr"] = neurotransmitter_data()
    out["src/receptor_data.cyr"] = receptor_data()
    out["src/pharmacology_data.cyr"] = pharmacology_data()
    out["src/hpa_data.cyr"] = hpa_data()
    out["src/chronobiology_data.cyr"] = chronobiology_data()
    out["src/sleep_data.cyr"] = sleep_data()
    out["src/inflammation_data.cyr"] = inflammation_data()
    out["src/gut_brain_data.cyr"] = gut_brain_data()
    out["src/autonomic_data.cyr"] = autonomic_data()
    out["src/regions_data.cyr"] = regions_data()
    out["src/dmn_data.cyr"] = dmn_data()
    out["src/eeg_data.cyr"] = eeg_data()
    out["src/circuit_data.cyr"] = circuit_data()
    out["src/spiking_data.cyr"] = spiking_data()
    out["src/coupling_data.cyr"] = coupling_data()
    out["src/brain_data.cyr"] = brain_data()
    out["src/bridge_data.cyr"] = bridge_data()
    out["src/biochemistry_data.cyr"] = biochemistry_data()
    out["tests/parity_const.cyr"] = parity_const()
    out["docs/examples/basic.expected"] = example_basic()
    out["tests/golden/modules.txt"] = (
        "# mastishk golden corpus: one module per line; tests/parity.tcyr replays each\n"
        + "".join(f"{name}\n" for name, _ in MODULES))
    return out


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def read_digests():
    if not DIGESTS.exists():
        return {}
    d = {}
    for line in DIGESTS.read_text().splitlines():
        if line and not line.startswith("#"):
            h, path = line.split(None, 1)
            d[path] = h
    return d


def write_digests(files):
    lines = ["# sha256 of each generated golden file (D2: the corpus is not committed; gen.py --check requires these).",
             f"# MPFR {MPFR}; regenerate after a reviewed change: python3 -I -B scripts/oracle/gen.py --digests ."]
    lines += [f"{digest(text)}  {path}" for path, text in sorted(files.items()) if path.startswith("tests/golden/")]
    DIGESTS.write_text("\n".join(lines) + "\n")


def main(argv):
    if len(argv) < 2 or argv[1] not in ("--write", "--check", "--digests"):
        print(__doc__)
        return 2
    mpfr_ref.self_checks()
    files = outputs()
    if argv[1] == "--write":
        for path, text in files.items():
            p = ROOT / path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        print(f"gen: wrote {len(files)} files")
        return 0
    if argv[1] == "--digests":
        write_digests(files)
        print(f"gen: wrote {DIGESTS.relative_to(ROOT)}")
        return 0
    want = read_digests()
    bad = 0
    for path, text in sorted(files.items()):
        if path.startswith("tests/golden/"):
            if want.get(path) != digest(text):
                print(f"gen --check: {path}: digest differs from scripts/oracle/digests.txt")
                bad += 1
        elif not (ROOT / path).exists() or (ROOT / path).read_text() != text:
            print(f"gen --check: {path} is not current")
            bad += 1
    stale = set(want) - set(files)
    for path in sorted(stale):
        print(f"gen --check: digests.txt lists {path}, which gen.py no longer writes")
        bad += 1
    rows = sum(t.count("\n") - 5 for p, t in files.items() if p.endswith(".tsv"))
    print(f"gen --check: {len(files)} files, {rows} golden rows, {bad} differences")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
