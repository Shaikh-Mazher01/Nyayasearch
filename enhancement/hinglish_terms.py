"""Deterministic Hinglish/Hindi legal vocabulary for QUERY expansion only.
It adds English search terms next to the user's words; it never rewrites statutory text and never replaces the user's
question. The terms applied are returned so the UI can show them."""
import re

LEXICON = {
    "dhokha": "cheating", "dhokhadhadi": "cheating", "thagi": "cheating", "thag": "cheater", "jaali": "forged",
    "jaal": "forgery", "jalsaazi": "forgery", "farzi": "false forged", "chori": "theft", "vishwasghat": "criminal breach of trust",
    "amanat": "entrusted property criminal breach of trust", "khyanat": "criminal breach of trust", "saboot": "evidence",
    "sabut": "evidence", "gawah": "witness", "gawaah": "witness", "giraftari": "arrest", "girftar": "arrest",
    "talashi": "search", "samman": "summons", "warrant": "warrant", "dhara": "section", "kanoon": "law", "saza": "punishment",
    "jurm": "offence", "shikayat": "complaint", "praman": "certificate", "pramaan": "certificate", "iradaa": "intention",
    "irada": "intention", "jaankari": "knowledge", "beimani": "dishonesty", "beimaan": "dishonestly", "dhokhe": "fraudulently",
    "kiraya": "rent tenancy", "kirayedar": "tenant", "makaan": "premises", "zamanat": "bail", "jamanat": "bail",
    "raseed": "receipt", "daftar": "document", "dastavez": "document", "dastaavez": "document",
    "electronic saboot": "electronic evidence", "digital saboot": "electronic evidence",
    "प्रमाण": "evidence", "धोखाधड़ी": "cheating", "जालसाजी": "forgery", "चोरी": "theft", "गिरफ्तारी": "arrest",
    "धारा": "section", "सज़ा": "punishment", "सजा": "punishment", "गवाह": "witness", "इलेक्ट्रॉनिक": "electronic",
}


def expand(text: str) -> tuple[str, list[tuple[str, str]]]:
    low = text.lower()
    applied = [(k, v) for k, v in LEXICON.items() if re.search(rf"(?<!\w){re.escape(k)}(?!\w)", low)]
    if not applied:
        return text, []
    extra = " ".join(dict.fromkeys(v for _, v in applied))
    return f"{text} ({extra})", applied
