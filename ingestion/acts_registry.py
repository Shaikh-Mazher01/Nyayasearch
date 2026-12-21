"""List of Acts we index. Add a new Act here and re-run ingestion - nothing else changes."""
from dataclasses import dataclass


@dataclass(frozen=True)
class ActSpec:
    short: str                  # used in ids: BNS-318
    act_name: str
    year: int
    filename: str               # file inside data/raw/
    style: str                  # "indiacode" (heading.—text) or "model_law" (margin headings)
    expected_max: int | None    # highest section number, used to detect parsing misses


ACTS: dict[str, ActSpec] = {
    a.short: a
    for a in [
        ActSpec("BNS", "Bharatiya Nyaya Sanhita", 2023, "bns_2023.pdf", "indiacode", 358),
        ActSpec("BNSS", "Bharatiya Nagarik Suraksha Sanhita", 2023, "bnss_2023.pdf", "indiacode", 531),
        ActSpec("BSA", "Bharatiya Sakshya Adhiniyam", 2023, "bsa_2023.pdf", "indiacode", 170),
        ActSpec("CPA", "Consumer Protection Act", 2019, "cpa_2019.pdf", "indiacode", 107),
        ActSpec("ITA", "Information Technology Act", 2000, "it_act_2000.pdf", "indiacode", 94),
        ActSpec("RTI", "Right to Information Act", 2005, "rti_2005.pdf", "indiacode", 31),
        ActSpec("MTA", "Model Tenancy Act", 2021, "mta_2021.pdf", "model_law", 47),
    ]
}
