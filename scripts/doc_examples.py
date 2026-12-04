"""Compiles and runs every `cyrius` code block in the README and the docs' guides and architecture pages against the
shipped bundles: the Cyrius form of Rust's doc tests (port plan M8 part 2; pravash 2.0.1's scripts/doc_examples.py
with mastishk's names and its two profiles).

Usage, from the repo root, after `cyrius distlib --all`:
    python3 -I -B scripts/doc_examples.py .

The blocks are written as a consumer's code, whose `cyrius deps` vendors a bundle into lib/:
- A block that defines `fn main` is a whole program. Its `include "lib/mastishk.cyr"` (`[lib]`) or
  `include "lib/mastishk-biochemistry.cyr"` (`[lib.biochemistry]`, after rasayan's `lib/rasayan.cyr`, which this repo
  vendors) is pointed at dist/, where `cyrius distlib` writes the bundle. It must include one of the two.
- Any other block is a fragment. It goes into `fn main(): i64 { alloc_init(); <block> return 0; }` after the `[lib]`
  bundle's include, so a fragment may `return 1` on an error.

Each program is written to build/doc_examples/, must be formatted (`cyrius fmt --check`) and lint-clean
(`cyrius lint`), and is built with `cyrius build` and run on x86_64. A compile warning, a failed build, a nonzero exit,
formatting or a lint warning fails the check: exit 1, naming the block by its file and line. The example
(docs/examples/basic.cyr) is not a block: scripts/gates.sh builds it on three targets and compares its output.
"""
import re
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(".").resolve()
DOCS = ["README.md"] + sorted(
    str(p.relative_to(root))
    for d in ("docs/guides", "docs/architecture")
    for p in (root / d).glob("*.md"))
# A consumer's include → the bundle `cyrius distlib --all` writes.
BUNDLES = {
    'include "lib/mastishk.cyr"': 'include "dist/mastishk.cyr"',
    'include "lib/mastishk-biochemistry.cyr"': 'include "dist/mastishk-biochemistry.cyr"',
}
TRAILER = "\nvar r = main();\nsys_exit_group(r);\n"


def blocks(text):
    """(line number, code) of each ```cyrius block."""
    out = []
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        if lines[i].strip() == "```cyrius":
            start = i + 1
            j = start
            while j < len(lines) and lines[j].strip() != "```":
                j += 1
            out.append((start + 1, "\n".join(lines[start:j])))
            i = j
        i += 1
    return out


def program(code):
    """The block as a whole program, or (None, the reason it cannot be one)."""
    if re.search(r"^fn main\(", code, re.M):
        src = code
        for consumer, dist in BUNDLES.items():
            src = src.replace(consumer, dist)
        if not any(dist in src for dist in BUNDLES.values()):
            return None, 'a whole program must include "lib/mastishk.cyr" or "lib/mastishk-biochemistry.cyr"'
        if "sys_exit_group(" not in src:
            src += "\n" + TRAILER
        return src.rstrip("\n") + "\n", None
    body = "\n".join("    " + ln if ln else "" for ln in code.split("\n"))
    head = BUNDLES['include "lib/mastishk.cyr"']
    src = f"{head}\n\n# A docs fragment.\nfn main(): i64 {{\n    alloc_init();\n{body}\n    return 0;\n}}\n"
    return src + TRAILER, None


def check(label, src, out_dir):
    """Formats, lints, builds and runs one program: None, or why it failed."""
    stem = re.sub(r"[^A-Za-z0-9]+", "_", label)
    cyr, exe = out_dir / f"{stem}.cyr", out_dir / stem
    cyr.write_text(src)
    rel = str(cyr.relative_to(root))
    f = subprocess.run(["cyrius", "fmt", "--check", rel], cwd=root, capture_output=True, text=True)
    if f.returncode != 0:
        return "not formatted (cyrius fmt --check)"
    lint = subprocess.run(["cyrius", "lint", rel], cwd=root, capture_output=True, text=True)
    lines = [ln.strip() for ln in (lint.stdout + lint.stderr).split("\n")]
    count = [ln for ln in lines if re.search(r"^[1-9][0-9]* warnings?$", ln)]
    if count:
        detail = [ln for ln in lines if "warn" in ln.lower() and ln not in count] or count
        return "lint: " + " | ".join(detail[:3])
    b = subprocess.run(["cyrius", "build", rel, str(exe.relative_to(root))], cwd=root, capture_output=True, text=True)
    log = (b.stdout + b.stderr).split("\n")
    warn = [ln.strip() for ln in log if "warning" in ln.lower()]
    if b.returncode != 0 or warn:
        errs = [ln.strip() for ln in log if "error" in ln.lower()]
        detail = warn if b.returncode == 0 else (errs or [ln for ln in log if ln.strip()][-3:])
        what = "warned" if b.returncode == 0 else "failed"
        return f"build {what}: " + " | ".join(detail[:3])
    r = subprocess.run([str(exe)], cwd=root, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        return f"exit {r.returncode}"
    return None


def main():
    out_dir = root / "build/doc_examples"
    out_dir.mkdir(parents=True, exist_ok=True)
    total, failed = 0, []
    for doc in DOCS:
        path = root / doc
        if not path.exists():
            continue
        for line, code in blocks(path.read_text()):
            total += 1
            label = f"{doc}:{line}"
            src, why = program(code)
            if src is None:
                failed.append(f"{label}: {why}")
                continue
            why = check(label, src, out_dir)
            if why is not None:
                failed.append(f"{label}: {why}")
    for f in failed:
        print("DOC", f)
    print(f"doc examples: {total} blocks in {len(DOCS)} docs, {total - len(failed)} built and ran, "
          f"{len(failed)} failed")
    return 1 if failed else 0


sys.exit(main())
