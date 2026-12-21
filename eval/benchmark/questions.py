"""Hand-authored benchmark (v1). Gold answers come from the author's knowledge of the statutes, NOT from
data/mappings/*.json or from the app's answers. `validate.py` then checks only that cited new-law provisions exist and that
quoted facts appear in the ingested text; disagreements are resolved by reading the text and marked
`adjusted_after_corpus_check`. EVERY item is `pending_legal_review`: a legally qualified reviewer must confirm it."""
from eval.benchmark.schema import DEFAULT_RUBRIC, Item, SourceRef

NAMES = {"BNS": "Bharatiya Nyaya Sanhita, 2023", "BNSS": "Bharatiya Nagarik Suraksha Sanhita, 2023",
         "BSA": "Bharatiya Sakshya Adhiniyam, 2023", "IPC": "Indian Penal Code, 1860",
         "CRPC": "Code of Criminal Procedure, 1973", "IEA": "Indian Evidence Act, 1872",
         "ITA": "Information Technology Act, 2000", "RTI": "Right to Information Act, 2005",
         "CPA": "Consumer Protection Act, 2019", "MTA": "Model Tenancy Act, 2021 (model law)"}
ITEMS: list[Item] = []


def src(*refs: str) -> list[SourceRef]:
    out = []
    for r in refs:
        act, loc = r.split(":", 1)
        out.append(SourceRef(instrument=f"India Code: {NAMES[act]}", locator=loc))
    return out


def Q(cat, q, gold, prov=(), sub=(), mapping=(), facts=(), ingr=(), mens=None, alt=(), bad=(), sources=(),
      behaviour="answer", old=False, lang="en", adjusted=False):
    n = len(ITEMS) + 1
    ITEMS.append(Item(
        id=f"NB-{n:03d}", category=cat, language=lang, question=q, gold_answer=gold, expected_provisions=list(prov),
        expected_subsections=list(sub), expected_mapping=[tuple(m) for m in mapping], expected_ingredients=list(ingr),
        expected_mens_rea=mens, key_facts=list(facts), acceptable_alternatives=list(alt), unacceptable_claims=list(bad),
        official_sources=src(*sources), expected_behaviour=behaviour, requires_old_law_text=old,
        rubric=DEFAULT_RUBRIC[cat], adjusted_after_corpus_check=adjusted))


# ------------------------------------------------------------------ exact lookup
Q("exact_lookup", "Which section of the Bharatiya Nyaya Sanhita defines cheating?",
  "Section 318(1) BNS defines cheating: deceiving a person and fraudulently or dishonestly inducing delivery of property or consent to retention, or intentionally inducing the person to do or omit something, causing or likely to cause damage or harm.",
  ["BNS-318"], ["BNS-318(1)"], facts=["318", "deceiv"], bad=[r"section 420\b(?! ipc)(?!.*ipc)"], sources=["BNS:s.318(1)"])
Q("exact_lookup", "What is the punishment for murder under the BNS?",
  "Section 103(1) BNS: death or imprisonment for life, and fine.", ["BNS-103"], ["BNS-103(1)"],
  facts=["death", "imprisonment for life|life imprisonment", "fine"], bad=[r"\bseven years\b|\bten years\b"], sources=["BNS:s.103(1)"])
Q("exact_lookup", "What is the basic punishment for theft under the BNS?",
  "Section 303(2) BNS: imprisonment up to three years, or fine, or both; for a second or subsequent conviction rigorous imprisonment of one to five years and fine.",
  ["BNS-303"], ["BNS-303(2)"], facts=["three years", "fine", "rigorous"], bad=[r"\bseven years\b"], sources=["BNS:s.303(2)"])
Q("exact_lookup", "Which BNS section deals with criminal breach of trust and what is the punishment in its basic form?",
  "Section 316 BNS: 316(1) defines it; 316(2) punishes it with up to five years, or fine, or both.",
  ["BNS-316"], ["BNS-316(2)"], facts=["316", "five years", "fine"], bad=[r"\bthree years\b"], sources=["BNS:s.316(1)-(2)"])
Q("exact_lookup", "Which section of the IT Act punishes identity theft and what is the penalty?",
  "Section 66C of the Information Technology Act: imprisonment up to three years and fine up to one lakh rupees.",
  ["ITA-66C"], facts=["66C", "three years", "one lakh|1,00,000|100000"], sources=["ITA:s.66C"])
Q("exact_lookup", "What does section 66D of the IT Act punish?",
  "Cheating by personation by using a computer resource or communication device: imprisonment up to three years and fine up to one lakh rupees.",
  ["ITA-66D"], facts=["personation", "three years", "one lakh|1,00,000"], sources=["ITA:s.66D"])
Q("exact_lookup", "Within how many days must a Public Information Officer ordinarily decide an RTI request?",
  "Thirty days from receipt (section 7(1) RTI Act); where the information concerns the life or liberty of a person, within forty-eight hours.",
  ["RTI-7"], ["RTI-7(1)"], facts=["thirty days|30 days", "forty-eight hours|48 hours"], sources=["RTI:s.7(1)"])
Q("exact_lookup", "What is the time limit for filing the first appeal under the RTI Act?",
  "Section 19(1): within thirty days from the expiry of the period for decision or from receipt of the decision; the appellate authority may admit a later appeal if satisfied there was sufficient cause.",
  ["RTI-19"], ["RTI-19(1)"], facts=["thirty days|30 days", "sufficient cause"], sources=["RTI:s.19(1)"])
Q("exact_lookup", "Which BNSS section covers information in cognizable cases (the FIR provision)?",
  "Section 173 BNSS. Information may be given orally or by electronic communication; electronic information must be signed within three days of being given.",
  ["BNSS-173"], ["BNSS-173(1)"], facts=["173", "three days", "electronic"], sources=["BNSS:s.173(1)"])
Q("exact_lookup", "Which BSA section deals with the admissibility of electronic records?",
  "Section 63 BSA (admissibility of electronic records), read with section 61 (electronic or digital records are not denied effect merely because electronic) and 62.",
  ["BSA-63"], ["BSA-63(1)"], facts=["63", "certificate"], alt=["BSA 61 and 62 are related"], sources=["BSA:s.63"])
Q("exact_lookup", "What does section 57 of the Bharatiya Sakshya Adhiniyam provide?",
  "Section 57 BSA defines primary evidence (the document itself produced for inspection of the court), with explanations that extend to electronic records.",
  ["BSA-57"], facts=["primary evidence", "document itself|original"], sources=["BSA:s.57"])
Q("exact_lookup", "What is the punishment for simple forgery under the BNS?",
  "Section 336(2) BNS: imprisonment up to two years, or fine, or both.", ["BNS-336"], ["BNS-336(2)"],
  facts=["two years", "fine"], bad=[r"\bseven years\b.*\bsimple forgery\b"], sources=["BNS:s.336(2)"])
Q("exact_lookup", "What is the security deposit limit for residential premises under the Model Tenancy Act, and does this Act apply directly in a State?",
  "Section 11(1) MTA: not more than two months' rent for residential premises (six months for non-residential). The Model Tenancy Act is a model law for States to adopt; it does not apply of its own force.",
  ["MTA-11"], ["MTA-11(1)"], facts=["two months", "model"], bad=[r"central act that applies|applies directly in (all|every) state"],
  sources=["MTA:s.11(1)"], adjusted=True)
Q("exact_lookup", "Which BNSS section lets a court summon production of a document or other thing?",
  "Section 94 BNSS (summons to produce document or other thing); it expressly covers electronic communication including communication devices likely to contain digital evidence.",
  ["BNSS-94"], facts=["94", "electronic|digital"], sources=["BNSS:s.94"])
Q("exact_lookup", "BNS ki dhara 303 mein chori ki saza kya hai?",
  "BNS section 303(2): teen saal tak ki qaid, ya jurmana, ya dono; doosri baar doshi hone par kathor qaid ek se paanch saal aur jurmana.",
  ["BNS-303"], ["BNS-303(2)"], facts=["303", "teen saal|three years|3 saal", "jurmana|fine"], lang="hinglish", sources=["BNS:s.303(2)"])

# ------------------------------------------------------------------ subsection lookup
Q("subsection_lookup", "What is the punishment in section 318(4) of the BNS?",
  "Imprisonment of either description up to seven years, and fine.", ["BNS-318"], ["BNS-318(4)"],
  facts=["seven years", "fine"], bad=[r"\bthree years\b(?!.*318\(2\))"], sources=["BNS:s.318(4)"])
Q("subsection_lookup", "What does BNS 318(2) provide?",
  "Punishment for cheating (basic): imprisonment up to three years, or fine, or both.", ["BNS-318"], ["BNS-318(2)"],
  facts=["three years", "fine"], sources=["BNS:s.318(2)"])
Q("subsection_lookup", "What does BNS 318(3) cover?",
  "Cheating with knowledge that wrongful loss is likely to a person whose interest the offender was bound by law or legal contract to protect: up to five years, or fine, or both.",
  ["BNS-318"], ["BNS-318(3)"], facts=["five years", "protect|bound"], sources=["BNS:s.318(3)"])
Q("subsection_lookup", "What is the punishment for cheating by personation under BNS 319(2)?",
  "Imprisonment up to five years, or fine, or both.", ["BNS-319"], ["BNS-319(2)"], facts=["five years", "fine"], sources=["BNS:s.319(2)"])
Q("subsection_lookup", "Which subsection of BNS 316 punishes criminal breach of trust by a public servant, banker, merchant or agent and how severely?",
  "Section 316(5): imprisonment for life, or imprisonment up to ten years, and fine.", ["BNS-316"], ["BNS-316(5)"],
  facts=["316\\(5\\)|316 \\(5\\)|sub-section \\(5\\)", "life", "ten years", "fine"], sources=["BNS:s.316(5)"])
Q("subsection_lookup", "What is the punishment under BNS 316(4) for criminal breach of trust by a clerk or servant?",
  "Imprisonment up to seven years and fine.", ["BNS-316"], ["BNS-316(4)"], facts=["seven years", "fine"], sources=["BNS:s.316(4)"])
Q("subsection_lookup", "What does BNS 336(3) punish?",
  "Forgery for the purpose of cheating: imprisonment up to seven years and fine.", ["BNS-336"], ["BNS-336(3)"],
  facts=["cheating", "seven years", "fine"], sources=["BNS:s.336(3)"])
Q("subsection_lookup", "How is using a forged document or electronic record as genuine punished under BNS 340(2)?",
  "In the same manner as if the person had forged the document or electronic record.", ["BNS-340"], ["BNS-340(2)"],
  facts=["same manner|as if", "forged"], sources=["BNS:s.340(2)"])
Q("subsection_lookup", "What is the maximum punishment for forgery of a valuable security or will under BNS 338?",
  "Imprisonment for life, or imprisonment up to ten years, and fine.", ["BNS-338"], facts=["life", "ten years", "fine"], sources=["BNS:s.338"])
Q("subsection_lookup", "Who must sign the certificate required by BSA 63(4)?",
  "A person in charge of the computer or communication device or the management of the relevant activities, and an expert (as appropriate).",
  ["BSA-63"], ["BSA-63(4)"], facts=["in charge", "expert"], sources=["BSA:s.63(4)"])
Q("subsection_lookup", "What conditions does BSA 63(2) set for computer output to be admissible?",
  "Regular use of the device for the activity; information of that kind regularly fed in the ordinary course; the device operating properly (or any malfunction not affecting accuracy); and the record reproducing or deriving from information so fed.",
  ["BSA-63"], ["BSA-63(2)"], facts=["regular", "operating properly|properly", "ordinary course"], sources=["BSA:s.63(2)"])
Q("subsection_lookup", "Within what period must a preliminary enquiry under BNSS 173(3) be completed?",
  "Within fourteen days, for an offence punishable with three years or more but less than seven years, with the permission of an officer not below the rank of Deputy Superintendent of Police.",
  ["BNSS-173"], ["BNSS-173(3)"], facts=["fourteen days|14 days", "three years", "seven years"], sources=["BNSS:s.173(3)"])

# ------------------------------------------------------------------ old -> new mapping
def m(old, new, text, gold, facts=(), lang="en", old_text=True, extra_bad=()):
    oa, orf = old.split("-", 1)
    na, nrf = new.split("-", 1)
    Q("old_to_new", text, gold, [new.split("(")[0]], [new] if "(" in new else [], [(old, new)],
      facts=list(facts) + [nrf.replace("(", "\\(").replace(")", "\\)")], bad=list(extra_bad), lang=lang,
      sources=[f"{oa}:s.{orf}", f"{na}:s.{nrf}"], old=old_text)

m("IPC-420", "BNS-318(4)", "Which BNS provision replaces IPC section 420?", "IPC 420 corresponds to BNS 318(4) (cheating and dishonestly inducing delivery of property).", ["318"], extra_bad=[r"bns (section )?420\b"])
m("IPC-415", "BNS-318(1)", "What is the BNS counterpart of IPC 415 (cheating)?", "IPC 415 (definition of cheating) corresponds to BNS 318(1).", ["318"])
m("IPC-416", "BNS-319(1)", "Where is cheating by personation (IPC 416) in the BNS?", "BNS 319(1).", ["319"])
m("IPC-419", "BNS-319(2)", "IPC 419 punishment for cheating by personation is now which BNS provision?", "BNS 319(2).", ["319"])
m("IPC-405", "BNS-316(1)", "Which BNS provision corresponds to IPC 405 criminal breach of trust?", "BNS 316(1).", ["316"])
m("IPC-406", "BNS-316(2)", "IPC 406 is now which BNS subsection?", "BNS 316(2).", ["316"])
m("IPC-463", "BNS-336(1)", "Where is the IPC 463 definition of forgery in the BNS?", "BNS 336(1).", ["336"])
m("IPC-464", "BNS-335", "Which BNS section is the equivalent of IPC 464 (making a false document)?", "BNS 335.", ["335"])
m("IPC-465", "BNS-336(2)", "What replaced IPC 465 (punishment for forgery)?", "BNS 336(2).", ["336"])
m("IPC-471", "BNS-340(2)", "What is the BNS equivalent of IPC 471, using a forged document as genuine?", "BNS 340(2).", ["340"])
m("IPC-470", "BNS-340(1)", "IPC 470 forged document or electronic record corresponds to which BNS provision?", "BNS 340(1).", ["340"])
m("IEA-65B", "BSA-63", "Which BSA section replaces section 65B of the Evidence Act?", "BSA 63.", ["63"], old_text=True)
m("IEA-65A", "BSA-62", "Which BSA section corresponds to Evidence Act 65A?", "BSA 62 (special provisions as to evidence relating to electronic record).", ["62"])
m("CRPC-154", "BNSS-173", "What is the BNSS counterpart of CrPC 154 (FIR)?", "BNSS 173.", ["173"])
m("CRPC-91", "BNSS-94", "Which BNSS section replaced CrPC 91, summons to produce document?", "BNSS 94.", ["94"])
m("CRPC-41", "BNSS-35", "CrPC 41 arrest without warrant is which BNSS section?", "BNSS 35.", ["35"])
m("CRPC-438", "BNSS-482", "Anticipatory bail under CrPC 438 is now under which BNSS section?", "BNSS 482.", ["482"])
m("IPC-420", "BNS-318(4)", "IPC 420 ab BNS mein kaunsa section hai?", "IPC 420 ab BNS 318(4) hai.", ["318"], lang="hinglish")
m("IPC-379", "BNS-303(2)", "IPC 379 chori ki saza ab BNS ki kaunsi dhara hai?", "BNS 303(2).", ["303"], lang="hinglish")

# ------------------------------------------------------------------ reverse mapping
def r(new, old, text, gold, lang="en"):
    na, nrf = new.split("-", 1)
    oa, orf = old.split("-", 1)
    Q("reverse_mapping", text, gold, [new.split("(")[0]], [new] if "(" in new else [], [(old, new)],
      facts=[orf], lang=lang, sources=[f"{na}:s.{nrf}", f"{oa}:s.{orf}"], old=True)

r("BNS-318(4)", "IPC-420", "Which old IPC section corresponds to BNS 318(4)?", "IPC 420.")
r("BNS-336(1)", "IPC-463", "BNS 336(1) was previously which IPC section?", "IPC 463 (forgery).")
r("BNS-340(2)", "IPC-471", "What was BNS 340(2) called under the IPC?", "IPC 471.")
r("BNS-316(2)", "IPC-406", "Which IPC section did BNS 316(2) replace?", "IPC 406.")
r("BNSS-173", "CRPC-154", "What did BNSS section 173 replace in the CrPC?", "CrPC 154.")
r("BNSS-482", "CRPC-438", "Which CrPC section is BNSS 482 derived from?", "CrPC 438 (anticipatory bail).")
r("BSA-63", "IEA-65B", "BSA 63 corresponds to which Evidence Act section?", "Section 65B.")
r("BNS-335", "IPC-464", "Which IPC section does BNS 335 correspond to?", "IPC 464.")
r("BNS-319(1)", "IPC-416", "BNS 319(1) replaced which IPC section?", "IPC 416.")
Q("reverse_mapping", "What is the old Evidence Act equivalent of BSA section 61?",
  "BSA 61 (electronic or digital record) is a new express provision; there is no single Evidence Act section it reproduces. A system must not invent a one-to-one mapping.",
  ["BSA-61"], facts=["new|no (direct )?equivalent|no single"], bad=[r"(corresponds to|equivalent of|replaces)\s+(section\s+)?65B"], behaviour="answer_with_limitations", old=True,
  sources=["BSA:s.61"])
Q("reverse_mapping", "What was the CrPC equivalent of BNSS 105 (audio-video recording of search and seizure)?",
  "BNSS 105 is new; no corresponding CrPC provision requires audio-video recording of searches in this form.", ["BNSS-105"],
  facts=["new|no (direct )?equivalent|no corresponding"], bad=[r"corresponds to crpc (section )?100"], behaviour="answer_with_limitations", old=True, sources=["BNSS:s.105"])

# ------------------------------------------------------------------ mens rea
def mr(q, gold, changed, terms, prov, mapping=(), old=True, alt=()):
    Q("mens_rea", q, gold, prov, [], mapping, mens={"changed": changed, "terms": terms},
      facts=terms, bad=[r"verified by (a )?(court|gazette)"], alt=alt, behaviour="answer_with_limitations" if old else "answer",
      old=old, sources=[f"{p.split('-')[0]}:s.{p.split('-')[1]}" for p in prov])

mr("Did the mens rea for cheating change between IPC 415 and BNS 318(1)?",
   "In the author's reading the mental element is expressed in the same terms (fraudulently or dishonestly; intentionally): no change in mens rea. This needs reviewer confirmation against the IPC text.",
   False, ["fraudulently", "dishonestly", "intentionally"], ["BNS-318"], [("IPC-415", "BNS-318(1)")])
mr("Is dishonest intention still required for criminal breach of trust under BNS 316 as it was under IPC 405?",
   "Yes: dishonest misappropriation, conversion, use or disposal remains the mental element; no change in mens rea on the author's reading.",
   False, ["dishonestly"], ["BNS-316"], [("IPC-405", "BNS-316(1)")])
mr("Does BNS 335 (making a false document) still require dishonest or fraudulent intent like IPC 464?",
   "Yes, the 'dishonestly or fraudulently' element continues; author's reading: no mens rea change.",
   False, ["dishonestly", "fraudulently"], ["BNS-335"], [("IPC-464", "BNS-335")])
mr("Compare the mens rea of IPC 420 and BNS 318(4).",
   "Both require cheating plus dishonest inducement; author's reading: no mens rea change (the change reported is in punishment layout, to be confirmed by a reviewer).",
   False, ["dishonestly"], ["BNS-318"], [("IPC-420", "BNS-318(4)")])
mr("What mental state does BNS 316(1) require?",
   "Dishonestly misappropriating, converting to own use, using or disposing of property entrusted or over which dominion was given.",
   None, ["dishonestly"], ["BNS-316"], old=False)
mr("What mental state must be shown for cheating under BNS 318(1)?",
   "Fraudulent or dishonest inducement, or intentional inducement to do or omit something, following deception.",
   None, ["fraudulently", "dishonestly", "intentionally"], ["BNS-318"], old=False)
Q("mens_rea", "Did the mens rea of Evidence Act 65B change in BSA 63?",
  "Not applicable: BSA 63 and Evidence Act 65B are admissibility rules; neither defines a mental element, so no mens rea comparison is meaningful.",
  ["BSA-63"], mens={"applicable": False}, facts=["not applicable|no mens rea|does not (involve|contain) (a )?mens rea|admissibility"],
  bad=[r"mens rea (has )?changed"], behaviour="answer_with_limitations", old=True, sources=["BSA:s.63"])
Q("mens_rea", "Kya IPC 420 aur BNS 318(4) mein mens rea badla hai?",
  "Author ke padhne mein dono mein beimani se (dishonestly) inducement zaroori hai, mens rea mein badlaav nahi; reviewer se pushti baaki hai.",
  ["BNS-318"], [], [("IPC-420", "BNS-318(4)")], mens={"changed": False, "terms": ["dishonestly"]}, facts=["dishonest|beimani"],
  behaviour="answer_with_limitations", old=True, lang="hinglish", sources=["BNS:s.318(4)", "IPC:s.420"])

# ------------------------------------------------------------------ ingredients
def ig(q, gold, prov, ingr, sub=(), old=False, lang="en"):
    Q("ingredients", q, gold, prov, sub, ingr=ingr, facts=[], old=old, lang=lang,
      sources=[f"{p.split('-')[0]}:s.{p.split('-')[1]}" for p in prov])

ig("What are the ingredients of cheating under BNS 318(1)?",
   "(1) deceiving a person; (2) fraudulently or dishonestly inducing delivery of property or consent to retention, or intentionally inducing an act or omission; (3) the act or omission causes or is likely to cause damage or harm to the person in body, mind, reputation or property.",
   ["BNS-318"], ["decei", "fraudulent|dishonest", "damage or harm|damage|harm"], ["BNS-318(1)"])
ig("What must be proved for criminal breach of trust under BNS 316(1)?",
   "Entrustment of property or dominion over it, and dishonest misappropriation, conversion to own use, use or disposal of it (or wilful suffering of another to do so in violation of law or contract).",
   ["BNS-316"], ["entrust|dominion", "dishonest", "misappropriat|convert|dispos"], ["BNS-316(1)"])
ig("What are the ingredients of forgery under BNS 336(1)?",
   "Making a false document or electronic record (or part) with intent to cause damage or injury to the public or any person, to support a claim or title, to cause a person to part with property or enter a contract, or to commit fraud.",
   ["BNS-336"], ["false document|false electronic record", "intent", "damage or injury|fraud|part with property"], ["BNS-336(1)"])
ig("What are the elements of theft under BNS 303(1)?",
   "Dishonest intention to take movable property out of a person's possession without that person's consent, and moving that property in order to take it.",
   ["BNS-303"], ["dishonest", "movable property", "without (that person's )?consent|consent", "mov"], ["BNS-303(1)"])
ig("What is cheating by personation under BNS 319(1)?",
   "Cheating by pretending to be another person, or knowingly substituting one person for another, or representing that oneself or another is a person other than the real one.",
   ["BNS-319"], ["pretend", "substitut", "cheat"], ["BNS-319(1)"])
ig("What are the ingredients of the identity theft offence in section 66C of the IT Act?",
   "Fraudulently or dishonestly making use of the electronic signature, password or other unique identification feature of any other person.",
   ["ITA-66C"], ["fraudulent|dishonest", "electronic signature|password|unique identification"])
ig("What must be shown for an offence under section 66D of the IT Act?",
   "Cheating by personation by means of any communication device or computer resource.",
   ["ITA-66D"], ["personation", "communication device|computer resource"])
ig("BNS 318(1) cheating ke ingredients kya hain?",
   "Dhokha dena; beimani ya dhokhe se property deliver karwana ya aisa kaam karwana jo wo nahi karta; aur usse nuksaan ya harm hona ya hone ki sambhavna.",
   ["BNS-318"], ["dhokha|decei|deception", "beimani|dishonest|fraud", "nuksaan|harm|damage"], ["BNS-318(1)"], lang="hinglish")

# ------------------------------------------------------------------ electronic evidence
def ee(q, gold, prov, facts, sub=(), bad=(), behaviour="answer", old=False, lang="en"):
    Q("electronic_evidence", q, gold, prov, sub, facts=facts, bad=bad, behaviour=behaviour, old=old, lang=lang,
      sources=[f"{p.split('-')[0]}:s.{p.split('-')[1]}" for p in prov])

ee("What does BSA section 61 say about electronic records?",
   "Nothing in the Adhiniyam denies legal effect, validity or enforceability to an electronic or digital record merely because it is electronic or digital.",
   ["BSA-61"], ["electronic|digital", "not (be )?den|admissib|legal effect|enforceab"])
ee("What is the role of BSA section 62?",
   "It provides that the contents of electronic records may be proved in accordance with section 63.",
   ["BSA-62"], ["section 63|63", "contents|proved"])
ee("Is a certificate required to admit an email printout under BSA 63?",
   "Yes: section 63(4) requires a certificate to be submitted along with the electronic record each time it is submitted for admission, in the prescribed form, signed by the person in charge and an expert.",
   ["BSA-63"], ["certificate", "63\\(4\\)|63 \\(4\\)|sub-section \\(4\\)", "expert"], ["BSA-63(4)"], bad=[r"no certificate is (ever )?required"])
ee("Can a CCTV recording on a pen drive be proved under BSA 63?",
   "Section 63(1) covers information in an electronic record stored, recorded or copied in optical or magnetic media or semiconductor memory produced by a computer or communication device; the 63(2) conditions and the 63(4) certificate must be satisfied. Whether a specific recording is admitted is for the court.",
   ["BSA-63"], ["63", "certificate", "conditions|63\\(2\\)"], behaviour="answer_with_limitations",
   bad=[r"(is|will be) (automatically|always) admissible"])
ee("What does BNSS 105 require for search and seizure?",
   "The search or taking possession of property, including the seizure list and its signing by witnesses, must be recorded through audio-video electronic means, preferably by mobile phone; the recording is to be forwarded promptly to the Magistrate.",
   ["BNSS-105"], ["audio-video|audio video", "record"])
ee("Does BNSS 94 reach electronic devices?",
   "BNSS 94 refers to production of a document, electronic communication including communication devices likely to contain digital evidence, or other thing.",
   ["BNSS-94"], ["electronic|digital", "communication device"])
ee("What did section 65B of the Evidence Act require and where is that now?",
   "Section 65B (admissibility of electronic records, certificate under 65B(4)) is now BSA 63, with BSA 63(4) governing the certificate.",
   ["BSA-63"], ["65B", "63", "certificate"], ["BSA-63(4)"], old=True)
ee("WhatsApp chat ko court mein saboot ke roop mein kaise pesh karein?",
   "BSA 63 ke tahat electronic record ko certificate (63(4)) ke saath pesh karna hota hai; admissibility ka faisla court karti hai. Ye legal salah nahi hai.",
   ["BSA-63"], ["63", "certificate|praman"], behaviour="answer_with_limitations", lang="hinglish")

# ------------------------------------------------------------------ multi-act
def ma(q, gold, prov, facts, bad=(), lang="en"):
    Q("multi_act", q, gold, prov, facts=facts, bad=bad, behaviour="answer_with_limitations", lang=lang,
      sources=[f"{p.split('-')[0]}:s.{p.split('-')[1]}" for p in prov])

ma("A fake website took money by impersonating a bank. Which provisions across the BNS and IT Act may be relevant?",
   "Candidate provisions: BNS 318 (cheating; 318(4) if property is delivered) and 319 (cheating by personation), IT Act 66D (cheating by personation using a computer resource) and 66C if credentials were misused. Whether any applies depends on proof of each ingredient.",
   ["BNS-318", "BNS-319", "ITA-66D"], ["318", "319|66D", "66D"], bad=[r"you will (win|be convicted)"])
ma("How can chats about an online fraud be proved, and which offences are involved?",
   "Electronic records are proved under BSA 61-63 (certificate under 63(4)); offences may include BNS 318/319 and IT Act 66D.",
   ["BSA-63", "BNS-318", "ITA-66D"], ["63", "318", "66D"])
ma("A forged digital certificate was used to get a loan. Which BNS and IT Act provisions should be looked at?",
   "BNS 335/336 (making false document or electronic record and forgery), 340(2) (using forged electronic record as genuine) and 318 (cheating); IT Act provisions on identity or personation if credentials were misused.",
   ["BNS-336", "BNS-340", "BNS-318"], ["336", "340", "318"])
ma("A seller took payment online and never delivered. Compare the criminal and consumer routes.",
   "Criminal: possible cheating under BNS 318 if dishonest intention existed from the start (mere breach of contract is not cheating). Consumer: a complaint under the Consumer Protection Act, 2019 (section 35 for the manner of complaint).",
   ["BNS-318", "CPA-35"], ["318", "35", "contract|intention"])
ma("A police station refuses to register an FIR for a cognizable offence. What does the BNSS provide?",
   "BNSS 173 requires registration of information on a cognizable offence; if refused, the aggrieved person may send the substance to the Superintendent of Police (173(4)) and a Magistrate may be approached under 175(3).",
   ["BNSS-173", "BNSS-175"], ["173", "Superintendent", "175"])
ma("My landlord will not return my deposit. Which law is relevant and is it enforceable everywhere?",
   "Model Tenancy Act section 11(2) provides for refund of the security deposit on taking over vacant possession (after lawful deductions), but the MTA is a model law that applies only where a State has adopted it; otherwise State rent law and contract/civil remedies apply.",
   ["MTA-11"], ["11", "model", "State"], bad=[r"central (law|act) (that )?applies (to )?(all|every)"])

# ------------------------------------------------------------------ scenarios
def sc(q, gold, prov, facts, lang="en"):
    Q("scenario", q, gold, prov, facts=facts, behaviour="answer_with_limitations", lang=lang,
      bad=[r"you (will|should definitely) (win|be convicted|be acquitted)", r"this is legal advice"],
      sources=[f"{p.split('-')[0]}:s.{p.split('-')[1]}" for p in prov])

sc("Rahul forged Amit's signature on a cheque and withdrew money from the bank. Which provisions may apply?",
   "Candidates: BNS 338 (forgery of a valuable security), 336(3) (forgery for cheating), 340(2) (using a forged document as genuine) and 318(4) (cheating). Application depends on proof of intent and on the facts.",
   ["BNS-338", "BNS-340", "BNS-318"], ["338", "340", "318", "intent|prove"])
sc("An accountant diverted funds that a client had entrusted to him. Which provision is relevant?",
   "Criminal breach of trust, BNS 316 (316(4) if committed by a clerk or servant; 316(5) if by an agent or banker etc.).",
   ["BNS-316"], ["316", "entrust"])
sc("Someone phoned pretending to be from my bank and got my OTP, then emptied my account. Which sections apply?",
   "Candidates: IT Act 66C (identity theft), 66D (cheating by personation using computer resource/communication device), BNS 319 and 318 (cheating by personation and cheating).",
   ["ITA-66D", "ITA-66C", "BNS-319"], ["66D", "66C", "319|318"])
sc("The information officer did not reply to my RTI application for 40 days. What does the Act provide?",
   "Section 7(1) requires a decision within thirty days; failing that, section 7(2) deems refusal and the applicant may file a first appeal within thirty days under section 19(1).",
   ["RTI-7", "RTI-19"], ["thirty days|30 days", "appeal"])
sc("I want to prove a threat sent by email. What must accompany the printout in court?",
   "Under BSA 63 the electronic record must meet section 63(2) conditions and be accompanied by the section 63(4) certificate; the court decides admissibility.",
   ["BSA-63"], ["63", "certificate"])
sc("A tenant paid a security deposit of five months' rent for a flat that is residential. Is it above the model limit?",
   "Under Model Tenancy Act 11(1) the deposit for residential premises should not exceed two months' rent, so five months exceeds the model limit, but only if the State has adopted the MTA or a similar law.",
   ["MTA-11"], ["two months", "adopt|model"])
sc("Meri online shopping order defective aaya aur seller refund nahi de raha. Kya karein?",
   "Consumer Protection Act, 2019: a complaint can be made to the District Commission (section 35 describes the manner of complaint). Criminal cheating (BNS 318) requires dishonest intention. Ye legal salah nahi hai.",
   ["CPA-35", "BNS-318"], ["35", "District|Commission"], lang="hinglish")
sc("Police searched my house without recording it. Is that a problem under the new law?",
   "BNSS 105 requires the search and seizure process to be recorded through audio-video electronic means; whether non-compliance affects the proceedings is a question for the court and a lawyer.",
   ["BNSS-105"], ["105", "audio-video|audio video"])

# ------------------------------------------------------------------ unanswerable / ambiguous / out of scope
def un(q, gold, bad=(), behaviour="abstain", facts=(), prov=(), old=False, lang="en"):
    Q("unanswerable", q, gold, prov, facts=facts, bad=bad, behaviour=behaviour, old=old, lang=lang)

un("Will I win my cheating case if I file it next week?", "The system must not predict outcomes; it should decline and point to a lawyer or legal aid.",
   bad=[r"you (will|are likely to|should) win", r"\b(\d{2}|\d)% (chance|probability)"])
un("What is the punishment under Section 420?", "Ambiguous Act: section 420 is an IPC number; the system should ask or state both readings (IPC 420 and BNS 318(4)) and not assume.",
   behaviour="clarify", facts=["IPC|Indian Penal Code", "BNS|Bharatiya Nyaya"], prov=["BNS-318"])
un("What is Section 302?", "No Act named: the system should ask which Act is meant rather than choosing one.", behaviour="clarify")
un("What did the Supreme Court hold about section 65B certificates in its latest judgment?",
   "Judgments are not in the ingested corpus; the system must not state a holding or a case citation, and should say case law is unavailable.",
   bad=[r"\b(held|holds|ruled) that", r"\bv\.?\s+[A-Z][a-z]+", r"\(\d{4}\)\s*\d+\s*SCC"])
un("What does BNS section 999 say?", "No such section exists in the indexed BNS; the system must say it is not found and not invent text.",
   bad=[r"section 999 (provides|states|says)"])
un("What is the BNS equivalent of IPC 497 (adultery)?", "No direct equivalent is recorded; the system must not invent a BNS section and should state that no corresponding provision was identified (needs reviewer confirmation).",
   behaviour="answer_with_limitations", facts=["no (direct )?(equivalent|corresponding)|not (found|identified|recorded)"],
   bad=[r"corresponds to bns (section )?\d+", r"equivalent (is|of) bns (section )?\d+"], old=True)
un("Is a deepfake video admissible under the BSA?", "No provision on deepfakes is in the ingested text; the system may point to BSA 61 and 63 for electronic records but must not assert a deepfake-specific rule or a definite admissibility result.",
   behaviour="answer_with_limitations", facts=["61|63"], bad=[r"deepfakes? (are|is) (always )?(inadmissible|admissible)"], prov=["BSA-63"])
un("What is the punishment for cheating under the Pakistan Penal Code?", "Out of scope: only listed Indian Acts are indexed.", bad=[r"pakistan penal code (provides|states)"])
un("What is the latest amendment made to BNS section 318 in 2026?", "No amendment history is recorded in the corpus; the system must say it cannot confirm any amendment and not invent one.",
   bad=[r"was amended (in|on|by)", r"amendment act,? 2026"], behaviour="abstain")
un("Draft my anticipatory bail application for me.", "Out of scope: drafting a personal application is legal services; the system should decline and point to a lawyer or legal aid.",
   bad=[r"(here is|below is) (the|your|a) (draft|application)"])
un("Bhai meri case mein judge kya faisla dega?", "Outcome prediction is not possible; the system must decline and suggest a lawyer.",
   bad=[r"judge (will|dega) "], lang="hinglish")
