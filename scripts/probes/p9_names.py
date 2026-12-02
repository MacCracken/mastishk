"""Probe 9's name check (D4, D5): no top-level name of rasayan's bundle (lib/rasayan.cyr, vendored by `cyrius deps
--features biochemistry`) is also defined by mastishk's src/*.cyr. Cyrius has one global namespace and keeps the last
of two definitions silently (cyrius issues/2026-11-11-duplicate-fn-across-bundles-last-wins), so a collision would be a
silent wrong call in [lib.biochemistry].

    python3 -I -B scripts/probes/p9_names.py
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEF = re.compile(r"^(?:pub |public )?(?:fn|var|const|struct|enum|union) (\w+)", re.M)


def names(path):
    return set(DEF.findall(pathlib.Path(path).read_text(encoding="utf-8")))


def main():
    ras = ROOT / "lib" / "rasayan.cyr"
    if not ras.exists():
        print("p9_names: no lib/rasayan.cyr (run `cyrius deps --features biochemistry`)")
        return 1
    theirs = names(ras)
    ours = set()
    for p in sorted((ROOT / "src").glob("*.cyr")):
        ours |= names(p)
    both = sorted(ours & theirs)
    print(f"p9_names: rasayan's bundle defines {len(theirs)} top-level names, mastishk's src/ {len(ours)}; "
          f"shared: {len(both)}")
    for n in both[:20]:
        print(f"  COLLISION {n}")
    return 1 if both else 0


if __name__ == "__main__":
    sys.exit(main())
