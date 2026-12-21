import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # repo root, so `ui.lib` imports under `streamlit run`
import streamlit as st

from ui.lib import load_results

st.set_page_config(page_title="Evaluation · NyayaSearch", page_icon="⚖️", layout="wide")
st.title("Evaluation dashboard")
st.warning("Shows only result files that exist in eval/benchmark/results. Gold answers are pending legal review; "
           "scores are an engineering signal, not a legal-accuracy claim.")
res = load_results()
if not res:
    st.info("No benchmark results yet. Run `python -m eval.benchmark.run --system deterministic`.")
for r in res:
    a = r["aggregate"]
    st.subheader(f"{r['meta']['system'].get('name')}  ·  {r['meta']['date_utc'][:10]}")
    c = st.columns(4)
    c[0].metric("Accuracy", f"{a['accuracy']:.1%}", help=f"Wilson 95% CI {a['accuracy_ci95_wilson']}")
    c[1].metric("Mean score", a["mean_score"])
    c[2].metric("Bad-claim rate", f"{a['bad_claim_rate']['rate']:.1%}")
    c[3].metric("Median latency (ms)", (a["latency_ms"] or {}).get("median", "n/a"))
    st.dataframe([{"category": k, **v} for k, v in a["by_category"].items()], use_container_width=True)
    st.caption("Not measured: " + "; ".join(a["not_measured"]))
