from legal.claims import quantities, validate_answer, should_abstain

P = {"BNS-318": "318. Cheating.\u2014(1) Whoever, by deceiving any person, fraudulently or dishonestly induces delivery of property, is said to cheat. "
                "(2) Whoever cheats shall be punished with imprisonment of either description for a term which may extend to three years, or with fine, or with both. "
                "(4) Whoever cheats and thereby dishonestly induces the person deceived to deliver any property shall be punished with imprisonment of either description for a term which may extend to seven years, and shall also be liable to fine."}
SUB = lambda sid, lab: {"(2)": P["BNS-318"].split("(2)")[1].split("(4)")[0], "(4)": P["BNS-318"].split("(4)")[1]}.get(lab)


def run(answer, **kw):
    return validate_answer(answer, P, subsection=SUB, **kw)


def statuses(r):
    return [c.status for c in r.claims]


def test_supported_claim_is_kept_with_its_evidence():
    r = run("Cheating that dishonestly induces delivery of property can be punished with up to seven years and fine [BNS-318(4)].")
    assert statuses(r) == ["supported"] and "seven" in r.claims[0].evidence_extract and not r.abstained


def test_wrong_number_is_removed_even_when_the_id_was_retrieved():
    r = run("Cheating is punishable with imprisonment up to ten years [BNS-318]. Cheating means deceiving a person dishonestly [BNS-318].")
    assert statuses(r) == ["unsupported", "supported"]
    assert "ten years" not in r.answer and "quantity not found" in r.claims[0].reasons[0]


def test_subsection_citation_narrows_the_evidence():
    ok = run("Cheating with punishment of three years [BNS-318(2)].")
    bad = run("Cheating with punishment of seven years and liability to fine [BNS-318(2)].")
    assert statuses(ok) == ["supported"] and statuses(bad) == ["unsupported"]


def test_invented_legal_term_is_caught():
    r = run("Cheating is punishable with death [BNS-318].")
    assert statuses(r) == ["unsupported"] and "death" in r.claims[0].reasons[0]


def test_uncited_substantive_sentence_is_removed():
    r = run("Cheating is punished harshly in India. Cheating means deceiving a person dishonestly [BNS-318].")
    assert statuses(r) == ["uncited", "supported"] and "harshly" not in r.answer
    assert "claim_removed_uncited" in r.flags


def test_change_assertions_need_a_reviewed_change_fact():
    q = "The mens rea did not change between IPC 420 and BNS 318 [BNS-318]."
    assert statuses(run(q)) == ["unsupported"]
    assert statuses(run(q, change_facts={"mens_rea": None})) == ["unsupported"]
    unverified = run(q, change_facts={"mens_rea": False, "verified": False})
    assert statuses(unverified) == ["partially_supported"] and "unverified" in unverified.claims[0].reasons[-1]
    assert "only partly supported" in unverified.answer
    reviewed = run(q, change_facts={"mens_rea": False, "verified": True})
    assert statuses(reviewed) == ["supported"]
    other_topic = run(q, change_facts={"punishment": True, "verified": True})
    assert statuses(other_topic) == ["unsupported"]                     # a fact about punishment cannot back a mens-rea claim


def test_all_unsupported_means_abstention_with_disclaimer():
    r = run("Cheating is punishable with ten years [BNS-318].")
    assert r.abstained and "abstained_unsupported" in r.flags and "could not find" in r.answer
    assert "not legal advice" in r.answer


def test_partial_support_is_qualified_not_removed():
    r = run("Cheating involves deceiving a person and blockchain tokens [BNS-318].")
    assert statuses(r) == ["partially_supported"] and "only partly supported" in r.answer and not r.abstained


def test_refusals_and_disclaimers_are_not_claims():
    r = run("I could not find a provision on that. This is general information, not legal advice.")
    assert all(c.status == "not_a_claim" for c in r.claims)


def test_quantities_normalises_words_and_digits():
    assert quantities("up to seven years") == {(7, "year")} == quantities("a term of 7 years")
    assert (24, "hour") in quantities("within twenty-four hours")


def test_retrieval_level_abstention():
    assert should_abstain(None, 0) and should_abstain(-9.0, 3) and not should_abstain(2.0, 3)


def test_claim_rates_are_reported():
    r = run("Cheating means deceiving a person dishonestly [BNS-318]. It carries twelve years [BNS-318].")
    rates = r.rates()
    assert rates["claims"] == 2 and rates["claim_support_rate"] == 0.5 and rates["unsupported_claim_rate"] == 0.5
