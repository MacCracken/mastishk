"""The functional spec, read as text: mastishk 1.3.0's Rust source (rust-old/src), parsed for the generators.

Nothing here compiles or runs Rust (ADR 001). The readers are rasayan 2.0.1's (scripts/oracle/validate.py:
library_part, strip_comments, matching, scan_items, eval_const, block, fn_body, struct_fields, default_fields,
shortest, positional, json_f64, display_f64), extended for mastishk's spec:

- the spec is f32. Under D1 (ADR 005) the port is f64, so a constant's value is its initializer evaluated in
  binary64: a literal is the nearest f64 of its decimal text, never rounded through f32 first, and arithmetic between
  constants is binary64, left to right;
- `_f32` / `_f64` suffixes, tuples of scalars, and `f32::EPSILON` (kept as 2^-23, D12) are understood.

rustfmt's layout is assumed (the readers are regular expressions over it), and every reader fails loudly on a shape
it does not model, so a change in the spec cannot pass silently.
"""
import ast
import math
import pathlib
import re
import struct

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SPEC = ROOT / "rust-old" / "src"

# D12: the four f32::EPSILON guards keep 1.3.0's value.
GUARD_EPSILON = 2.0 ** -23


def bits(x):
    return struct.unpack("<Q", struct.pack("<d", x))[0]


def modules():
    """The spec's library modules, in file order (lib.rs is wiring, not a module)."""
    return sorted(p.stem for p in SPEC.glob("*.rs") if p.stem != "lib")


def rust_text(module):
    return (SPEC / f"{module}.rs").read_text()


def library_part(text):
    """A Rust source file up to its first `#[cfg(test)]` line (mastishk's tests sit at the end of each file)."""
    at = text.find("\n#[cfg(test)]")
    return text if at < 0 else text[: at + 1]


def strip_comments(src):
    """The source with every `//` comment removed (strings and char literals kept intact)."""
    out = []
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c == '"':
            j = i + 1
            while src[j] != '"':
                j += 2 if src[j] == "\\" else 1
            out.append(src[i : j + 1])
            i = j + 1
        elif c == "'" and i + 2 < n and (src[i + 1] == "\\" or src[i + 2] == "'"):
            j = src.index("'", i + 3) if src[i + 1] == "\\" else i + 2
            out.append(src[i : j + 1])
            i = j + 1
        elif src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
        else:
            out.append(c)
            i += 1
    return "".join(out)


def module_src(module):
    """A module's comment-free library part."""
    return strip_comments(library_part(rust_text(module)))


def matching(text, at):
    """The index of the bracket closing the one at `at`, skipping string literals."""
    depth, i = 0, at
    while i < len(text):
        c = text[i]
        if c == '"':
            i += 1
            while text[i] != '"':
                i += 2 if text[i] == "\\" else 1
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError("unbalanced bracket")


ITEM = re.compile(r"^( *)(pub(?:\(crate\))? )?(const|static) (?:mut )?(\w+): ", re.M)
FN_LINE = re.compile(r"^( *)(?:pub(?:\(crate\))? )?(?:const )?fn (\w+)")


def scan_items(module, src):
    """Every const / static item of a module's comment-free library part: path, type, initializer.

    A fn-local item's path names its fn (found by rustfmt's indentation, walking out from the item to the first `fn`
    line); an item inside an `impl` names the impl's type. A second item of the same path gets `#2`.
    """
    lines = src.split("\n")
    items, seen = [], {}
    for m in ITEM.finditer(src):
        indent, name = len(m.group(1)), m.group(4)
        if name == "fn":
            continue
        i, depth = m.end(), 0
        while not (depth == 0 and src[i] == "="):
            depth += src[i] in "([<"
            depth -= src[i] in ")]>"
            i += 1
        ty = " ".join(src[m.end() : i].split())
        j, depth = i + 1, 0
        while not (depth == 0 and src[j] == ";"):
            if src[j] == '"':
                j += 1
                while src[j] != '"':
                    j += 2 if src[j] == "\\" else 1
            depth += src[j] in "([{"
            depth -= src[j] in ")]}"
            j += 1
        expr = " ".join(src[i + 1 : j].split())
        line_no = src.count("\n", 0, m.start())
        func, owner, level, k = None, None, indent, line_no
        while level > 0 and func is None:
            k -= 1
            while k >= 0 and (not lines[k].strip() or len(lines[k]) - len(lines[k].lstrip()) >= level):
                k -= 1
            if k < 0:
                break
            level = len(lines[k]) - len(lines[k].lstrip())
            h = k
            while lines[h].strip().startswith((")", "{", "where")):  # a multi-line signature
                h -= 1
                while len(lines[h]) - len(lines[h].lstrip()) != level:
                    h -= 1
            fm = FN_LINE.match(lines[h])
            if fm:
                func = fm.group(2)
            else:
                im = re.match(r" *impl(?:<[^>]*>)? (?:\w+ for )?(\w+)", lines[h])
                if im:
                    owner = im.group(1)
                    break
                if re.match(r" *(pub )?(mod|trait)\b", lines[h]):
                    break
        scope = func or owner
        base = f"{module}::{scope}::{name}" if scope else f"{module}::{name}"
        seen[base] = seen.get(base, 0) + 1
        path = base if seen[base] == 1 else f"{base}#{seen[base]}"
        items.append({"path": path, "name": name, "ty": ty, "expr": expr, "pub": m.group(2) == "pub ",
                      "static": m.group(3) == "static", "fn": func, "impl": owner, "line": line_no + 1})
    return items


def eval_const(expr, env):
    """An initializer of literals, names of other consts, unary minus, `* / + -` and tuples, evaluated in binary64
    (Python floats) left to right, as Rust's const evaluation does in the port's type (D1: f64)."""
    text = re.sub(r"(\d)_(f32|f64|u64|usize|u32|i32|i64|u8)\b", r"\1", expr)
    text = re.sub(r"(?<=\d)(f32|f64|u64|usize|u32|i32|i64|u8)\b", "", text)
    text = text.replace("f32::EPSILON", repr(GUARD_EPSILON))
    if re.search(r"[A-Za-z_]+::", text):
        raise ValueError(f"`{expr}` names a path this reader does not model")
    tree = ast.parse(text, mode="eval")

    def ev(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.Tuple):
            return tuple(ev(e) for e in node.elts)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -ev(node.operand)
        if isinstance(node, ast.BinOp) and type(node.op) in (ast.Add, ast.Sub, ast.Mult, ast.Div):
            a, b = ev(node.left), ev(node.right)
            if type(a) is not type(b):
                raise ValueError(f"mixed types in {expr}")
            if isinstance(node.op, ast.Add):
                return a + b
            if isinstance(node.op, ast.Sub):
                return a - b
            if isinstance(node.op, ast.Mult):
                return a * b
            if isinstance(a, int):
                raise ValueError(f"integer division in {expr}")
            return a / b
        if isinstance(node, ast.Name):
            return env(node.id)
        raise ValueError(f"`{expr}` is not an expression modelled here")

    return ev(tree.body)


def module_env(items):
    """Name resolution for a module's top-level consts (a fn-local const resolves through its own fn's items)."""
    top = {it["name"]: it for it in items if it["fn"] is None}

    def env(name):
        if name not in top:
            raise ValueError(f"no top-level const {name}")
        return eval_const(top[name]["expr"], env)

    return env


INT_TYPES = ("usize", "u64", "u32", "u8", "i32", "i64")
FLOAT_TYPES = ("f32", "f64")


def scalar_value(item, env):
    """A scalar or tuple item's value under D1: floats for f32/f64 (evaluated in binary64), ints for integer types."""
    v = eval_const(item["expr"], env)
    ty = item["ty"]
    if ty in FLOAT_TYPES:
        if isinstance(v, int) and not isinstance(v, bool):
            raise ValueError(f"{item['path']}: an integer literal in a float const")
        return float(v)
    if ty in INT_TYPES and isinstance(v, int):
        return v
    m = re.fullmatch(r"\((.*)\)", ty)
    if m and isinstance(v, tuple):
        parts = [p.strip() for p in m.group(1).split(",")]
        if len(parts) == len(v) and all(p in FLOAT_TYPES for p in parts):
            return tuple(float(x) for x in v)
    raise ValueError(f"{item['path']}: {ty} = {v!r} is not a scalar this reader models")


def block(src, head):
    """The bracketed initializer that follows `head` (a regex) in the source."""
    m = re.search(head, src)
    if not m:
        raise ValueError(f"no `{head}` in the source")
    at = m.end() - 1
    return src[at : matching(src, at) + 1]


def fn_body(src, name):
    m = re.search(rf"\bfn {name}\b[^{{]*\{{", src)
    if not m:
        raise ValueError(f"no fn {name}")
    return src[m.end() - 1 : matching(src, m.end() - 1) + 1]


def struct_fields(body):
    """`field: value` pairs of a struct literal's body, values as text (commas inside brackets kept)."""
    out, depth, cur = [], 0, ""
    for c in body.strip()[1:-1] + ",":
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if c == "," and depth == 0:
            if cur.strip():
                f, v = cur.split(":", 1)
                out.append((f.strip(), " ".join(v.split())))
            cur = ""
        else:
            cur += c
    return out


def struct_names(src, ty):
    """A struct's field names in declaration order (pub or private), attributes skipped."""
    body = block(src, rf"pub struct {ty}\b[^{{;]*\{{")
    return re.findall(r"^\s*(?:pub(?:\(crate\))? )?(\w+):", body[1:-1], re.M)


def default_fields(src, ty, names):
    """The `Self { … }` literal of `impl Default for <ty>`'s fn default, as (field, value text) pairs."""
    imp = block(src, rf"impl Default for {ty} \{{")
    g = struct_fields(block(fn_body(imp, "default")[1:], r"Self \{"))
    if [k for k, _ in g] != names:
        raise ValueError(f"{ty}::default fields {[k for k, _ in g]} != {names}")
    return g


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

UCD_GRAPHEME_EXTEND = HERE / "ucd" / "GraphemeExtend-17.0.0.txt"
# General categories Rust's `is_printable` treats as unprintable (library/core/src/unicode/printable.py: Zs Zl Zp Cc
# Cf Cs Co Cn, but not U+0020 SPACE). Python's `str.isprintable` once used the same set; it is spelled out here so a
# change in Python's definition cannot move a row.
UNPRINTABLE = frozenset(("Zs", "Zl", "Zp", "Cc", "Cf", "Cs", "Co", "Cn"))


def grapheme_extend_ranges():
    """[(first, last, category)] of Unicode 17.0.0's Grapheme_Extend (Me + Mn + Other_Grapheme_Extend), read from the
    committed extract of DerivedCoreProperties.txt, in file order (ascending)."""
    out = []
    for line in UCD_GRAPHEME_EXTEND.read_text(encoding="utf-8").splitlines():
        m = re.match(r"([0-9A-F]{4,6})(?:\.\.([0-9A-F]{4,6}))?\s*; Grapheme_Extend # (\w\w)", line)
        if m:
            lo = int(m.group(1), 16)
            out.append((lo, int(m.group(2), 16) if m.group(2) else lo, m.group(3)))
    if len(out) != 419 or sum(b - a + 1 for a, b, _ in out) != 2232:
        raise SystemExit(f"rustsrc: {UCD_GRAPHEME_EXTEND.name} is not the 17.0.0 extract (419 ranges, 2232 points)")
    return out


_GE = None


def is_grapheme_extended(cp):
    global _GE
    if _GE is None:
        _GE = [(a, b) for a, b, _ in grapheme_extend_ranges()]
    return any(a <= cp <= b for a, b in _GE)


def is_printable(ch):
    """Rust's `core::unicode::printable::is_printable`: by general category (UNPRINTABLE), with U+0020 printable."""
    import unicodedata
    return ch == " " or unicodedata.category(ch) not in UNPRINTABLE


def from_utf8_lossy(raw):
    """Rust's `String::from_utf8_lossy`: each maximal ill-formed subpart becomes one U+FFFD (Unicode's recommended
    substitution, which Python's "replace" handler also follows)."""
    return raw.decode("utf-8", "replace")


def debug_str(text):
    """Rust's `{:?}` of a str (core::fmt `impl Debug for str`): quoted; `\\0 \\t \\r \\n \\\\ \\"` escaped; then per
    char, `char::escape_debug_ext` with grapheme-extended escaping on and the single quote left alone: a
    Grapheme_Extend char as `\\u{hex}`, a printable one as itself, anything else as `\\u{hex}` (lowercase hex, no
    leading zeros)."""
    named = {"\0": "\\0", "\t": "\\t", "\r": "\\r", "\n": "\\n", "\\": "\\\\", '"': '\\"'}
    out = ['"']
    for ch in text:
        cp = ord(ch)
        if ch in named:
            out.append(named[ch])
        elif is_grapheme_extended(cp):
            out.append(f"\\u{{{cp:x}}}")
        elif is_printable(ch):
            out.append(ch)
        else:
            out.append(f"\\u{{{cp:x}}}")
    out.append('"')
    return "".join(out)
