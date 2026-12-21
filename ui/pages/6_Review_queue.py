import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, so `ui.lib` imports under `streamlit run`
import streamlit as st

from ui.lib import Api, ApiError

st.set_page_config(page_title="Review queue · NyayaSearch", page_icon="⚖️", layout="wide")
st.title("Legal review queue")
st.info("Reviewers sign off by adding a record to data/review (see docs/DATA_VERIFICATION.md). This page is read-only by design.")
try:
    q = Api().get("/v1/review/queue", page_size=50)
    st.dataframe(q["items"], use_container_width=True)
    st.caption(f"{q['total']} entries awaiting review")
except ApiError as e:
    st.error(e.message)
