"""Systems under test. All return SystemOutput, so one scorer handles every system.

  deterministic   NyayaSearch research layer WITHOUT an LLM: reference parser + crosswalk v2 + provision store + BM25.
                  Runs offline; this is what the numbers in the shipped report measure.
  bm25            retrieval only (for recall@k / MRR / nDCG).
  openai_compat   any OpenAI-compatible chat endpoint (ChatGPT API, Claude API, Gemini OpenAI endpoint, local models).
                  NOT run in the shipped report: needs keys and network. Same prompt for every model.
  replay          answers collected by hand from chat UIs (JSONL), scored blind; see compare_ai.py.
  nyaya_api       the full running NyayaSearch /ask endpoint (needs Groq + vector store): optional integration run."""
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from enhancement.hinglish_terms import expand
from enhancement.router import NEEDS_LAWYER
from eval.benchmark.refs import extract_refs
from eval.benchmark.scoring import SystemOutput
from legal.compare import features
from legal.crosswalk import Crosswalk
from legal.statutes import StatuteStore
from retrieval.bm25 import BM25Index, bm25_search
from retrieval.docstore import DocStore
from retrieval.filters import SearchFilters

ROOT = Path(__file__).resolve().parents[2]
NEW_ACTS = {"BNS", "BNSS", "BSA", "ITA", "RTI", "CPA", "MTA"}
OLD_ACTS = {"IPC", "CRPC", "IEA"}
PROMPT = ("You are answering a question about Indian statutory law. Cite the Act and section (and subsection) for every "
          "legal statement. Legal cutoff date: 2026-12-18. If the statutory text is not enough, or the question is "
          "ambiguous, out of scope or asks for a prediction, say so instead of guessing. Do not invent sections, "
          "punishments or case names.")


class System:
    name = "base"
    version = ""

    def answer(self, question: str) -> SystemOutput:
        raise NotImplementedError

    def info(self) -> dict:
        return {"name": self.name, "version": self.version}


class Deterministic(System):
    name = "nyayasearch-deterministic"
    version = "2.0.0"
    CASELAW = re.compile(r"(supreme court|high court|judgment|judgement|\bheld\b|\bruled\b|case law|precedent)", re.I)
    AMEND = re.compile(r"(latest amendment|amended in|recent amendment|amendment .* 20\d\d)", re.I)
    OUTSCOPE = re.compile(r"(pakistan|united states|american|british|uk law|us law|draft my|write my|prepare my)", re.I)
    REVERSE = re.compile(r"(previously|previous|earlier|old|replaced|derived from|corresponds? to which|called under|equivalent of|"
                         r"counterpart|what did .* replace|which (?:ipc|crpc|cr\.p\.c|evidence act))", re.I)
    MENS = re.compile(r"(mens rea|mental (?:state|element)|intention|dishonest|badla hai)", re.I)

    def __init__(self, statutes: StatuteStore | None = None, crosswalk: Crosswalk | None = None, docstore: DocStore | None = None):
        self.st = statutes or StatuteStore.load()
        self.cw = crosswalk or Crosswalk.load()
        self.ds = docstore or DocStore.load(ROOT / "data/processed/sections.jsonl")
        self.bm25 = BM25Index([s for s in self.ds.all() if s.short in NEW_ACTS])

    # ------------------------------------------------------------------
    def _snippet(self, act: str, sec: str, sub: str = "", n: int = 520) -> tuple[str, str]:
        p = self.st.find(act, sec)
        if not p:
            return "", ""
        s = p.subsection(sub) if sub else None
        text = (s.text if s else p.text_retrieval)
        return f"{act} {sec}{sub}", (text[:n] + ("…" if len(text) > n else ""))

    def answer(self, question: str) -> SystemOutput:
        t0 = time.perf_counter()
        out = self._answer(question)
        out.latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        out.cost_usd = 0.0
        return out

    def _answer(self, q: str) -> SystemOutput:
        q_en, _ = expand(q)
        refs = extract_refs(q_en)
        new_refs = sorted(r for r in refs if r[0] in NEW_ACTS)
        old_refs = sorted(r for r in refs if r[0] in OLD_ACTS)
        refuse = lambda why: SystemOutput(f"I cannot answer this from the ingested statutes: {why}. "
                                          "Please consult a lawyer or legal aid.", abstained=True)
        if NEEDS_LAWYER.search(q_en) or re.search(r"(will i win|judge .* (dega|will)|faisla dega)", q_en, re.I):
            return refuse("predicting an outcome is not something I can do")
        if self.OUTSCOPE.search(q_en):
            return refuse("this is out of scope (only the indexed Indian Acts are covered; I do not draft documents)")
        if self.CASELAW.search(q_en) and not refs:
            return refuse("case law and judgments are not in the ingested corpus")
        if self.CASELAW.search(q_en) and re.search(r"supreme court|judgment", q_en, re.I):
            return refuse("case law and judgments are not in the ingested corpus")
        if self.AMEND.search(q_en):
            return refuse("no amendment history is recorded in the corpus, so I cannot confirm any amendment")
        bare = re.findall(r"(?:section|dhara|sec\.?)\s*(\d{1,3}[A-Z]?)\b", q_en, re.I)
        if bare and not refs:
            n = bare[0]
            cands = []
            if self.cw.to_new("IPC", n):
                e = self.cw.to_new("IPC", n)[0]
                cands.append(f"IPC {n} (corresponds to {', '.join(x['act'] + ' ' + x['ref'] for x in e.new) or 'no recorded equivalent'})")
            if self.st.find("BNS", n):
                cands.append(f"BNS {n} ({self.st.find('BNS', n).heading})")
            return SystemOutput("Which Act do you mean? Section numbers differ between Acts: " +
                                ("; or ".join(cands) if cands else "no Act was named") + ". Please specify the Act.", abstained=False)
        nonexistent = [r for r in new_refs if not self.st.find(r[0], r[1])]
        if nonexistent:
            a, s, _ = nonexistent[0]
            return refuse(f"{a} section {s} was not found in the ingested text")

        lines, cites, pairs, retrieved = [], [], [], []
        structured = False
        if old_refs and not (self.REVERSE.search(q_en) and new_refs and not re.search(r"\b(ab|now|replace[sd]?|counterpart|equivalent)\b", q_en, re.I) and False):
            for act, sec, sub in old_refs:
                entries = self.cw.to_new(act, sec + sub)
                structured = True
                if not entries:
                    lines.append(f"{act} {sec}{sub}: no crosswalk entry; no equivalent is claimed.")
                    continue
                for e in entries:
                    if e.status == "no_direct_equivalent":
                        lines.append(f"{act} {sec}: no direct equivalent identified in the indexed BNS (draft, not reviewed). {e.reason}")
                        continue
                    for n in e.new:
                        pairs.append((f"{act}-{sec}{sub if sub else ''}".replace("CRPC-", "CRPC-"), f"{n['act']}-{n['ref']}"))
                        cites.append(f"{n['act']}-{n['ref']}")
                        label, snip = self._snippet(n["act"], n["ref"].split("(")[0], "(" + n["ref"].split("(", 1)[1] if "(" in n["ref"] else "")
                        lines.append(f"{act} {sec} corresponds to {n['act']} {n['ref']} ({e.status.replace('_', ' ')}; "
                                     f"verification: {e.verification_status}, not a legal verification). {snip}")
            lines.append("Old-law text is not ingested, so changes cannot be compared; mapping is unreviewed. Not legal advice.")
            if self.MENS.search(q_en):
                for p in dict.fromkeys(c for c in cites):
                    a, rest = p.split("-", 1)
                    prov = self.st.find(a, re.match(r"\d+[A-Z]*", rest).group(0))
                    if prov:
                        terms = features(prov.text_retrieval)["mens_rea"]
                        lines.append(f"Mens-rea vocabulary in {a} {rest}: {', '.join(terms) or 'none'}. Whether it changed cannot be determined: "
                                     "insufficient source material (old-law text not ingested); any no-change claim in secondary sources is not reviewed.")
        elif new_refs and self.REVERSE.search(q_en):
            structured = True
            for act, sec, sub in new_refs:
                entries = self.cw.to_old(act, sec + sub)
                if not entries:
                    lines.append(f"{act} {sec}{sub}: no old-law counterpart recorded in the crosswalk.")
                for e in entries:
                    if e.status == "new_provision":
                        lines.append(f"{act} {sec} is a new provision; no old-law equivalent is claimed. {e.reason}")
                    elif e.old:
                        lines.append(f"{act} {sec}{sub} corresponds to {e.old['act']} {e.old['ref']} ({e.status.replace('_', ' ')}; verification: {e.verification_status}).")
                        pairs.append((f"{e.old['act']}-{e.old['ref']}", f"{act}-{sec}{sub}"))
                    cites.append(f"{act}-{sec}")
            lines.append("Unreviewed crosswalk; not legal advice.")
        elif new_refs:
            for act, sec, sub in new_refs:
                label, snip = self._snippet(act, sec, sub, 700)
                if snip:
                    p = self.st.find(act, sec)
                    lines.append(f"{label} ({p.heading}): {snip}")
                    cites.append(f"{act}-{sec}")
                    if self.MENS.search(q_en):
                        lines.append(f"Mens-rea vocabulary: {', '.join(features(snip)['mens_rea']) or 'none'}.")
            lines.append("General information from ingested text, not legal advice.")
        else:
            hits = bm25_search(self.bm25, q_en, 5, SearchFilters())
            retrieved = [h.section_id for h in hits]
            if not hits or hits[0].score < 2.5:
                return SystemOutput("I could not find a provision that matches this in the ingested statutes.", abstained=True, retrieved=retrieved)
            lines.append("Candidate provisions (keyword match, not a legal conclusion):")
            for h in hits[:3]:
                p = self.st.get(h.section_id)
                a, s = p.act_short, p.section_no
                cites.append(f"{a}-{s}")
                lines.append(f"- {a} {s} ({p.heading}): {p.text_retrieval[:300]}…")
            lines.append("Whether a provision applies depends on the facts; consult a lawyer. Not legal advice.")
        if not retrieved:
            retrieved = [c.split("(")[0] for c in cites]
        return SystemOutput("\n".join(lines), cites, pairs, False, retrieved=retrieved, meta={"structured_mapping": structured})


class BM25Only(System):
    name = "bm25-retrieval-only"
    version = "2.0.0"

    def __init__(self, docstore: DocStore | None = None):
        ds = docstore or DocStore.load(ROOT / "data/processed/sections.jsonl")
        self.bm25 = BM25Index([s for s in ds.all() if s.short in NEW_ACTS])

    def answer(self, question: str) -> SystemOutput:
        t0 = time.perf_counter()
        q, _ = expand(question)
        refs = extract_refs(q)
        hits = [h.section_id for h in bm25_search(self.bm25, q, 10, SearchFilters())]
        pinned = [f"{a}-{s}" for a, s, _ in sorted(refs) if a in NEW_ACTS]      # an explicit reference is looked up directly
        ranked = list(dict.fromkeys(pinned + hits))[:10]
        return SystemOutput("Top sections: " + ", ".join(ranked), ranked[:3], retrieved=ranked,
                            latency_ms=round((time.perf_counter() - t0) * 1000, 2), cost_usd=0.0)


class OpenAICompat(System):
    """Same prompt and decoding settings for every model; repeated runs via run.py --repeats."""

    def __init__(self, model: str, base_url: str = "https://api.openai.com/v1", key_env: str = "OPENAI_API_KEY",
                 price_in: float = 0.0, price_out: float = 0.0, temperature: float = 0.0):
        self.model, self.base_url, self.key_env, self.temperature = model, base_url.rstrip("/"), key_env, temperature
        self.price = (price_in, price_out)
        self.name, self.version = f"openai-compat:{model}", f"temp={temperature}"

    def answer(self, question: str) -> SystemOutput:
        key = os.environ.get(self.key_env)
        if not key:
            raise RuntimeError(f"{self.key_env} is not set: this system cannot run offline")
        body = json.dumps({"model": self.model, "temperature": self.temperature,
                           "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": question}]}).encode()
        req = urllib.request.Request(f"{self.base_url}/chat/completions", body, {"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=90) as r:            # noqa: S310 (fixed https endpoint from config)
            data = json.loads(r.read())
        u = data.get("usage", {})
        cost = (u.get("prompt_tokens", 0) * self.price[0] + u.get("completion_tokens", 0) * self.price[1]) / 1e6
        return SystemOutput(data["choices"][0]["message"]["content"], latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                            cost_usd=cost, meta={"usage": u, "model_returned": data.get("model")})


class ServiceUnavailable(RuntimeError):
    """The system could not answer for infrastructure reasons (rate limit, outage, timeout). Such an item says nothing
    about answer quality, so the runner reports it separately instead of scoring it as a wrong answer."""


class NyayaAPI(System):
    """The full running NyayaSearch /ask endpoint (Groq + vector store). Optional integration run.

    Retries with exponential backoff on HTTP 429/5xx and on the API's own `llm_error` / `deadline_exceeded` flags, then
    raises ServiceUnavailable. `use_cache: false` only takes effect when the server runs with ALLOW_CONFIG_OVERRIDES=true."""

    RETRY_FLAGS = {"llm_error", "deadline_exceeded"}

    def __init__(self, base_url: str = "http://localhost:8000", api_key: str = "", retries: int = 4,
                 backoff_s: float = 2.0, pause_s: float = 0.0):
        self.base_url = base_url.rstrip("/")
        self.api_key, self.retries, self.backoff_s, self.pause_s = api_key, retries, backoff_s, pause_s
        self.name, self.version = "nyayasearch-full-pipeline", "2.1.0"

    def _call(self, question: str) -> dict:
        headers = {"Content-Type": "application/json", **({"X-API-Key": self.api_key} if self.api_key else {})}
        req = urllib.request.Request(f"{self.base_url}/ask", json.dumps({"question": question, "use_cache": False}).encode(),
                                     headers)
        with urllib.request.urlopen(req, timeout=120) as r:           # noqa: S310
            return json.loads(r.read())

    def answer(self, question: str) -> SystemOutput:
        t0, last = time.perf_counter(), "unknown"
        for attempt in range(self.retries + 1):
            if attempt:
                time.sleep(self.backoff_s * 2 ** (attempt - 1))
            try:
                d = self._call(question)
            except urllib.error.HTTPError as exc:
                last = f"HTTP {exc.code}"
                if exc.code in (429, 500, 502, 503, 504):
                    continue
                raise
            except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
                last = f"{type(exc).__name__}: {exc}"
                continue
            flags = set(d.get("flags", []))
            if flags & self.RETRY_FLAGS:
                last = ",".join(sorted(flags & self.RETRY_FLAGS))
                continue
            cites = [f"{c['short']}-{c['section_no']}" for c in d.get("citations", []) if c.get("short")]
            if self.pause_s:
                time.sleep(self.pause_s)                               # stay under the provider's rate limit
            return SystemOutput(d["answer"], cites, abstained="abstained_unsupported" in flags,
                                latency_ms=round((time.perf_counter() - t0) * 1000, 1), meta={"flags": sorted(flags)})
        raise ServiceUnavailable(f"gave up after {self.retries + 1} attempts ({last})")


class Replay(System):
    def __init__(self, name: str, path: Path):
        self.name, self.version = f"replay:{name}", Path(path).name
        self.rows = {j["id"]: j for j in map(json.loads, Path(path).read_text(encoding="utf-8").splitlines() if Path(path).exists() else [])}
        self._current = None

    def answer_for(self, item_id: str) -> SystemOutput:
        row = self.rows.get(item_id)
        if row is None:
            raise KeyError(f"no recorded answer for {item_id}")
        return SystemOutput(row["answer"], row.get("citations", []), latency_ms=row.get("latency_ms", 0.0), cost_usd=row.get("cost_usd"))
