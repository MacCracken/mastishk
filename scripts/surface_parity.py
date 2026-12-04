#!/usr/bin/env python3
"""Surface parity (port plan §6.2, every milestone's gate): every public item of the Rust spec has its Cyrius name.

    python3 -I -B scripts/surface_parity.py .

rasayan 2.0.1's scripts/surface_parity.py (ushma's before it), with mastishk's names (D4) and modules. For each Rust
module whose milestone has come (PORTED), it lists rust-old/src/<module>.rs's public items before `#[cfg(test)]` and
checks that src/*.cyr defines the name D4's rules give:

- `pub fn f`                                -> `fn msk_f(` (`fn msk_log_f(` in logging)
- `impl T { pub fn m }`                     -> `fn msk_<t>_m(`, with <t> from TYPES
- `pub struct T` / `pub enum T`             -> `struct <TYPES[T]>` / `enum <TYPES[T]>`
- `#[derive(Serialize)]` / `Deserialize`    -> `fn msk_<t>_to_json(` / `fn msk_<t>_from_json(` (D6, ADR 004)
- `#[derive(Debug)]`, `impl Debug for T`    -> `fn msk_<t>_debug(` (D11, ADR 004)
- `#[derive(PartialEq)]` on a pub struct    -> `fn msk_<t>_eq(` (ADR 002 row 12; an enum is an integer, compared
                                               with `==`)
- `impl Default for T`                      -> `fn msk_<t>_default(`
- `pub const X: <scalar>` (in `impl T` too) -> `const MSK_<MODULE>_[<SCOPE>_]X =` (src/constants.cyr, generated at
                                               M0 for every module)
- `pub f: U` in a pub struct T, U a pub struct -> `fn msk_<t>_f(`: the nested state's address, for its type's functions
                                               (a field's address cannot be taken; ADR 002 rows 22 and 25), or the
                                               FIELD_VIA accessor that reaches every such field of T
- `MastishkError::Variant`                  -> `MSK_ERR_<SNAKE>` in `enum MskError`
- `T::Variant`, another public enum         -> `MSK_<t>_<SNAKE>` in `enum <TYPES[T]>`

Where the rules give no single name, MAPPED lists the Cyrius names that carry the item, and they are checked too:
there are no exemptions. Every file under rust-old/src is PORTED, SCHEDULED (its milestone not yet come; counted) or
WIRING (module declarations, which Cyrius's flat namespace and the [lib] lists replace). Exits 1 on a missing name, an
unaccounted file or a MAPPED entry that names no Rust item. Nothing here runs Rust (ADR 001).
"""
import re
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()

# The modules whose milestone has come.
PORTED = ["error", "logging", "neurotransmitter", "receptor", "pharmacology", "hpa", "chronobiology", "sleep",
          "inflammation", "gut_brain", "autonomic", "regions", "dmn", "eeg", "circuit", "spiking", "coupling", "brain",
          "bridge", "biochemistry"]
# The rest, with their milestone (port plan §4.1): none since M7 part 2.
SCHEDULED = {
}
WIRING = {
    "lib": "module declarations and the `logging` / `biochemistry` features: the [lib] / [lib.biochemistry] lists",
}
# The free-function prefix per module (default `msk_`).
PREFIX = {"logging": "msk_log_"}
# Rust type -> (Cyrius type, the `msk_<t>_` prefix of its functions). Each module adds its types at its milestone.
TYPES = {
    "MastishkError": ("MskError", "error"),
    "TransmitterState": ("MskTransmitterState", "transmitter_state"),
    "NeurotransmitterProfile": ("MskNeurotransmitterProfile", "neurotransmitter_profile"),
    "TransporterType": ("MskTransporterType", "transporter_type"),
    "ReceptorSubtype": ("MskReceptorSubtype", "receptor_subtype"),
    "ReceptorState": ("MskReceptorState", "receptor_state"),
    "ReceptorOccupancies": ("MskReceptorOccupancies", "receptor_occupancies"),
    "ReceptorMap": ("MskReceptorMap", "receptor_map"),
    "DrugMechanism": ("MskDrugMechanism", "drug_mechanism"),
    "ReceptorBinding": ("MskReceptorBinding", "receptor_binding"),
    "TransporterBinding": ("MskTransporterBinding", "transporter_binding"),
    "DrugProfile": ("MskDrugProfile", "drug_profile"),
    "ActiveDrug": ("MskActiveDrug", "active_drug"),
    "PharmacologyState": ("MskPharmacologyState", "pharmacology_state"),
    "HpaKinetics": ("MskHpaKinetics", "hpa_kinetics"),
    "HpaState": ("MskHpaState", "hpa_state"),
    "CircadianState": ("MskCircadianState", "circadian_state"),
    "SleepStage": ("MskSleepStage", "sleep_stage"),
    "SleepState": ("MskSleepState", "sleep_state"),
    "InflammationState": ("MskInflammationState", "inflammation_state"),
    "GutBrainState": ("MskGutBrainState", "gut_brain_state"),
    "AutonomicState": ("MskAutonomicState", "autonomic_state"),
    "PfcState": ("MskPfcState", "pfc_state"),
    "AmygdalaState": ("MskAmygdalaState", "amygdala_state"),
    "HippocampusState": ("MskHippocampusState", "hippocampus_state"),
    "BasalGangliaState": ("MskBasalGangliaState", "basal_ganglia_state"),
    "CerebellumState": ("MskCerebellumState", "cerebellum_state"),
    "RewardCircuitState": ("MskRewardCircuitState", "reward_circuit_state"),
    "LocusCoeruleusState": ("MskLocusCoeruleusState", "locus_coeruleus_state"),
    "RapheState": ("MskRapheState", "raphe_state"),
    "AccState": ("MskAccState", "acc_state"),
    "InsulaState": ("MskInsulaState", "insula_state"),
    "DmnState": ("MskDmnState", "dmn_state"),
    "EegBand": ("MskEegBand", "eeg_band"),
    "EegState": ("MskEegState", "eeg_state"),
    "NeuralPopulation": ("MskNeuralPopulation", "neural_population"),
    "Synapse": ("MskSynapse", "synapse"),
    "Circuit": ("MskCircuit", "circuit"),
    "IzhikevichNeuron": ("MskIzhikevichNeuron", "izhikevich_neuron"),
    "LifNeuron": ("MskLifNeuron", "lif_neuron"),
    "SpikingNeuron": ("MskSpikingNeuron", "spiking_neuron"),
    "SpikingSynapse": ("MskSpikingSynapse", "spiking_synapse"),
    "StdpRule": ("MskStdpRule", "stdp_rule"),
    "BcmRule": ("MskBcmRule", "bcm_rule"),
    "SpikingNetwork": ("MskSpikingNetwork", "spiking_network"),
    "CircuitGainParams": ("MskCircuitGainParams", "circuit_gain_params"),
    "CouplingParams": ("MskCouplingParams", "coupling_params"),
    "RegionCouplingParams": ("MskRegionCouplingParams", "region_coupling_params"),
    "AppliedModulation": ("MskAppliedModulation", "applied_modulation"),
    "SexHormoneState": ("MskSexHormoneState", "sex_hormone_state"),
    "InteroceptiveState": ("MskInteroceptiveState", "interoceptive_state"),
    "AgeProfile": ("MskAgeProfile", "age_profile"),
    "TdLearner": ("MskTdLearner", "td_learner"),
    "OpponentProcess": ("MskOpponentProcess", "opponent_process"),
    "BrainState": ("MskBrainState", "brain_state"),
    "BrainMoodEffect": ("MskBrainMoodEffect", "brain_mood_effect"),
    "PrecursorState": ("MskPrecursorState", "precursor_state"),
    "BiochemFlux": ("MskBiochemFlux", "biochem_flux"),
}
# Rust item -> the Cyrius names that carry it ("fn x", "const X", "enum X", "struct X"), where the rules give none.
MAPPED = {
    # An error's Display: its fixed message, and thiserror's whole text from one writer per payload shape, into a
    # caller's buffer; a failure site writes it as a DEBUG event (ADR 002 row 2).
    "error::MastishkError: Display": ["fn msk_error_message", "fn msk_error_display_f", "fn msk_error_display_text",
                                      "fn msk_error_display_level", "fn msk_error_display_transition",
                                      "fn _msk_fail_f", "fn _msk_fail_text"],
    # An error code's Debug is its variant name (D11).
    "error::MastishkError: Debug": ["fn msk_error_name"],
    # The two private effect ledgers' `impl Default` (the scan reads every `impl Default for`): one layout serves
    # both, reset to identity by one function (ADR 002 row 13).
    "pharmacology::AppliedDrugEffects: Default": ["fn _msk_drug_effects_default"],
    "pharmacology::PendingEffects: Default": ["fn _msk_drug_effects_default"],
    # The data-carrying SpikingNeuron is a tagged struct, a kind and both payloads (ADR 002 row 10), until the `enum
    # E: union` proposal ships: its variants are the kind enum's members, each with its constructor.
    "spiking::enum SpikingNeuron": ["struct MskSpikingNeuron", "enum MskSpikingNeuronKind"],
    "spiking::SpikingNeuron::Izhikevich": ["MskSpikingNeuronKind MSK_SPIKING_NEURON_IZHIKEVICH",
                                           "fn msk_spiking_neuron_izhikevich"],
    "spiking::SpikingNeuron::Lif": ["MskSpikingNeuronKind MSK_SPIKING_NEURON_LIF", "fn msk_spiking_neuron_lif"],
}
# Rust type -> the accessor that reaches each of its public nested-struct fields, where one carries them all (ADR 002
# row 25): ReceptorMap's 19 receptor states through Rust's own `get_mut(subtype)`.
FIELD_VIA = {
    "ReceptorMap": "fn msk_receptor_map_get_mut",
}
# Public scalar constants: the Rust types src/constants.cyr carries as `const`.
SCALAR = ("f32", "f64", "u32", "u64", "usize")
# Every public struct of the spec (a nested field's type may be another module's).
PUB_STRUCTS = {m for path in (root / "rust-old/src").glob("*.rs")
               for m in re.findall(r"^pub struct (\w+)", path.read_text(), re.M)}


def snake(camel):
    return re.sub(r"(?<!^)([A-Z])", r"_\1", camel).lower()


def upper_snake(name):
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).upper()


def rust_source(module):
    src = (root / f"rust-old/src/{module}.rs").read_text()
    # The top-level `#[cfg(test)]` (column 0): pharmacology.rs has an indented one on a helper at line 292.
    cut = src.find("\n#[cfg(test)]")
    return src if cut < 0 else src[: cut + 1]


def rust_items(module):
    """(label, kind, type, name) for each public item; a const in an `impl T` has type `T::<scalar>`."""
    src = rust_source(module)
    items = []
    impl = None
    fields_of = None
    depth = 0
    derives = []
    for line in src.splitlines():
        s = line.strip()
        fd = re.match(r"pub (\w+):\s*(\w+),$", s)
        if fields_of and depth == 1 and fd and fd.group(2) in PUB_STRUCTS:
            items.append((f"{fields_of}.{fd.group(1)}", "field", fields_of, fd.group(1)))
        dm = re.match(r"#\[derive\(([^)]*)\)\]", s)
        if dm and depth == 0:
            derives = [d.strip().split("::")[-1] for d in dm.group(1).split(",")]
        if depth == 0:
            im = re.match(r"impl(?:<[^>]*>)?\s+(?:(\w+(?:::\w+)*)\s+for\s+)?(\w+)", s)
            if im:
                impl = im.group(2) if im.group(1) is None else None
            tm = re.match(r"pub (struct|enum) (\w+)", s)
            if tm:
                kind, ty = tm.groups()
                items.append((f"{kind} {ty}", kind, ty, ty))
                for d in ("Serialize", "Deserialize", "Debug"):
                    if d in derives:
                        items.append((f"{ty}: {d}", d, ty, ty))
                if kind == "struct" and s.endswith("{"):
                    fields_of = ty
                if kind == "struct" and "PartialEq" in derives:
                    items.append((f"{ty}: PartialEq", "PartialEq", ty, ty))
                if "Error" in derives:
                    items.append((f"{ty}: Display", "Display", ty, ty))
                derives = []
        cm = re.match(r"pub const ([A-Z][A-Z0-9_]*)\s*:\s*(\w+)", s)
        if cm and (depth == 0 or (impl and depth == 1)):
            name, ty = cm.groups()
            label = f"const {impl}::{name}" if depth == 1 else f"const {name}"
            items.append((label, "const", ty, (impl, name) if depth == 1 else (None, name)))
        tr = re.match(r"impl(?:<[^>]*>)?\s+(?:std::fmt::|core::fmt::)?(Default|Debug)\s+for\s+(\w+)", s)
        if tr and depth == 0:
            items.append((f"{tr.group(2)}: {tr.group(1)}", tr.group(1), tr.group(2), tr.group(2)))
        fm = re.match(r"pub (?:const |async )?fn (\w+)", s)
        if fm:
            if impl and depth >= 1:
                items.append((f"{impl}::{fm.group(1)}", "method", impl, fm.group(1)))
            elif depth == 0:
                items.append((fm.group(1), "fn", None, fm.group(1)))
        depth += line.count("{") - line.count("}")
        if depth == 0 and s.endswith("}"):
            impl = None
            fields_of = None
    if module == "error":
        body = src[src.index("pub enum MastishkError"):]
        body = body[: body.index("\n}")]
        for v in re.findall(r"^\s{4}([A-Z]\w+)", body, re.M):
            items.append((f"MastishkError::{v}", "variant", "MastishkError", v))
    for em in re.finditer(r"^pub enum (\w+) \{\n(.*?)^\}", src, re.M | re.S):
        if em.group(1) == "MastishkError":
            continue
        for v in re.findall(r"^\s{4}([A-Z]\w+)", em.group(2), re.M):
            items.append((f"{em.group(1)}::{v}", "member", em.group(1), v))
    return items


cyr = "\n".join(p.read_text() for p in sorted((root / "src").glob("*.cyr")))


def defined(spec):
    """`fn x`, `const X`, `struct X` or `enum X`, defined at the start of a line."""
    kind, name = spec.split(" ", 1)
    pat = {"fn": rf"^fn {name}\(", "const": rf"^(?:const|var) {name}\s*(?::\s*\w+\s*)?=",
           "struct": rf"^struct {name}\b", "enum": rf"^enum {name}\b"}[kind]
    return re.search(pat, cyr, re.M) is not None


def const_name(module, scoped):
    """The generated const of a public Rust const (scripts/oracle/gen.py's cyr_name)."""
    impl, name = scoped
    scope = f"_{upper_snake(impl)}" if impl else ""
    return f"const MSK_{module.upper()}{scope}_{name}"


def counterpart(module, kind, ty, name):
    """The Cyrius names an item's rule gives, or None when the rule gives none."""
    t = TYPES.get(ty)
    if kind == "fn":
        return [f"fn {PREFIX.get(module, 'msk_')}{name}"]
    if kind == "method" and t:
        return [f"fn msk_{t[1]}_{name}"]
    if kind in ("struct", "enum") and t:
        return [f"{kind} {t[0]}"]
    if kind == "Serialize" and t:
        return [f"fn msk_{t[1]}_to_json"]
    if kind == "Deserialize" and t:
        return [f"fn msk_{t[1]}_from_json"]
    if kind == "Debug" and t:
        return [f"fn msk_{t[1]}_debug"]
    if kind == "Default" and t:
        return [f"fn msk_{t[1]}_default"]
    if kind == "PartialEq" and t:
        return [f"fn msk_{t[1]}_eq"]
    if kind == "field" and t:
        return [FIELD_VIA.get(ty, f"fn msk_{t[1]}_{name}")]
    if kind == "const" and ty in SCALAR:
        return [const_name(module, name)]
    if kind == "variant":
        return [f"const MSK_ERR_{snake(name).upper()}"]
    if kind == "member" and t:
        return [f"{t[0]} MSK_{t[1].upper()}_{snake(name).upper()}"]
    return None


def variant_defined(spec, enum="MskError"):
    """An error code is a member of `enum MskError`; an enum value of its enum."""
    head, name = spec.split(" ", 1)
    if head != "const":
        enum = head
    m = re.search(rf"^enum {enum} \{{(.*?)^\}}", cyr, re.M | re.S)
    return m is not None and re.search(rf"\b{name}\s*=", m.group(1)) is not None


def present(spec, kind):
    """Whether one Cyrius name is defined: `fn`, `struct` and `enum` at the start of a line; `const MSK_ERR_*` as a
    member of `enum MskError` for an error variant, a generated `const` otherwise; `<Enum> <NAME>` as a member of
    that enum."""
    head = spec.split(" ", 1)[0]
    if head in ("fn", "struct", "enum") or (head == "const" and kind != "variant"):
        return defined(spec)
    return variant_defined(spec)


missing = 0
seen_mapped = set()
for module in PORTED:
    items = rust_items(module)
    found = 0
    for label, kind, ty, name in items:
        key = f"{module}::{label}"
        names = MAPPED.get(key)
        if names is not None:
            seen_mapped.add(key)
        else:
            names = counterpart(module, kind, ty, name)
        if names is None:
            missing += 1
            print(f"MISSING  {key}: no rule gives its Cyrius name and MAPPED has no entry")
            continue
        absent = [n for n in names if not present(n, kind)]
        if absent:
            missing += 1
            print(f"MISSING  {key}: {', '.join(absent)}")
        else:
            found += 1
    print(f"{module:<20} {found} of {len(items)} Rust public items have their Cyrius names")
for key in sorted(set(MAPPED) - seen_mapped):
    module, label = key.split("::", 1)
    if module in SCHEDULED and label in {lab for lab, *_ in rust_items(module)}:
        continue  # mapped ahead of its milestone; checked once the module is PORTED
    missing += 1
    print(f"STALE    MAPPED names {key}, which is no public Rust item")
# Public scalar constants are generated for every module at once (src/constants.cyr), so they are checked everywhere.
consts = 0
for module in SCHEDULED:
    for label, kind, ty, name in rust_items(module):
        if kind == "const" and ty in SCALAR:
            consts += 1
            if not defined(const_name(module, name)):
                missing += 1
                print(f"MISSING  {module}::{label}: {const_name(module, name)}")
print(f"{'constants':<20} {consts} public scalar constants of the scheduled modules have their Cyrius names")
for module, ms in SCHEDULED.items():
    print(f"{module:<20} {len(rust_items(module))} Rust public items, scheduled for {ms}")
known = set(PORTED) | set(SCHEDULED) | set(WIRING)
for path in sorted((root / "rust-old/src").rglob("*.rs")):
    mod = str(path.relative_to(root / "rust-old/src"))[:-3]
    if mod not in known:
        missing += 1
        print(f"UNKNOWN  rust-old/src/{mod}.rs is not ported, scheduled or wiring")
for mod, why in WIRING.items():
    print(f"{mod:<20} wiring: {why}")
print(f"surface parity: {missing} missing")
sys.exit(1 if missing else 0)
