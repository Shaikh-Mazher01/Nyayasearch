"""Regression tests for the claim validator: Hindi/Hinglish answers, mapping sentences and reversed meanings.
These cases used to fail: correct Hindi answers were deleted (0% English word overlap), the sentence that states
an IPC -> BNS mapping was removed, and "is NOT punishable" passed as supported."""
import pytest

from legal.claims import claim_numbers, has_negation, split_sentences, validate_answer

PASSAGES = {
    "BNS-303": "303. Theft.— Whoever commits theft shall be punished with imprisonment of either description for a term "
               "which may extend to three years, or with fine, or with both.",
    "BNS-103": "103. Punishment for murder.— Whoever commits murder shall be punished with death or imprisonment for life, "
               "and shall also be liable to fine.",
    "BNS-318": "318. Cheating.— (4) Whoever cheats and thereby dishonestly induces the person deceived to deliver any property "
               "shall be punished with imprisonment which may extend to seven years, and shall also be liable to fine.",
}
NOTES = "Crosswalk v2: IPC 420 -> BNS 318(4) is direct equivalent; verification: machine_checked. Cheating."


def run(answer, lang="en", notes=""):
    return validate_answer(answer, PASSAGES, notes=notes, language=lang)


def statuses(report):
    return [c.status for c in report.claims]


@pytest.mark.parametrize("lang,answer", [
    ("en", "Theft is punishable with imprisonment up to three years, or fine, or both [BNS-303]."),
    ("hi", "चोरी के लिए तीन साल तक की कैद, या जुर्माना, या दोनों हो सकते हैं [BNS-303]।"),
    ("hi", "चोरी पर ३ साल तक की सज़ा हो सकती है [BNS-303]।"),
    ("hinglish", "Chori karne par teen saal tak ki jail, jurmana ya dono ho sakte hain [BNS-303]."),
    ("hinglish", "Chori par 3 saal tak ki jail ho sakti hai [BNS-303]."),
])
def test_correct_answers_survive_in_every_language(lang, answer):
    report = run(answer, lang)
    assert not report.abstained, report.as_dict()
    assert answer.split(" [")[0][:15] in report.answer


@pytest.mark.parametrize("lang,answer", [
    ("hi", "चोरी के लिए सात साल तक की कैद हो सकती है [BNS-303]।"),
    ("hinglish", "Chori par 7 saal ki jail ho sakti hai [BNS-303]."),
    ("en", "Theft is punishable with imprisonment up to seven years [BNS-303]."),
])
def test_wrong_numbers_are_still_caught_in_every_language(lang, answer):
    assert run(answer, lang).abstained


def test_non_english_claims_are_marked_as_only_structurally_checked():
    report = run("चोरी के लिए तीन साल तक की कैद हो सकती है [BNS-303]।", "hi")
    assert statuses(report) == ["structural_only"]
    assert "claim_check_limited_language" in report.flags


def test_hindi_sentences_are_split_on_the_danda():
    assert len(split_sentences("चोरी पर कैद हो सकती है [BNS-303]। हत्या पर आजीवन कारावास हो सकता है [BNS-103]।")) == 2


def test_hindi_framing_without_numbers_is_not_deleted():
    report = run("चोरी पर कैद हो सकती है [BNS-303]। कृपया किसी वकील से सलाह लें।", "hi")
    assert "वकील" in report.answer


# ---- mapping sentences ---------------------------------------------------------------------------------------
def test_mapping_sentence_is_supported_by_the_crosswalk_notes():
    report = run("IPC Section 420 has been replaced by Section 318(4) of the Bharatiya Nyaya Sanhita [BNS-318].", notes=NOTES)
    assert statuses(report) == ["supported"] and not report.abstained


def test_wrong_mapping_is_rejected():
    report = run("IPC Section 420 has been replaced by Section 303 of the Bharatiya Nyaya Sanhita [BNS-303].", notes=NOTES)
    assert report.abstained
    assert "not present in the crosswalk notes" in " ".join(report.claims[0].reasons)


def test_mapping_claim_without_any_notes_cannot_be_supported():
    assert run("IPC 420 now corresponds to BNS 318 [BNS-318].").abstained


def test_mapping_plus_punishment_in_one_answer():
    report = run("IPC 420 now corresponds to BNS 318(4) [BNS-318]. Cheating is punishable with imprisonment up to seven "
                 "years [BNS-318].", notes=NOTES)
    assert statuses(report) == ["supported", "supported"]


# ---- reversed meaning ----------------------------------------------------------------------------------------
def test_flipped_meaning_is_caught():
    assert run("Murder is not punishable with death or imprisonment for life [BNS-103].").abstained
    assert not run("Murder is punishable with death or imprisonment for life [BNS-103].").abstained


def test_limits_are_not_mistaken_for_negation():
    assert not has_negation("imprisonment which may extend to three years and not exceeding five years")
    assert not has_negation("This is general information, not legal advice.")
    assert has_negation("The offence is not bailable")


def test_claim_numbers_reads_devanagari_digits_and_hindi_words():
    assert claim_numbers("३ साल और teen din") == {3}
    assert claim_numbers("BNS 2023 ke tahat 5 saal") == {5}
