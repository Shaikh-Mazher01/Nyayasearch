"""Hinglish = Hindi written in English letters ("mera landlord deposit wapas nahi de raha").
Step 1: detect it with a cheap word list.  Step 2: translate to English with the fast LLM.
Search runs on the English text; the ANSWER is written back in the user's language."""
import re

from llm import prompts
from observability.tracing import traced

# Words that are Hindi but NOT English. ("to", "par", "me" are left out on purpose - they are English too.)
HINGLISH_WORDS = {
    "mera", "meri", "mere", "mujhe", "mujhko", "hum", "humne", "tum", "aap", "uska", "unka", "kya", "kaise", "kyun",
    "kab", "kahan", "kaun", "kitna", "hai", "hain", "tha", "thi", "nahi", "nahin", "nhi", "mat", "ka", "ki", "ke",
    "ko", "wala", "wali", "wale", "kar", "kiya", "karna", "karo", "karun", "chahiye", "sakta", "sakte", "sakti",
    "agar", "lekin", "aur", "bhi", "toh", "abhi", "wapas", "paisa", "paise", "kiraya", "kirayedar", "makaan",
    "malik", "thag", "thagi", "dhokha", "chori", "dhara", "kanoon", "saza", "jurm", "shikayat", "sarkar", "de",
    "diya", "raha", "rahi", "rahe", "bola", "bata", "batao", "samjhao", "hota", "hoga", "karein", "maine", "usne",
    "gaya", "gayi", "mil", "milega", "lautaya", "nikal", "dikha", "pe", "mein", "se",
}
_STRONG = {"hai", "nahi", "nhi", "kya", "mera", "meri", "mere", "kaise", "wapas", "chahiye", "kiya", "raha", "rahi",
           "karna", "karun", "mujhe", "malik", "makaan", "kiraya", "dhokha", "thag", "kanoon", "dhara"}


def detect_language(text: str) -> str:
    """Returns 'en', 'hinglish' or 'hi' (Devanagari)."""
    letters = [c for c in text if c.isalpha()]
    if letters and sum("\u0900" <= c <= "\u097f" for c in letters) / len(letters) > 0.3:
        return "hi"
    words = re.findall(r"[a-z]+", text.lower())
    if not words:
        return "en"
    hits = [w for w in words if w in HINGLISH_WORDS]
    strong = [w for w in hits if w in _STRONG]
    if len(strong) >= 2 or len(hits) >= max(3, int(len(words) * 0.3)):
        return "hinglish"
    return "en"


@traced("hinglish_normaliser")
async def to_english(llm, text: str) -> str:
    msg = await llm.ainvoke(prompts.HINGLISH_TO_ENGLISH.invoke({"question": text}))
    return str(msg.content).strip()
