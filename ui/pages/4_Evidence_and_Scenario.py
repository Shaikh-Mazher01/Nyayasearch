import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, so `ui.lib` imports under `streamlit run`
import streamlit as st

from ui.lib import Api, ApiError

st.set_page_config(page_title="Evidence & scenarios · NyayaSearch", page_icon="⚖️", layout="wide")
st.title("Electronic evidence and scenario triage")
api = Api()
t1, t2, t3 = st.tabs(["Electronic evidence pack", "Scenario triage", "Which law applies?"])
with t1:
    if st.button("Load pack"):
        st.json(api.get("/v1/topics/electronic-evidence"))
with t2:
    facts = st.text_area("Describe the facts (personal data is masked before processing)", max_chars=2000)
    if st.button("Triage") and facts.strip():
        try:
            r = api.post("/v1/scenario", {"facts": facts})
            for i in r["issues"]:
                st.markdown(f"**{i['issue']}** (matched: {', '.join(i['matched_terms'])})")
                for p in i["candidate_provisions"]:
                    st.write(f"- {p['id']}: {p['heading']}")
            st.caption("Keyword candidates only; no ingredient test was run.")
            for line in r["limitations"]:
                st.caption("• " + line)
        except ApiError as e:
            st.error(e.message)
with t3:
    d = st.date_input("Date of offence")
    if st.button("Check regime"):
        st.json(api.get("/v1/regime", offence_date=str(d)))
