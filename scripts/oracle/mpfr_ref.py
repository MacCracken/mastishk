"""Correctly rounded results from the system MPFR library, and the accuracy check of the golden corpus.

    python3 -I -B scripts/oracle/mpfr_ref.py               # the self-checks
    python3 -I -B scripts/oracle/mpfr_ref.py --check .     # every class-C and -T golden row against its MPFR model

Each binary64 primitive returns the IEEE-754 round-to-nearest-even value of the exact result: MPFR at 53 bits with
binary64's exponent range (emin = -1073, emax = 1024) and `mpfr_subnormalize`, so subnormal results, overflow and
exact ties round exactly as IEEE round-to-nearest does. The binary32 primitives do the same at 24 bits with binary32's
range (emin = -148, emax = 128): they model mastishk 1.3.0's f32 path for class F (port plan §3.1, §6.1), where Rust's
glibc `expf` / `logf` / `cosf` / `powf` are within about half an ulp of these.

The core is rasayan 2.0.1's scripts/oracle/mpfr_ref.py (ushma's and kimiya's before it), cut to the primitives
mastishk's library calls through Rust std (port plan §8.1): exp, log, pow and cos; cos is new here. No Python package
is needed: MPFR (libmpfr.so.6, MPFR 4.x) is called through ctypes. Nothing here runs Rust (ADR 001).

The accuracy check (ADR 001, ADR 003): the golden values are the accurate ones. For every class-C row this evaluates
the operation sequence with these primitives, independently of gen.py's emitters, and the golden outputs must be
exactly those. A math row is one call (`f64::exp` is `exp`, `f64::ln` `log`, `f64::cos` `cos`, `f64::powf` `pow`).
Module models join as their modules land (M1 onward).
"""
import ctypes
import ctypes.util
import math
import pathlib
import struct
import sys

_lib = ctypes.util.find_library("mpfr") or "libmpfr.so.6"
_m = ctypes.CDLL(_lib)

# mpfr_t on LP64: _mpfr_prec (long), _mpfr_sign (int, padded), _mpfr_exp (long), _mpfr_d (limb *).
_MPFR_T = ctypes.c_byte * 32
_RNDN = 0
_P = ctypes.c_void_p

_m.mpfr_get_version.restype = ctypes.c_char_p
_m.mpfr_set_emin.argtypes = [ctypes.c_long]
_m.mpfr_set_emax.argtypes = [ctypes.c_long]
_m.mpfr_init2.argtypes = [_P, ctypes.c_long]
_m.mpfr_set_prec.argtypes = [_P, ctypes.c_long]
_m.mpfr_set_d.argtypes = [_P, ctypes.c_double, ctypes.c_int]
_m.mpfr_get_d.argtypes = [_P, ctypes.c_int]
_m.mpfr_get_d.restype = ctypes.c_double
_m.mpfr_subnormalize.argtypes = [_P, ctypes.c_int, ctypes.c_int]

_UNARY = ("exp", "log", "cos")
_BINARY = ("pow",)
for _name in _UNARY:
    getattr(_m, "mpfr_" + _name).argtypes = [_P, _P, ctypes.c_int]
for _name in _BINARY:
    getattr(_m, "mpfr_" + _name).argtypes = [_P, _P, _P, ctypes.c_int]

# Inputs are held at 53 bits (an f32 input is exact there too); the result's precision is the format's.
_a = _MPFR_T()
_b = _MPFR_T()
_r = _MPFR_T()
for _v in (_a, _b, _r):
    _m.mpfr_init2(ctypes.byref(_v), 53)

# (precision, emin, emax) of each format.
_F64 = (53, -1073, 1024)
_F32 = (24, -148, 128)

VERSION = _m.mpfr_get_version().decode()


def bits(x):
    return struct.unpack("<Q", struct.pack("<d", x))[0]


def from_bits(b):
    return struct.unpack("<d", struct.pack("<Q", b))[0]


def f32(x):
    """x rounded to binary32, nearest even (the value as a Python float: binary32 values are exact in binary64)."""
    return struct.unpack("<f", struct.pack("<f", x))[0]


def f32_bits(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def _call(fmt, name, args):
    prec, emin, emax = fmt
    _m.mpfr_set_emin(emin)
    _m.mpfr_set_emax(emax)
    _m.mpfr_set_prec(ctypes.byref(_r), prec)
    _m.mpfr_set_d(ctypes.byref(_a), args[0], _RNDN)
    if len(args) == 2:
        _m.mpfr_set_d(ctypes.byref(_b), args[1], _RNDN)
        t = getattr(_m, "mpfr_" + name)(ctypes.byref(_r), ctypes.byref(_a), ctypes.byref(_b), _RNDN)
    else:
        t = getattr(_m, "mpfr_" + name)(ctypes.byref(_r), ctypes.byref(_a), _RNDN)
    t = _m.mpfr_subnormalize(ctypes.byref(_r), t, _RNDN)
    out = _m.mpfr_get_d(ctypes.byref(_r), _RNDN)
    _m.mpfr_set_emin(_F64[1])
    _m.mpfr_set_emax(_F64[2])
    return out


def exp(x): return _call(_F64, "exp", (x,))
def log(x): return _call(_F64, "log", (x,))
def cos(x): return _call(_F64, "cos", (x,))
def pow(x, y): return _call(_F64, "pow", (x, y))


# binary32: the arguments must already be binary32 values (the f32 model rounds every operand it makes).
def expf(x): return _call(_F32, "exp", (f32(x),))
def logf(x): return _call(_F32, "log", (f32(x),))
def cosf(x): return _call(_F32, "cos", (f32(x),))
def powf(x, y): return _call(_F32, "pow", (f32(x), f32(y)))


def self_checks():
    # Exact ties, rounded to even (glibc 2.44's pow returns 121 here: kimiya port-parity.md §8).
    assert bits(pow(3 * 2.0 ** -215, 5)) == 122
    assert pow(0.5, 1075) == 0.0 and bits(pow(0.5, 1074)) == 1
    # Subnormal and overflow ends of exp.
    assert bits(exp(-745.1332191019411)) == 1 and exp(-745.2) == 0.0
    assert exp(709.78) < math.inf and exp(709.8) == math.inf
    # Specials (C99 Annex F, as glibc's).
    assert bits(log(1.0)) == 0 and math.isnan(log(-1.0)) and log(0.0) == -math.inf and log(math.inf) == math.inf
    assert exp(-math.inf) == 0.0 and bits(exp(-0.0)) == bits(1.0) and math.isnan(exp(math.nan))
    assert pow(-1.0, math.inf) == 1.0 and pow(math.nan, 0.0) == 1.0 and pow(1.0, math.nan) == 1.0
    assert bits(pow(-0.0, 3.0)) == bits(-0.0) and pow(-0.0, -1.0) == -math.inf and math.isnan(pow(-1.0, 0.5))
    assert cos(0.0) == 1.0 and bits(cos(-0.0)) == bits(1.0) and math.isnan(cos(math.inf)) and math.isnan(cos(math.nan))
    # cos near the zeros of the ramp's argument: cos(pi) is -1 exactly at binary64 (pi's double is below pi).
    assert cos(math.pi) == -1.0 and cos(math.pi / 2) == 6.123233995736766e-17
    # pow(x, 0.5) is sqrt(x) exactly (math.sqrt is correctly rounded).
    for x in (3.0, 10.0, 1e-300, 5e-324, 1.7976931348623157e308):
        assert pow(x, 0.5) == math.sqrt(x), x
    # Agrees with glibc where glibc is correctly rounded.
    assert exp(1.0) == math.e and log(10.0) == math.log(10.0) and log(2.0) == math.log(2.0)
    # binary32: the format's range and rounding.
    assert f32_bits(expf(0.0)) == 0x3F800000 and f32_bits(expf(1.0)) == 0x402DF854
    assert expf(88.8) == math.inf and expf(-104.0) == 0.0 and f32_bits(expf(-103.9)) == 1
    assert f32_bits(logf(2.0)) == 0x3F317218 and f32_bits(cosf(1.0)) == 0x3F0A5140
    # f32's exp of a tiny argument rounds to 1 - ulp(1)/2 or 1: the 60 fps decay of port plan §3.2.
    assert f32(expf(f32(-(1.0 / 60.0) / f32(30 * 86400.0)))) == 1.0


# ── the accuracy check ──

CR_FN = {"f64::exp": exp, "f64::ln": log, "f64::cos": cos, "f64::powf": pow}


def _f(tok):
    if not tok.startswith("f:") or len(tok) != 18:
        raise ValueError(f"expected an f: token, got {tok!r}")
    return from_bits(int(tok[2:], 16))


def _same(x, y):
    """Identical bits, or both NaN (a NaN's payload is not a rounding)."""
    return (math.isnan(x) and math.isnan(y)) or bits(x) == bits(y)


def check(root):
    """Every class-C math row: one call, its golden output exactly the correctly rounded value. A module's class C and
    T rows (a tick calling these primitives) come from gen.py's model on this binding; `gen.py --check` re-derives
    them, so here they are counted. A primitive (`f64::…`) with no model here refuses, so none is skipped."""
    golden = pathlib.Path(root) / "tests" / "golden"
    rows = bad = module_rows = 0
    for path in sorted(golden.glob("*.tsv")):
        for line in path.read_text().splitlines():
            if line.startswith("#"):
                continue
            fn, cls, ins, outs, _ = line.split("\t")
            if cls not in ("C", "T"):
                continue
            if fn not in CR_FN and not fn.startswith("f64::"):
                module_rows += 1
                continue
            if fn not in CR_FN:
                raise SystemExit(f"mpfr_ref: {path.name}: no model for class-{cls} fn {fn} (add it here)")
            args = [_f(t) for t in ins.split()]
            want = CR_FN[fn](*args)
            got = _f(outs.split()[0])
            rows += 1
            if not _same(want, got):
                bad += 1
                print(f"FAILED {path.name}: {fn}{tuple(args)} golden {got!r} != MPFR {want!r}")
    print(f"mpfr_ref --check: {rows} class C/T rows, {bad} failed (MPFR {VERSION}); {module_rows} module rows on "
          f"these primitives, re-derived by gen.py --check")
    return bad


def main(argv):
    self_checks()
    if len(argv) >= 2 and argv[1] == "--check":
        return 1 if check(argv[2] if len(argv) > 2 else ".") else 0
    print(f"mpfr_ref: self-checks pass (MPFR {VERSION})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
