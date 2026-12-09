"""Rust's text forms of a value, modelled in Python: serde_json's and Display's f64 text, and Debug's rendering of
mastishk's types (`{:?}` and `{:#?}`), for the golden rows of the JSON and Debug writers.

These model the text mastishk writes, which serde_json and Rust's Debug wrote for 1.3.0. They read no Rust:
`debug_xcheck.py` and `json_xcheck.py` compare them with recordings that rustc and serde_json made for siblings.
Until 2.0.1 this was rustsrc.py, whose readers parsed the 1.3.0 source for the generators (rasayan 2.0.1's
validate.py, extended); 2.0.1 froze the values they read into spec_values.py and removed the readers (audit T7).
"""
import math
import pathlib
import re
import struct

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]

# D12: the four f32::EPSILON guards keep 1.3.0's value.
GUARD_EPSILON = 2.0 ** -23


def bits(x):
    return struct.unpack("<Q", struct.pack("<d", x))[0]


# ── Rust's f64 text: serde_json's and Display's (rasayan's validate.py) ──

def shortest(x):
    """(digits, k) of |x| > 0: the shortest round-trip digits (no leading or trailing zeros) and the decimal exponent
    of the first one; ties to even (repr)."""
    r = repr(abs(x))
    m, _, e = r.partition("e")
    e = int(e) if e else 0
    ip, _, fp = m.partition(".")
    if fp == "0":
        fp = ""
    digits = (ip + fp).lstrip("0")
    k = e + len(ip.lstrip("0") or "") - 1 if ip.lstrip("0") else e - (len(fp) - len(fp.lstrip("0"))) - 1
    return digits.rstrip("0") or "0", k


def positional(d, k, int_suffix):
    if k >= len(d) - 1:
        return d + "0" * (k - len(d) + 1) + (".0" if int_suffix else "")
    if k >= 0:
        return d[: k + 1] + "." + d[k + 1:]
    return "0." + "0" * (-k - 1) + d


def positional_literal(x):
    """A positional decimal (no exponent) whose correctly rounded parse is exactly x: for the generated data files,
    since Cyrius has no exponent literals."""
    if x != x or math.isinf(x):
        raise ValueError("not a finite literal")
    if x == 0:
        return "-0.0" if math.copysign(1.0, x) < 0 else "0.0"
    d, k = shortest(x)
    lit = ("-" if x < 0 else "") + positional(d, k, True)
    if bits(float(lit)) != bits(x):
        raise ValueError(f"{lit} does not round-trip")
    return lit


def display_digits(x):
    """shortest(), with an exact tie rounded up (in magnitude), as core's Display rounds it."""
    from fractions import Fraction
    d, k = shortest(x)
    q = k - len(d) + 1  # the unit of the last digit is 10^q
    X = abs(Fraction(x))
    c = Fraction(int(d)) * Fraction(10) ** q
    half = Fraction(1, 2) * Fraction(10) ** q
    if X - c == -half or X - c == half:
        other = 2 * X - c
        if other > c and float(other) == abs(x):
            up = int(d) + 1
            s = str(up)
            if len(s) > len(d):
                return s.rstrip("0"), k + 1
            return s.rstrip("0"), k
    return d, k


def json_f64(x):
    """serde_json 1.0.154's text of an f64 (zmij: the shortest digits, ties to even, as Python's repr): positional
    while the decimal exponent is in −5..=15, with `.0` on an integer; otherwise `d.ddde±x`; `null` for NaN and ±∞."""
    if math.isnan(x) or math.isinf(x):
        return "null"
    sign = "-" if math.copysign(1.0, x) < 0 else ""
    if x == 0:
        return sign + "0.0"
    d, k = shortest(x)
    if -5 <= k <= 15:
        return sign + positional(d, k, True)
    mant = d[0] + ("." + d[1:] if len(d) > 1 else "")
    return f"{sign}{mant}e{'+' if k > 0 else '-'}{abs(k)}"


def display_f64(x):
    """Rust's `{}` of an f64: always positional, no `.0`; NaN, inf, -inf; an exact tie rounds up."""
    if math.isnan(x):
        return "NaN"
    if math.isinf(x):
        return "inf" if x > 0 else "-inf"
    sign = "-" if math.copysign(1.0, x) < 0 else ""
    if x == 0:
        return sign + "0"
    d, k = display_digits(x)
    return sign + positional(d, k, False)


# ── text: Rust's Display and Debug of a String (M1 part 1) ──

STR_DEBUG_DATA = ROOT / "src" / "str_debug_data.cyr"
_ESC = None


def str_debug_escapes():
    """[(lo, hi)]: the code points rustc's `<str as Debug>` writes as `\\u{…}`, rustc 1.99.1's own set (Unicode
    17.0.0) as pravash recorded it, read from the vendored src/str_debug_data.cyr (scripts/vendor_str_debug.py).
    Since 2.0.2 the ranges are a `const` string literal: little-endian 64-bit words, every byte a `\\xHH` escape."""
    global _ESC
    if _ESC is None:
        text = STR_DEBUG_DATA.read_text()
        n = int(re.search(r"const _MSK_STR_DEBUG_RANGES = (\d+);", text).group(1))
        lit = re.search(r'^const _MSK_STR_DEBUG_ESC = "((?:\\x[0-9A-F]{2})*)";', text, re.M)
        if lit is None:
            raise SystemExit(f"textform: {STR_DEBUG_DATA.name} holds no `const _MSK_STR_DEBUG_ESC` literal")
        raw = bytes.fromhex(lit.group(1).replace("\\x", ""))
        words = [int.from_bytes(raw[k:k + 8], "little") for k in range(0, len(raw), 8)]
        if len(words) != 2 * n:
            raise SystemExit(f"textform: {STR_DEBUG_DATA.name} holds {len(words)} words for {n} ranges")
        _ESC = list(zip(words[0::2], words[1::2]))
    return _ESC


def debug_escapes(cp):
    """1 when rustc writes code point cp as `\\u{…}` in a str's Debug text (the named escapes aside)."""
    import bisect
    ranges = str_debug_escapes()
    k = bisect.bisect_right([lo for lo, _ in ranges], cp) - 1
    return k >= 0 and ranges[k][0] <= cp <= ranges[k][1]


def from_utf8_lossy(raw):
    """Rust's `String::from_utf8_lossy`: each maximal ill-formed subpart becomes one U+FFFD (Unicode's recommended
    substitution, which Python's "replace" handler also follows)."""
    return raw.decode("utf-8", "replace")


def debug_str(text):
    """Rust's `{:?}` of a str (core::fmt `impl Debug for str`): quoted; `\\0 \\t \\r \\n \\\\ \\"` escaped by name;
    a char rustc escapes (debug_escapes: its grapheme extenders and the chars its is_printable rejects) as `\\u{hex}`
    (lowercase hex, no leading zeros); any other as itself, the single quote included."""
    named = {"\0": "\\0", "\t": "\\t", "\r": "\\r", "\n": "\\n", "\\": "\\\\", '"': '\\"'}
    out = ['"']
    for ch in text:
        cp = ord(ch)
        if ch in named:
            out.append(named[ch])
        elif debug_escapes(cp):
            out.append(f"\\u{{{cp:x}}}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


# ── Rust's derived Debug (M1 part 3b) ──

def debug_f64(x):
    """Rust's `{:?}` of an f64 (core's `float_to_general_debug`): NaN, inf, -inf; the shortest digits (an exact tie
    rounds up, as Display's), in exponent form `d.ddde<k>` when x is not 0 and |x| < 1e-4 or |x| >= 1e16, else
    positionally with `.0` on an integer. A negative zero is `-0.0`."""
    if math.isnan(x):
        return "NaN"
    sign = "-" if math.copysign(1.0, x) < 0 else ""
    if math.isinf(x):
        return sign + "inf"
    if x == 0:
        return sign + "0.0"
    d, k = display_digits(x)
    ax = abs(x)
    if ax < 1e-4 or ax >= 1e16:
        mant = d[0] + ("." + d[1:] if len(d) > 1 else "")
        return f"{sign}{mant}e{k}"
    return sign + positional(d, k, True)


def _pad(text):
    """core::fmt's PadAdapter: four spaces at the start of every line written through it."""
    return "".join("    " + line for line in text.splitlines(keepends=True))


def debug_render(v, alt):
    """Rust's derived `{:?}` (alt False) or `{:#?}` (alt True) of a value described as a tuple:
    ("f64", x), ("int", n), ("bool", b), ("str", text), ("unit", name), ("struct", name, [(field, value)]),
    ("tuple", name, [value]) (a tuple struct or variant, `Some` included), ("list", [value]). Written the way
    core::fmt's DebugStruct, DebugTuple and DebugList write, nesting through the PadAdapter."""
    kind = v[0]
    if kind == "f64":
        return debug_f64(v[1])
    if kind == "int":
        return str(v[1])
    if kind == "bool":
        return "true" if v[1] else "false"
    if kind == "str":
        return debug_str(v[1])
    if kind == "unit":
        return v[1]
    if kind == "struct":
        name, fields = v[1], v[2]
        if not fields:
            return name
        if alt:
            return name + " {\n" + "".join(_pad(f"{k}: {debug_render(x, alt)},\n") for k, x in fields) + "}"
        return name + " { " + ", ".join(f"{k}: {debug_render(x, alt)}" for k, x in fields) + " }"
    if kind == "tuple":
        name, items = v[1], v[2]
        if not items:
            return name
        if alt:
            return name + "(\n" + "".join(_pad(debug_render(x, alt) + ",\n") for x in items) + ")"
        return name + "(" + ", ".join(debug_render(x, alt) for x in items) + ")"
    if kind == "list":
        items = v[1]
        if alt and items:
            return "[\n" + "".join(_pad(debug_render(x, alt) + ",\n") for x in items) + "]"
        return "[" + ", ".join(debug_render(x, alt) for x in items) + "]"
    raise ValueError(f"debug_render: {kind}")
