import pytest

from enhancement.citation_normaliser import normalise_citations
from enhancement.hinglish import detect_language
from enhancement.rewriters import parse_json_list
from enhancement.router import rule_route
from enhancement.section_mapper import SectionMapper

CASES = [
    ("What is Section 318 of BNS?", "What is Section 318 Bharatiya Nyaya Sanhita?", ["BNS-318"]),
    ("S. 420 IPC punishment", "Section 420 Indian Penal Code punishment", ["IPC-420"]),
    ("sec 420 of the Indian Penal Code", "Section 420 Indian Penal Code", ["IPC-420"]),
    ("420 IPC", "Section 420 Indian Penal Code", ["IPC-420"]),
    ("u/s 302 IPC", "Section 302 Indian Penal Code", ["IPC-302"]),
    ("IPC section 498A", "Section 498A Indian Penal Code", ["IPC-498A"]),
    ("Explain section 66C of the IT Act", "Explain Section 66C Information Technology Act", ["ITA-66C"]),
    ("What does RTI Act 2005 say about section 6?", "What does RTI Act 2005 say about Section 6 Right to Information Act?", ["RTI-6"]),
    ("Article 21", "Article 21 of the Constitution of India", ["COI-21"]),
    ("what is 318(4) BNS", "what is Section 318 Bharatiya Nyaya Sanhita", ["BNS-318"]),
    ("it's 5 days since I paid", "it's 5 days since I paid", []),
]


@pytest.mark.parametrize("text,expected,keys", CASES)
def test_citation_normaliser(text, expected, keys):
    result = normalise_citations(text)
    assert result.text == expected
    assert [r.key for r in result.refs] == keys


def test_mapper_both_directions():
    m = SectionMapper.load("data/mappings/section_map.json")
    assert m.to_new("ipc", "420").new_sections == ["318"]
    assert m.to_new("CRPC", "438").new_act == "BNSS"
    assert "IPC 420" in m.to_old("BNS", "318")
    assert m.to_new("ipc", "99999") is None
    assert m.to_new("iea", "65B").verified is False          # honest flag: BSA table not verified


@pytest.mark.parametrize("text,lang", [
    ("mera landlord deposit wapas nahi de raha", "hinglish"),
    ("kya main FIR kar sakta hu", "hinglish"),
    ("What is the punishment for theft?", "en"),
    ("someone cheated me online", "en"),
    ("मेरा मकान मालिक डिपॉजिट नहीं लौटा रहा", "hi"),
])
def test_language_detection(text, lang):
    assert detect_language(text) == lang


def route_of(text):
    d = rule_route(text, normalise_citations(text).refs)
    return d.route if d else None


def test_router_rules():
    assert route_of("What is Section 318 of BNS?") == "lookup"
    assert route_of("What is IPC 420 now?") == "mapping"
    assert route_of("Which BNS section replaced section 302 IPC") == "mapping"
    assert route_of("My landlord is not returning my deposit") == "situational"
    assert route_of("Will I win my case against my landlord?") == "refused"
    assert route_of("hello how are you") is None                      # unclear -> LLM decides
    assert route_of("my landlord took section 11 deposit what can I do") == "situational"


def test_parse_json_list_is_forgiving():
    assert parse_json_list('Sure!\n```json\n["a", "b"]\n```') == ["a", "b"]
    assert parse_json_list("no list here") == []
