"""Vendors the code points rustc's `<str as Debug>` escapes into src/str_debug_data.cyr.

Rust's `{:?}` of a String writes some chars as `\\u{…}`: the ones core's `char::escape_debug_ext` marks, from rustc's
own Unicode tables. mastishk first rebuilt that set from the general category and Grapheme_Extend (M1 part 1), and
pravash's recording of rustc showed the rule wrong on 6 code points (port-parity §4.4). So the set is rustc's own:
pravash 2.0.0's Rust generator read `<str as Debug>` char by char from rustc 1.99.1 (Unicode 17.0.0) and froze the
result as src/str_debug_data.cyr (910 ranges) before the generator left its tree. pravash is GPL-3.0-only, as mastishk
is. This copies that file from pravash's git tag VERSION (not its working tree), renaming `_PV_` → `_MSK_`.

    python3 -I -B scripts/vendor_str_debug.py .            # write src/str_debug_data.cyr from ../pravash
    python3 -I -B scripts/vendor_str_debug.py . --check    # exit 1 when it differs from what ../pravash gives

Without ../pravash (CI checks out mastishk alone), `--check` reports "unverified" and exits 0. Stdlib only.
"""

import os
import re
import subprocess
import sys

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ".")
CHECK = "--check" in sys.argv
PRAVASH = os.path.join(os.path.dirname(ROOT), "pravash")
VERSION = "2.0.1"
SRC = "src/str_debug_data.cyr"
OUT = os.path.join(ROOT, "src", "str_debug_data.cyr")


def git(*args):
    return subprocess.run(["git", "-C", PRAVASH, *args], capture_output=True, text=True, check=True).stdout


def build():
    text = git("show", f"{VERSION}:{SRC}")
    commit = git("rev-parse", "--short", f"{VERSION}^{{commit}}").strip()
    body = text[text.index("# The number of ranges."):]
    body = body.replace("_PV_STR_DEBUG_RANGES", "_MSK_STR_DEBUG_RANGES").replace("_PV_STR_DEBUG_ESC", "_MSK_STR_DEBUG_ESC")
    if "_PV_" in body or "_pv_" in body:
        raise SystemExit("vendor_str_debug: a pravash name is left after the renames")
    words = re.findall(r"0x[0-9A-F]+", body.split("= {", 1)[1])
    n = int(re.search(r"const _MSK_STR_DEBUG_RANGES = (\d+);", body).group(1))
    if len(words) != 2 * n:
        raise SystemExit(f"vendor_str_debug: {len(words)} words for {n} ranges")
    head = [
        "# str_debug_data.cyr — the code points rustc's `<str as Debug>` writes as `\\u{…}`",
        "#",
        f"# VENDORED by scripts/vendor_str_debug.py from pravash {VERSION} (tag {VERSION}, {commit}) {SRC}: do not edit.",
        "# Regenerate: python3 -I -B scripts/vendor_str_debug.py . (--check verifies it against ../pravash)",
        "#",
        "# pravash 2.0.0's Rust generator read rustc 1.99.1's `<str as Debug>` char by char (Unicode 17.0.0) and froze",
        "# what it escapes: the code points it writes as \\u{…} beside its named escapes (\\0 \\t \\n \\r \\\" \\\\), the",
        "# grapheme extenders and the chars core's is_printable rejects, as rustc applies them. Inclusive ranges [lo, hi]",
        "# in code point order; the surrogates, which no string holds, are folded in. src/error.cyr searches it",
        "# (_msk_debug_escapes). pravash is GPL-3.0-only, as mastishk is. A rule rebuilt from the general category and",
        "# Grapheme_Extend misses 6 of these code points (port-parity §4.4), so the set is rustc's own.",
        "",
        "",
    ]
    return "\n".join(head) + body


def main():
    if not os.path.isdir(os.path.join(PRAVASH, ".git")):
        if CHECK:
            print(f"vendor_str_debug: unverified ({PRAVASH} is not a checkout)")
            return 0
        print(f"vendor_str_debug: {PRAVASH} is not a checkout")
        return 2
    want = build()
    if CHECK:
        have = open(OUT).read() if os.path.exists(OUT) else ""
        if have != want:
            print(f"vendor_str_debug: src/str_debug_data.cyr is stale against pravash {VERSION}")
            return 1
        print(f"vendor_str_debug: ok (src/str_debug_data.cyr is pravash {VERSION}'s, renamed)")
        return 0
    with open(OUT, "w") as fh:
        fh.write(want)
    print(f"vendor_str_debug: wrote src/str_debug_data.cyr from pravash {VERSION}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
