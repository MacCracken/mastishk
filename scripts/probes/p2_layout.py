"""Probe 2's generator: BrainState's type tree, read from rust-old/src as text, as Cyrius structs under D1's mapping,
so the probe measures the real shape: its size, a by-value copy, and a walk through a pointer. Nothing here runs Rust.

    python3 -I -B scripts/probes/p2_layout.py build/probes/p2_layout.cyr   # writes the structs; prints the summary

The mapping (an upper bound for the port, which may pack bools and small enums tighter):
- f32 / f64 → f64; integer types → i64; bool → i64 (8-aligned); an enum → i64;
- [f32; N] / [f64; N] → N f64 fields (no array fields in Cyrius: ADR 002 row 13);
- (f32, f32, …) → one f64 per element; Option<T> → T's lowering and an i64 presence word;
- Vec<T>, BinaryHeap<T> → a (pointer, length, capacity) triple, 24 bytes (D8: the elements live outside);
- a struct → its own P2_<Type>, nested inline, declared before its user.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "oracle"))
import rustsrc as rs  # noqa: E402

FLOATS = {"f32", "f64"}
INTS = {"u8", "u16", "u32", "u64", "usize", "i8", "i16", "i32", "i64"}


def all_items():
    """{name: ("struct", body text) | ("enum", None)} over the spec's library code."""
    out = {}
    for mod in rs.modules():
        src = rs.module_src(mod)
        for m in re.finditer(r"(?:pub(?:\(crate\))? )?struct (\w+)\b[^{;]*\{", src):
            body = rs.block(src[m.start():], r"struct \w+\b[^{;]*\{")
            out[m.group(1)] = ("struct", body)
        for m in re.finditer(r"(?:pub(?:\(crate\))? )?enum (\w+)\b", src):
            out.setdefault(m.group(1), ("enum", None))
    return out


def fields(body):
    """(name, type text) of a struct body, attributes and visibility dropped."""
    inner = body.strip()[1:-1]
    out, depth, cur = [], 0, ""
    for c in inner + ",":
        if c in "<([":
            depth += 1
        elif c in ">)]":
            depth -= 1
        if c == "," and depth == 0:
            t = re.sub(r"#\[[^\]]*\]", "", cur).strip()
            t = re.sub(r"^pub(?:\(crate\))? ", "", t)
            if t:
                name, ty = t.split(":", 1)
                out.append((name.strip(), " ".join(ty.split())))
            cur = ""
        else:
            cur += c
    return out


def main(path):
    items = all_items()
    consts = {}
    for mod in rs.modules():
        src = rs.module_src(mod)
        its = rs.scan_items(mod, src)
        env = rs.module_env(its)
        for it in its:
            if it["fn"] is None:
                try:
                    consts[it["name"]] = rs.scalar_value(it, env)
                except ValueError:
                    pass
    emitted, order, sizes, leaves, offsets = set(), [], {}, {}, {}
    counts = {"f64": 0, "i64": 0, "buffers": 0}

    def word(name, kind):
        return f"    {name}: {kind};"

    def lower(ty):
        """[(suffix, cyrius type, bytes)] for one Rust field type."""
        ty = re.sub(r"^(crate::)?(\w+::)*", "", ty) if "<" not in ty else ty
        if ty in FLOATS:
            counts["f64"] += 1
            return [("", "f64", 8)]
        if ty in INTS or ty == "bool":
            counts["i64"] += 1
            return [("", "i64", 8)]
        m = re.fullmatch(r"\[(f32|f64); (\w+)\]", ty)
        if m:
            n = int(m.group(2)) if m.group(2).isdigit() else consts[m.group(2)]
            counts["f64"] += n
            return [(f"_{k}", "f64", 8) for k in range(n)]
        m = re.fullmatch(r"\((.*)\)", ty)
        if m:
            parts = [p.strip() for p in m.group(1).split(",")]
            if all(p in FLOATS for p in parts):
                counts["f64"] += len(parts)
                return [(f"_{k}", "f64", 8) for k in range(len(parts))]
        m = re.fullmatch(r"Option<(.*)>", ty)
        if m:
            counts["i64"] += 1
            return lower(m.group(1)) + [("_has", "i64", 8)]
        if re.fullmatch(r"(Vec|BinaryHeap)<.*>", ty):
            counts["buffers"] += 1
            return [("_ptr", "i64", 8), ("_len", "i64", 8), ("_cap", "i64", 8)]
        base = re.sub(r"^(crate::)?(\w+::)*", "", ty)
        if base in items and items[base][0] == "enum":
            counts["i64"] += 1
            return [("", "i64", 8)]
        if base in items and items[base][0] == "struct":
            emit(base)
            return [("", f"P2_{base}", sizes[base])]
        raise SystemExit(f"p2_layout: no mapping for `{ty}`")

    def emit(name):
        if name in emitted:
            return
        emitted.add(name)
        lines, size, lv, offs = [], 0, [], {}
        for fname, fty in fields(items[name][1]):
            for suffix, cty, nbytes in lower(fty):
                lines.append(word(fname + suffix, cty))
                offs[fname + suffix] = size
                size += nbytes
                if cty == "f64":
                    lv.append("0.0")
                elif cty == "i64":
                    lv.append("0")
                else:
                    lv += leaves[cty[3:]]
        sizes[name] = size
        leaves[name] = lv
        offsets[name] = offs
        order.append(f"struct P2_{name} {{\n" + "\n".join(lines) + "\n}\n")

    emit("BrainState")
    total = sizes["BrainState"]
    words = total // 8
    head = ("# GENERATED by scripts/probes/p2_layout.py from rust-old/src (read as text). Do not edit.\n"
            f"# BrainState under D1's mapping: {len(order)} struct types, {total} bytes ({words} words). Across the "
            f"distinct struct declarations:\n# {counts['f64']} f64 fields, {counts['i64']} integer / bool / enum "
            f"words, {counts['buffers']} buffers (a type used twice is counted once).\n\n")
    lv = leaves["BrainState"]
    if len(lv) != words:
        raise SystemExit("p2_layout: the zero literal's leaves do not cover the words")
    lit, line = [], "    "
    for x in lv:
        piece = x + ", "
        if len(line) + len(piece) > 118:
            lit.append(line.rstrip())
            line = "    "
        line += piece
    lit.append(line.rstrip().rstrip(","))
    off_applied = offsets["BrainState"]["pharmacology"] + offsets["PharmacologyState"]["applied"]
    text = head + "\n".join(order) + (
        f"\n#assert sizeof(P2_BrainState) == {total}, \"P2_BrainState: {total} bytes\";\n"
        f"var P2_WORDS = {words};\n"
        "# The byte offset of pharmacology.applied (the drug-effect ledger) in a BrainState: a field's address is not\n"
        "# taken at 6.7.18, so the port reaches a nested value by its offset (rasayan's ADR 0002 row 15).\n"
        f"var P2_OFF_APPLIED = {off_applied};\n"
        "# A zeroed BrainState, flattened to its leaves (a struct local needs an initial value).\n"
        "var P2_ZERO: P2_BrainState = P2_BrainState {\n" + "\n".join(lit) + "\n};\n")
    pathlib.Path(path).write_text(text)
    print(f"p2_layout: BrainState {total} bytes ({words} words) in {len(order)} struct types; per distinct "
          f"declaration: f64 {counts['f64']}, integer/bool/enum {counts['i64']}, buffers {counts['buffers']}")


if __name__ == "__main__":
    main(sys.argv[1])
