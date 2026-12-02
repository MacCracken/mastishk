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
import hashlib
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


MODULES = [("constants", constants), ("math", math_rows)]


def outputs():
    """{relative path: text} of every generated file."""
    out = {}
    for name, build in MODULES:
        mod = build()
        out[f"tests/golden/{name}.tsv"] = mod.render(MPFR, REGENERATE)
    out["src/constants.cyr"] = constants_data()
    out["tests/parity_const.cyr"] = parity_const()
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
