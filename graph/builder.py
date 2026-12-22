"""Wires the nodes into a LangGraph. This file is the 'map' of the whole pipeline.

 guard_input -> understand_language -> normalise -> router -+-> lookup ---+--------------------> generate -> guard_output
        |                                                    +-> mapping --+                         ^
        +-> refuse                                           +-> enhance -> retrieve -> rerank -+-----+
                                                             +-> refuse        ^               |
                                                                               +-- corrective <+ (weak results, once)
"""
from langgraph.graph import END, START, StateGraph

from app.config import PipelineConfig
from graph.nodes import GraphDeps, build_nodes
from graph.state import GraphState

ROUTE_TO_NODE = {"lookup": "lookup", "mapping": "mapping", "situational": "enhance", "refused": "refuse"}


def build_graph(deps: GraphDeps):
    nodes = build_nodes(deps)
    g = StateGraph(GraphState)
    for name, fn in nodes.items():
        g.add_node(name, fn)

    g.add_edge(START, "guard_input")
    g.add_conditional_edges(
        "guard_input", lambda s: "refuse" if s.get("blocked") else "understand_language",
        {"refuse": "refuse", "understand_language": "understand_language"})
    g.add_conditional_edges(
        "understand_language", lambda s: "refuse" if s.get("blocked") else "normalise",
        {"refuse": "refuse", "normalise": "normalise"})
    g.add_edge("normalise", "router")
    g.add_conditional_edges("router", lambda s: ROUTE_TO_NODE[s["route"]], {v: v for v in ROUTE_TO_NODE.values()})

    # fast paths: if they found nothing they switch the route to "situational" and we fall back to full search
    for fast in ("lookup", "mapping"):
        g.add_conditional_edges(
            fast, lambda s, fast=fast: "generate" if s["route"] == fast else "enhance",
            {"generate": "generate", "enhance": "enhance"})

    g.add_edge("enhance", "retrieve")
    g.add_edge("retrieve", "rerank")
    g.add_conditional_edges("rerank", after_rerank, {"corrective": "corrective", "generate": "generate"})
    g.add_edge("corrective", "retrieve")

    g.add_edge("generate", "guard_output")
    g.add_edge("guard_output", END)
    g.add_edge("refuse", END)
    return g.compile()


def after_rerank(state: dict) -> str:
    """Corrective RAG: weak results (and the user did not name a section) -> rewrite and search once more."""
    cfg = PipelineConfig(**state["cfg"])
    top = state.get("top_score")
    weak = top is not None and top < cfg.grade_threshold
    if cfg.use_corrective_retry and cfg.use_rerank and weak and state.get("retries", 0) < 1 \
            and not state.get("pinned_ids"):
        return "corrective"
    return "generate"
