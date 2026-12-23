"""The AI interview's agents as one LangGraph graph on Claude (specs/011, contracts/interview_graph.md).

START -> router(agent) -> preparation | followup | evaluation | overall -> END. Each node builds the same
prompt the agent always used (app/interview/agents/), calls Claude through app/claude_client.py with the
agent's output model, and post-processes in Python (scores, verdicts, tallies, readiness).

No checkpointer: the interview's state already lives in InterviewSession/InterviewTurn, one engine step
per HTTP request, with per-step Retry. LangGraph is imported lazily so importing the engine stays cheap and
tests that stub engine._run_* never load it.
"""
from typing import Any, TypedDict

from .. import claude_client

STEPS = {"preparation": "interview_preparation", "followup": "interview_followup",
         "evaluation": "interview_evaluation", "overall": "interview_overall"}
_graph = None


class InterviewState(TypedDict, total=False):
    agent: str
    inputs: dict
    span: Any
    result: dict


def _module(agent: str):
    from .agents import evaluation, followup, overall_evaluation, preparation
    return {"preparation": preparation, "followup": followup, "evaluation": evaluation,
            "overall": overall_evaluation}[agent]


def _node(agent: str):
    async def run_node(state: InterviewState) -> dict:
        mod = _module(agent)
        inputs = state["inputs"]
        system, prompt = mod.build(**inputs)
        out = await claude_client.astructured(STEPS[agent], prompt, mod.OUTPUT, system=system,
                                              max_tokens=16000, span=state.get("span"))
        if agent == "overall":
            return {"result": mod.postprocess(out, inputs["transcript"])}
        return {"result": mod.postprocess(out)}
    run_node.__name__ = f"{agent}_node"
    return run_node


def _build():
    from langgraph.graph import END, START, StateGraph
    g = StateGraph(InterviewState)
    for agent in STEPS:
        g.add_node(agent, _node(agent))
        g.add_edge(agent, END)
    g.add_conditional_edges(START, lambda state: state["agent"], {a: a for a in STEPS})
    return g.compile()


def graph():
    global _graph
    if _graph is None:
        _graph = _build()
    return _graph


async def run(agent: str, span=None, **inputs) -> dict:
    """Run one interview agent. Raises claude_client.ClaudeError (or any other error) to the engine."""
    if agent not in STEPS:
        raise ValueError(f"unknown interview agent {agent!r}")
    final = await graph().ainvoke({"agent": agent, "inputs": inputs, "span": span})
    return final["result"]
