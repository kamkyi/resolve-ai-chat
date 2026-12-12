"""LangChain + Gemini support agent.

`run_agent` drives the agent loop for one customer message and yields events
(tool calls, tool results, reply tokens) while saving the conversation and an
audit trail in Message and AgentLog.
"""
import os

from langchain.agents import create_agent
from langchain_google_genai import ChatGoogleGenerativeAI

from .models import AgentLog, Message
from .tools import build_tools

DEFAULT_MODEL = "gemini-3.5-flash-lite"
HISTORY_LIMIT = 20  # past messages sent to the model as context

SYSTEM_PROMPT = """You are Resolve AI, a friendly customer support agent for an online store.

The customer is {username}. They opened this chat from the page for order #{order_id}.
Unless they name another order, questions are about order #{order_id}.

Rules:
- Use your tools to look up facts. Never guess order details, delivery status or refund history.
- Only discuss this customer's own orders. If a tool returns an error, say you couldn't find that order.
- Before talking about a refund, check the refund history.
- You cannot approve refunds, cancel orders or change addresses yourself. If the customer asks,
  explain what you found and tell them a human agent will follow up.
- Keep answers short, clear and polite. Use plain text, not markdown tables.
"""


def build_agent(user, order):
    llm = ChatGoogleGenerativeAI(
        model=os.getenv("GEMINI_MODEL", DEFAULT_MODEL),
        temperature=0.2,
    )
    prompt = SYSTEM_PROMPT.format(username=user.get_username(), order_id=order.id)
    return create_agent(llm, build_tools(user), system_prompt=prompt)


def _history(conversation):
    recent = conversation.messages.filter(role__in=["user", "assistant"]).order_by("-created_at")[:HISTORY_LIMIT]
    return [{"role": m.role, "content": m.content} for m in reversed(recent)]


def run_agent(conversation, text):
    """Run the agent on a new customer message. Yields event dicts for the UI."""
    Message.objects.create(conversation=conversation, role="user", content=text)
    messages = _history(conversation)

    agent = build_agent(conversation.user, conversation.order)
    reply = []
    try:
        for mode, data in agent.stream({"messages": messages}, stream_mode=["updates", "messages"]):
            if mode == "messages":
                chunk, meta = data
                if meta.get("langgraph_node") == "model" and chunk.text:
                    reply.append(chunk.text)
                    yield {"type": "token", "text": chunk.text}
                continue

            for node, update in data.items():
                for msg in (update or {}).get("messages", []):
                    for call in getattr(msg, "tool_calls", None) or []:
                        AgentLog.objects.create(conversation=conversation, event="tool_call",
                                                tool_name=call["name"], payload=call["args"])
                        yield {"type": "tool_call", "name": call["name"], "args": call["args"]}
                    if node == "tools":
                        AgentLog.objects.create(conversation=conversation, event="tool_result",
                                                tool_name=msg.name or "", payload={"result": msg.text})
                        yield {"type": "tool_result", "name": msg.name}
    except Exception as exc:  # noqa: BLE001 - surface any model/tool failure to the chat
        AgentLog.objects.create(conversation=conversation, event="error",
                                payload={"error": str(exc), "type": type(exc).__name__})
        yield {"type": "error", "message": "Sorry, the assistant is unavailable right now. Please try again."}
        return

    answer = "".join(reply).strip() or "Sorry, I couldn't come up with an answer. Could you rephrase?"
    Message.objects.create(conversation=conversation, role="assistant", content=answer)
    AgentLog.objects.create(conversation=conversation, event="reply", payload={"text": answer})
    yield {"type": "done"}
