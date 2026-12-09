"""Vendors kimiya's correctly rounded f64 primitives into src/crmath_data.cyr and src/crmath.cyr (ledger L2).

Port plan §8.1 and ADR 003: every transcendental mastishk computes (exp, ln, pow, cos) goes through a correctly
rounded function, and ganita has no correctly rounded tier (ledger L2). kimiya 2.0.2 has them two-phase (Ziv) on
MPFR-generated tables, from + − × ÷, `f64_sqrt` and integer bit operations only, so they give the same bits on every
target. The `_fast` and `_acc` entry points come too: the dense MPFR sweep forces each path, as rasayan's and
pramana's cr_verify do.

This is pramana's scripts/vendor_crmath.py (itself after soorat's), with mastishk's roots and prefix. It copies the
dependency closure of ROOTS (functions with their doc comments, and the tables of src/mathx_data.cyr they read) in
kimiya's source order, from kimiya's git tag VERSION (not its working tree), renaming `_km_` → `_msk_km_` and `_KM_` →
`_MSK_KM_` so nothing collides with a consumer that includes kimiya, rasayan or pramana too. Usage, from the repo root:

    python3 -I -B scripts/vendor_crmath.py .            # write src/crmath_data.cyr and src/crmath.cyr from ../kimiya
    python3 -I -B scripts/vendor_crmath.py . --check    # exit 1 when either differs from what ../kimiya gives

Without ../kimiya (CI checks out mastishk alone), `--check` reports "unverified" and exits 0. Stdlib only.
"""

import os
import re
import subprocess
import sys

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ".")
CHECK = "--check" in sys.argv
KIMIYA = os.path.join(os.path.dirname(ROOT), "kimiya")
VERSION = "2.0.2"
ROOTS = [
    # the primitives mastishk's library calls (port plan §8.1: Rust's f32 exp, ln, powf and cos, ported to f64)
    "_km_cr_exp", "_km_cr_ln", "_km_cr_pow", "_km_cr_cos",
    # their fast and accurate paths, which scripts/oracle/cr_verify.py forces separately
    "_km_cr_exp_fast", "_km_cr_exp_acc", "_km_cr_ln_fast", "_km_cr_ln_acc", "_km_cr_pow_fast", "_km_cr_pow_acc",
    "_km_cr_cos_fast", "_km_cr_cos_acc",
]
OUT_DATA = os.path.join(ROOT, "src", "crmath_data.cyr")
OUT_FNS = os.path.join(ROOT, "src", "crmath.cyr")


def items(text, kind):
    """{name: (start, end)} of the top-level `fn`, `var` or `const` items of text, each starting at its doc
    comment."""
    out = {}
    lines = text.split("\n")
    offs = [0]
    for ln in lines:
        offs.append(offs[-1] + len(ln) + 1)
    pat = re.compile({"fn": r"^fn (\w+)\(", "var": r"^var (\w+)", "const": r"^const (\w+)"}[kind])
    for i, ln in enumerate(lines):
        m = pat.match(ln)
        if not m:
            continue
        j = i
        while j > 0 and lines[j - 1].startswith("#"):
            j -= 1
        k = i
        if kind == "fn":
            while lines[k] != "}":
                k += 1
        elif "{" in ln and "}" not in ln:
            while not lines[k].startswith("}"):
                k += 1
        out[m.group(1)] = (offs[j], offs[k + 1])
    return out


def git_show(path):
    return subprocess.run(["git", "-C", KIMIYA, "show", f"{VERSION}:{path}"], capture_output=True, text=True,
                          check=True).stdout


def rename(text):
    """kimiya's names to mastishk's. The prefix is 4 characters longer, so a comment line it pushes past 120 columns is
    wrapped at its last space before them (lint's limit); nothing else changes."""
    text = re.sub(r"\b_km_", "_msk_km_", text)
    text = re.sub(r"\b_KM_", "_MSK_KM_", text)
    out = []
    for line in text.split("\n"):
        stripped = line.lstrip()
        if len(line) <= 120 or not stripped.startswith("#"):
            out.append(line)
            continue
        lead = line[: len(line) - len(stripped)] + "# "
        cut = line.rfind(" ", 0, 121)
        out.append(line[:cut])
        out.append(lead + line[cut + 1:])
    return "\n".join(out)


def main():
    if not os.path.isdir(os.path.join(KIMIYA, ".git")):
        if CHECK:
            print("vendor_crmath: unverified (../kimiya is not checked out)")
            return 0
        print("vendor_crmath: ../kimiya not found", file=sys.stderr)
        return 1
    try:
        src = git_show("src/mathx.cyr")
        data = git_show("src/mathx_data.cyr")
        commit = subprocess.run(["git", "-C", KIMIYA, "rev-parse", "--short", VERSION], capture_output=True,
                                text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"vendor_crmath: can't read kimiya's tag {VERSION}: {e}", file=sys.stderr)
        return 1
    fns = items(src, "fn")
    # The data file's `var` items (the scalars) and, since kimiya 2.0.2, its `const` items (the ten tables, each a
    # string literal): every const line is copied byte for byte and only its name renamed, so the literal is
    # kimiya's and a program that links several vendors' copies stores the bytes once (kimiya CHANGELOG 2.0.2,
    # Migration step 1; docs/architecture/001-vendored-mathx.md, "The tables").
    dvars = {**items(data, "var"), **items(data, "const")}
    consts = items(src, "const")  # mathx.cyr's own compile-time constants (`_KM_INF`), copied with the functions
    missing = [r for r in ROOTS if r not in fns]
    if missing:
        print(f"vendor_crmath: kimiya {VERSION} has no {', '.join(missing)}", file=sys.stderr)
        return 1
    seen, need, cneed, stack = set(), set(), set(), list(ROOTS)
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        a, b = fns[name]
        body = src[src.index("fn " + name + "(", a):b]
        for ref in re.findall(r"\b(_[kK][mM]_\w+)\b", body):
            if ref in fns and ref not in seen:
                stack.append(ref)
            elif ref in dvars:
                need.add(ref)
            elif ref in consts:
                cneed.add(ref)
    order_fns = sorted(seen, key=lambda n: fns[n][0])
    order_vars = sorted(need, key=lambda n: dvars[n][0])
    tables = items(data, "const")
    n_tables = sum(1 for n in order_vars if n in tables)
    # Byte for byte: each table's line, renamed, differs from kimiya's in its name alone, or a second stored copy of
    # the bytes would appear in a program that links another vendor's copy.
    for n in order_vars:
        if n in tables:
            a, b = tables[n]
            line = data[a:b].rstrip("\n").split("\n")[-1]
            if rename(line) != line.replace(n, "_MSK" + n, 1) or not line.startswith(f"const {n} = \""):
                print(f"vendor_crmath: the line of {n} would not be copied byte for byte", file=sys.stderr)
                return 1
    order_consts = sorted(cneed, key=lambda n: consts[n][0])
    origin = f"kimiya {VERSION} (tag {VERSION}, {commit})"
    data_head = [
        "# crmath_data.cyr — the tables of mastishk's correctly rounded primitives, vendored from",
        f"# {origin} src/mathx_data.cyr, where they are generated from MPFR 4.2.2.",
        "# GENERATED by scripts/vendor_crmath.py: do not edit. Regenerate: python3 -I -B scripts/vendor_crmath.py .",
        "# (--check verifies it against ../kimiya)",
        "#",
        f"# The {n_tables} tables and {len(order_vars) - n_tables} scalars src/crmath.cyr reads, renamed `_KM_` → "
        "`_MSK_KM_`. kimiya is",
        "# GPL-3.0-only, as mastishk is. Since kimiya 2.0.2 each table is a `const` string literal, its line copied",
        "# byte for byte with only the name renamed: little-endian 64-bit words, word i = load64(NAME + 8·i), and no",
        "# `&` (a const has no storage). The compiler counts no string literal as static data and stores identical",
        "# literals once, so this copy, kimiya's and every other vendor's share one copy of the bytes in a program.",
        "# UPSTREAM(L2): ganita:docs/development/issues/archived/2026-11-09-correctly-rounded-exp-sin-cos-hypot.md",
        "#   replace with ganita's correctly rounded tier (opt-in since ganita 1.3.0) once the toolchain pin's "
        "stdlib",
        "#   carries it (6.7.18's is ganita 1.2.15); parity: every class C row at 0 ulp",
        "",
        "",
    ]
    fns_head = [
        f"# crmath.cyr — mastishk's correctly rounded f64 primitives, vendored from {origin}",
        "# src/mathx.cyr. GENERATED by scripts/vendor_crmath.py: do not edit. Regenerate:",
        "# python3 -I -B scripts/vendor_crmath.py .   (--check verifies it against ../kimiya)",
        "#",
        "# Port plan §8.1 and ADR 003: `_msk_km_cr_exp`, `_msk_km_cr_ln`, `_msk_km_cr_pow` and `_msk_km_cr_cos` are",
        "# kimiya's `_km_cr_*` renamed (`_km_` → `_msk_km_`, `_KM_` → `_MSK_KM_`), with their `_fast` and `_acc` paths.",
        "# Each is two-phase (Ziv): a fast path with a proven error bound and a rounding test, then a triple-double",
        "# accurate path.",
        f"# {len(order_fns)} functions in all, in kimiya's source order; the ADR and section numbers in the comments "
        "below are",
        "# kimiya's. Its tables are src/crmath_data.cyr. kimiya is GPL-3.0-only, as mastishk is.",
        "# UPSTREAM(L2): ganita:docs/development/issues/archived/2026-11-09-correctly-rounded-exp-sin-cos-hypot.md",
        "#   replace with ganita's correctly rounded tier (opt-in since ganita 1.3.0) once the toolchain pin's "
        "stdlib",
        "#   carries it (6.7.18's is ganita 1.2.15); parity: every class C row at 0 ulp",
        "",
        "",
    ]
    # Only the vendored text is renamed: the headers name kimiya's originals.
    data_text = "\n".join(data_head) + rename("".join(data[dvars[n][0]:dvars[n][1]] + "\n" for n in order_vars))
    fns_text = "\n".join(fns_head) + rename("".join(src[consts[n][0]:consts[n][1]] + "\n" for n in order_consts)
                                             + "".join(src[fns[n][0]:fns[n][1]] + "\n" for n in order_fns))
    data_text = data_text.rstrip("\n") + "\n"
    fns_text = fns_text.rstrip("\n") + "\n"
    if CHECK:
        stale = []
        for path, text in ((OUT_DATA, data_text), (OUT_FNS, fns_text)):
            try:
                with open(path, encoding="utf-8") as f:
                    if f.read() != text:
                        stale.append(os.path.relpath(path, ROOT))
            except FileNotFoundError:
                stale.append(os.path.relpath(path, ROOT))
        if stale:
            print(f"vendor_crmath: {', '.join(stale)} stale (regenerate: python3 -I -B scripts/vendor_crmath.py .)")
            return 1
        print(f"vendor_crmath: ok ({origin}: {len(order_fns)} functions, {n_tables} tables, "
              f"{len(order_vars) - n_tables} scalars)")
        return 0
    for path, text in ((OUT_DATA, data_text), (OUT_FNS, fns_text)):
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"wrote {os.path.relpath(path, ROOT)}: {text.count(chr(10))} lines")
    print(f"{len(order_fns)} functions, {n_tables} tables, {len(order_vars) - n_tables} scalars from {origin}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
