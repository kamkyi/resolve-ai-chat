"""The LangGraph support graph.

    START -> triage --critical--> escalate -> END
                    --refund----> refund_agent ----> END
                    --complaint-> complaint_agent -> END
                    --general---> general_agent ---> END

Triage is the Safety Guard and Supervisor in one step. High severity alerts the shop owner
and still lets the Complaint agent answer; critical hands the chat to a human straight away.
"""

import operator
import os
from functools import wraps
from typing import Annotated

from django.db import close_old_connections

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, AnyMessage
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict

from knowledge.services.context import cag_context
from support.escalation import HANDOFF_MESSAGE, escalate
from support.models import AgentLog
from support.tools import build_tools

from . import prompts
from .triage import triage

DEFAULT_MODEL = "gemini-3.5-flash-lite"
NO_POLICY = "(No policy documents yet. Use search_policy or say a human will confirm.)"


class SupportState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    severity: str
    intent: str
    reason: str
    source: str
    escalated: Annotated[bool, operator.or_]


def db_node(func):
    """LangGraph may run a node on a worker thread with its own DB connection: keep it fresh."""

    @wraps(func)
    def wrapper(*args, **kwargs):
        close_old_connections()
        try:
            return func(*args, **kwargs)
        finally:
            close_old_connections()

    return wrapper


def _history_text(messages, limit=6) -> str:
    lines = [f"{getattr(m, 'type', '')}: {m.content}" for m in messages[-limit - 1:-1] if isinstance(m.content, str)]
    return "\n".join(lines)


def build_specialist(name: str, conversation):
    order = conversation.order
    llm = _chat_model()
    tools_by_name = {t.name: t for t in build_tools(conversation.user, order.shop, conversation)}
    prompt = prompts.BASE.format(
        shop_name=order.shop.name, username=conversation.user.get_username(), order_id=order.pk,
        policy=cag_context(order.shop) or NO_POLICY,
    ) + prompts.SPECIALISTS[name]
    return create_agent(llm, [tools_by_name[t] for t in prompts.AGENT_TOOLS[name]], system_prompt=prompt)


def _chat_model():
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(model=os.getenv("GEMINI_MODEL", DEFAULT_MODEL))


def build_graph(conversation):
    @db_node
    def triage_node(state: SupportState):
        text = state["messages"][-1].content
        result = triage(text, _history_text(state["messages"]))
        AgentLog.objects.create(conversation=conversation, event="triage", payload={
            "severity": result.severity, "intent": result.intent, "reason": result.reason, "source": result.source,
        })
        escalated = False
        if result.severity == "high":
            escalate(conversation, severity="high", reason=result.reason, source=result.source, trigger_message=text)
            escalated = True
            get_stream_writer()({"type": "escalated", "severity": "high"})
        if result.severity != "critical":
            conversation.active_agent = result.intent
            conversation.save(update_fields=["active_agent", "updated_at"])
            AgentLog.objects.create(conversation=conversation, event="handoff", payload={"agent": result.intent})
            get_stream_writer()({"type": "agent_handoff", "agent": result.intent})
        return {"severity": result.severity, "intent": result.intent, "reason": result.reason,
                "source": result.source, "escalated": escalated}

    @db_node
    def escalate_node(state: SupportState):
        escalate(conversation, severity="critical", reason=state["reason"], source=state["source"],
                 trigger_message=state["messages"][-1].content)
        writer = get_stream_writer()
        writer({"type": "escalated", "severity": "critical"})
        writer({"type": "token", "text": HANDOFF_MESSAGE})
        return {"messages": [AIMessage(content=HANDOFF_MESSAGE)], "escalated": True}

    def route(state: SupportState) -> str:
        if state["severity"] == "critical":
            return "escalate"
        return f"{state['intent']}_agent"

    graph = StateGraph(SupportState)
    graph.add_node("triage", triage_node)
    graph.add_node("escalate", escalate_node)
    for name in prompts.SPECIALISTS:
        graph.add_node(f"{name}_agent", build_specialist(name, conversation))
        graph.add_edge(f"{name}_agent", END)
    graph.add_edge(START, "triage")
    graph.add_conditional_edges("triage", route, ["escalate", *(f"{n}_agent" for n in prompts.SPECIALISTS)])
    graph.add_edge("escalate", END)
    return graph.compile()
