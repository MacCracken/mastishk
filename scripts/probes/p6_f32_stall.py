"""Probe P6 (M0 part 3): where mastishk 1.3.0's f32 arithmetic stops being tick-rate independent (port plan §3.2,
ADR 005), for every slow accumulator and decay in the spec's library code.

    python3 -I -B scripts/probes/p6_f32_stall.py          # the tables, as markdown, on stdout
    python3 -I -B scripts/probes/p6_f32_stall.py --all    # also every (process, state, dt) measurement

Nothing here runs Rust (ADR 001): rust-old/src is read as text (scripts/oracle/rustsrc.py), each module up to its
`#[cfg(test)]` line. Every process is one update statement of that code, modelled twice in the source's operation
order from the same inputs:

- **f32 model of 1.3.0**: every `+ − × ÷` rounded to binary32 (a binary64 op rounded once to binary32 is the exact
  binary32 result, since 53 ≥ 2·24 + 2), literals as the nearest binary32 of their decimal text, `exp` / `ln` as
  correctly rounded binary32 (mpfr_ref.expf / logf; glibc's are within about half an ulp of these);
- **exact rate**: binary64 with correctly rounded `exp` / `ln` (mpfr_ref.exp / log): the port's arithmetic under D1,
  with literals as the nearest f64 of their decimal text.

The states are 0.1, 0.3, 0.5 and 0.9, or points of the process's own range (hours, seconds, availability), plus its
`Default` value where that is not its target (a relaxation sitting on its target has nothing to measure). Both models
start from the same binary32 state x0 and run the same number of ticks N at dt ∈ {1/60, 1/30, 0.1, 1} s (f32: the
nearest binary32 of dt). N is 1,000, cut so the exact state moves at most 1% of its distance to its target (1% of its
range for an accumulator): the result is the local rate at x0. Per-dt factors (`1 − e^(−k·dt)`, `e^(−dt/τ)`,
`rate·dt`) are computed once per dt; Rust recomputes them every tick, to the same value. Clamps are left out (no
window reaches one). A **stall** is an f32 state that stops moving (over the window's second half, or its one tick)
while the exact one moves; that also catches a state that steps one ulp onto a fixed point and stays there.

A second pass scans each process's range on a grid, one tick per point, for the states where the f32 step does
nothing: the **dead band** of a relaxation (how far short of its target f32 stops), the **onset** of an
accumulator's stall, or the stalled share of a receptor's range. A third pass runs the linear accumulators and clocks
for days of simulated time with an exact fast-forward (inside one binade, `x + inc` rounds to the same step, or to a
period-2 pattern at a tie, so whole periods can be added at once).

BrainState::tick sub-steps any dt above `max_step_seconds` (1 s) into equal steps of at most 1 s, so a module sees
min(dt, 1 s): the 1 s column holds for every coarser brain tick too. Spiking rows take the same numbers in ms (their
dt unit), BCM's in the caller's unit of τθ.

The process list is checked against the source: every `.exp()` site, every statement doing arithmetic with `dt`,
`dt_hours`, `dt_ms` or `step_ms`, every use of a factor bound from one (`alpha`, `*_keep`, `ema_alpha`, …) and every
call of `relax`, `decay` or `time_to_reach` must be claimed by a process or by an exclusion with its reason, or the
probe exits 1. Every rate, target and time constant written in the formula must appear in the claimed source text.
"""
import math
import pathlib
import re
import struct
import sys
from fractions import Fraction

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "oracle"))
import mpfr_ref as M  # noqa: E402
import rustsrc as rs  # noqa: E402

_F = struct.Struct("<f")
_U = struct.Struct("<I")


def f32(x):
    """x rounded to binary32, nearest even."""
    return _F.unpack(_F.pack(x))[0]


def f32lit(text):
    """The nearest binary32 of a decimal literal (ties to even), with no double rounding through binary64."""
    q = Fraction(text.replace("_", ""))
    x = f32(float(q))
    b = _U.unpack(_F.pack(x))[0]
    cands = [x]
    for nb in (b - 1, b + 1):
        if 0 <= nb < 0x7F800000:
            cands.append(_F.unpack(_U.pack(nb))[0])
    return min(cands, key=lambda c: (abs(Fraction(c) - q), _U.unpack(_F.pack(c))[0] & 1))


class F32:
    """mastishk 1.3.0's path."""
    tag = "f32"
    LN_2 = f32lit("0.693147180559945309417232121458176568")

    @staticmethod
    def c(v):
        return f32lit(v) if isinstance(v, str) else f32(v)

    @staticmethod
    def add(a, b):
        return f32(a + b)

    @staticmethod
    def sub(a, b):
        return f32(a - b)

    @staticmethod
    def mul(a, b):
        return f32(a * b)

    @staticmethod
    def div(a, b):
        return f32(a / b)

    exp = staticmethod(M.expf)
    ln = staticmethod(M.logf)


class F64:
    """The exact rate: the port's binary64 with correctly rounded primitives."""
    tag = "f64"
    LN_2 = 0.6931471805599453

    @staticmethod
    def c(v):
        return float(v.replace("_", "")) if isinstance(v, str) else float(v)

    @staticmethod
    def add(a, b):
        return a + b

    @staticmethod
    def sub(a, b):
        return a - b

    @staticmethod
    def mul(a, b):
        return a * b

    @staticmethod
    def div(a, b):
        return a / b

    exp = staticmethod(M.exp)
    ln = staticmethod(M.log)


def val(A, v):
    """A parameter in A's arithmetic: a decimal text (a literal), a number, or a function of A."""
    return v(A) if callable(v) else A.c(v)


# ── The spec, read as text ───────────────────────────────────────────

MODS = rs.modules()
CODE = {m: rs.module_src(m).split("\n") for m in MODS}  # comment-free library part; same line numbers as the file
for _m in MODS:
    assert len(CODE[_m]) == len(rs.library_part(rs.rust_text(_m)).split("\n")), _m


def locate(mod, path):
    """The 1-based line of the last snippet of `path`, each snippet searched after the previous one's line."""
    lines, i = CODE[mod], 0
    for k, s in enumerate(path):
        while i < len(lines) and s not in lines[i]:
            i += 1
        if i >= len(lines):
            raise SystemExit(f"p6: {mod}.rs: `{s}` not found (path {path})")
        if k < len(path) - 1:
            i += 1
    return i + 1


def _ends(s):
    return s.rstrip().endswith((";", "{", "}"))


def statement(mod, ln):
    """The lines and the joined text of the statement holding line `ln` (rustfmt layout)."""
    L = CODE[mod]
    a = b = ln - 1
    if re.match(r"\s*let (?:mut )?\w+(?:: \w+)? = if\b", L[a]):  # `let x = if … { … } else { … };`
        while not L[b].rstrip().endswith("};"):
            b += 1
    else:
        while a > 0 and L[a - 1].strip() and not _ends(L[a - 1]):
            a -= 1
        while b < len(L) - 1 and not _ends(L[b]):
            b += 1
    text = ""
    for k in range(a, b + 1):
        piece = L[k].strip()
        text += piece if (not text or piece.startswith(".") or text.endswith("(")) else " " + piece
    return list(range(a + 1, b + 2)), text


def mod_items(mod):
    items = rs.scan_items(mod, rs.module_src(mod))
    return {it["name"]: it for it in items if it["fn"] is None and it["impl"] is None}


def const(mod, name):
    """A module const's text for both arithmetics: its literal, or (an expression) its binary64 value, which must then
    be exact in binary32 too (each of mastishk's is)."""
    it = mod_items(mod)[name]
    if re.fullmatch(r"[\d_.]+(?:_?f32)?", it["expr"]):
        return re.sub(r"_?f32$", "", it["expr"])
    v = rs.eval_const(it["expr"], rs.module_env(rs.scan_items(mod, rs.module_src(mod))))
    if f32(v) != v:
        raise SystemExit(f"p6: {mod}::{name} = {v} is not exact in binary32; model its f32 evaluation")
    return float(v)


def defaults(mod, ty):
    """`impl Default for ty`'s literal fields, as text."""
    src = rs.module_src(mod)
    return dict(rs.default_fields(src, ty, rs.struct_names(src, ty)))


HPA_K = defaults("hpa", "HpaKinetics")
COUPLING = defaults("coupling", "CouplingParams")
REGION = defaults("coupling", "RegionCouplingParams")
SPD = const("hpa", "SECONDS_PER_DAY")


def num(v):
    """A const's value as a float (its text is a Rust literal)."""
    return float(str(v).replace("_", ""))


# ── Processes ────────────────────────────────────────────────────────

STD = (0.1, 0.3, 0.5, 0.9)
DTS = ((1 / 60, "1/60 s"), (1 / 30, "1/30 s"), (0.1, "0.1 s"), (1.0, "1 s"))
DT_LABEL = {"1/60 s": "60 fps", "1/30 s": "30 fps", "0.1 s": "10 Hz", "1 s": "1 Hz"}


class Factor:
    """`e^(arg)` of a rate form, per dt: `(-k * d).exp()` or `(-d / tau).exp()`, d = dt or dt/3600 (dt_hours)."""

    def __init__(self, form, p, src, hours=False, tau_s=None):
        self.form, self.p, self.src, self.hours = form, p, src, hours
        self.tau_s = tau_s

    def __call__(self, A, dt):
        d = A.div(dt, A.c("3600.0")) if self.hours else dt
        p = val(A, self.p)
        return A.exp(A.mul(-p, d) if self.form == "k" else A.div(-d, p))


def kx(k, src=None, tau_s=None):
    """`(-k * dt).exp()`."""
    if tau_s is None and isinstance(k, str):
        tau_s = 1.0 / float(k)
    return Factor("k", k, src or f"(-{k} * dt).exp()", tau_s=tau_s)


def tx(tau, src=None, hours=False, tau_s=None):
    """`(-dt / tau).exp()` (`(-dt_hours / tau)` when hours)."""
    if tau_s is None and isinstance(tau, (str, float, int)) and not callable(tau):
        tau_s = float(str(tau).replace("_", "")) * (3600.0 if hours else 1.0)
    d = "dt_hours" if hours else "dt"
    return Factor("t", tau, src or (f"(-{d} / {tau}).exp()" if isinstance(tau, str) else None), hours, tau_s)


PROCS = []
EXCLUDED = []


class Proc:
    def __init__(self, mod, owner, var, where, kind, prep, step, *, target=None, states=STD, rng=(0.0, 1.0),
                 tau_s=None, tau_text=None, also=(), check=(), scen="", dt_unit="s", fmt=None,
                 rng_text=None):
        self.mod, self.owner, self.var, self.kind = mod, owner, var, kind
        self.prep, self.step, self.target = prep, step, target
        self.states, self.rng, self.tau_s, self.tau_text, self.scen, self.dt_unit = (
            states, rng, tau_s, tau_text, scen, dt_unit)
        self.line = locate(mod, where)
        lines, self.text = statement(mod, self.line)
        self.claims = {(mod, k) for k in lines}
        texts = [self.text]
        for a in also:
            amod, path = (a[0][1:], a[1:]) if a[0].startswith("@") else (mod, a)
            al, at = statement(amod, locate(amod, path))
            self.claims |= {(amod, k) for k in al}
            texts.append(at)
        alltext = " ".join(texts)
        for s in check:
            if s and s not in alltext:
                raise SystemExit(f"p6: {self.name}: `{s}` is not in the claimed source:\n  {alltext}")
        self.fmt = fmt or (lambda x: f"{x:.3g}")
        self.rng_text = rng_text or f"[{rng[0]:g}, {rng[1]:g}]"
        PROCS.append(self)

    @property
    def name(self):
        return f"{self.mod}::{self.owner} — {self.var}"

    def tau_str(self):
        if self.tau_text:
            return self.tau_text
        return fmt_time(self.tau_s, self.dt_unit) if self.tau_s else "—"


def fmt_time(s, unit="s"):
    if unit != "s":
        return f"{s:g} {unit}"
    if s < 120:
        return f"{s:.3g} s"
    if s < 7200:
        return f"{s / 60:.3g} min"
    if s < 2 * 86400:
        return f"{s / 3600:.3g} h"
    return f"{s / 86400:.3g} d"


def relax(mod, owner, var, where, factor, T, **kw):
    """`x += (T − x) · (1 − e^(…))`."""
    def prep(A, dt):
        return val(A, T), A.sub(1.0, factor(A, dt))

    def step(A, x, p):
        return A.add(x, A.mul(A.sub(p[0], x), p[1]))

    kw.setdefault("tau_s", factor.tau_s)
    kw["check"] = tuple(kw.get("check", ())) + ((factor.src,) if factor.src else ())
    return Proc(mod, owner, var, where, "relax", prep, step, target=T, **kw)


def drive(mod, owner, var, where, factor, c, sign=1, **kw):
    """`x ± c · (1 − e^(…))`: a drive term smoothed by the same factor."""
    def prep(A, dt):
        return A.mul(val(A, c), A.sub(1.0, factor(A, dt)))

    def step(A, x, inc):
        return A.add(x, inc) if sign > 0 else A.sub(x, inc)

    kw.setdefault("tau_s", factor.tau_s)
    kw["check"] = tuple(kw.get("check", ())) + ((factor.src,) if factor.src else ())
    return Proc(mod, owner, var, where, "drive", prep, step, **kw)


def decay(mod, owner, var, where, factor, **kw):
    """`x *= e^(…)`, toward 0."""
    def prep(A, dt):
        return factor(A, dt)

    def step(A, x, e):
        return A.mul(x, e)

    kw.setdefault("tau_s", factor.tau_s)
    kw["check"] = tuple(kw.get("check", ())) + ((factor.src,) if factor.src else ())
    return Proc(mod, owner, var, where, "decay", prep, step, target="0.0", **kw)


def fixed(mod, owner, var, where, factor, T, **kw):
    """`x = T + (x − T) · e^(…)`."""
    def prep(A, dt):
        return val(A, T), factor(A, dt)

    def step(A, x, p):
        return A.add(p[0], A.mul(A.sub(x, p[0]), p[1]))

    kw.setdefault("tau_s", factor.tau_s)
    kw["check"] = tuple(kw.get("check", ())) + ((factor.src,) if factor.src else ())
    return Proc(mod, owner, var, where, "fixed", prep, step, target=T, **kw)


def linear(mod, owner, var, where, inc, sign=1, kind="linear", **kw):
    """`x ± inc(dt)`: an accumulator (or a clock)."""
    def prep(A, dt):
        return inc(A, dt)

    def step(A, x, i):
        return A.add(x, i) if sign > 0 else A.sub(x, i)

    p = Proc(mod, owner, var, where, kind, prep, step, **kw)
    p.sign = sign
    return p


def hours(A, dt):
    """BrainState::step's `let dt_hours = dt / 3600.0;`."""
    return A.div(dt, A.c("3600.0"))


def stress_inc(A, intensity, sens="0.0"):
    """HpaState::stress: `effective = intensity * (1.0 + sensitization * 0.5)`, `crh + effective * 0.3`."""
    effective = A.mul(intensity, A.add(1.0, A.mul(val(A, sens), A.c("0.5"))))
    return A.mul(effective, A.c("0.3"))


STRESS_BODY = (("@hpa", "pub fn stress", "let effective = intensity * (1.0 + self.sensitization * 0.5);"),
               ("@hpa", "pub fn stress", "self.crh = (self.crh + effective * 0.3).min(1.0);"))

# autonomic ------------------------------------------------------------------------------------------------------------
_AUT = ("autonomic", "fn tick(", "let alpha = 1.0 - (-0.08 * dt).exp();")
relax("autonomic", "AutonomicState::tick", "sympathetic", ("fn tick(", "self.sympathetic += (sym_target"),
      kx("0.08"), lambda A: max(A.sub(A.c("0.3"), A.mul(A.c("0.5"), A.c("0.2"))), A.c("0.05")),
      also=(_AUT[1:], ("fn tick(", "let sym_target")), scen="parasympathetic 0.5 → target 0.2")
relax("autonomic", "AutonomicState::tick", "parasympathetic", ("fn tick(", "self.parasympathetic += (para_target"),
      kx("0.08"), lambda A: max(A.sub(A.c("0.5"), A.mul(A.c("0.3"), A.c("0.3"))), A.c("0.05")),
      also=(_AUT[1:], ("fn tick(", "let para_target")), scen="sympathetic 0.3 → target 0.41")

# brain ----------------------------------------------------------------------------------------------------------------
def _balance(A):  # AutonomicState::balance at its defaults: 0.5 / (0.3 + 0.5)
    return A.div(A.c("0.5"), A.add(A.c("0.3"), A.c("0.5")))


relax("brain", "InteroceptiveState::update_from_autonomic", "prediction_error",
      ("fn update_from_autonomic", "self.prediction_error += (raw_error"), kx("0.2"),
      lambda A: A.mul(abs(A.sub(A.c("0.5"), _balance(A))), A.c("0.5")),
      also=(("fn update_from_autonomic", "let raw_error"), ("fn update_from_autonomic", "let alpha = 1.0 - (-0.2")),
      scen="balance 0.625, prediction 0.5, accuracy 0.5 → target 0.0625")
relax("brain", "InteroceptiveState::update_from_autonomic", "body_prediction",
      ("fn update_from_autonomic", "self.body_prediction += (actual"), kx("0.05"), _balance,
      also=(("fn update_from_autonomic", "let learn_alpha"),), scen="balance 0.625")
decay("brain", "OpponentProcess::tick", "a_process", ("impl OpponentProcess", "fn tick(", "self.a_process *="),
      tx("0.5"))
decay("brain", "OpponentProcess::tick", "b_process", ("impl OpponentProcess", "fn tick(", "self.b_process *="),
      tx("5.0"))
drive("brain", "BrainState::step (7.5)", "amygdala.activation (testosterone)",
      ("fn step(", "(self.amygdala.activation + testosterone_boost * alpha)"), kx("0.01"),
      lambda A: A.mul(A.sub(A.c("0.8"), A.c("0.5")), A.c("0.05")),
      also=(("fn step(", "let alpha = 1.0 - (-0.01 * dt).exp();"), ("fn step(", "let testosterone_boost")),
      scen="testosterone 0.8 → boost 0.015")
_CYT_GAIN = const("brain", "CYTOKINE_HPA_GAIN")
linear("brain", "BrainState::step (12.5) → HpaState::stress", "hpa.crh (cytokines)",
       ("fn step(", ".stress(self.inflammation.cytokine_level * CYTOKINE_HPA_GAIN * dt)"),
       lambda A, dt: stress_inc(A, A.mul(A.mul(A.c("0.3"), val(A, _CYT_GAIN)), dt)),
       also=STRESS_BODY, tau_text="+0.0012 /h", scen="cytokines 0.3, sensitization 0")
_GUT_TAU = const("brain", "GUT_DAMPENING_TAU")
_REST_ACT = const("inflammation", "RESTING_ACTIVATION")
fixed("brain", "BrainState::step (14)", "inflammation.microglial_activation (gut)",
      ("fn step(", "*mg = RESTING_ACTIVATION + (*mg - RESTING_ACTIVATION) * (-rate * dt).exp();"),
      kx(lambda A: A.div(A.c("0.6"), val(A, _GUT_TAU)), src="(-rate * dt).exp()", tau_s=num(_GUT_TAU) / 0.6),
      _REST_ACT, also=(("fn step(", "let rate = self.gut_brain.microbiome_diversity.max(0.0) / GUT_DAMPENING_TAU;"),),
      scen="diversity 0.6 → τ = 24 h / 0.6")
_AUT2 = ("fn step(", "let alpha = 1.0 - (-0.1 * dt).exp();")
drive("brain", "BrainState::step (19)", "autonomic.sympathetic", ("fn step(", "self.autonomic.sympathetic = (self"),
      kx("0.1"), lambda A: A.add(A.add(A.mul(A.c("0.3"), A.c("0.3")), A.mul(A.c("0.2"), A.c("0.2"))),
                                 A.mul(A.c("0.0"), A.c("0.25"))),
      also=(_AUT2, ("fn step(", "let sym_drive")), scen="NE 0.3, cortisol 0.2, no threat → drive 0.13")
drive("brain", "BrainState::step (19)", "autonomic.parasympathetic",
      ("fn step(", "(self.autonomic.parasympathetic + para_drive * alpha)"), kx("0.1"),
      lambda A: A.mul(A.c("0.5"), A.c("0.3")), also=(_AUT2, ("fn step(", "let para_drive")),
      scen="vagal tone 0.5 → drive 0.15")
_SMR = const("brain", "SEROTONIN_MODULATION_RATE")


def _photo(A):  # CircadianState::serotonin_photoperiod_modifier at an 8 h photoperiod
    return A.add(A.c("0.7"), A.mul(A.c("0.6"), A.div(A.sub(A.c("8.0"), A.c("6.0")), A.c("12.0"))))


relax("brain", "BrainState::apply_modulation", "serotonin_synthesis_multiplier",
      ("fn apply_modulation", "(target.max(0.0) - m.serotonin_synthesis_multiplier) * alpha;"),
      kx(_SMR, src="(-SEROTONIN_MODULATION_RATE * dt).exp()", tau_s=1 / num(_SMR)),
      lambda A: A.mul(A.mul(A.mul(A.mul(A.c("1.0"), A.c("1.0")), _photo(A)), A.c("1.0")), A.c("1.0")),
      states=(0.5, 1.0, 1.2), rng=(0.0, 2.0),
      also=(("fn apply_modulation", "let alpha = 1.0 - (-SEROTONIN_MODULATION_RATE * dt).exp();"),),
      scen="winter (8 h photoperiod) → target 0.8")

# chronobiology --------------------------------------------------------------------------------------------------------
linear("chronobiology", "CircadianState::tick", "phase_hours (circadian clock, h)",
       ("fn tick(", "self.phase_hours = wrap_24(self.phase_hours + dt_hours);"), hours, kind="clock",
       states=(0.5, 3.0, 7.0, 8.0, 12.0, 20.0), rng=(0.0, 24.0), tau_text="clock (24 h)",
       also=(("@brain", "fn step(", "let dt_hours = dt / 3600.0;"),), scen="dt_hours = dt / 3600")

# circuit --------------------------------------------------------------------------------------------------------------
relax("circuit", "NeuralPopulation::tick_unchecked", "rate", ("fn tick_unchecked", "self.rate += (target"),
      tx("0.5", src="(-dt / self.tau).exp()"), "0.5", states=(0.1, 0.3, 0.9),
      also=(("fn tick_unchecked", "let alpha = if self.tau > 0.0"),), tau_text="caller's τ (0.5 s here)",
      scen="τ 0.5 s (the tests'), resting 0.2 + input 0.3")

# coupling -------------------------------------------------------------------------------------------------------------
_WAKE = re.search(r"SleepStage::Wake => \(([^)]*)\)", "\n".join(CODE["coupling"])).group(1).split(", ")
_SNT = COUPLING["sleep_nt_smoothing"]
for _var, _t in zip(("acetylcholine", "serotonin", "norepinephrine", "histamine", "orexin"), _WAKE):
    relax("coupling", "apply_sleep_neurotransmitter_coupling", f"{_var}.baseline",
          ("fn apply_sleep_neurotransmitter_coupling", f"profile.{_var}.baseline +="),
          kx(_SNT, src="(-smoothing_rate * dt).exp()"), _t,
          also=(("fn apply_sleep_neurotransmitter_coupling", "let alpha = 1.0 - (-smoothing_rate * dt).exp();"),),
          scen=f"awake → target {_t}; sleep_nt_smoothing {_SNT}")
relax("coupling", "apply_circadian_hpa_coupling", "hpa.cortisol_baseline",
      ("fn apply_circadian_hpa_coupling", "hpa.cortisol_baseline +="),
      kx(COUPLING["circadian_hpa_smoothing"], src="(-smoothing_rate * dt).exp()"), "0.35",
      also=(("fn apply_circadian_hpa_coupling", "let alpha = 1.0 - (-smoothing_rate * dt).exp();"),),
      scen="circadian cortisol 0.35 (waking level)")
linear("coupling", "apply_dmn_hpa_coupling → HpaState::stress", "hpa.crh (rumination)",
       ("fn apply_dmn_hpa_coupling", "hpa.stress(dmn.rumination * params.dmn_hpa_gain * dt);"),
       lambda A, dt: stress_inc(A, A.mul(A.mul(A.c("0.6"), A.c(COUPLING["dmn_hpa_gain"])), dt)),
       also=STRESS_BODY, tau_text="+0.26 /h", scen="rumination 0.6")
linear("coupling", "apply_dmn_hpa_coupling", "hpa.feedback_gain (rumination)",
       ("fn apply_dmn_hpa_coupling", "- params.dmn_hpa_feedback_reduction * dmn.rumination * dt)"),
       lambda A, dt: A.mul(A.mul(A.c(COUPLING["dmn_hpa_feedback_reduction"]), A.c("0.6")), dt), sign=-1,
       states=(0.2, 0.3, 0.5), rng=(0.1, 1.0), tau_text="−0.09 /s", scen="rumination 0.6")
relax("coupling", "apply_dmn_hpa_coupling", "hpa.feedback_gain (restore)",
      ("fn apply_dmn_hpa_coupling", "hpa.feedback_gain += (params.dmn_hpa_feedback_default"), kx("0.05"),
      COUPLING["dmn_hpa_feedback_default"], states=(0.1, 0.3, 0.9),
      also=(("fn apply_dmn_hpa_coupling", "let restore_alpha = 1.0 - (-0.05 * dt).exp();"),))
_PFC = ("fn apply_nt_pfc_coupling_with_maturation", "let alpha = 1.0 - (-0.1 * dt).exp();")


def _wm_target(A):  # 0.7 · DA inverted-U (DA 0.4) · pfc_maturation (age 30)
    d = A.sub(A.c("0.4"), A.c("0.5"))
    da = A.sub(A.c("1.0"), A.mul(A.c("4.0"), A.mul(d, d)))
    rising = A.div(A.c("1.0"), A.add(A.c("1.0"), A.exp(A.mul(-A.c("0.3"), A.sub(A.c("30.0"), A.c("18.0"))))))
    return A.mul(A.mul(A.c("0.7"), da), A.mul(rising, A.c("1.0")))


relax("coupling", "apply_nt_pfc_coupling_with_maturation", "pfc.working_memory_capacity",
      ("fn apply_nt_pfc_coupling_with_maturation", "pfc.working_memory_capacity += (wm_target"), kx("0.1"),
      _wm_target, states=(0.3, 0.5, 0.9), rng=(0.3, 1.0), also=(_PFC,), scen="DA 0.4, age 30 → target 0.654")
for _var, _snip, _c, _sign, _scen in (
        ("pfc.executive_control (5-HT)", "(pfc.executive_control + serotonin_boost * alpha)",
         lambda A: A.mul(A.sub(A.c("0.7"), A.c("0.5")), A.c("0.2")), 1, "5-HT 0.7"),
        ("pfc.fatigue (cortisol)", "(pfc.fatigue + cortisol_impairment * alpha)",
         lambda A: A.mul(max(A.sub(A.c("0.6"), A.c("0.3")), 0.0), A.c("0.15")), 1, "cortisol 0.6"),
        ("pfc.fatigue (sleep debt)", "(pfc.fatigue + debt_penalty * alpha)",
         lambda A: A.mul(min(A.div(A.c("8.0"), A.c("24.0")), 1.0), A.c("0.1")), 1, "sleep debt 8 h"),
        ("pfc.executive_control (amygdala)", "(pfc.executive_control - amygdala_impairment * alpha)",
         lambda A: A.mul(max(A.sub(A.c("0.6"), A.c("0.3")), 0.0), A.c("0.2")), -1, "amygdala activation 0.6"),
        ("pfc.working_memory_capacity (threat)", "(pfc.working_memory_capacity - threat_wm_penalty * alpha)",
         lambda A: A.mul(A.mul(A.mul(A.c("0.6"), A.c("0.5")), A.c("1.0")), A.c("0.15")), -1,
         "threat response 0.3")):
    drive("coupling", "apply_nt_pfc_coupling_with_maturation", _var,
          ("fn apply_nt_pfc_coupling_with_maturation", _snip), kx("0.1"), _c, _sign, also=(_PFC,), scen=_scen)
_AMY = ("fn apply_nt_amygdala_coupling", "let alpha = 1.0 - (-0.15 * dt).exp();")
for _var, _snip, _c, _sign, _scen in (
        ("amygdala.activation (NE)", "(amygdala.activation + ne_boost * alpha)",
         lambda A: A.mul(A.c("0.3"), A.c(REGION["ne_amygdala_gain"])), 1, "NE 0.3"),
        ("amygdala.activation (5-HT)", "(amygdala.activation - serotonin_dampen * alpha)",
         lambda A: A.mul(A.c("0.5"), A.c(REGION["serotonin_amygdala_dampen"])), -1, "5-HT 0.5"),
        ("amygdala.activation (GABA)", "(amygdala.activation - gaba_dampen * alpha)",
         lambda A: A.mul(A.c("0.5"), A.c("0.15")), -1, "GABA 0.5"),
        ("amygdala.activation (PFC)", "(amygdala.activation - pfc_inhibit * alpha)",
         lambda A: A.mul(A.mul(A.c("0.5"), A.sub(A.c("1.0"), A.mul(A.c("0.0"), A.c("0.5")))),
                         A.c(REGION["pfc_amygdala_inhibit"])), -1, "impulse control 0.5")):
    drive("coupling", "apply_nt_amygdala_coupling", _var, ("fn apply_nt_amygdala_coupling", _snip), kx("0.15"),
          _c, _sign, also=(_AMY,), scen=_scen, states=(0.1, 0.3, 0.5, 0.9))
_HIP = ("fn apply_nt_hippocampus_coupling", "let alpha = 1.0 - (-0.1 * dt).exp();")
drive("coupling", "apply_nt_hippocampus_coupling", "hippocampus.encoding_strength (ACh)",
      ("fn apply_nt_hippocampus_coupling", "(hippocampus.encoding_strength + ach_boost * alpha)"), kx("0.1"),
      lambda A: A.mul(A.c("0.4"), A.c(REGION["ach_hippocampus_encoding"])), also=(_HIP,), scen="ACh 0.4")
relax("coupling", "apply_nt_hippocampus_coupling", "hippocampus.neurogenesis",
      ("fn apply_nt_hippocampus_coupling", "(bdnf_target - hippocampus.neurogenesis) * (1.0"),
      kx(REGION["bdnf_neurogenesis"], src="(-params.bdnf_neurogenesis * dt).exp()"), "0.5", scen="BDNF 0.5")
drive("coupling", "apply_nt_hippocampus_coupling", "hippocampus.encoding_strength (salience)",
      ("fn apply_nt_hippocampus_coupling", "(hippocampus.encoding_strength + salience_boost * alpha)"), kx("0.1"),
      lambda A: A.mul(A.mul(A.c("0.3"), A.c("0.1")), A.c("0.15")), also=(_HIP,),
      scen="salience 0.3, activation 0.1")
drive("coupling", "apply_nt_hippocampus_coupling", "hippocampus.consolidation_rate",
      ("fn apply_nt_hippocampus_coupling", "(hippocampus.consolidation_rate + sleep_boost * alpha)"), kx("0.1"),
      lambda A: A.mul(A.c("0.7"), A.c("0.3")), also=(_HIP,), scen="NREM3")
linear("coupling", "apply_amygdala_hpa_coupling → HpaState::stress", "hpa.crh (threat)",
       ("fn apply_amygdala_hpa_coupling", "hpa.stress(threat * gain * dt);"),
       lambda A, dt: stress_inc(A, A.mul(A.mul(A.c("0.3"), A.c(REGION["amygdala_hpa_gain"])), dt)),
       also=STRESS_BODY, tau_text="+0.097 /h", scen="threat response 0.3")
_BG = ("fn apply_nt_basal_ganglia_coupling", "let alpha = 1.0 - (-0.1 * dt).exp();")
for _var, _snip, _c, _scen in (
        ("bg.go_signal (DA)", "bg.go_signal = (bg.go_signal + go_boost * alpha)",
         lambda A: A.mul(A.c("0.4"), A.c(REGION["dopamine_bg_gain"])), "DA 0.4"),
        ("bg.nogo_signal (DA)", "(bg.nogo_signal + nogo_boost * alpha)",
         lambda A: A.mul(A.mul(A.sub(A.c("1.0"), A.c("0.4")), A.c(REGION["dopamine_bg_gain"])), A.c("0.5")),
         "DA 0.4"),
        ("bg.go_signal (goal)", "bg.go_signal = (bg.go_signal + goal_bias * alpha)",
         lambda A: A.mul(A.c("0.5"), A.c("0.1")), "goal maintenance 0.5"),
        ("bg.reward_prediction (context)", "(bg.reward_prediction + context_mod * alpha)",
         lambda A: A.mul(A.mul(A.c("0.5"), A.c("0.5")), A.c("0.1")), "context 0.5 × retrieval 0.5")):
    drive("coupling", "apply_nt_basal_ganglia_coupling", _var, ("fn apply_nt_basal_ganglia_coupling", _snip),
          kx("0.1"), _c, also=(_BG,), scen=_scen)
linear("coupling", "apply_nt_basal_ganglia_coupling", "bg.habit_strength (phasic DA)",
       ("fn apply_nt_basal_ganglia_coupling", "(bg.habit_strength + profile.dopamine_phasic * 0.01 * dt)"),
       lambda A, dt: A.mul(A.mul(A.c("0.3"), A.c("0.01")), dt), tau_text="+0.003 /s", scen="phasic DA 0.3")
_CB = ("fn apply_nt_cerebellum_coupling", "let alpha = 1.0 - (-0.1 * dt).exp();")
relax("coupling", "apply_nt_cerebellum_coupling", "cerebellum.adaptation_rate (BDNF)",
      ("fn apply_nt_cerebellum_coupling", "cerebellum.adaptation_rate += (bdnf_target"), kx("0.1"), "0.5",
      states=(0.1, 0.3, 0.9), also=(_CB,), scen="BDNF 0.5")
drive("coupling", "apply_nt_cerebellum_coupling", "cerebellum.motor_precision (sleep debt)",
      ("fn apply_nt_cerebellum_coupling", "(cerebellum.motor_precision - debt_penalty * alpha)"), kx("0.1"),
      lambda A: A.mul(min(A.div(A.c("8.0"), A.c("24.0")), 1.0), A.c("0.1")), -1, also=(_CB,),
      scen="sleep debt 8 h")
drive("coupling", "apply_nt_cerebellum_coupling", "cerebellum.adaptation_rate (NE)",
      ("fn apply_nt_cerebellum_coupling", "(cerebellum.adaptation_rate + ne_mod * alpha)"), kx("0.1"),
      lambda A: A.mul(A.c("0.3"), A.c("0.1")), also=(_CB,), scen="NE 0.3")

# dmn ------------------------------------------------------------------------------------------------------------------
linear("dmn", "DmnState::meditate", "meditation_depth", ("fn meditate", "(self.meditation_depth + 0.05 * dt)"),
       lambda A, dt: A.mul(A.c("0.05"), dt), tau_text="+0.05 /s")
linear("dmn", "DmnState::meditate", "dmn_activation", ("fn meditate", "self.meditation_depth * 0.1 * dt"),
       lambda A, dt: A.mul(A.mul(A.c("0.5"), A.c("0.1")), dt), sign=-1, tau_text="−0.05 /s",
       scen="meditation depth 0.5")
linear("dmn", "DmnState::meditate", "rumination", ("fn meditate", "self.meditation_depth * 0.15 * dt"),
       lambda A, dt: A.mul(A.mul(A.c("0.5"), A.c("0.15")), dt), sign=-1, tau_text="−0.075 /s",
       scen="meditation depth 0.5")
linear("dmn", "DmnState::update_rumination", "rumination (push)", ("fn update_rumination", "(self.rumination + push)"),
       lambda A, dt: A.mul(A.mul(A.mul(A.c("0.7"), -(-A.c("0.5"))), A.c("0.1")), dt),
       also=(("fn update_rumination", "let push = self.dmn_activation * (-emotional_valence) * 0.1 * dt;"),),
       tau_text="+0.035 /s", scen="DMN 0.7, valence −0.5")
linear("dmn", "DmnState::update_rumination", "rumination (decay)", ("fn update_rumination", "0.02 * dt).max(0.0)"),
       lambda A, dt: A.mul(A.c("0.02"), dt), sign=-1, tau_text="−0.02 /s")
decay("dmn", "DmnState::tick", "meditation_depth", ("fn tick(", "self.meditation_depth *="), tx("300.0"))

# eeg ------------------------------------------------------------------------------------------------------------------
_EEG_T = {  # BrainState::step's awake target at defaults: focus 0.5, meditation 0, amygdala 0.1
    "delta": lambda A: A.c("0.05"),
    "theta": lambda A: A.add(A.c("0.1"), A.mul(A.c("0.0"), A.c("0.3"))),
    "alpha": lambda A: A.add(A.mul(A.c("0.4"), A.sub(A.c("1.0"), A.c("0.5"))), A.mul(A.c("0.0"), A.c("0.2"))),
    "beta": lambda A: A.add(A.mul(A.c("0.3"), A.c("0.5")), A.c("0.1")),
    "gamma": lambda A: A.add(A.c("0.1"), A.mul(A.c("0.1"), A.c("0.2"))),
}
for _b, _t in _EEG_T.items():
    relax("eeg", "EegState::tick_toward", _b, ("fn tick_toward", f"self.{_b} += (target.{_b}"), kx("0.5"), _t,
          also=(("fn tick_toward", "let alpha = 1.0 - (-0.5 * dt).exp();"),), scen="awake target")

# gut_brain ------------------------------------------------------------------------------------------------------------
_GB = ("fn tick(", "let alpha = 1.0 - (-0.02 * dt).exp();")
relax("gut_brain", "GutBrainState::tick", "gut_serotonin", ("fn tick(", "self.gut_serotonin += (serotonin_target"),
      kx("0.02"), lambda A: A.add(A.c("0.3"), A.mul(A.c("0.6"), A.c("0.4"))), also=(_GB,),
      scen="diversity 0.6 → target 0.54")
relax("gut_brain", "GutBrainState::tick", "vagal_tone", ("fn tick(", "self.vagal_tone += (0.5 - self.vagal_tone)"),
      kx("0.01"), "0.5", states=(0.1, 0.3, 0.9))
relax("gut_brain", "GutBrainState::tick", "interoceptive_signal",
      ("fn tick(", "self.interoceptive_signal += (self.gut_serotonin * 0.5"), kx("0.02"),
      lambda A: A.mul(A.c("0.5"), A.c("0.5")), also=(_GB,), scen="gut 5-HT 0.5 → target 0.25")

# hpa ------------------------------------------------------------------------------------------------------------------
_DECAY_BODY = ("fn decay(", "(-dt / tau).exp()")


def _crh_rate(A):  # rate(900) + cortisol 0.2 · feedback 0.5 · rate(900)
    r = A.div(1.0, A.c(HPA_K["crh_feedback_tau_s"]))
    return A.add(A.div(1.0, A.c(HPA_K["crh_clearance_tau_s"])), A.mul(A.mul(A.c("0.2"), A.c("0.5")), r))


decay("hpa", "HpaState::tick", "crh", ("pub fn tick(", "self.crh = (self.crh * (-crh_rate * dt).exp())"),
      kx(_crh_rate, src="(-crh_rate * dt).exp()", tau_s=float(HPA_K["crh_clearance_tau_s"]) / 1.1),
      also=(("pub fn tick(", "let drive = self.cortisol"), ("pub fn tick(", "let feedback_rate"),
            ("pub fn tick(", "let crh_rate")), scen="cortisol 0.2 × feedback 0.5")
fixed("hpa", "HpaState::tick", "acth",
      ("pub fn tick(", "self.acth = (acth_target + (self.acth - acth_target) * acth_keep)"),
      tx(HPA_K["acth_tau_s"], src="(-dt / tau).exp()"),
      lambda A: A.div(min(A.mul(A.c("0.1"), A.c("1.67")), 1.0),
                      A.add(1.0, A.mul(A.c(HPA_K["pituitary_feedback"]), A.c("0.0")))),
      also=(("pub fn tick(", "let acth_keep = decay(dt, k.acth_tau_s);"), ("pub fn tick(", "let acth_target"),
            _DECAY_BODY), scen="CRH 0.1, no excess → target 0.167")
fixed("hpa", "HpaState::tick", "cortisol",
      ("pub fn tick(", "self.cortisol = (cort_target + (self.cortisol - cort_target) * cort_keep)"),
      tx(lambda A: A.div(A.c(HPA_K["cortisol_half_life_s"]), A.LN_2), src="(-dt / tau).exp()",
         tau_s=float(HPA_K["cortisol_half_life_s"]) / math.log(2)),
      lambda A: A.add(A.c("0.2"), A.mul(A.c(HPA_K["adrenal_gain"]),
                                        A.div(A.c("0.1"), A.add(A.c("0.1"), A.c(HPA_K["adrenal_half_saturation"]))))),
      also=(("pub fn tick(", "let cort_keep = decay(dt, k.cortisol_half_life_s / core::f32::consts::LN_2);"),
            ("pub fn tick(", "let cort_target"), _DECAY_BODY), states=(0.1, 0.2, 0.3, 0.5, 0.9),
      scen="ACTH 0.1 → target 0.7")


def _acc_rate(A):  # per_second(0.5 * allostatic_days_to_chronic * SECONDS_PER_DAY)
    return A.div(1.0, A.mul(A.mul(A.c("0.5"), A.c(HPA_K["allostatic_days_to_chronic"])), val(A, SPD)))


def _rec_rate(A):  # per_second(allostatic_recovery_days * SECONDS_PER_DAY)
    return A.div(1.0, A.mul(A.c(HPA_K["allostatic_recovery_days"]), val(A, SPD)))


_ALLO_STATES = (0.1, 0.3, 0.5, 0.9, 1.5, 2.5)
linear("hpa", "HpaState::tick", "allostatic_load (accumulation)",
       ("pub fn tick(", "(self.cortisol - self.cortisol_baseline) * k.allostatic_accumulation_rate() * dt;"),
       lambda A, dt: A.mul(A.mul(A.sub(A.c("0.7"), A.c("0.2")), _acc_rate(A)), dt),
       states=(0.0,) + _ALLO_STATES, rng=(0.0, 3.0),
       also=(("fn allostatic_accumulation_rate",
              "per_second(0.5 * self.allostatic_days_to_chronic * SECONDS_PER_DAY)"),),
       tau_text=f"1.0 in {HPA_K['allostatic_days_to_chronic']} d at +0.5", scen="cortisol 0.7, baseline 0.2")
linear("hpa", "HpaState::tick", "allostatic_load (recovery)",
       ("pub fn tick(", "(self.allostatic_load - k.allostatic_recovery_rate() * dt).max(0.0);"),
       lambda A, dt: A.mul(_rec_rate(A), dt), sign=-1, states=(0.05, 0.1, 0.3, 0.9, 1.5, 2.5), rng=(0.0, 3.0),
       also=(("fn allostatic_recovery_rate", "per_second(self.allostatic_recovery_days * SECONDS_PER_DAY)"),),
       tau_text=f"1.0 → 0 in {HPA_K['allostatic_recovery_days']} d")
fixed("hpa", "HpaState::tick", "sensitization",
      ("pub fn tick(", "(sens_target + (self.sensitization - sens_target) * sens_keep)"),
      tx(lambda A: A.mul(A.c(HPA_K["sensitization_tau_days"]), val(A, SPD)), src="(-dt / tau).exp()",
         tau_s=num(HPA_K["sensitization_tau_days"]) * num(SPD)),
      lambda A: min(A.div(A.c("1.5"), A.c("3.0")), 1.0), states=(0.0, 0.1, 0.3, 0.9),
      also=(("pub fn tick(", "let sens_keep = decay(dt, k.sensitization_tau_days * SECONDS_PER_DAY);"),
            ("pub fn tick(", "let sens_target"), _DECAY_BODY), scen="allostatic load 1.5 → target 0.5")

# inflammation ---------------------------------------------------------------------------------------------------------
_TAUS = {n: const("inflammation", n) for n in ("CYTOKINE_TAU", "NEURO_TAU", "SICKNESS_TAU", "MICROGLIA_TAU")}
relax("inflammation", "InflammationState::tick", "cytokine_level",
      ("fn tick(", "self.cytokine_level += (self.microglial_activation"),
      tx(_TAUS["CYTOKINE_TAU"], src="(-dt / CYTOKINE_TAU).exp()"), "0.45", states=(0.05, 0.1, 0.3, 0.9),
      also=(("fn tick(", "let cytokine_alpha"),), scen="microglia 0.45 (after infect(1.0))")
relax("inflammation", "InflammationState::tick", "neuroinflammation",
      ("fn tick(", "(neuro_target - self.neuroinflammation) * (1.0 - (-dt / NEURO_TAU).exp());"),
      tx(_TAUS["NEURO_TAU"], src="(-dt / NEURO_TAU).exp()"),
      lambda A: min(A.mul(max(A.div(A.sub(A.c("0.3"), val(A, _REST_ACT)), A.sub(1.0, val(A, _REST_ACT))), 0.0),
                          val(A, const("inflammation", "NEURO_GAIN"))), 1.0),
      also=(("fn tick(", "let excess ="), ("fn tick(", "let neuro_target")), states=(0.0,) + STD,
      scen="cytokines 0.3 → target 0.526")
relax("inflammation", "InflammationState::tick", "sickness_behavior",
      ("fn tick(", "(self.neuroinflammation - self.sickness_behavior) * (1.0 - (-dt / SICKNESS_TAU).exp());"),
      tx(_TAUS["SICKNESS_TAU"], src="(-dt / SICKNESS_TAU).exp()"), "0.4", states=(0.0,) + STD,
      scen="neuroinflammation 0.4")
fixed("inflammation", "InflammationState::tick", "microglial_activation",
      ("fn tick(", "+ (self.microglial_activation - RESTING_ACTIVATION) * (-dt / MICROGLIA_TAU).exp();"),
      tx(_TAUS["MICROGLIA_TAU"], src="(-dt / MICROGLIA_TAU).exp()"), _REST_ACT)

# neurotransmitter -----------------------------------------------------------------------------------------------------
_NT_SRC = "\n".join(CODE["neurotransmitter"])
_NT = dict(re.findall(r"(\w+): TransmitterState::at_baseline\(([^)]*)\)", _NT_SRC))
for _fn, _args in re.findall(r"fn (default_\w+)\(\) -> TransmitterState \{\s*TransmitterState::at_baseline\(([^)]*)\)",
                             _NT_SRC):
    for _field in re.findall(rf"(\w+): {_fn}\(\)", _NT_SRC):
        _NT[_field] = _args


def _nt(name, args):
    b, s, c = (a.strip() for a in args.split(","))

    def prep(A, dt):
        return (A.c(b), A.sub(1.0, A.exp(A.mul(-A.c(s), dt))), A.sub(1.0, A.exp(A.mul(-A.c(c), dt))))

    def step(A, x, p):
        diff = A.sub(p[0], x)
        return A.add(x, A.mul(diff, p[1] if diff > 0.0 else p[2]))

    Proc("neurotransmitter", "TransmitterState::tick_unchecked", f"{name}.level",
         ("fn tick_unchecked", "self.level += diff * (1.0 - (-rate * dt).exp());"), "relax", prep, step, target=b,
         tau_s=1 / float(s), tau_text=f"{1 / float(s):.3g} s up / {1 / float(c):.3g} s down",
         also=(("fn tick_unchecked", "let diff"), ("fn tick_unchecked", "let rate = if diff > 0.0")),
         check=("(-rate * dt).exp()",), scen=f"baseline {b}, synthesis {s}, clearance {c}")


assert len(_NT) == 12, _NT
for _name, _args in _NT.items():
    _nt(_name, _args)
decay("neurotransmitter", "NeurotransmitterProfile::tick_all", "dopamine_phasic",
      ("fn tick_all", "self.dopamine_phasic *= (-dt / 0.5).exp();"), tx("0.5"))

# pharmacology ---------------------------------------------------------------------------------------------------------
linear("pharmacology", "ActiveDrug::tick_pk_with", "time_since_admin (PK clock, s)",
       ("fn tick_pk_with", "self.time_since_admin += dt;"), lambda A, dt: dt, kind="clock",
       states=(0.0, 3600.0, 21600.0, 86400.0, 345600.0, 604800.0, 1.5e6, 3.0e6), rng=(0.0, 4.32e6),
       tau_text="clock (fluoxetine: 50 d to clear)", fmt=lambda x: f"{x:.0f} s ({x / 86400:.3g} d)")

# receptor -------------------------------------------------------------------------------------------------------------
_REC_SRC = "\n".join(CODE["receptor"])
_REC_FN = dict(re.findall(r"fn (default_\w+)\(\) -> ReceptorState \{\s*ReceptorState::new\(([^)]*)\)", _REC_SRC))
_REC_DEF = rs.block(_REC_SRC, r"impl Default for ReceptorMap \{")
_REC = {}
for _field, _args in re.findall(r"(\w+): ReceptorState::new\(([^)]*)\)", _REC_DEF):
    _REC[_field] = _args
for _field, _fn in re.findall(r"(\w+): (default_\w+)\(\)", _REC_DEF):
    _REC[_field] = _REC_FN[_fn]
assert len(_REC) == 19, _REC
relax("receptor", "ReceptorState::tick_with_ema_alpha", "occupancy_ema",
      ("fn tick_with_ema_alpha", "self.occupancy_ema += (occupancy - self.occupancy_ema) * ema_alpha;"),
      tx("300.0", src="(-dt / 300.0).exp()"), "0.8", states=(-0.5, 0.1, 0.3, 0.5, 0.9), rng=(-1.0, 1.0),
      also=(("fn occupancy_ema_alpha", "1.0 - (-dt / 300.0).exp()"), ("fn tick_all", "let ema_alpha"),
            ("fn tick_unchecked", "occupancy_ema_alpha(dt)"), ("fn tick_all", "self.$field.tick_with_ema_alpha")),
      scen="occupancy 0.8")


def _receptor(params, subtypes, ema_text, regime, states):
    base, tau, kdes, kup = (a.strip() for a in params.split(","))

    def prep(A, dt):
        ema = A.c(ema_text)
        e_ag, e_ant = max(ema, 0.0), max(-ema, 0.0)
        inv_tau = A.div(1.0, A.c(tau))
        drv = A.sub(A.mul(A.c(kup), e_ant), A.mul(A.c(kdes), e_ag))
        lb = A.add(inv_tau, A.mul(A.c(kup), A.sub(1.0, e_ag)))
        la = inv_tau
        b = A.c(base)
        return dict(A=A, b=b, dt=dt, drive=drv, lb=lb, la=la,
                    fb=A.add(b, A.div(drv, lb)), fa=A.add(b, A.div(drv, la)),
                    kb=A.exp(A.mul(-lb, dt)), ka=A.exp(A.mul(-la, dt)))

    def step(A, a0, p):
        b = p["b"]
        below = a0 < b
        lam, fx, keep = (p["lb"], p["fb"], p["kb"]) if below else (p["la"], p["fa"], p["ka"])
        a = A.add(fx, A.mul(A.sub(a0, fx), keep))  # relax(a0, b, lambda, drive, dt)
        if (below and a > b) or (not below and a < b):
            ttr = A.div(A.ln(A.div(A.sub(a0, fx), A.sub(b, fx))), lam)  # time_to_reach
            rest = min(max(A.sub(p["dt"], ttr), 0.0), p["dt"])
            olam, ofx = (p["la"], p["fa"]) if below else (p["lb"], p["fb"])
            a = A.add(ofx, A.mul(A.sub(b, ofx), A.exp(A.mul(-olam, rest))))
        return min(max(a, 0.0), 1.5)

    p = Proc("receptor", "ReceptorState::tick_with_ema_alpha", f"availability [{', '.join(subtypes)}] — {regime}",
             ("fn tick_with_ema_alpha", "let mut a = relax(a0, b, lambda, drive, dt);"), "receptor", prep, step,
             target=base, states=states, rng=(0.3, 1.3), tau_s=float(tau.replace("_", "")),
             rng_text="0–1.5 (scan 0.3–1.3)",
             tau_text=f"{float(tau.replace('_', '')) / 86400:.3g} d (k_des {float(kdes.replace('_', '')):.2g}, "
                      f"k_up {float(kup.replace('_', '')):.2g})",
             also=(("fn tick_with_ema_alpha", "let inv_tau"), ("fn tick_with_ema_alpha", "let drive ="),
                   ("fn tick_with_ema_alpha", "let lambda_below"), ("fn tick_with_ema_alpha", "let rest = "),
                   ("fn tick_with_ema_alpha", "a = relax(b, b, other, drive, rest);"),
                   ("fn relax(", "fixed + (a0 - fixed) * (-lambda * t).exp()"),
                   ("fn time_to_reach", "((a0 - fixed) / (b - fixed)).ln() / lambda")),
             scen=f"occupancy EMA {ema_text} held; parameters read from ReceptorMap::default")
    p.receptor = True


_GROUPS = {}
for _field, _args in _REC.items():
    _GROUPS.setdefault(", ".join(a.strip() for a in _args.split(",")), []).append(_field)
for _args, _fields in sorted(_GROUPS.items(), key=lambda kv: -float(kv[0].split(",")[1].replace("_", ""))):
    for _ema, _regime, _st in (("0.5", "agonist (EMA +0.5)", (1.0, 0.9, 0.7)),
                               ("0.0", "drug-free recovery / rebound (EMA 0)", (0.5, 0.7, 0.9, 1.2)),
                               ("-0.5", "antagonist (EMA −0.5)", (1.0, 1.1, 0.8))):
        _receptor(_args, _fields, _ema, _regime, _st)

# regions --------------------------------------------------------------------------------------------------------------
_R = "regions"
for _impl, _var, _snip, _k, _T, _also, _states, _scen in (
        ("PfcState", "fatigue", "self.fatigue += (0.0 - self.fatigue) * fatigue_alpha;", "0.01", "0.0",
         "let fatigue_alpha = 1.0 - (-0.01 * dt).exp();", STD, ""),
        ("PfcState", "executive_control", "self.executive_control += (resting - self.executive_control) * ec_alpha;",
         "0.05", lambda A: A.mul(A.c("0.5"), A.sub(A.c("1.0"), A.mul(A.c("0.4"), A.c("0.5")))),
         "let ec_alpha = 1.0 - (-0.05 * dt).exp();", STD, "fatigue 0.4 → resting 0.4"),
        ("PfcState", "working_memory_load", "self.working_memory_load += (0.0 - self.working_memory_load) * wm_alpha;",
         "0.02", "0.0", "let wm_alpha = 1.0 - (-0.02 * dt).exp();", STD, ""),
        ("PfcState", "goal_maintenance", "self.goal_maintenance += (0.3 - self.goal_maintenance) * gm_alpha;", "0.01",
         "0.3", "let gm_alpha = 1.0 - (-0.01 * dt).exp();", STD, ""),
        ("AmygdalaState", "activation", "self.activation += (resting - self.activation)", "0.15",
         lambda A: A.add(A.c("0.1"), A.mul(A.c("0.2"), A.c("0.1"))), "let resting = 0.1 + self.fear_conditioning",
         STD, "fear conditioning 0.2 → resting 0.12"),
        ("AmygdalaState", "threat_level", "self.threat_level += (0.0 - self.threat_level)", "0.2", "0.0", None, STD,
         ""),
        ("AmygdalaState", "salience", "self.salience += (0.1 - self.salience)", "0.1", "0.1", None, STD, ""),
        ("AmygdalaState", "habituation", "self.habituation += (0.0 - self.habituation)", "0.005", "0.0", None, STD, ""),
        ("HippocampusState", "encoding_strength", "self.encoding_strength += (0.4 - self.encoding_strength)", "0.08",
         "0.4", None, STD, ""),
        ("HippocampusState", "consolidation_rate", "self.consolidation_rate += (0.2 - self.consolidation_rate)", "0.03",
         "0.2", None, STD, ""),
        ("HippocampusState", "context_signal", "self.context_signal += (0.3 - self.context_signal)", "0.05", "0.3",
         None, STD, ""),
        ("HippocampusState", "retrieval_strength", "self.retrieval_strength += (0.4 - self.retrieval_strength)", "0.04",
         "0.4", None, STD, ""),
        ("HippocampusState", "neurogenesis", "self.neurogenesis += (0.5 - self.neurogenesis)", "0.001", "0.5", None,
         (0.1, 0.3, 0.9), ""),
        ("BasalGangliaState", "go_signal", "self.go_signal += (0.3 - self.go_signal)", "0.1", "0.3", None, STD, ""),
        ("BasalGangliaState", "nogo_signal", "self.nogo_signal += (0.3 - self.nogo_signal)", "0.1", "0.3", None, STD,
         ""),
        ("BasalGangliaState", "prediction_error", "self.prediction_error += (0.0 - self.prediction_error)", "0.3",
         "0.0", None, STD, ""),
        ("BasalGangliaState", "reward_prediction", "self.reward_prediction += (0.3 - self.reward_prediction)", "0.005",
         "0.3", None, STD, ""),
        ("CerebellumState", "error_signal", "self.error_signal += (0.0 - self.error_signal)", "0.2", "0.0", None, STD,
         ""),
        ("CerebellumState", "motor_precision (consolidation)",
         "self.motor_precision += (0.8 - self.motor_precision) * consolidation;", "0.002", "0.8",
         "let consolidation = 1.0 - (-0.002 * dt).exp();", STD, ""),
        ("CerebellumState", "timing_accuracy", "self.timing_accuracy += (0.7 - self.timing_accuracy)", "0.003", "0.7",
         None, STD, ""),
        ("RewardCircuitState", "vta_activity", "self.vta_activity += (0.3 - self.vta_activity)", "0.1", "0.3", None,
         STD, ""),
        ("RewardCircuitState", "incentive_salience", "(salience_target - self.incentive_salience) * (1.0", "0.08",
         lambda A: A.mul(A.c("0.3"), A.add(A.c("1.0"), A.mul(A.c("0.4"), A.c("0.5")))),
         "let salience_target = self.vta_activity", STD, "VTA 0.3, sensitization 0.4 → target 0.36"),
        ("RewardCircuitState", "satiation", "self.satiation += (0.0 - self.satiation)", "0.03", "0.0", None, STD, ""),
        ("RewardCircuitState", "sensitization", "self.sensitization += (0.0 - self.sensitization)", "0.0005", "0.0",
         None, STD, ""),
        ("AccState", "conflict_signal", "self.conflict_signal += (0.1 - self.conflict_signal) * alpha;", "0.15", "0.1",
         "let alpha = 1.0 - (-0.15 * dt).exp();", STD, ""),
        ("AccState", "error_detection", "self.error_detection += (0.0 - self.error_detection)", "0.2", "0.0", None, STD,
         ""),
        ("AccState", "effort_allocation", "self.effort_allocation += (effort_target - self.effort_allocation) * alpha;",
         "0.15", lambda A: A.add(A.mul(A.c("0.1"), A.c("0.6")), A.mul(A.c("0.0"), A.c("0.4"))),
         "let alpha = 1.0 - (-0.15 * dt).exp();", STD, "conflict 0.1 → target 0.06"),
        ("InsulaState", "disgust", "self.disgust += (0.0 - self.disgust) * alpha;", "0.1", "0.0",
         "let alpha = 1.0 - (-0.1 * dt).exp();", STD, ""),
        ("InsulaState", "pain", "self.pain += (0.0 - self.pain)", "0.08", "0.0", None, STD, ""),
        ("InsulaState", "empathy", "self.empathy += (0.3 - self.empathy)", "0.03", "0.3", None, STD, ""),
        ("InsulaState", "body_awareness", "self.body_awareness += (0.5 - self.body_awareness)", "0.05", "0.5", None,
         (0.1, 0.3, 0.9), "")):
    relax(_R, f"{_impl}::tick", _var, (f"impl {_impl}", "fn tick(", _snip), kx(_k), _T, states=_states,
          also=(((f"impl {_impl}", "fn tick(", _also),) if _also else ()), scen=_scen)
linear(_R, "CerebellumState::tick", "motor_precision (error correction)",
       ("impl CerebellumState", "fn tick(",
        "self.motor_precision -= self.error_signal * self.adaptation_rate * 0.05 * dt;"),
       lambda A, dt: A.mul(A.mul(A.mul(A.c("0.15"), A.c("0.5")), A.c("0.05")), dt), sign=-1, tau_text="−0.0038 /s",
       scen="error 0.15 (< 0.2), adaptation 0.5")
linear(_R, "CerebellumState::practice", "motor_precision", ("fn practice", "(self.motor_precision + 0.01 * dt)"),
       lambda A, dt: A.mul(A.c("0.01"), dt), tau_text="+0.01 /s")
linear(_R, "CerebellumState::practice", "timing_accuracy", ("fn practice", "(self.timing_accuracy + 0.005 * dt)"),
       lambda A, dt: A.mul(A.c("0.005"), dt), tau_text="+0.005 /s")
decay(_R, "LocusCoeruleusState::tick_toward", "phasic_burst", ("fn tick_toward", "self.phasic_burst *="), tx("0.3"))
relax(_R, "LocusCoeruleusState::tick_toward", "tonic_rate", ("fn tick_toward", "self.tonic_rate += (resting_tonic"),
      kx("0.05"), "0.3", states=(0.1, 0.5, 0.9), scen="awake: resting tonic 0.3")
relax(_R, "RapheState::tick_with_autoreceptor", "firing_rate",
      ("fn tick_with_autoreceptor", "self.firing_rate += (target - self.firing_rate) * alpha;"), kx("0.05"),
      lambda A: min(max(A.sub(A.c("0.6"), A.mul(A.mul(A.c("0.5"), A.c("0.5")), A.c("1.0"))), 0.1), 0.8),
      also=(("fn tick_with_autoreceptor", "let alpha = 1.0 - (-0.05 * dt).exp();"),
            ("fn tick_with_autoreceptor", "let target = (0.6 - self.autoreceptor_inhibition)")),
      scen="5-HT 0.5, 5-HT1A availability 1 → target 0.35")
_INS = ("fn update_from_body", "let alpha = 1.0 - (-0.1 * dt).exp();")
drive(_R, "InsulaState::update_from_body", "body_awareness",
      ("fn update_from_body", "+ (autonomic_sympathetic * 0.3 + sickness * 0.2) * alpha)"), kx("0.1"),
      lambda A: A.add(A.mul(A.c("0.3"), A.c("0.3")), A.mul(A.c("0.4"), A.c("0.2"))), also=(_INS,),
      scen="sympathetic 0.3, sickness 0.4")
drive(_R, "InsulaState::update_from_body", "pain", ("fn update_from_body", "(self.pain + sickness * 0.15 * alpha)"),
      kx("0.1"), lambda A: A.mul(A.c("0.4"), A.c("0.15")), also=(_INS,), scen="sickness 0.4")

# sleep ----------------------------------------------------------------------------------------------------------------
_ADEN = ("fn tick_adenosine", "let alpha_w = 1.0 - (-dt_hours / 18.2).exp();")
relax("sleep", "SleepState::tick_adenosine (awake)", "adenosine (Process S rise)",
      ("fn tick_adenosine", "self.adenosine += (1.0 - self.adenosine) * alpha_w;"), tx("18.2", hours=True), "1.0",
      states=(0.1, 0.3, 0.5, 0.8, 0.9), also=(_ADEN,), scen="dt_hours = dt / 3600")
linear("sleep", "SleepState::tick_adenosine (awake)", "sleep_debt (h)",
       ("fn tick_adenosine", "self.sleep_debt += dt_hours.max(0.0) * 0.125;"),
       lambda A, dt: A.mul(hours(A, dt), A.c("0.125")), states=(0.0, 0.5, 3.0, 6.0, 12.0, 20.0), rng=(0.0, 24.0),
       tau_text="+1 h per 8 h awake")
decay("sleep", "SleepState::tick_adenosine (asleep)", "adenosine (Process S decay)",
      ("fn tick_adenosine", "self.adenosine *= (-dt_hours / 4.2).exp();"), tx("4.2", hours=True))
linear("sleep", "SleepState::tick_adenosine (asleep)", "sleep_debt (h)",
       ("fn tick_adenosine", "self.sleep_debt = (self.sleep_debt - dt_hours * 0.25).max(0.0);"),
       lambda A, dt: A.mul(hours(A, dt), A.c("0.25")), sign=-1, states=(0.5, 3.0, 6.0, 12.0, 20.0), rng=(0.0, 24.0),
       tau_text="−1 h per 4 h asleep")
linear("sleep", "SleepState::tick_adenosine (asleep)", "total_sleep (h)",
       ("fn tick_adenosine", "self.total_sleep += dt_hours;"), hours, kind="clock", states=(1.0, 3.0, 6.0, 9.0),
       rng=(0.0, 12.0), tau_text="clock (h)")
linear("sleep", "SleepState::tick_stage_transitions", "time_in_stage (h)",
       ("fn tick_stage_transitions", "self.time_in_stage += dt_hours;"), hours, kind="clock",
       states=(0.05, 0.2, 0.4, 0.7), rng=(0.0, 1.5), tau_text="stage timer (≤ 0.75 h)")

# spiking --------------------------------------------------------------------------------------------------------------
fixed("spiking", "LifNeuron::tick", "v (mV)",
      ("impl LifNeuron", "fn tick(", "self.v = v_inf + (self.v - v_inf) * (-dt / tau).exp();"),
      tx("15.0", src="(-dt / tau).exp()"), lambda A: A.add(A.c("-65.0"), A.mul(A.c("10.0"), A.c("0.8"))),
      states=(-70.0, -65.0, -60.0), rng=(-70.0, -55.0), dt_unit="ms", tau_text="15 ms (dt in ms)",
      also=(("impl LifNeuron", "fn tick(", "let tau = self.tau_m.max(f32::EPSILON);"),
            ("impl LifNeuron", "fn tick(", "let v_inf")), scen="input 0.8 → v∞ −57 mV")
linear("spiking", "LifNeuron::tick", "refractory_remaining_ms",
       ("impl LifNeuron", "fn tick(", "self.refractory_remaining_ms -= dt;"), lambda A, dt: dt, sign=-1,
       states=(0.5, 1.0, 1.9), rng=(0.0, 2.0), dt_unit="ms", tau_text="2 ms countdown (dt in ms)",
       also=(("impl LifNeuron", "fn tick(", "dt -= self.refractory_remaining_ms;"),))
relax("spiking", "BcmRule::update_threshold", "theta_m", ("fn update_threshold", "self.theta_m += (target"),
      tx("1000.0", src="(-dt / self.tau_theta).exp()"), lambda A: A.mul(A.c("0.9"), A.c("0.9")),
      also=(("fn update_threshold", "let alpha = if self.tau_theta > 0.0"), ("fn update_threshold", "let target")),
      dt_unit="τ's unit", tau_text="1000 (caller's unit)", scen="post activity 0.9 → target 0.81")

# Sites that are not slow processes, each with its reason.
for _mod, _path, _why in (
        ("brain", ("fn pfc_maturation", "let rising"), "age curve: a function of age_years, no dt"),
        ("brain", ("pub fn tick(", "let steps = ((dt / max_step).ceil()"), "sub-step count (probe P1)"),
        ("brain", ("pub fn tick(", "let step = dt / steps as f32;"), "sub-step size (probe P1); dt ≤ 1 s here"),
        ("brain", ("fn step(", "let dt_hours = dt / 3600.0;"),
         "unit conversion, modelled inside every hour-based process"),
        ("chronobiology", ("fn cortisol_curve", "CAR_AMPLITUDE * x * (1.0 - x).exp()"),
         "CAR pulse: a function of the clock's phase, recomputed each tick (the clock is the accumulator)"),
        ("pharmacology", ("fn new(tmax", "let peak = (-ke * tmax).exp()"), "absorption normalisation, once per drug"),
        ("pharmacology", ("fn relative_concentration", "Self::Bateman { ka, ke, norm } => norm"),
         "concentration as a function of the PK clock (the clock is the accumulator)"),
        ("pharmacology", ("fn relative_concentration", "x * (1.0 - x).exp()"), "the same, Coincident limit"),
        ("pharmacology", ("fn relative_concentration", "Self::Instant { ke } => (-ke * t).exp(),"),
         "the same, no absorption phase"),
        ("spiking", ("impl IzhikevichNeuron", "let full_steps = (dt_ms / MAX_STEP_MS) as u64;"),
         "Izhikevich sub-step count (probe P1)"),
        ("spiking", ("impl IzhikevichNeuron", "let remainder = dt_ms - full_steps as f32 * MAX_STEP_MS;"),
         "Izhikevich sub-step remainder (probe P1)"),
        ("spiking", ("fn euler_step", "self.v += step_ms * (0.04 * self.v * self.v"),
         "Izhikevich forward Euler in mV at ≤ 0.5 ms: millisecond dynamics, steps far above an ulp; not slow"),
        ("spiking", ("fn euler_step", "self.u += step_ms * self.a * (self.b * self.v - self.u);"),
         "Izhikevich recovery variable, the same"),
        ("spiking", ("fn apply_stdp", "rule.a_plus * (-delta_t / rule.tau_plus).exp()"),
         "STDP kernel of a spike-time difference (f64 clock); no dt"),
        ("spiking", ("fn apply_stdp", "-rule.a_minus * (-delta_t / rule.tau_minus).exp()"), "the same, LTD")):
    _ls, _ = statement(_mod, locate(_mod, _path))
    EXCLUDED.append((_mod, _ls[0], _why, {(_mod, k) for k in _ls}))


# ── The completeness check ───────────────────────────────────────────

_DT = r"\b(?:dt|dt_hours|dt_ms|step_ms)\b"


def sites():
    """Every line of library code a slow process could live on (see the module docstring)."""
    out = {}
    for m in MODS:
        L = CODE[m]
        factors = set()
        for i, line in enumerate(L):
            mm = re.match(r"\s*let (?:mut )?(\w+)(?:: \w+)? = ", line)
            if mm:
                _, text = statement(m, i + 1)
                if re.search(r"\.exp\(\)|\bdecay\(|occupancy_ema_alpha\(", text) and re.search(_DT, text):
                    factors.add(mm.group(1))
        for i, line in enumerate(L):
            s = line.strip()
            if not s or re.match(r"(pub(\(crate\))? )?fn |#\[|tracing::", s) or "validate_dt(" in s:
                continue
            hit = ".exp()" in s
            hit |= re.search(_DT, s) is not None and re.search(
                rf"[-+*/]=|[-+*/]\s*\(?{_DT}|{_DT}\s*[-+*/]|{_DT}\.max\(", s) is not None
            hit |= re.search(r"\b(?:relax|decay|time_to_reach|occupancy_ema_alpha)\(", s) is not None
            uses = [f for f in factors
                    if re.search(rf"(?<![.\w]){f}\b(?!: )", s) and not re.match(rf"let (?:mut )?{f}\b", s)]
            hit |= bool(uses)
            if hit:
                out[(m, i + 1)] = s
    return out


def check_complete():
    claimed = set()
    for p in PROCS:
        claimed |= p.claims
    for e in EXCLUDED:
        claimed |= e[3]
    missing = {k: v for k, v in sites().items() if k not in claimed}
    if missing:
        print("p6: library sites no process or exclusion claims (a slow process may be missing):", file=sys.stderr)
        for (m, ln), s in sorted(missing.items()):
            print(f"  {m}.rs:{ln}: {s}", file=sys.stderr)
        raise SystemExit(1)
    return len(sites())


# ── Measurements ─────────────────────────────────────────────────────

WINDOW = 1000
REL_BIAS = 0.01  # |relative error| counted as a bias
REL_MINOR = 0.001


class Ctx:
    """One process at one dt: the per-dt factors of both models."""

    def __init__(self, p, dt):
        self.p, self.dt = p, dt
        self.p32 = p.prep(F32, f32(dt))
        self.p64 = p.prep(F64, dt)
        self.T32 = None if p.target is None else val(F32, p.target)
        self.T64 = None if p.target is None else val(F64, p.target)

    def s32(self, x):
        return self.p.step(F32, x, self.p32)

    def s64(self, x):
        return self.p.step(F64, x, self.p64)

    def scale(self, x0):
        p = self.p
        if p.kind == "receptor":
            fx = self.p64["fb"] if x0 < self.p64["b"] else self.p64["fa"]
            return abs(fx - x0)
        if self.T64 is not None:
            return abs(self.T64 - x0)
        return p.rng[1] - p.rng[0]


def window(ctx, x0):
    """(N, Δ f32, Δ exact, frozen) from x0 over the measuring window. `frozen`: the f32 state did not move in the
    window's second half (all of it for N = 1) while the exact one did, which also catches a state that moves an ulp
    onto a fixed point and stops there."""
    d1 = ctx.s64(x0) - x0
    n = WINDOW if d1 == 0 else int(min(WINDOW, max(1, math.floor(0.01 * ctx.scale(x0) / abs(d1)))))
    a = b = x0
    half = n // 2
    am, bm = x0, x0
    for i in range(n):
        if i == half:
            am, bm = a, b
        a = ctx.s32(a)
        b = ctx.s64(b)
    frozen = a == am and b != bm
    return n, a - x0, b - x0, frozen


def uniform(p):
    lo, hi = p.rng
    return sorted({f32(lo + (hi - lo) * i / 200) for i in range(201)})


def grid(p, ctx):
    lo, hi = p.rng
    pts = set(uniform(p))
    if p.kind in ("relax", "fixed", "receptor") and ctx.T64 is not None:
        t = ctx.T32 if p.kind != "receptor" else 1.0
        span = max(hi - t, t - lo)
        d = 1e-9
        while d < span:
            pts |= {t - d, t + d}
            d *= 1.12
    else:
        pos = max(lo, 1e-7 * hi) if lo <= 0 else lo
        x = pos
        while x < hi:
            pts.add(x)
            x *= 1.05
    return sorted({f32(x) for x in pts if lo <= x <= hi})


def scan(p, ctx):
    """The states on the grid where the f32 step does nothing and the exact one moves."""
    out = []
    for x in grid(p, ctx):
        if ctx.s32(x) == x:
            e = ctx.s64(x) - x
            if e != 0 and abs(e) > 1e-12 * max(1.0, abs(x)):
                out.append(x)
    return out


def region(p, ctx, stalled):
    """(text, significant) describing where f32 stalls inside the process's range."""
    lo, hi = p.rng
    if not stalled:
        return "", False
    if p.kind in ("relax", "fixed"):
        d = max(abs(x - ctx.T32) for x in stalled)
        sig = d >= 0.01 * (hi - lo)
        return f"stops {d:.2g} short of target", sig
    if p.kind in ("decay", "receptor"):
        fz = [x for x in uniform(p) if frozen1(ctx, x)]
        frac = len(fz) / len(uniform(p))
        if frac < 0.005:
            return "", False
        if frac >= 0.995:
            return "frozen everywhere", True
        return f"frozen on {frac:.0%} of [{lo:g}, {hi:g}] (within {min(fz):.3g}–{max(fz):.3g})", frac >= 0.01
    onset = min(stalled)
    below = [x for x in grid(p, ctx) if x < onset]
    prev = max(below) if below else lo
    e = math.ceil(math.log2(onset)) if onset > 0 else 0
    while 2.0 ** (e - 1) > prev:
        e -= 1
    rel = "≥"
    if prev < 2.0 ** e <= onset:
        if frozen1(ctx, 2.0 ** e):
            onset = 2.0 ** e
        elif frozen1(ctx, _step_ulps(2.0 ** e, 1)):  # a decrement leaves the binade at 2^e itself
            onset, rel = 2.0 ** e, ">"
    above = [x for x in grid(p, ctx) if x > onset]
    full = all(x in set(stalled) for x in above)
    return f"stops at x {rel} {p.fmt(onset)}" + ("" if full else " (partly)"), True


def frozen1(ctx, x):
    return ctx.s32(x) == x and ctx.s64(x) != x


def measure():
    res = []
    for p in PROCS:
        per_dt = []
        for dt, label in DTS:
            ctx = Ctx(p, dt)
            rows = []
            for s in p.states:
                x0 = f32lit(repr(s))
                if ctx.T64 is not None and p.kind in ("relax", "fixed") and abs(ctx.T64 - x0) < 1e-6:
                    continue
                n, d32, d64, frozen = window(ctx, x0)
                stall = frozen
                rel = None if d64 == 0 else (d32 - d64) / d64
                rows.append(dict(x0=x0, n=n, d32=d32, d64=d64, rel=rel, stall=stall))
            stalled = scan(p, ctx)
            rtext, rsig = region(p, ctx, stalled)
            per_dt.append(dict(label=label, dt=dt, rows=rows, region=rtext, region_sig=rsig, ctx=ctx))
        res.append((p, per_dt))
    return res


def classify(d):
    """'stall', 'bias', 'minor' or 'ok' for one process at one dt, and the worst relative error."""
    stall = any(r["stall"] for r in d["rows"]) or d["region_sig"]
    rels = [abs(r["rel"]) for r in d["rows"] if r["rel"] is not None and not r["stall"]]
    worst = max(rels) if rels else 0.0
    if stall:
        return "stall", worst
    if worst >= REL_BIAS:
        return "bias", worst
    return ("minor" if worst >= REL_MINOR else "ok"), worst


ORDER = {"stall": 3, "bias": 2, "minor": 1, "ok": 0}


def flagged_from(per):
    """The largest dt at which the process stalls or biases by ≥ 1%."""
    for d in reversed(per):
        if classify(d)[0] in ("stall", "bias"):
            return d["label"]
    return "—"


def receptor_cell(ds):
    """One dt of a receptor regime, over its parameter sets."""
    cls = [classify(d)[0] for d in ds]
    n, ns = len(ds), cls.count("stall")
    rels = []
    for d in ds:
        r = [x["rel"] for x in d["rows"] if x["rel"] is not None and not x["stall"]]
        if r:
            rels.append(max(r, key=abs))
    fr = [float(m.group(1)) for d in ds for m in [re.search(r"frozen on (\d+)%", d["region"])] if m]
    fr += [100.0 for d in ds if d["region"] == "frozen everywhere"]
    parts = []
    if ns == n:
        parts.append(f"**STALL** (all {n} sets)")
    elif ns:
        parts.append(f"**STALL** in {ns}/{n} sets")
    if rels and ns < n:
        lo, hi = min(rels), max(rels)
        big = max(abs(lo), abs(hi)) >= REL_BIAS
        rng = f"{lo:+.0%} … {hi:+.0%}"
        parts.append(f"**{rng}**" if big and not ns else rng)
    if fr:
        parts.append(f"frozen on {min(fr):.0f}–{max(fr):.0f}% of range" if min(fr) != max(fr)
                     else f"frozen on {fr[0]:.0f}% of range")
    return "; ".join(parts) or "<0.1%"


def cell(d):
    cls, worst = classify(d)
    signed = max((r for r in d["rows"] if r["rel"] is not None and not r["stall"]),
                 key=lambda r: abs(r["rel"]), default=None)
    sv = signed["rel"] if signed else 0.0
    txt = "**STALL**" if any(r["stall"] for r in d["rows"]) else (
        f"**{sv:+.0%}**" if abs(sv) >= REL_BIAS else (f"{sv:+.1%}" if abs(sv) >= REL_MINOR else "<0.1%"))
    if d["region_sig"]:
        txt += f"; {d['region']}"
    elif cls == "stall" and d["region"]:
        txt = "**STALL**; " + d["region"]
    return txt


# ── Long runs: the accumulators and clocks over days ─────────────────

def run_linear(x0, inc, sign, n_max, x_stop=None):
    """f32 `x ± inc` from x0 for up to n_max ticks, or until x passes x_stop: (ticks, x, stalled). Exact
    fast-forward inside a binade, where the step is constant or period-2 (a tie)."""
    x, n = x0, 0
    while n < n_max:
        if x_stop is not None and ((sign > 0 and x >= x_stop) or (sign < 0 and x <= x_stop)):
            break
        xs = [x]
        for _ in range(4):
            xs.append(f32(xs[-1] + sign * inc))
        st = [xs[i + 1] - xs[i] for i in range(4)]
        if st[0] == 0.0:
            return n, x, True
        if x > 0:
            _, e = math.frexp(x)
            lo, hi = 2.0 ** (e - 1), 2.0 ** e
            per = 1 if st[0] == st[1] == st[2] == st[3] else (2 if st[0] == st[2] and st[1] == st[3] else 0)
            if per and lo <= min(xs) and max(xs) < hi:
                S = sum(st[:per])
                room = (hi - x) if sign > 0 else (x - lo)
                if x_stop is not None:
                    room = min(room, abs(x_stop - x))
                k = int(room // abs(S)) - 2
                k = min(k, (n_max - n) // per)
                if k > 0:
                    x += k * S
                    n += k * per
                    continue
        x = xs[1]
        n += 1
    return n, x, False


def _proc(owner_prefix, var_prefix):
    return next(p for p in PROCS if p.owner.startswith(owner_prefix) and p.var.startswith(var_prefix))


def long_runs():
    out = []
    clock = _proc("CircadianState::tick", "phase_hours")
    out.append("**Circadian clock** (`phase_hours += dt_hours`, wrapped at 24 h): simulated time for the clock to "
               "go round once (exact: 24 h).\n")
    out.append("| dt | simulated hours per f32 circadian day | the f32 day is |")
    out.append("|---|---|---|")
    for dt, label in DTS:
        inc = clock.prep(F32, f32(dt))
        n, x, stalled = run_linear(0.0, inc, 1, 10 ** 9, x_stop=24.0)
        h = n * dt / 3600
        out.append(f"| {label} | {h:.4f} h | {abs(h - 24) * 60:.1f} min {'longer' if h > 24 else 'shorter'} |")
    out.append("")

    pk = _proc("ActiveDrug::tick_pk_with", "time_since_admin")
    out.append("**PK clock** (`time_since_admin += dt`, seconds): where it stops, and what it reads after a given "
               "simulated time.\n")
    out.append("| dt | stops at (reading) | simulated time to get there | reads after 4 d | after 7 d | after 30 d |")
    out.append("|---|---|---|---|---|---|")
    stops = {}
    for dt, label in DTS:
        inc = pk.prep(F32, f32(dt))
        n, x, stalled = run_linear(0.0, inc, 1, int(400 * 86400 / dt))
        stops[label] = (x if stalled else math.inf, n * dt)
        reads = []
        for days in (4, 7, 30):
            _, r, _ = run_linear(0.0, inc, 1, int(round(days * 86400 / dt)))
            reads.append(f"{r / 86400:.3f} d")
        out.append(f"| {label} | {x / 86400:.3f} d ({x:.0f} s) | {n * dt / 86400:.3f} d | " + " | ".join(reads) + " |"
                   if stalled else f"| {label} | no stop within 400 d | — | " + " | ".join(reads) + " |")
    out.append("")
    out.append("Drugs whose elimination outlasts the stop are never removed (`is_negligible` needs the clock past the "
               "point where plasma < 0.001); their plasma concentration freezes at the stop:\n")
    out.append("| drug (t½, Tmax) | exact: cleared after | " + " | ".join(DT_LABEL[lb] for _, lb in DTS) + " |")
    out.append("|---|---|" + "---|" * len(DTS))
    for name, hl, tmax in drug_profiles():
        conc = bateman(hl, tmax)
        t_neg = negligible_time(conc, tmax)
        cells = []
        for dt, label in DTS:
            stop, _ = stops[label]
            if t_neg < stop:
                n, _, _ = run_linear(0.0, f32(dt), 1, 10 ** 12, x_stop=t_neg)
                cells.append(f"cleared after {n * dt / 86400:.2f} d")
            else:
                cells.append(f"**never; frozen at {conc(stop):.3g}**")
        out.append(f"| {name} ({hl / 3600:.3g} h, {tmax / 3600:.3g} h) | {t_neg / 86400:.2f} d | " + " | ".join(cells)
                   + " |")
    out.append("")

    hpa_acc = _proc("HpaState::tick", "allostatic_load (accumulation)")
    hpa_rec = _proc("HpaState::tick", "allostatic_load (recovery)")
    debt_w = _proc("SleepState::tick_adenosine (awake)", "sleep_debt")
    debt_s = _proc("SleepState::tick_adenosine (asleep)", "sleep_debt")
    tot = _proc("SleepState::tick_adenosine (asleep)", "total_sleep")
    out.append("**Accumulators over their own time scales** (f32 from the start state, against the exact figure):\n")
    out.append("| accumulator | exact | " + " | ".join(DT_LABEL[lb] for _, lb in DTS) + " |")
    out.append("|---|---|" + "---|" * len(DTS))

    def row(title, exact, fn):
        out.append(f"| {title} | {exact} | " + " | ".join(fn(dt) for dt, _ in DTS) + " |")

    def to_reach(p, x0, x_stop, sign, unit_s, unit):
        def fn(dt):
            n, x, st = run_linear(x0, p.prep(F32, f32(dt)), sign, int(400 * 86400 / dt), x_stop=x_stop)
            return f"**stops at {x:.4g}**" if st else f"{n * dt / unit_s:.3g} {unit}"
        return fn

    def after(p, x0, secs, sign):
        def fn(dt):
            n, x, st = run_linear(x0, p.prep(F32, f32(dt)), sign, int(round(secs / dt)))
            return f"**{x:.4g} (stopped)**" if st else f"{x:.4g}"
        return fn

    row("allostatic load 0 → 1.0 (`is_chronic`) at +0.5 cortisol excess", "10 d",
        to_reach(hpa_acc, 0.0, 1.0, 1, 86400, "d"))
    row("allostatic load 1.0 → 0 at baseline cortisol", "30 d", to_reach(hpa_rec, 1.0, 0.0, -1, 86400, "d"))
    row("allostatic load 3.0 → 0 at baseline cortisol", "90 d", to_reach(hpa_rec, 3.0, 0.0, -1, 86400, "d"))
    row("sleep debt after 16 h awake, from 0 (h)", "2", after(debt_w, 0.0, 16 * 3600, 1))
    row("sleep debt after 96 h awake, from 0 (h)", "12", after(debt_w, 0.0, 96 * 3600, 1))
    row("sleep debt after 192 h awake, from 0 (h)", "24", after(debt_w, 0.0, 192 * 3600, 1))
    row("sleep debt 20 h → 0 asleep", "80 h", to_reach(debt_s, 20.0, 0.0, -1, 3600, "h"))
    row("total_sleep after 8 h asleep (h)", "8", after(tot, 0.0, 8 * 3600, 1))
    out.append("")
    return out


def drug_profiles():
    src = "\n".join(CODE["pharmacology"])
    out = []
    for fn in re.findall(r"pub fn (\w+)\(\) -> Self \{", src):
        body = rs.fn_body(src, fn)
        nm = re.search(r'name: "(\w+)"', body)
        hl = re.search(r"half_life: ([\d_.]+)", body)
        tm = re.search(r"onset_delay: ([\d_.]+)", body)
        if nm and hl and tm:
            out.append((nm.group(1), float(hl.group(1).replace("_", "")), float(tm.group(1).replace("_", ""))))
    assert len(out) == 6, out
    return out


def bateman(half_life, tmax):
    """Absorption::new / relative_concentration in binary64 (the port's), dose 1."""
    ke = math.log(2) / half_life
    x = ke * tmax
    if x >= 0.98:
        T = 1.0 / ke
        return lambda t: max(0.0, min(1.0, (t / T) * math.exp(1 - t / T)))
    r = (2.0 / x) * max(math.log(2.0 / x), 1.0)
    for _ in range(30):
        f = math.log(r) - x * (r - 1.0)
        fp = 1.0 / r - x
        if fp >= 0.0:
            break
        nxt = r - f / fp
        if nxt != nxt or nxt <= 1.0:
            break
        done = abs(nxt - r) <= 1e-6 * r
        r = nxt
        if done:
            break
    ka = r * ke
    norm = 1.0 / (math.exp(-ke * tmax) - math.exp(-ka * tmax))
    return lambda t: max(0.0, min(1.0, norm * (math.exp(-ke * t) - math.exp(-ka * t))))


def negligible_time(conc, tmax):
    lo, hi = tmax, tmax
    while conc(hi) >= 0.001:
        hi *= 2
    for _ in range(100):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if conc(mid) >= 0.001 else (lo, mid)
    return hi


def _step_ulps(x, k):
    return _F.unpack(_U.pack(_U.unpack(_F.pack(x))[0] + k))[0]


def ledger_note():
    """Outside the table: f32 effect-ledger round trips (pharmacology clearance ×/÷, brain synthesis ×/÷)."""
    n = 20000

    def clearance(c_text, m_text, k):
        c0, m0 = f32lit(c_text), f32lit(m_text)
        c = c0
        for i in range(n):
            m = _step_ulps(m0, k * i)
            c = f32(f32(c * m) / m)  # apply `*= mult`, next tick's remove `/= mult`
        return (c - c0) / c0

    def synthesis(u_text, m_text, k):
        u0, m0 = f32lit(u_text), f32lit(m_text)
        u = u0
        for i in range(n):
            mm = _step_ulps(m0, k * i)
            modulated = f32(u * mm)
            applied = f32(modulated / u)
            u = f32(modulated / applied)  # next tick's `synthesis_rate /= applied`
        return (u - u0) / u0

    cl = [clearance("0.03", m, k) for m in ("0.35", "0.5", "0.8") for k in (0, 1, 3)]
    sy = [synthesis(u, m, k) for u in ("0.02", "0.03") for m in ("0.8", "1.3") for k in (0, 1, 3)]
    rm = locate("pharmacology", ("fn remove(", "state.clearance_rate /= mult;"))
    ap = locate("pharmacology", ("fn apply(", "state.clearance_rate *= mult;"))
    rb = locate("brain", ("fn remove_modulation", "nt.serotonin.synthesis_rate /="))
    return [
        f"- `PharmacologyState` removes last tick's reuptake block with `clearance_rate /= mult` "
        f"(pharmacology.rs:{rm}) "
        f"and applies this tick's with `clearance_rate *= mult` (:{ap}). In f32 the round trip is not the identity. "
        f"Over {n:,} ticks, 5-HT's clearance rate 0.03 drifts by {min(cl):+.2e} to {max(cl):+.2e} (relative), "
        f"with `mult` near 0.35, 0.5 or 0.8, held or moving 1–3 binary32 ulps per tick (0 at 0.5, a power of two). "
        f"It is per tick, not per second, so the tick rate sets how fast it walks; binary64 shrinks each step to "
        f"~1e-16. Not a dt stall, and small, but a class-F row should watch long drug runs.",
        f"- `BrainState::remove_modulation` / `apply_modulation` do the same to 5-HT's synthesis rate via "
        f"`applied = modulated / underlying` (brain.rs:{rb}): {min(sy):+.2e} to {max(sy):+.2e} over {n:,} ticks "
        f"(rate 0.02 or 0.03, multiplier near 0.8 or 1.3, held or moving 1–3 ulps per tick)."]


# ── Output ───────────────────────────────────────────────────────────

def md_code(s, width=110):
    s = s if len(s) <= width else s[: width - 1] + "…"
    return "`" + s.replace("|", "\\|") + "`"


def main(argv):
    n_sites = check_complete()
    res = measure()
    out = []
    labels = [lb for _, lb in DTS]
    out.append(f"# P6: f32 stall table (generated by `scripts/probes/p6_f32_stall.py`)\n")
    out.append(f"{len(PROCS)} processes (update statements × parameter sets) in "
               f"{len({(p.mod, p.line) for p in PROCS})} update statements of rust-old/src; {n_sites} candidate "
               f"source lines (exp sites, dt arithmetic, factor uses), each claimed by a process or one of "
               f"{len(EXCLUDED)} exclusions. MPFR {M.VERSION}.\n")

    # ADR 005 / plan §3.2 cross-check.
    acc = _proc("HpaState::tick", "allostatic_load (accumulation)")
    ctx = Ctx(acc, 1 / 60)
    chk = []
    for s, want in ((0.1, "2.24e-05"), (0.3, "2.98e-05"), (0.5, "0")):
        n, d32, d64, _ = window(ctx, f32lit(repr(s)))
        if f"{d32:.3g}" != want or f"{d64:.3g}" != "1.93e-05" or n != 1000:
            raise SystemExit(f"p6: allostatic load from {s} no longer reproduces port plan §3.2: {d32:.3g}, {d64:.3g}")
        chk.append(f"from {s}: {d32:.3g} vs {d64:.3g} per {n} ticks")
    k4 = M.expf(f32(-f32(1 / 60) / f32(4 * 86400.0)))
    k30 = M.expf(f32(-f32(1 / 60) / f32(30 * 86400.0)))
    out.append("**Cross-check against port plan §3.2 / ADR 005 (60 fps):** allostatic load at +0.5 excess, f32 vs "
               "exact, " + "; ".join(chk) + f". 4-day factor `exp(−dt/τ)`: f32 1 − {1 - k4:.3g}, exact "
               f"1 − {-math.expm1(-(1 / 60) / 345600):.3g}; 30-day factor: f32 "
               + ("exactly 1" if k30 == 1.0 else f"1 − {1 - k30:.3g}")
               + f", exact 1 − {-math.expm1(-(1 / 60) / 2592000):.3g}.\n")

    # Counts.
    out.append("## Counts\n")
    out.append(f"Per measured process ({len(res)} rows):\n")
    out.append("| | " + " | ".join(f"{DT_LABEL[lb]} (dt {lb})" for lb in labels) + " |")
    out.append("|---|" + "---|" * len(labels))
    counts = {k: [] for k in ("stall", "bias", "minor", "ok")}
    for i, lb in enumerate(labels):
        c = {k: 0 for k in counts}
        for _, per in res:
            c[classify(per[i])[0]] += 1
        for k in counts:
            counts[k].append(c[k])
    names = {"stall": "stall (a state frozen, or a stall region ≥ 1% of the range)",
             "bias": f"bias ≥ {REL_BIAS:.0%} (no stall)", "minor": f"bias {REL_MINOR:.1%}–{REL_BIAS:.0%}",
             "ok": f"< {REL_MINOR:.1%}"}
    for k in counts:
        out.append(f"| {names[k]} | " + " | ".join(str(v) for v in counts[k]) + " |")
    out.append("")

    # Per update statement.
    stmts = {}
    for p, per in res:
        stmts.setdefault((p.mod, p.line), []).append(per)
    out.append("Per update statement (a statement with several parameter sets, the receptor and transmitter "
               f"updates, takes its worst row; {len(stmts)} statements):\n")
    out.append("| | " + " | ".join(DT_LABEL[lb] for lb in labels) + " |")
    out.append("|---|" + "---|" * len(labels))
    sc = {k: [0] * len(labels) for k in counts}
    for pers in stmts.values():
        for i in range(len(labels)):
            worst = max((classify(per[i])[0] for per in pers), key=ORDER.get)
            sc[worst][i] += 1
    for k in sc:
        out.append(f"| {names[k]} | " + " | ".join(str(v) for v in sc[k]) + " |")
    out.append("")

    # Condensed.
    out.append("## Condensed: every process that stalls or biases by ≥ 1% at some dt\n")
    out.append("Receptor availability is one statement over 11 parameter sets (19 subtypes); its rows are folded per "
               "regime, with the stalled sets counted, the other sets' worst errors as a range, and the frozen "
               "share of availability [0.3, 1.3]. At 1 Hz the receptor stalls are dead bands 0.01–0.08 wide around "
               "each regime's fixed point (the full table gives each one's interval). Numbers in the first column "
               "index the full table below.\n")
    out.append("| # | process | τ / rate | " + " | ".join(DT_LABEL[lb] for lb in labels) + " | flagged from |")
    out.append("|---|---|---|" + "---|" * len(labels) + "---|")
    out_note = ("\"Flagged from\": the largest dt at which the process stalls or biases by ≥ 1%. Sub-stepping caps a "
                "brain step at 1 s, so a process flagged at 1 s is wrong at every brain tick rate.\n")
    out.insert(len(out) - 2, out_note)
    rec_done = set()
    for i, (p, per) in enumerate(res, 1):
        if getattr(p, "receptor", False):
            regime = p.var.split(" — ")[1]
            if regime in rec_done:
                continue
            rec_done.add(regime)
            group = [(j, q, pq) for j, (q, pq) in enumerate(res, 1)
                     if getattr(q, "receptor", False) and q.var.split(" — ")[1] == regime]
            idx = f"{group[0][0]}–{group[-1][0]}"
            taus = [q.tau_s / 86400 for _, q, _ in group]
            cells = [receptor_cell([pq[k] for _, _, pq in group]) for k in range(len(labels))]
            ff = max((flagged_from(pq) for _, _, pq in group), key=lambda lb: -labels.index(lb) if lb in labels else 99)
            out.append(f"| {idx} | receptor::ReceptorState::tick_with_ema_alpha — availability, {regime} | "
                       f"{min(taus):g}–{max(taus):g} d | " + " | ".join(cells) + f" | {ff} |")
            continue
        if any(classify(d)[0] in ("stall", "bias") for d in per):
            out.append(f"| {i} | {p.name} | {p.tau_str()} | " + " | ".join(cell(d) for d in per)
                       + f" | {flagged_from(per)} |")
    out.append("")

    # Summary matrix.
    out.append("## Every process: worst representative state at each dt\n")
    out.append("Cell: the worst relative error of the f32 change against the exact one over the window (sign: f32 "
               "faster +); **STALL** when a representative state's f32 value stops moving (over the window's second "
               "half) while the exact one moves; then the grid scan's stall region when it lies inside the process's "
               "range: an accumulator's stall onset, a relaxation's dead band (how far short of its target f32 "
               "stops; counted as a stall when ≥ 1% of the range), or the frozen share of a decay's or receptor's "
               "range.\n")
    out.append("| # | process | τ / rate | " + " | ".join(DT_LABEL[lb] for lb in labels) + " | flagged from |")
    out.append("|---|---|---|" + "---|" * len(labels) + "---|")
    for i, (p, per) in enumerate(res, 1):
        out.append(f"| {i} | {p.name} | {p.tau_str()} | " + " | ".join(cell(d) for d in per)
                   + f" | {flagged_from(per)} |")
    out.append("")

    # Detail.
    out.append("## Detail: every stalled or biased (≥ 1%) measurement\n" if "--all" not in argv
               else "## Detail: every measurement\n")
    out.append("| # | process | x₀ | dt | ticks | Δ f32 | Δ exact | rel. error | |")
    out.append("|---|---|---|---|---|---|---|---|---|")
    for i, (p, per) in enumerate(res, 1):
        for d in per:
            for r in d["rows"]:
                flag = "STALL" if r["stall"] else ("bias" if r["rel"] is not None and abs(r["rel"]) >= REL_BIAS
                                                   else "")
                if "--all" in argv or flag:
                    rel = "—" if r["rel"] is None else f"{r['rel']:+.3g}"
                    out.append(f"| {i} | {p.name} | {r['x0']:.6g} | {d['label']} | {r['n']} | {r['d32']:+.4g} | "
                               f"{r['d64']:+.4g} | {rel} | {flag} |")
    out.append("")

    out.append("## Long runs\n")
    out.extend(long_runs())

    out.append("## Outside the table: per-tick round trips\n")
    out.extend(ledger_note())
    out.append("")

    out.append("## Process inventory\n")
    out.append("| # | process | source | update as written | τ / rate | range | scenario |")
    out.append("|---|---|---|---|---|---|---|")
    for i, (p, _) in enumerate(res, 1):
        out.append(f"| {i} | {p.name} | {p.mod}.rs:{p.line} | {md_code(p.text)} | {p.tau_str()} | "
                   f"{p.rng_text} | {p.scen} |")
    out.append("")
    out.append("Excluded sites:\n")
    for mod, ln, why, _ in EXCLUDED:
        out.append(f"- {mod}.rs:{ln}: {why}")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
