"""One section = one citation unit. But the embedding model only reads ~512 tokens,
so a very long section is embedded as several overlapping PARTS.
All parts carry the same section id, and search results are merged back to one section."""
from ingestion.models import Section


def split_for_embedding(section: Section, max_words: int = 220, overlap: int = 40) -> list[tuple[str, str]]:
    """Returns [(vector_id, text_to_embed), ...]. Every part starts with the act + section header."""
    header = f"{section.act_name} ({section.short}) Section {section.section_no}: {section.title}. "
    words = section.text.split()
    if len(words) <= max_words:
        return [(f"{section.id}#0", header + section.text)]
    parts, start, n = [], 0, 0
    while start < len(words):
        chunk = " ".join(words[start:start + max_words])
        parts.append((f"{section.id}#{n}", header + chunk))
        if start + max_words >= len(words):
            break
        start += max_words - overlap
        n += 1
    return parts
