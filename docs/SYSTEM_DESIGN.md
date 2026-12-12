# 🏗️ Resolve AI: System Design

> How the agentic customer support system is built: what exists today and what comes next.
>
> **Legend:** ✅ built · 🚧 next · 📋 planned

---

## 1. Goals

| Goal | How the design meets it |
|---|---|
| **Resolve issues, don't just answer them** | Agent calls tools against real order data |
| **Never block the web server on the LLM** | Agent runs in a background worker (🚧 v0.3) |
| **Real-time replies that survive disconnects** | SSE stream backed by Redis Streams, resumable with `Last-Event-ID` |
| **The LLM never moves money on its own** | Action tools only create *pending* requests that a human or policy approves |
| **Plug in more AI frameworks** | One Agent Router interface; each framework is an adapter |
| **Every decision is auditable** | `Message`, `AgentLog` and `AgentRun` record each step |

---

## 2. Architecture

```mermaid
flowchart LR
  subgraph Client["🖥️ Client"]
    UI["Chat box<br/>chat.js"]
  end

  subgraph Web["🌐 Django (ASGI · uvicorn)"]
    API["POST /api/chat/<br/>auth · CSRF · rate limit"]
    SSE["GET /api/chat/stream/:run_id<br/>SSE · resumable"]
    ADMIN["Support dashboard<br/>human agents"]
  end

  subgraph Async["⚙️ Async layer"]
    Q[("Redis<br/>task queue")]
    W["Celery worker"]
    BUS[("Redis Streams<br/>event bus")]
  end

  subgraph Agent["🤖 Agent runtime"]
    G["Guardrails<br/>input + output checks"]
    R["Agent Router<br/>LangChain · LangGraph · ..."]
    T["Tools<br/>scoped to the user"]
  end

  LLM[["✨ Gemini API<br/>+ fallback model"]]
  DB[("🗄️ MySQL<br/>Orders · Refunds<br/>Conversation · Message<br/>AgentLog · AgentRun")]
  OBS[["📈 Tracing<br/>AgentLog · LangSmith"]]

  UI -- "1 send message" --> API
  API -- "2 save Message + AgentRun" --> DB
  API -- "3 enqueue run" --> Q
  API -. "returns run_id" .-> UI
  UI -- "4 open stream" --> SSE
  Q --> W --> G --> R
  R <-- "5 think" --> LLM
  R <-- "6 call tools" --> T
  T <--> DB
  R -- "7 publish events" --> BUS
  BUS -- "8 stream tokens" --> SSE
  SSE --> UI
  R -- "action needs approval" --> ADMIN
  R -.-> OBS
```

---

## 3. Request lifecycle

```mermaid
sequenceDiagram
  autonumber
  actor C as Customer
  participant UI as chat.js
  participant API as Django API
  participant Q as Redis queue
  participant W as Celery worker
  participant LLM as Gemini
  participant DB as MySQL
  participant BUS as Redis Streams

  C->>UI: "I want a refund for order #5"
  UI->>API: POST /api/chat/ {order_id, message}
  API->>DB: save Message, create AgentRun (queued)
  API->>Q: enqueue run
  API-->>UI: 202 {run_id}
  UI->>API: GET /api/chat/stream/run_id (SSE)
  Q->>W: deliver run
  W->>LLM: history + tools
  LLM-->>W: tool_call get_refund_history
  W->>BUS: event tool_call
  W->>DB: run tool (user-scoped), log AgentLog
  W->>LLM: tool result
  LLM-->>W: reply tokens
  W->>BUS: event token ... token
  BUS-->>API: read events
  API-->>UI: data: {"type":"token"} ...
  W->>DB: save reply Message, AgentRun = done
  W->>BUS: event done
  API-->>UI: data: {"type":"done"}
```

> **Today (v0.2 ✅):** steps run inside the `POST` request and stream straight back, with no queue. v0.3 moves them into the worker as shown.

---

## 4. Components

| Component | Responsibility | Status |
|---|---|:---:|
| **Chat box** (`chat.js`) | Send messages, render the SSE stream, show tool progress | ✅ |
| **`POST /api/chat/`** | Auth, CSRF, order ownership, validation, start a run | ✅ (inline) |
| **`GET /api/chat/stream/<run_id>/`** | Stream run events over SSE; replay from `Last-Event-ID` | 🚧 |
| **Redis queue + Celery worker** | Run the agent outside the web process, with retries and time limits | 🚧 |
| **Redis Streams event bus** | Durable, replayable events between worker and web (not pub/sub, which drops events) | 🚧 |
| **Agent Router** | One interface `run(conversation, text) → events`; one adapter per framework | 📋 |
| **LangChain adapter** (`support/agent.py`) | Gemini + tool-calling agent loop | ✅ |
| **LangGraph adapter** | Stateful multi-step workflows | 📋 |
| **Guardrails** | Prompt-injection and abuse checks in; data-leak and hallucinated-ID checks out | 📋 |
| **Read tools** (`support/tools.py`) | `get_order_details`, `get_refund_history`, `check_delivery_status` | ✅ |
| **Action tools** | `request_refund`, `cancel_order`, `escalate_to_human`: create *pending* requests only | 📋 |
| **Support dashboard** | Human agents approve actions and take over escalated chats | 📋 |
| **LLM gateway** | Primary model, fallback model, timeouts, token and cost counting | 🚧 |
| **Tracing** | `AgentLog` today; LangSmith optional | ✅ / 📋 |

---

## 5. Data model

```mermaid
erDiagram
  USER ||--o{ ORDER : places
  PRODUCT ||--o{ ORDER : "ordered as"
  ORDER ||--o{ REFUND_REQUEST : has
  USER ||--o{ CONVERSATION : opens
  ORDER ||--o{ CONVERSATION : "is about"
  CONVERSATION ||--o{ MESSAGE : contains
  CONVERSATION ||--o{ AGENT_LOG : records
  CONVERSATION ||--o{ AGENT_RUN : runs

  ORDER { int id string status decimal amount string carrier string tracking_number }
  REFUND_REQUEST { int id text reason string status }
  CONVERSATION { int id string status }
  MESSAGE { int id string role text content }
  AGENT_LOG { int id string event string tool_name json payload }
  AGENT_RUN { uuid id string status string model int tokens int latency_ms decimal cost }
```

`AGENT_RUN` is 🚧 new in v0.3. Everything else is ✅ built.

---

## 6. API contract

### `POST /api/chat/`

```json
{ "order_id": 5, "message": "Where is my order?" }
```

| Response | Meaning |
|---|---|
| `200 text/event-stream` | v0.2: events stream inline |
| `202 {"run_id": "..."}` | v0.3: run queued, open the stream endpoint |
| `400` | Missing or invalid `order_id` / `message` (1–2000 chars) |
| `404` | Order doesn't exist or belongs to someone else |
| `429` | Rate limit hit (📋) |

### Stream events

| `type` | Fields | When |
|---|---|---|
| `tool_call` | `name`, `args` | Agent decided to call a tool |
| `tool_result` | `name` | Tool finished |
| `token` | `text` | A piece of the reply |
| `done` | | Reply complete and saved |
| `error` | `message` | Run failed; friendly text for the customer |

---

## 7. Security

- **Tool scoping:** tools are built per request with `build_tools(user)`; every query filters by `user`. The model cannot see another customer's data even if it asks.
- **Auth + CSRF** on every endpoint; order ownership checked before a run starts.
- **No direct writes by the LLM:** action tools create pending requests; a human or policy approves.
- **Prompt injection:** the system prompt is fixed server-side; guardrails screen input and output (📋).
- **Secrets** live in `.env`, never in code.
- **Rate limits** per user and per IP (📋).

---

## 8. Failure handling

| Failure | Behaviour |
|---|---|
| Gemini timeout / quota | Retry once → fallback model → `error` event, run marked `failed` |
| Tool raises | Error returned to the model as the tool result; logged in `AgentLog` |
| Worker crash mid-run | Celery `acks_late` re-delivers; events already in the stream are kept |
| Browser disconnects | Run still completes; reconnect replays from `Last-Event-ID`; reply is in history |
| Bad input | `400` before any LLM call |

---

## 9. Deployment

```mermaid
flowchart LR
  B["🌍 Browser"] --> N["nginx"]
  N --> U["uvicorn<br/>Django ASGI"]
  U --> M[("MySQL")]
  U --> RD[("Redis")]
  CW["Celery worker"] --> RD
  CW --> M
  CW --> GM[["Gemini API"]]
```

All services run from one `docker-compose.yml` (📋). Streaming needs ASGI (`uvicorn`), or nginx with buffering off (`X-Accel-Buffering: no`, already set).

---

## 10. Roadmap

| Version | Scope | Status |
|---|---|:---:|
| **v0.1** | Django, auth, data model, demo data, chat UI, `.env` | ✅ |
| **v0.2** | LangChain + Gemini agent, read tools, inline SSE, `Message` / `AgentLog` | ✅ |
| **v0.3** | `AgentRun`, Celery + Redis, Redis Streams, resumable SSE | 🚧 |
| **v0.4** | Action tools with confirmation, `escalate_to_human`, support dashboard | 📋 |
| **v0.5** | Agent Router, LangGraph adapter, guardrails, fallback model | 📋 |
| **v1.0** | docker-compose, rate limits, cost dashboard, evaluation | 📋 |
