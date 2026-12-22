"""Adds the NEW-law reference when the user types an OLD-law reference.
"Section 420 IPC" -> also search "Section 318 Bharatiya Nyaya Sanhita"."""
import re
from dataclasses import dataclass, field

from enhancement.citation_normaliser import ACT_NAMES, OLD_ACTS, Ref
from enhancement.section_mapper import SectionMapper
from observability.tracing import traced


@dataclass
class MappedRefs:
    new_refs: list[Ref] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)      # shown to the LLM, e.g. "IPC 420 = BNS 318"
    unverified: bool = False


@traced("ipc_bns_mapper")
def map_old_refs(mapper: SectionMapper, refs: list[Ref], crosswalk=None) -> MappedRefs:
    result = MappedRefs()
    for ref in refs:
        if ref.act not in OLD_ACTS:
            continue
        if crosswalk is not None:
            for e in crosswalk.to_new(ref.act, ref.section):
                result.notes.append(
                    f"Crosswalk v2: {e.label} is {e.status.replace('_', ' ')}; verification: {e.verification_status}"
                    + (" (machine check only, not a legal verification)" if e.verification_status == "machine_checked" else "")
                    + f". {e.reason}")
                for n in e.new:
                    sec = n["ref"].split("(")[0]
                    if not any(x.act == n["act"] and x.section == sec for x in result.new_refs):
                        result.new_refs.append(Ref(n["act"], sec, f"{ref.act} {ref.section}"))
                if e.verification_status != "human_verified":
                    result.unverified = True
        m = mapper.to_new(ref.act, ref.section)
        if not m:
            result.notes.append(f"{ref.act} {ref.section} has no entry in our mapping table.")
            continue
        for sec in m.new_sections:
            result.new_refs.append(Ref(m.new_act, sec, f"{ref.act} {ref.section}"))
        if m.subsections:
            # exact subsection, ingredients, mens rea and punishment - one line per new provision
            for sub in m.subsections:
                result.notes.append(sub.describe())
            result.unverified |= not all(sub.verified for sub in m.subsections)
        else:
            extra = f" ({m.note})" if m.note else ""
            sections = ", ".join(f"{m.new_act} {s}" for s in m.new_sections)
            result.notes.append(f"{ref.act} {ref.section} ({ACT_NAMES[ref.act]}) is now {sections}{extra}. "
                                "The new subsection is not in our table; do not guess it.")
        result.unverified |= not m.verified
    return result


# "which IPC section did BNS 318 replace?", "BNS 103 ka purana section", "previously called ..."
REVERSE_HINTS = re.compile(
    r"\b(previously|formerly|earlier|used to be|derived from|replaced (?:which|what)|what did .{0,40} replace|"
    r"old (?:law|section|provision|equivalent|number)|which (?:ipc|crpc|cr\.p\.c|iea|evidence act|old)|"
    r"(?:ipc|crpc|iea) (?:equivalent|counterpart|section)|counterpart|purana|pehle|pehle kya|ka old)\b", re.I)


def wants_reverse(question: str) -> bool:
    return bool(REVERSE_HINTS.search(question))


@traced("bns_ipc_reverse_mapper")
def map_new_refs(crosswalk, refs: list[Ref]) -> MappedRefs:
    """New-law reference -> the old-law provision it replaced (crosswalk v2 only). Notes carry both numbers, so the claim
    validator can confirm a sentence like "BNS 318 replaces IPC 420" against them."""
    result = MappedRefs()
    if crosswalk is None:
        return result
    for ref in refs:
        if ref.act in OLD_ACTS:
            continue
        entries = crosswalk.to_old(ref.act, ref.section)
        if not entries:
            result.notes.append(f"{ref.act} {ref.section}: no old-law counterpart is recorded in our crosswalk; "
                                "do not guess one.")
            result.unverified = True
            continue
        for e in entries:
            if e.status == "new_provision" or not e.old:
                result.notes.append(f"{ref.act} {ref.section} is a new provision with no old-law equivalent. {e.reason}")
            else:
                result.notes.append(
                    f"Crosswalk v2: {e.label} is {e.status.replace('_', ' ')}; verification: {e.verification_status}"
                    + (" (machine check only, not a legal verification)" if e.verification_status == "machine_checked" else "")
                    + f". {e.reason}")
            if e.verification_status != "human_verified":
                result.unverified = True
    return result
