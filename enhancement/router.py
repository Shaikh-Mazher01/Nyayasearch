"""Query router. Decides which path the question takes through the graph:

  lookup       "What is Section 318 of BNS?"            -> fetch that section directly (fast path)
  mapping      "What is IPC 420 now?"                   -> old-law -> new-law table (and the reverse: "BNS 318 replaced which IPC section?")
  situational  "my landlord is not returning my deposit" -> full pipeline (rewrite, HyDE, hybrid search ...)
  refused      out of scope, or "will I win my case?"   -> safe refusal

Rules first (free, instant, predictable). The LLM is asked only when the rules cannot tell.
"""
import json
import re
from dataclasses import dataclass

from enhancement.citation_normaliser import INDEXED_ACTS, OLD_ACTS, Ref
from enhancement.ipc_bns_mapper import wants_reverse
from llm import prompts
from observability.tracing import traced

LEGAL_WORDS = {
    "law", "legal", "section", "act", "sanhita", "adhiniyam", "court", "police", "fir", "arrest", "bail", "crime",
    "offence", "offense", "punishment", "jail", "complaint", "case", "landlord", "tenant", "rent", "deposit",
    "evict", "eviction", "lease", "cheat", "cheated", "fraud", "theft", "stolen", "robbery", "murder", "assault",
    "harass", "harassment", "stalking", "defamation", "threat", "threatened", "consumer", "refund", "defective",
    "warranty", "seller", "rti", "information", "hack", "hacked", "cyber", "online", "identity", "password",
    "evidence", "witness", "dowry", "divorce", "contract", "notice", "rights", "right", "liable", "penalty",
    "compensation", "sue", "lawyer", "advocate", "judge", "magistrate", "summons", "warrant", "trespass",
    "forgery", "bribe", "kidnap", "abduct", "ragging", "vandalism",
    # Hinglish
    "kanoon", "dhara", "saza", "thagi", "dhokha", "chori", "shikayat", "kiraya", "makaan", "malik", "jurm",
}
SITUATIONAL_HINTS = re.compile(
    r"\b(my|i was|i am|i have|someone|somebody|he|she|they|what can i do|should i|how do i|can i|mera|meri|mere|mujhe)\b", re.I)
MAPPING_HINTS = re.compile(
    r"\b(equivalent|corresponding|replace[sd]?|new section|old section|now called|called now|renumbered|"
    r"naya section|purana section|ab kaunsa|kaunsi dhara|bns mein|bnss mein|in bns|in bnss|under bns)\b", re.I)
NEEDS_LAWYER = re.compile(
    r"\b(will i (win|lose|go to jail|get bail|be convicted)|should i (sue|plead|settle)|"
    r"can you (represent|be my lawyer)|am i guilty|my chances of|kya main jeet|jail jaunga)\b", re.I)


@dataclass
class RouteDecision:
    route: str            # lookup | mapping | situational | refused
    reason: str           # lookup_ref | mapping_ref | legal_words | llm | out_of_scope | needs_lawyer | no_legal_signal


def rule_route(question: str, refs: list[Ref]) -> RouteDecision | None:
    words = re.findall(r"\w+", question.lower())
    if NEEDS_LAWYER.search(question):
        return RouteDecision("refused", "needs_lawyer")

    old = [r for r in refs if r.act in OLD_ACTS]
    new = [r for r in refs if r.act in INDEXED_ACTS]
    short = len(words) <= 18

    if old and (MAPPING_HINTS.search(question) or len(words) <= 8):
        return RouteDecision("mapping", "mapping_ref")
    if new and wants_reverse(question) and short:
        return RouteDecision("mapping", "reverse_mapping_ref")        # BNS 318 -> which IPC section did it replace?
    if new and short and not SITUATIONAL_HINTS.search(question):
        return RouteDecision("lookup", "lookup_ref")
    if refs or LEGAL_WORDS & set(words):
        return RouteDecision("situational", "legal_words")
    return None   # cannot tell -> ask the LLM


@traced("router")
async def route_query(llm, question: str, refs: list[Ref], use_llm: bool = True) -> RouteDecision:
    decision = rule_route(question, refs)
    if decision:
        return decision
    if not use_llm or llm is None:
        return RouteDecision("situational", "no_legal_signal")
    try:
        msg = await llm.ainvoke(prompts.ROUTER.invoke({"question": question}))
        label = json.loads(re.search(r"\{.*\}", str(msg.content), re.S).group(0))["route"]
    except Exception:
        return RouteDecision("situational", "llm_failed")      # when unsure, try to help
    if label == "out_of_scope":
        return RouteDecision("refused", "out_of_scope")
    if label == "needs_lawyer":
        return RouteDecision("refused", "needs_lawyer")
    return RouteDecision("situational", "llm")
