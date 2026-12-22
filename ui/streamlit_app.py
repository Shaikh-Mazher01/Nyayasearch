"""Simple chat UI.   streamlit run ui/streamlit_app.py      (API must be running on API_URL)"""
import json
import os

import httpx
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")
HEADERS = {"X-API-Key": os.environ["API_KEY"]} if os.getenv("API_KEY") else {}      # needed when the API sets API_KEYS
st.set_page_config(page_title="NyayaSearch", page_icon="⚖️", layout="wide")
st.title("⚖️ NyayaSearch")
st.caption("Indian law in plain English or Hinglish, with section citations. General information, not legal advice.")
st.info("Answers cite ingested statute text. Old→new mappings are unreviewed drafts unless marked HUMAN VERIFIED. Use the pages in the sidebar for the section, mapping, comparison and evaluation views.")

with st.sidebar:
    stream = st.toggle("Stream the answer", value=True)
    debug = st.toggle("Show debug info", value=False)
    acts = st.multiselect("Search only these Acts", ["BNS", "BNSS", "BSA", "CPA", "ITA", "RTI", "MTA"])
    st.markdown("**Try:** `What is Section 318 of BNS?` · `IPC 420 ab kaunsa section hai?` · "
                "`my landlord is not returning my deposit`")

if "messages" not in st.session_state:
    st.session_state.messages = []


def render_assistant(msg: dict, index: int) -> None:
    st.markdown(msg["answer"])
    for c in msg.get("citations", []):
        with st.expander(f"{c['act_name']} ({c['short']}) Section {c['section_no']}: {c['title']}"):
            st.write(c["snippet"] + " ...")
            st.caption(f"as on {c['as_on'] or 'n/a'}" + (f" · old law: {c['old_equivalent_section']}" if c["old_equivalent_section"] else ""))
    st.caption(f"route: {msg['route']} · language: {msg['language']} · {msg['latency_ms']} ms")
    if debug and msg.get("debug"):
        st.json(msg["debug"])
    cols = st.columns([1, 1, 8])
    for col, label, score in ((cols[0], "👍", 1), (cols[1], "👎", 0)):
        if col.button(label, key=f"fb{index}{score}"):
            httpx.post(f"{API_URL}/feedback", json={"run_id": msg["run_id"], "score": score}, headers=HEADERS, timeout=10)
            st.toast("Thanks for the feedback!")


for i, m in enumerate(st.session_state.messages):
    with st.chat_message(m["role"]):
        if m["role"] == "assistant":
            render_assistant(m, i)
        else:
            st.markdown(m["content"])

if question := st.chat_input("Ask a legal question"):
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    body = {"question": question, "debug": debug, "filters": {"acts": acts} if acts else None}
    with st.chat_message("assistant"):
        final = None
        if stream:
            placeholder, text = st.empty(), ""
            placeholder.caption("Searching the Acts and checking the answer against the statute text...")
            with httpx.stream("POST", f"{API_URL}/ask/stream", json=body, headers=HEADERS, timeout=120) as r:
                for line in r.iter_lines():
                    if not line.startswith("data: "):
                        continue
                    event = json.loads(line[6:])
                    if event["type"] == "step":
                        placeholder.caption(f"Working: {event['node'].replace('_', ' ')} ...")
                    elif event["type"] == "token":          # only when the API runs with STREAM_DRAFT_TOKENS=true
                        text += event["text"]
                        placeholder.markdown("*Draft, not yet checked against the statute:*\n\n" + text + "▌")
                    elif event["type"] == "final":
                        final = event
                    elif event["type"] == "error":
                        st.error(event["message"])
            placeholder.empty()
        else:
            final = httpx.post(f"{API_URL}/ask", json=body, headers=HEADERS, timeout=120).json()
        if final:
            msg = {"role": "assistant", **final}
            st.session_state.messages.append(msg)
            render_assistant(msg, len(st.session_state.messages))
