"""Run one customer message through the support graph and yield events for the chat UI.

Events: conversation, agent_handoff, escalated, tool_call, tool_result, token, human_mode, done, error.
Every message and step is saved in Message / AgentLog.
"""

import logging

from realtime import notify
from support.models import AgentLog, Conversation, Message

from .graph import build_graph

logger = logging.getLogger(__name__)

HISTORY_LIMIT = 20
ERROR_MESSAGE = "Sorry, the assistant is unavailable right now. Please try again."


def _history(conversation):
    recent = conversation.messages.filter(role__in=["user", "assistant", "staff"]).order_by("-created_at")[:HISTORY_LIMIT]
    # Staff replies are shown to the model as assistant turns so it knows what the shop already said.
    return [{"role": "user" if m.role == "user" else "assistant", "content": m.content} for m in reversed(recent)]


def run_agent(conversation: Conversation, text: str):
    message = Message.objects.create(conversation=conversation, role="user", content=text)
    notify.chat_message(message)  # staff watching the conversation see it live
    yield {"type": "conversation", "id": conversation.pk, "mode": conversation.mode}

    if conversation.mode == Conversation.Mode.HUMAN:
        yield {"type": "human_mode"}  # a person is handling the chat: the AI stays silent
        yield {"type": "done"}
        return

    graph = build_graph(conversation)
    reply = []
    try:
        for namespace, mode, data in graph.stream(
            {"messages": _history(conversation)}, stream_mode=["updates", "messages", "custom"], subgraphs=True,
        ):
            if mode == "custom":
                if data.get("type") == "token":
                    reply.append(data["text"])
                yield data
            elif mode == "messages":
                chunk, meta = data
                if meta.get("langgraph_node") == "model" and chunk.text:
                    reply.append(chunk.text)
                    yield {"type": "token", "text": chunk.text}
            elif namespace:  # tool activity inside a specialist; top-level updates only repeat it
                yield from _tool_events(conversation, data)
    except Exception as exc:  # noqa: BLE001 - surface any model/tool failure to the chat
        logger.exception("Agent run failed for conversation %s", conversation.pk)
        AgentLog.objects.create(conversation=conversation, event="error",
                                payload={"error": str(exc), "type": type(exc).__name__})
        yield {"type": "error", "message": ERROR_MESSAGE}
        return

    answer = "".join(reply).strip() or "Sorry, I couldn't come up with an answer. Could you rephrase?"
    saved = Message.objects.create(conversation=conversation, role="assistant", content=answer)
    notify.chat_message(saved)
    AgentLog.objects.create(conversation=conversation, event="reply", payload={"text": answer})
    yield {"type": "done"}


def _tool_events(conversation, update):
    for node, change in update.items():
        for msg in (change or {}).get("messages", []):
            for call in getattr(msg, "tool_calls", None) or []:
                AgentLog.objects.create(conversation=conversation, event="tool_call",
                                        tool_name=call["name"], payload=call["args"])
                yield {"type": "tool_call", "name": call["name"], "args": call["args"]}
            if node == "tools":
                AgentLog.objects.create(conversation=conversation, event="tool_result",
                                        tool_name=msg.name or "", payload={"result": msg.text})
                yield {"type": "tool_result", "name": msg.name}
