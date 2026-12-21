import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, so `ui.lib` imports under `streamlit run`
import streamlit as st

from ui.lib import Api, ApiError, badge, badge_help

st.set_page_config(page_title="Mapping · NyayaSearch", page_icon="⚖️", layout="wide")
st.title("Old ⇄ new law mapping")
st.info("Mappings are an engineering draft. Nothing is shown as verified unless a named reviewer signed it off.")
api = Api()
mode = st.radio("Direction", ["Old → new", "New → old"], horizontal=True)
c1, c2 = st.columns(2)
if mode == "Old → new":
    act = c1.selectbox("Old Act", ["IPC", "CRPC", "IEA"])
    ref = c2.text_input("Section", "420")
    path = f"/v1/crosswalk/old/{act}/{ref}"
else:
    act = c1.selectbox("New Act", ["BNS", "BNSS", "BSA"])
    ref = c2.text_input("Section", "318")
    path = f"/v1/crosswalk/new/{act}/{ref}"
if st.button("Look up"):
    try:
        data = api.get(path)
        if not data["found"]:
            st.warning(data["message"])
        for e in data["entries"]:
            st.markdown(f"**{e['old']['act'] if e.get('old') else 'NEW'} {e['old']['ref'] if e.get('old') else ''}** → "
                        f"{', '.join(n['act'] + ' ' + n['ref'] for n in e['new']) or 'no equivalent'}  ·  `{e['status']}`")
            st.markdown(badge(e["verification_status"]), help=badge_help(e["verification_status"]))
            st.write(e["reason"])
            with st.expander("Machine checks / source"):
                st.json({"machine_checks": e["machine_checks"], "origin": e["origin"], "reported_changes_secondary": e["reported_changes_secondary"]})
    except ApiError as err:
        st.error(err.message)
with st.expander("Coverage"):
    if st.button("Load coverage"):
        st.json(api.get("/v1/crosswalk-coverage"))
