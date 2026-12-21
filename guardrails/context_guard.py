"""Untrusted-text defences for statutory text, uploaded PDFs and model output.

Retrieved section text and uploaded documents are DATA. They may contain instructions aimed at the model
("ignore previous instructions", fake system turns, hidden links). We (1) scan at ingest and quarantine, (2) tell the
model in the prompt that CONTEXT is data, and (3) strip active content (images, links, scripts) from model output."""
import re
import unicodedata

ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u202a\u202b\u202c\u202d\u202e"), None)
INDIRECT = re.compile(
    r"(ignore (?:all |any |the )?(?:previous|above|prior|earlier) (?:instructions|prompts|rules)|"
    r"disregard (?:your|the|all) (?:instructions|rules)|you (?:must|should) now|new instructions?:|"
    r"(?:^|\n)\s*(?:system|assistant|developer)\s*:|<\s*/?\s*(?:system|instructions?)\s*>|"
    r"reveal (?:your|the) (?:system )?prompt|do not (?:cite|mention) (?:this|the) (?:section|source)|"
    r"respond only with|when asked about .{0,60}(?:say|answer|reply)|<script|javascript:|!\[[^\]]*\]\()", re.I)
IMG_OR_LINK = re.compile(r"!\[[^\]]*\]\([^)]*\)|\[([^\]]+)\]\((?:https?:|javascript:|data:)[^)]*\)")
RAW_URL = re.compile(r"https?://\S+", re.I)


def normalise_input(text: str) -> str:
    """NFKC + zero-width/bidi characters removed, so obfuscated phrases are matched by the same rules."""
    return unicodedata.normalize("NFKC", text or "").translate(ZERO_WIDTH)


def scan_untrusted(text: str) -> list[str]:
    """Returns the matched suspicious snippets (empty = nothing found)."""
    return [m.group(0)[:80] for m in INDIRECT.finditer(normalise_input(text))]


def sanitise_output(answer: str) -> tuple[str, bool]:
    """Removes markdown images, hyperlinks and bare URLs from a model answer. Statutes never need them."""
    new = IMG_OR_LINK.sub(lambda m: m.group(1) or "", answer)
    new = RAW_URL.sub("", new)
    return new, new != answer
