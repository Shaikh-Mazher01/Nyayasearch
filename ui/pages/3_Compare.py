import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, so `ui.lib` imports under `streamlit run`
import streamlit as st

from ui.lib import Api, ApiError, badge

st.set_page_config(page_title="Compare · NyayaSearch", page_icon="⚖️", layout="wide")
st.title("Side-by-side comparison")
st.warning("Automated comparison is not legal interpretation. If old-law text is not ingested the result says so and no change is claimed.")
api = Api()
c1, c2, c3 = st.columns(3)
act = c1.selectbox("Old Act", ["IPC", "CRPC", "IEA"])
ref = c2.text_input("Section", "415")
focus = c3.radio("View", ["all", "mens_rea"], horizontal=True)
if st.button("Compare"):
    try:
        d = api.get(f"/v1/compare/{act}/{ref}", focus=focus)
        for r in d["results"]:
            st.markdown(badge(r.get("verification_status", "unverified")))
            if focus == "mens_rea":
                a, b = st.columns(2)
                a.metric("Old-law mens-rea terms", ", ".join(r["old_terms"] or []) or "not available (old text not ingested)")
                b.metric("New-law mens-rea terms", ", ".join(r["new_terms"] or []) or "none")
                st.caption(r["basis"])
                if r["terms_set_differs"] is None:
                    st.error("Cannot determine whether mens rea changed: insufficient source material.")
            else:
                st.json(r)
        st.caption(d["disclaimer"])
    except ApiError as e:
        st.error(e.message)
