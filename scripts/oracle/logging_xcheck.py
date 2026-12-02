#!/usr/bin/env python3
"""MASTISHK_LOG's forms against Rust's own filter, through rasayan's measurement (port-parity §4.2).

    python3 -I -B scripts/oracle/logging_xcheck.py . [../rasayan] [-v]

mastishk runs no Rust (ADR 001), so tests/golden/logging.tsv holds the port's level for each form (gen.py's model of
the grammar ADR 002 row 8 reads). rasayan 2.0.1's tests/golden/logging.tsv holds, for the same 196 forms with its own
crate name, the level Rust's filter itself gave every rasayan event target: its generator compiled logging.rs's
statement against tracing-subscriber 0.3.23, which mastishk 1.3.0 pins too, with the same statement. Filter
behaviour depends on a target only through its text, so a form carries over with the crate's name and prefixes
renamed (gen.LOG_ENV_FORMS lists the forms in rasayan's row order).

This reads rasayan's frozen rows (no Rust is run) and checks, row by row:
- the pair is the same form: both read by the grammar, or both refused (with their own crate name);
- a form the grammar reads gives the level Rust gave every rasayan target;
- a refused form: counted as identical when Rust's level equals the port's default, else as a divergence ADR 002
  row 8 accepts (Rust reads it as directives the port doesn't carry, or per module: "mixed").
Exits 1 on a pair that is not the same form or a read form whose level differs.
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen  # noqa: E402
import golden as g  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("-")]
root = pathlib.Path(args[0] if args else ".").resolve()
rasayan = pathlib.Path(args[1] if len(args) > 1 else root.parent / "rasayan").resolve()
theirs_path = rasayan / "tests/golden/logging.tsv"
if not theirs_path.exists():
    print(f"logging_xcheck: {theirs_path} not found (pass rasayan's checkout as the second argument)")
    sys.exit(2)


def rasayan_list(text, empty):
    """rasayan's grammar (gen.log_list with its crate name)."""
    saved = gen.CRATE
    gen.CRATE = b"rasayan"
    try:
        return gen.log_list(text, empty)
    finally:
        gen.CRATE = saved


def tok(t):
    return None if t == "n:" else g.unpct(t[2:])


theirs = []
for line in theirs_path.read_text().splitlines():
    if line.startswith("#") or not line.strip():
        continue
    fn, cls, ins, outs, *_ = line.split("\t")
    ins = ins.split(" ")
    env = tok(ins[0])
    default = b"info" if fn == "logging::init" else tok(ins[1])
    levels = {o.split(".", 1)[1] for o in outs.split(" ")}
    theirs.append((fn, env, default, levels.pop() if len(levels) == 1 else "mixed"))

ours = [("logging::init", None, b"info")] + [("logging::init", e, b"info") for e in gen.LOG_ENV_FORMS]
for env in (None, b"debug", gen._c(b"{c}=verbose"), b""):
    for d in gen.LOG_DEFAULTS:
        ours.append(("logging::init_with_level", env, d))
if len(ours) != len(theirs):
    print(f"logging_xcheck: {len(ours)} mastishk rows against {len(theirs)} rasayan rows")
    sys.exit(1)


def read(env, default, lister):
    """Which input decides the level, and whether the grammar reads it: ('env', True), ('default', False), ..."""
    if env is not None:
        try:
            env.decode("utf-8")
            if lister(env, "OFF") is not None:
                return "env", True
        except UnicodeDecodeError:
            pass
    return "default", lister(default, "ERROR") is not None


bad = read_same = refused_same = refused_diff = 0
diffs = []
for (fn, env, default), (tfn, tenv, tdefault, rust) in zip(ours, theirs):
    if fn != tfn or read(env, default, gen.log_list) != read(tenv, tdefault, rasayan_list):
        bad += 1
        print(f"NOT THE SAME FORM  {fn}({env!r}, {default!r}) against rasayan's {tfn}({tenv!r}, {tdefault!r})")
        continue
    level, refused = gen.log_level_of(env, default)
    if not refused:
        if rust == level:
            read_same += 1
        else:
            bad += 1
            print(f"DIFFERS  {fn}({env!r}, {default!r}): the port reads {level}, Rust gave rasayan {rust}")
    elif rust == level:
        refused_same += 1
    else:
        refused_diff += 1
        diffs.append(f"{env!r}: port {level}, Rust {rust}")
print(f"logging_xcheck: {len(ours)} forms against Rust's filter (rasayan 2.0.1's measurement): {read_same} read, "
      f"identical; {refused_same} refused with Rust's level anyway; {refused_diff} refused where Rust's level "
      f"differs (ADR 002 row 8); {bad} problem(s)")
if "-v" in sys.argv:
    print("\n".join(diffs))
sys.exit(1 if bad else 0)
