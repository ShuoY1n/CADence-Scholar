from typing import Any, TypedDict

from langgraph.graph import StateGraph, START, END

from app.rag import generate_answer, retrieve_sources, validate_citations

class ResearchState(TypedDict):
    question: str
    paper_id: str | None
    sources: list[dict[str, Any]]
    answer: str
    citations_valid: bool
    retry_count: int

def retrieve_node(state):
    sources = retrieve_sources(
        question=state["question"],
        paper_id=state.get("paper_id"),
    )

    return {
        "sources": sources,
        "retry_count": 0,
    }


def answer_node(state):
    answer = generate_answer(
        question=state["question"],
        sources=state["sources"],
        retry=state.get("retry_count", 0) > 0,
    )

    return {"answer": answer}


def validate_node(state):
    is_valid = validate_citations(
        answer=state["answer"],
        sources=state["sources"],
    )

    retry_count = state.get("retry_count", 0)

    if not is_valid:
        retry_count += 1

    return {
        "citations_valid": is_valid,
        "retry_count": retry_count,
    }


def route_after_validation(state):
    if state["citations_valid"]:
        return "finish"

    if state["retry_count"] < 2:
        return "retry"

    return "finish"


builder = StateGraph(ResearchState)

builder.add_node("retrieve", retrieve_node)
builder.add_node("answer", answer_node)
builder.add_node("validate", validate_node)

builder.add_edge(START, "retrieve")
builder.add_edge("retrieve", "answer")
builder.add_edge("answer", "validate")

builder.add_conditional_edges(
    "validate",
    route_after_validation,
    {
        "retry": "answer",
        "finish": END,
    },
)

research_graph = builder.compile()