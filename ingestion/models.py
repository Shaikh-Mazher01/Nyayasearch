"""The one data shape used everywhere: a Section is one chunk = one section of one Act."""
from typing import Literal

from pydantic import BaseModel


class Section(BaseModel):
    id: str                      # unique key, e.g. "BNS-318"
    short: str                   # act short name, e.g. "BNS"
    act_name: str                # e.g. "Bharatiya Nyaya Sanhita"
    section_no: str              # always a string: "318", "103", "66C"
    title: str                   # heading, e.g. "Cheating"
    text: str                    # full text of the section (never split across sections)
    year: int
    as_on: str = ""              # "6th October, 2025" -> law changes, so we keep the date
    status: Literal["in_force", "omitted"] = "in_force"
    source_file: str = ""
    old_equivalent_section: str = ""   # e.g. "IPC 420" (filled from the mapping table)

    def label(self) -> str:
        """Human readable name used in answers, e.g. 'Section 318, Bharatiya Nyaya Sanhita (BNS)'."""
        return f"Section {self.section_no}, {self.act_name} ({self.short})"
