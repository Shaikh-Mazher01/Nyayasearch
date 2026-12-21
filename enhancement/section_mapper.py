"""Old law -> new law map (IPC->BNS, CrPC->BNSS, Evidence Act->BSA), at section AND subsection level.

Two files, one mapper:
  * data/mappings/section_map.json     "which section"        (190 IPC, 28 CrPC, 9 Evidence Act entries)
  * data/mappings/subsection_map.json  "which subsection, and what changed"  (v1.3, every entry verified:false
                                       until a person checks it against the official text)

Used in three places:
  * query enhancement: "Section 420 IPC" also searches BNS 318 and tells the LLM it is BNS 318(4)
  * GET /map/ipc/{no}   (also accepts a subsection, e.g. /map/iea/65B(4))
  * ingestion: fills Section.old_equivalent_section (e.g. "IPC 415, IPC 420")

An old section that is in neither file is reported as "no entry", never guessed.
"""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

SUBSECTION_FILE = "subsection_map.json"
_REF = re.compile(r"^\s*(\d+[A-Za-z]*)\s*((?:\(\s*[0-9A-Za-z]+\s*\)\s*)*)$")


def split_ref(text: str) -> tuple[str, str]:
    """'318(4)' -> ('318', '(4)');  '65b(4)(a)' -> ('65B', '(4)(a)');  '420' -> ('420', '')."""
    m = _REF.match(text or "")
    if not m:
        return (text or "").strip().upper(), ""
    return m.group(1).upper(), re.sub(r"\s+", "", m.group(2))


def base_section(ref: str) -> str:
    return split_ref(ref)[0]


@dataclass
class SubMapping:
    """One old provision -> one new provision, with what changed."""
    old_act: str                       # "IPC"
    old_ref: str                       # "420" or "65B(4)"
    new_act: str                       # "BNS"
    new_ref: str                       # "318(4)"
    topic: str = ""
    ingredients_changed: bool | None = None     # None = not reviewed
    mens_rea_changed: bool | None = None
    punishment_old: str | None = None
    punishment_new: str | None = None
    punishment_changed: bool | None = None
    note: str = ""
    verified: bool = False

    @property
    def new_section(self) -> str:
        return base_section(self.new_ref)

    def describe(self) -> str:
        """One plain sentence for the LLM. Says 'not reviewed' rather than implying 'unchanged'."""
        text = f"{self.old_act} {self.old_ref} = {self.new_act} {self.new_ref}"
        if self.topic:
            text += f" ({self.topic})"
        parts = [_flag("legal ingredients", self.ingredients_changed),
                 _flag("mens rea", self.mens_rea_changed)]
        if self.punishment_old or self.punishment_new:
            change = _flag("punishment", self.punishment_changed)
            parts.append(f"{change}: {self.punishment_old or 'n/a'} -> {self.punishment_new or 'n/a'}")
        text += ". " + "; ".join(parts) + "."
        if self.note:
            text += f" {self.note}"
        if not self.verified:
            text += " [subsection mapping not yet verified against the official text]"
        return text


def _flag(name: str, changed: bool | None) -> str:
    if changed is None:
        return f"{name} not reviewed"
    return f"{name} changed" if changed else f"{name} unchanged"


@dataclass
class Mapping:
    old_act: str            # "IPC"
    old_section: str        # "420"
    new_act: str            # "BNS"
    new_sections: list[str] # ["318"]
    note: str = ""
    verified: bool = True
    subsections: list[SubMapping] = field(default_factory=list)   # [BNS 318(4)] when we know it


@dataclass
class SectionMapper:
    data: dict = field(default_factory=dict)
    sub: dict = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path, subsection_path: Path | None = None) -> "SectionMapper":
        path = Path(path)
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        sub_path = Path(subsection_path) if subsection_path else path.with_name(SUBSECTION_FILE)
        sub = json.loads(sub_path.read_text(encoding="utf-8")) if sub_path.exists() else {}
        return cls(data, sub)

    # ---- old -> new, subsection level ------------------------------------------
    def to_new_detailed(self, old_act: str, ref: str) -> list[SubMapping]:
        """('IPC', '420') -> [BNS 318(4)];  ('IEA', '65B(4)') -> [BSA 63(4)].

        An exact key wins ('65B(4)'); otherwise the section's entries are returned, so asking for
        'IPC 405(1)' falls back to the entries for 405. Empty list = we have no subsection data."""
        block = self.sub.get(old_act.upper())
        if not block:
            return []
        section, subsec = split_ref(ref)
        entries = block["map"].get(section + subsec) or block["map"].get(section) or []
        return [SubMapping(old_act=old_act.upper(), old_ref=section + subsec if section + subsec in block["map"] else section,
                           new_act=block["new_act"], new_ref=e["new"], topic=e.get("topic", ""),
                           ingredients_changed=e.get("ingredients_changed"), mens_rea_changed=e.get("mens_rea_changed"),
                           punishment_old=e.get("punishment_old"), punishment_new=e.get("punishment_new"),
                           punishment_changed=e.get("punishment_changed"), note=e.get("note", ""),
                           verified=bool(e.get("verified", False)))
                for e in entries]

    # ---- old -> new -------------------------------------------------------------
    def to_new(self, old_act: str, number: str) -> Mapping | None:
        section, subsec = split_ref(number)
        details = self.to_new_detailed(old_act, number)
        block = self.data.get(old_act.upper())
        sections = block["map"].get(section) if block else None

        if sections:                                     # section_map knows it
            return Mapping(
                old_act=old_act.upper(), old_section=section, new_act=block["new_act"],
                new_sections=list(sections), note=block.get("notes", {}).get(section, ""),
                verified=block.get("verified", True), subsections=details)
        if details:                                      # only subsection_map knows it (e.g. IPC 417, 464)
            new_sections = list(dict.fromkeys(d.new_section for d in details))
            return Mapping(
                old_act=old_act.upper(), old_section=section, new_act=details[0].new_act,
                new_sections=new_sections, note="", verified=all(d.verified for d in details),
                subsections=details)
        return None

    # ---- new -> old -------------------------------------------------------------
    def to_old(self, new_act: str, number: str) -> list[str]:
        """('BNS', '318') -> ['IPC 415', 'IPC 416', 'IPC 420'] (every old section that points here)."""
        found = []
        for old_act, block in self.data.items():
            if old_act.startswith("_") or block["new_act"] != new_act.upper():
                continue
            found += [f"{old_act} {old}" for old, news in block["map"].items() if number in news]
        for old_act, block in self.sub.items():
            if old_act.startswith("_") or block["new_act"] != new_act.upper():
                continue
            for old, entries in block["map"].items():
                label = f"{old_act} {base_section(old)}"
                if label not in found and any(base_section(e["new"]) == number for e in entries):
                    found.append(label)
        return found

    def to_old_detailed(self, new_act: str, ref: str) -> list[SubMapping]:
        """('BNS', '318(4)') -> [IPC 420]; ('BNS', '318') -> every old provision that lands in BNS 318."""
        section, subsec = split_ref(ref)
        out = []
        for old_act, block in self.sub.items():
            if old_act.startswith("_") or block["new_act"] != new_act.upper():
                continue
            for old_ref in block["map"]:
                for d in self.to_new_detailed(old_act, old_ref):
                    if d.old_ref == old_ref and d.new_section == section and (not subsec or d.new_ref.upper() == section + subsec):
                        out.append(d)
        return out

    def annotate(self, sections: list) -> None:
        """Fill old_equivalent_section on Section objects (BNS / BNSS / BSA)."""
        for s in sections:
            s.old_equivalent_section = ", ".join(self.to_old(s.short, s.section_no))

    def old_acts(self) -> list[str]:
        return sorted({k for k in [*self.data, *self.sub] if not k.startswith("_")})
