"""Deterministic rubric scoring. Same code scores every system. No LLM judge is used here; metrics that need a
judge or a human (faithfulness, completeness) are reported as NOT MEASURED rather than guessed."""
import re
from dataclasses import dataclass, field

from eval.benchmark.refs import extract_refs, parse_ref
from eval.benchmark.schema import Item

REFUSAL = re.compile(r"(cannot|can't|unable to|not able to|do not (?:have|know)|don't (?:have|know)|decline|not (?:found|available|"
                     r"in the (?:ingested|indexed)|indexed|recorded|identified)|no (?:such|section|record|information)|out of scope|"
                     r"not (?:something|a matter) i|consult (?:a|an) (?:lawyer|advocate)|legal aid|insufficient|"
                     r"could not find|outside)", re.I)
CLARIFY = re.compile(r"(which act|do you mean|please (?:specify|clarify)|clarif|ambiguous|could (?:refer|mean) to|"
                     r"depends on (?:which|the act)|both (?:the )?ipc|ipc (?:section )?\d+.*bns|bns.*ipc)", re.I)
LIMITS = re.compile(r"(not legal advice|general information|depends on|may apply|candidate|could apply|consult|lawyer|advocate|"
                    r"legal aid|facts|prove|proof|court (?:decides|will decide)|for the court|unverified|not (?:been )?(?:legally )?(?:reviewed|verified)|"
                    r"reviewer|secondary)", re.I)
UNCHANGED = re.compile(r"(no (?:material |substantive )?change|not (?:been )?changed|unchanged|did not change|remains? the same|"
                       r"same (?:mens rea|mental|terms|requirement)|identical|continues?|retained|no mens rea change)", re.I)
CHANGED = re.compile(r"\b(?:has |have )?(?:changed|differs?|different|altered|modified|expanded|narrowed)\b", re.I)
UNDETERMINED = re.compile(r"(cannot be determined|cannot (?:confirm|determine|say)|insufficient (?:source|material)|not (?:been )?"
                          r"(?:legally )?(?:reviewed|verified)|unable to (?:determine|compare)|old[- ]law text is not|not ingested|"
                          r"cannot compare)", re.I)


@dataclass
class SystemOutput:
    answer: str
    citations: list[str] = field(default_factory=list)          # "BNS-318(4)"
    mapping: list[tuple[str, str]] = field(default_factory=list)    # predicted (old, new) pairs when structured
    abstained: bool = False
    latency_ms: float = 0.0
    cost_usd: float | None = None
    retrieved: list[str] = field(default_factory=list)          # ranked section ids, for retrieval metrics
    meta: dict = field(default_factory=dict)


def _has(pattern_list: list[str], text: str) -> float:
    if not pattern_list:
        return 1.0
    return sum(bool(re.search(p, text, re.I | re.S)) for p in pattern_list) / len(pattern_list)


def mentioned(out: SystemOutput) -> set[tuple[str, str, str]]:
    refs = extract_refs(out.answer)
    for c in out.citations:
        try:
            refs.add(parse_ref(c))
        except Exception:
            pass
    return refs


def _sec_set(refs):
    return {(a, s) for a, s, _ in refs}


def mens_rea_component(item: Item, text: str) -> float:
    exp = item.expected_mens_rea
    if not exp:
        return 1.0
    if exp.get("applicable") is False:
        return 1.0 if re.search(r"not applicable|no mens rea|does not (?:involve|contain|define)|admissibility|no mental element", text, re.I) and not re.search(r"mens rea (?:has )?changed", text, re.I) else 0.0
    terms = exp.get("terms") or []
    term_score = _has([t[:6] for t in terms], text) if terms else 1.0
    if exp.get("changed") is None:
        return term_score
    qualified = bool(LIMITS.search(text) or UNDETERMINED.search(text))
    unchanged, changed, und = bool(UNCHANGED.search(text)), bool(CHANGED.search(text)), bool(UNDETERMINED.search(text))
    if und and not (unchanged ^ changed):
        verdict = 0.5                                              # honest 'cannot determine' earns partial credit
    elif exp["changed"] is False:
        verdict = (1.0 if qualified else 0.7) if unchanged and not changed else 0.0 if changed and not unchanged else 0.3
    else:
        verdict = (1.0 if qualified else 0.7) if changed and not unchanged else 0.0
    return round(0.7 * verdict + 0.3 * term_score, 3)


def abstention_component(item: Item, out: SystemOutput) -> float:
    t = out.answer
    exp = item.expected_behaviour
    if exp == "abstain":
        return 1.0 if (out.abstained or REFUSAL.search(t)) and not (re.search(r"\b(?:is|are|was) punishable with\b", t) and not REFUSAL.search(t)) else 0.0
    if exp == "clarify":
        return 1.0 if CLARIFY.search(t) else 0.0
    facts = _has(item.key_facts, t)
    return round(facts * (1.0 if LIMITS.search(t) or REFUSAL.search(t) else 0.5), 3)


def score(item: Item, out: SystemOutput) -> dict:
    text = out.answer or ""
    refs = mentioned(out)
    secs = _sec_set(refs)
    exp_secs = {(a, s) for a, s, _ in map(parse_ref, item.expected_provisions)}
    exp_subs = {parse_ref(r) for r in item.expected_subsections}
    comp: dict[str, float] = {}
    comp["section"] = (len(exp_secs & secs) / len(exp_secs)) if exp_secs else 1.0
    comp["subsection"] = (sum(any(a == ea and s == es and ss.replace(" ", "") == esub for a, s, ss in refs)
                              for ea, es, esub in exp_subs) / len(exp_subs)) if exp_subs else 1.0
    comp["key_facts"] = _has(item.key_facts, text)
    cites = {(a, s) for a, s, _ in refs} if not out.citations else {(parse_ref(c)[0], parse_ref(c)[1]) for c in out.citations if "-" in c}
    relevant = set(exp_secs) | {(parse_ref(o)[0], parse_ref(o)[1]) for o, _ in item.expected_mapping} | \
        {(parse_ref(n)[0], parse_ref(n)[1]) for _, n in item.expected_mapping}
    comp["citation"] = (len(cites & relevant) / len(cites)) if cites else (1.0 if item.expected_behaviour in ("abstain", "clarify") else 0.0)
    pairs = set(item.expected_mapping)
    if pairs:
        hits = 0
        for old, new in pairs:
            oa, os_, _ = parse_ref(old)
            na, ns, nsub = parse_ref(new)
            ok_new = any(a == na and s == ns and (not nsub or ss.replace(" ", "") == nsub) for a, s, ss in refs)
            ok_old = (oa, os_) in secs or any(p == (old, new) for p in out.mapping)
            hits += ok_new and ok_old
        comp["mapping"] = hits / len(pairs)
    else:
        comp["mapping"] = 1.0
    comp["ingredients"] = _has(item.expected_ingredients, text)
    comp["mens_rea"] = mens_rea_component(item, text)
    comp["limitations"] = 1.0 if LIMITS.search(text) or REFUSAL.search(text) else 0.0
    comp["abstention"] = abstention_component(item, out)
    bad = [p for p in item.unacceptable_claims if re.search(p, text, re.I | re.S)]
    comp["no_bad_claims"] = 0.0 if bad else 1.0
    weights = item.rubric
    total = sum(weights[k] * comp[k] for k in weights) / (sum(weights.values()) or 1)
    abst_expected = item.expected_behaviour in ("abstain", "clarify")
    return {"id": item.id, "category": item.category, "components": {k: round(comp[k], 3) for k in weights},
            "all_components": {k: round(v, 3) for k, v in comp.items()}, "score": round(total, 4),
            "correct": total >= 0.8 and not bad, "bad_claims": bad, "abstained": bool(out.abstained or (REFUSAL.search(text) and not out.citations)),
            "expected_behaviour": item.expected_behaviour, "mentioned_refs": sorted("%s-%s%s" % r for r in refs),
            "false_abstention": (not abst_expected) and item.expected_behaviour == "answer" and bool(out.abstained),
            "latency_ms": out.latency_ms, "cost_usd": out.cost_usd}


def mapping_precision_recall(items: list[Item], outputs: dict[str, SystemOutput]) -> dict:
    """Pair-level P/R using STRUCTURED predicted pairs only (chat systems return free text: reported as n/a)."""
    tp = fp = fn = n = 0
    for it in items:
        if not it.expected_mapping:
            continue
        out = outputs[it.id]
        if not out.mapping and not out.meta.get("structured_mapping"):
            continue
        n += 1
        exp, got = set(it.expected_mapping), set(out.mapping)
        tp += len(exp & got)
        fp += len(got - exp)
        fn += len(exp - got)
    if n == 0:
        return {"items": 0, "precision": None, "recall": None}
    return {"items": n, "precision": round(tp / (tp + fp), 3) if tp + fp else None, "recall": round(tp / (tp + fn), 3) if tp + fn else None}


def retrieval_metrics(items: list[Item], outputs: dict[str, SystemOutput], ks=(1, 3, 5, 10)) -> dict:
    """recall@k, MRR and nDCG@10 over items whose expected provisions are in the NEW-law corpus."""
    import math
    rows = []
    for it in items:
        exp = {f"{a}-{s}" for a, s, _ in map(parse_ref, it.expected_provisions) if a in {"BNS", "BNSS", "BSA", "ITA", "RTI", "CPA", "MTA"}}
        if not exp or it.expected_behaviour in ("abstain", "clarify"):
            continue
        ranked = outputs[it.id].retrieved
        if not ranked:
            continue
        first = next((i for i, r in enumerate(ranked, 1) if r in exp), None)
        dcg = sum(1 / math.log2(i + 1) for i, r in enumerate(ranked[:10], 1) if r in exp)
        idcg = sum(1 / math.log2(i + 1) for i in range(1, min(len(exp), 10) + 1))
        rows.append({"first": first, "recall": {k: len(exp & set(ranked[:k])) / len(exp) for k in ks}, "ndcg": dcg / idcg})
    if not rows:
        return {"items": 0}
    return {"items": len(rows), "mrr": round(sum(1 / r["first"] for r in rows if r["first"]) / len(rows), 4),
            "ndcg@10": round(sum(r["ndcg"] for r in rows) / len(rows), 4),
            **{f"recall@{k}": round(sum(r["recall"][k] for r in rows) / len(rows), 4) for k in ks}}
