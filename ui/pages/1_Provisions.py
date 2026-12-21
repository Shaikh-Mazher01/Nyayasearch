import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, so `ui.lib` imports under `streamlit run`
import streamlit as st

from ui.lib import Api, ApiError, badge, badge_help

st.set_page_config(page_title="Provisions · NyayaSearch", page_icon="⚖️", layout="wide")
st.title("Section explorer")
api = Api()
c1, c2, c3 = st.columns([1, 1, 1])
act = c1.selectbox("Act", ["BNS", "BNSS", "BSA", "ITA", "CPA", "RTI", "MTA"])
sec = c2.text_input("Section", "318")
sub = c3.text_input("Subsection (optional)", "")
if st.button("Show provision"):
    try:
        p = api.get(f"/v1/provisions/{act}/{sec}", subsection=sub)
        st.subheader(f"{p['act']} {p['section']}: {p['heading']}")
        st.caption(f"{p['kind_label']} · commencement: {p.get('commencement') or 'unverified/unknown'} · text as on: {p.get('as_on') or p.get('as_on_raw') or 'n/a'}")
        st.markdown(badge(p["verification_status"]), help=badge_help(p["verification_status"]))
        if p.get("text_warning"):
            st.warning(p["text_warning"])
        st.write(p["text"])
        with st.expander("Raw API response"):
            st.json(p)
    except ApiError as e:
        st.error(e.message)
q = st.text_input("Or search headings/text")
if q:
    st.json(api.get("/v1/provisions", q=q, act=act, page_size=10))
