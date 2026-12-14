# 🏗️ Resolve AI: System Design

> How the multi-shop, multi-agent customer support platform is built: what exists today and what comes next.
>
> **Legend:** ✅ built · 🚧 in progress · 📋 planned

---

## 1. Goals

| Goal | How the design meets it |
|---|---|
| **Resolve issues, don't just answer them** | Specialist agents call tools against real order data |
| **Many shops on one platform** | Every record belongs to a `Shop`; every query is shop-scoped |
| **Answers grounded in each shop's own policy** | Per-shop knowledge base, using CAG for short core policies and RAG for long documents |
| **Critical customers reach a human within seconds** | A Safety Guard flags critical messages and alerts the shop admin over WebSocket in real time |
| **The LLM never moves money on its own** | Agents only create *pending* refund requests that a human approves |
| **Never block the web server on the LLM** | Agent runs in a Celery worker; tokens stream back over SSE |
| **Every decision is auditable** | `Message`, `AgentLog`, `Escalation` and `RefundRequest` record each step |

---

## 2. Architecture

```mermaid
flowchart LR
  subgraph Clients["🖥️ Clients"]
    UI["Customer chat<br/>chat.js"]
    DASH["Staff dashboard<br/>shop owner"]
    PLAT["Platform CMS<br/>superadmin"]
  end

  subgraph Web["🌐 Django ASGI (uvicorn)"]
    API["POST /api/chat/<br/>auth · CSRF · shop scope"]
    SSE["SSE stream<br/>chat tokens"]
    WS["Channels WebSocket<br/>alerts · live chat"]
    STAFF["/staff/ views<br/>KB · inbox · approvals"]
  end

  subgraph Async["⚙️ Async layer"]
    Q[("Redis<br/>Celery queue")]
    W["Celery worker"]
    CL[("Redis<br/>channel layer")]
  end

  subgraph Agents["🤖 LangGraph runtime"]
    GRD["Safety Guard<br/>severity"]
    SUP["Supervisor"]
    RA["Refund Agent"]
    CA["Complaint Agent"]
    GA["General Agent"]
  end

  KB[("📚 Knowledge<br/>RAG + CAG")]
  LLM[["✨ Gemini"]]
  DB[("🗄️ MySQL<br/>Shop · Order · Conversation<br/>Escalation · Document")]

  UI --> API --> Q --> W --> GRD --> SUP
  SUP --> RA & CA & GA
  RA & CA & GA <--> LLM
  RA & CA & GA <--> KB
  RA & CA & GA <--> DB
  W -- "tokens" --> SSE --> UI
  GRD -- "critical" --> CL
  CA -- "escalate" --> CL
  CL --> WS --> DASH
  DASH -- "take over chat" --> WS
  WS -- "admin replies" --> UI
  DASH --> STAFF --> DB
  PLAT --> STAFF
```

> **Built today (v0.6):** everything above except the Celery queue and worker. The LangGraph graph runs inside the `POST /api/chat/` request and streams back over SSE. Moving it to a worker is v1.0.

---

## 3. Multi-agent graph (LangGraph) ✅ v0.5

```mermaid
flowchart TD
  MSG([Customer message]) --> MODE{Conversation mode}
  MODE -- "human" --> HUMAN[Saved and pushed to staff, AI stays silent]
  MODE -- "ai" --> TRI{"Triage<br/>Safety Guard + Supervisor"}
  TRI -- "critical" --> ESC[Escalate: alert owner, mode = human]
  TRI -- "high" --> ALERT[Alert owner] --> CA
  TRI -- "refund" --> RA[Refund Agent]
  TRI -- "complaint" --> CA[Complaint Agent]
  TRI -- "general" --> GA[General Agent]
  RA -- "fits policy" --> RR[create_refund_request: pending]
  RA -- "customer insists" --> TOOL[escalate_to_admin]
  CA -- "can't resolve" --> TOOL
  RR --> REPLY([Stream reply])
  GA --> REPLY
  CA --> REPLY
  ESC --> HANDOFF([Fixed handoff message])
```

| Node | How | Notes |
|---|---|---|
| **Triage** (`agents/triage.py`) | Keyword rules + one Gemini structured-output call | Returns severity (`low`…`critical`), intent and reason. Rules can only *raise* severity, so a relaxed model can't hide a threat; if the model fails, rules and keyword intent still work |
| **Escalate** | `support/escalation.py` | Critical only: opens an `Escalation`, switches the chat to human mode, streams a fixed handoff message |
| **Refund Agent** | `get_order_details`, `get_refund_history`, `search_policy`, `create_refund_request`, `escalate_to_admin` | Checks policy and history first; never says a refund is approved |
| **Complaint Agent** | `get_order_details`, `check_delivery_status`, `get_refund_history`, `search_policy`, `escalate_to_admin` | Apologises once, checks facts, escalates if unresolved (`critical=True` for threats) |
| **General Agent** | `get_order_details`, `check_delivery_status`, `search_policy` | Status questions and FAQs |

Each specialist is a LangChain `create_agent` subgraph added as a node of the parent `StateGraph` (`agents/graph.py`). The runner (`agents/runner.py`) streams the graph with `subgraphs=True` and turns its output into the SSE events below.

> **Changed from the plan:** Safety Guard and Supervisor are one triage step (one model call instead of two). Instead of `interrupt()` and a checkpointer, a critical escalation sets `Conversation.mode = human`: the graph ends, and later messages skip the AI until staff resolve the escalation. History comes from the `Message` table, so no checkpoint store is needed.

---

## 4. Critical escalation (real time)

```mermaid
sequenceDiagram
  autonumber
  actor C as Customer
  participant UI as Chat box
  participant W as Worker (LangGraph)
  participant DB as MySQL
  participant CL as Redis channel layer
  participant D as Shop admin dashboard
  actor A as Shop admin

  C->>UI: "I am calling the police, this is a scam"
  UI->>W: message (via POST /api/chat/)
  W->>W: Safety Guard: severity = critical
  W->>DB: Escalation(critical), Conversation.mode = human
  W-->>UI: "A manager has been notified and will join shortly."
  W->>CL: group_send shop_7_admins escalation.created
  CL-->>D: WebSocket event
  D->>A: red toast + sound + inbox badge
  A->>D: Acknowledge
  D->>DB: Escalation.status = acknowledged
  alt Take over chat
    A->>D: types reply
    D->>CL: chat.message
    CL-->>UI: "Shop manager joined" + reply
  else Call customer
    A->>C: phone call (tel: link)
    D->>DB: log call outcome
  end
  A->>D: Resolve with notes
  D->>DB: Escalation resolved, mode = ai
```

If a critical escalation isn't acknowledged within `ESCALATION_SLA_MINUTES` (default 5), `python manage.py check_escalations` (run every minute by cron, or `--watch`) re-alerts it to the shop and to platform superadmins with an `escalation.sla` event.

---

## 5. Knowledge base: CAG + RAG

| Mode | Used for | How |
|---|---|---|
| **CAG** | Short, critical rules: refund policy, return window, escalation rules | Full text is put in the agent's context on every run (Gemini context caching) |
| **RAG** | Long documents: terms, privacy policy, shipping guide, FAQs | Chunked → Gemini embeddings (`gemini-embedding-001`) → stored per chunk → top-k chunks by cosine similarity, filtered to the shop |

```mermaid
flowchart LR
  UP["Shop owner uploads<br/>PDF · DOCX · MD · text"] --> DOC[("Document")]
  DOC -- "mode = CAG" --> CAG["CAG cache<br/>per shop"]
  DOC -- "mode = RAG" --> IDX["Celery: load → chunk → embed"]
  IDX --> CH[("DocumentChunk<br/>embeddings per shop")]
  CAG --> AG["Agents"]
  CH -- "search_policy" --> AG
```

The retriever sits behind one interface (`knowledge/services/retriever.py → search(shop, query)`).

> **Vector store decision (v0.4):** Chroma was the plan, but it has no working build for Python 3.15 (pip only finds an old release that fails on import). Embeddings are therefore stored as JSON on `DocumentChunk` in MySQL and ranked in Python. That works well up to a few thousand chunks per shop. Chroma, pgvector or Qdrant can replace it behind the same `search` interface when the project moves to a supported Python version or outgrows it.

**What the agent gets:** active, ready CAG documents are added to the system prompt (capped at 20,000 characters). RAG documents are reached through the `search_policy` tool. `python manage.py seed_knowledge` gives every shop a sample refund policy (CAG) and FAQ (RAG).

---

## 6. Multi-shop tenancy

- **`Shop`** has one **owner**. **`ShopMembership`** (`owner` / `agent`) allows support staff to be added later without a schema change.
- `Product`, `Order` and (v0.4) `Document` carry a `shop` foreign key. `Conversation` is scoped through its order.
- All staff queries go through `Model.objects.for_shop(shop)`. Dashboard views get the shop from the signed-in user's membership, never from the URL.
- **Platform superadmin** (`is_superuser`) creates shops and their owners in the platform CMS at `/staff/platform/`.
- WebSocket groups are per shop (`shop_<id>_admins`), so alerts never cross shops.

---

## 7. Data model

```mermaid
erDiagram
  SHOP ||--o{ SHOP_MEMBERSHIP : has
  USER ||--o{ SHOP_MEMBERSHIP : "works at"
  SHOP ||--o{ PRODUCT : sells
  SHOP ||--o{ ORDER : receives
  SHOP ||--o{ DOCUMENT : owns
  DOCUMENT ||--o{ DOCUMENT_CHUNK : "split into"
  USER ||--o{ ORDER : places
  PRODUCT ||--o{ ORDER : "ordered as"
  ORDER ||--o{ REFUND_REQUEST : has
  ORDER ||--o{ CONVERSATION : "is about"
  CONVERSATION ||--o{ MESSAGE : contains
  CONVERSATION ||--o{ AGENT_LOG : records
  CONVERSATION ||--o{ ESCALATION : raises

  SHOP { int id string name string slug int owner_id string support_phone bool is_active }
  SHOP_MEMBERSHIP { int id string role }
  DOCUMENT { int id string title string category string mode string status int version }
  DOCUMENT_CHUNK { int id int position text content }
  ORDER { int id string status decimal amount }
  REFUND_REQUEST { int id text reason string status json policy_check }
  CONVERSATION { int id string status string mode string thread_id string active_agent }
  MESSAGE { int id string role text content }
  ESCALATION { int id string severity string reason text summary string status int assigned_to }
```

| Model | Status |
|---|:---:|
| Product, Order, RefundRequest, Conversation, Message, AgentLog | ✅ |
| Shop, ShopMembership, `shop` foreign keys | ✅ v0.3 |
| Document, DocumentChunk | ✅ v0.4 |
| Conversation `mode` / `active_agent`, Order `contact_phone` | ✅ v0.5 |
| Escalation | ✅ v0.6 |

---

## 8. API and event contract

### `POST /api/chat/`

```json
{ "order_id": 5, "message": "Where is my order?" }
```

| Response | Meaning |
|---|---|
| `200 text/event-stream` | Events stream back |
| `400` | Missing or invalid `order_id` / `message` (1–2000 chars) |
| `404` | Order doesn't exist or belongs to someone else |

### SSE events (customer chat)

| `type` | Fields | When |
|---|---|---|
| `conversation` | `id`, `mode` | First event: lets the browser open the live chat socket |
| `agent_handoff` | `agent` | Triage routed to `refund`, `complaint` or `general` |
| `escalated` | `severity` | The owner was alerted (`high`) or the chat was handed to a human (`critical`) |
| `human_mode` | | Staff are handling the chat; the AI won't reply |
| `tool_call` | `name`, `args` | Agent called a tool |
| `tool_result` | `name` | Tool finished |
| `token` | `text` | A piece of the reply |
| `done` | | Reply complete and saved |
| `error` | `message` | Run failed; friendly text for the customer |

### WebSocket events ✅ v0.6

Frames are `{"event": ..., "payload": {...}}`.

| Socket | Event | Payload |
|---|---|---|
| `/ws/staff/` | `escalation.created` | `id`, `severity`, `status`, `reason`, `message`, `customer`, `phone`, `order_id`, `conversation_id`, `shop` |
| `/ws/staff/` | `escalation.updated` | same; sent on upgrade, acknowledge and resolve |
| `/ws/staff/` | `escalation.sla` | same; critical not acknowledged in time (also to superadmins) |
| `/ws/chat/<conversation_id>/` | `chat.message` | `id`, `role` (`user` / `assistant` / `staff`), `content`, `sender` |
| `/ws/chat/<conversation_id>/` | `chat.mode` | `mode` (`ai` / `human`) |

Both sockets authenticate with the Django session and check the origin. `/ws/staff/` joins only the user's shop group; `/ws/chat/<id>/` accepts only that conversation's customer and its shop's staff. Sockets are **server-to-browser only**: staff send replies with a normal CSRF-protected POST (`/staff/escalations/<id>/reply/`), so validation and saving stay in Django views. The browser reconnects with backoff if the socket drops.

---

## 9. Security

- **Tool scoping:** tools are built per request with `build_tools(user)`; every query filters by user and shop.
- **Tenant isolation:** shop comes from membership, never from client input; tests cover cross-shop access.
- **The LLM never decides money (✅ v0.7):** the refund tool takes only `order_id` and `reason`. `orders/refund_policy.py` checks the real order against the shop's structured `RefundPolicy` and returns approved / pending / denied, holding a row lock so parallel requests can't double-refund. Automatic approval happens only when every rule passes, the amount is under the shop's limit, the customer isn't a frequent refunder and the chat isn't flagged.
- **Prompt-injection defence (✅ v0.7):** an input guard (`agents/security.py`) logs injection and fake-authority patterns as `SecurityEvent`s, alerts staff live and flags the conversation. The prompts treat customer messages and retrieved documents as data. An output guard replaces any reply that claims an approval the engine didn't make. `python manage.py redteam` runs live attacks and reports which layer stopped each one.
- **Auth + CSRF** on HTTP; session auth plus origin check on WebSockets.
- **Uploads:** type and size limits; text is extracted server-side; documents are never executed.
- **Secrets** live in `.env`, never in code.

---

## 10. Failure handling

| Failure | Behaviour |
|---|---|
| Gemini timeout / quota | Retry once, then an `error` event; logged in `AgentLog` |
| Safety Guard classifier fails | Keyword rules still apply; on doubt, escalate (fail safe) |
| Admin offline during critical alert | `check_escalations` re-alerts the shop and platform superadmins |
| Tool raises | Error returned to the model as the tool result; logged |
| Server restarts mid-run | The customer sees an error and resends; escalations already raised are saved |
| Realtime push fails | Logged and ignored; the escalation is saved and shows in the inbox and badge on the next page load |
| Indexing fails | `Document.status = failed` with the error shown in the dashboard |

---

## 11. Deployment

```mermaid
flowchart LR
  B["🌍 Browser"] --> N["nginx"]
  N --> U["uvicorn<br/>Django ASGI<br/>HTTP + WebSocket"]
  U --> M[("MySQL")]
  U --> RD[("Redis")]
  CW["Celery worker"] --> RD
  CB["check_escalations<br/>cron, SLA timer"] --> M
  CW --> M
  CW --> GM[["Gemini API"]]
```

`docker-compose.yml` runs Redis, and MySQL with `--profile db`. Web and worker services follow in v1.0.

### Staff dashboard pages (✅ v0.4)

| URL | Who | What |
|---|---|---|
| `/staff/` | shop members | Overview: orders, revenue, pending refunds, open AI chats |
| `/staff/orders/` | shop members | Shop orders with status filter and search; detail shows refunds and AI chat transcripts |
| `/staff/refunds/` | shop members | Approve or deny pending refunds |
| `/staff/conversations/` | shop members | Every AI conversation for the shop |
| `/staff/knowledge/` | shop members | Add, edit, re-index and delete CAG / RAG documents (PDF, DOCX, MD, text) |
| `/staff/settings/` | owner only | Shop name, support email and phone, team |
| `/staff/platform/` | superuser | Create shops with their owners, edit or deactivate shops |

After login, `/` sends superusers to the platform CMS, shop members to `/staff/` and customers to `/orders/`.

### UI themes

Each audience gets its own color, so a screen recording shows at a glance who is looking at what.

| Surface | Theme | Tokens |
|---|---|---|
| Customer site and chat | Teal | `#0d9488` primary, `#0f766e` hover |
| Shop owner dashboard and platform CMS | Indigo | `#4f46e5` primary, `#4338ca` hover, `#1e1b4b` sidebar |
| Critical alerts | Red | `#dc2626`, reserved for severity `critical` |

---

## 12. Code layout

```
ai_agent/
├── ai_agent/     settings/ (base, dev, prod), asgi.py, urls.py
├── shops/        Shop, ShopMembership, shop scoping, permissions        ✅ v0.3
├── orders/       Product, Order, RefundRequest, customer order views    ✅
├── support/      Conversation, Message, AgentLog, chat API (SSE)        ✅
├── knowledge/    Document, chunks, loaders, retriever, CAG context     ✅ v0.4
├── agents/       LangGraph graph, triage, prompts, runner               ✅ v0.5
├── realtime/     Channels consumers, routing, notify service            ✅ v0.6
└── dashboard/    Staff dashboard and platform CMS                       ✅ v0.4
```

---

## 13. Roadmap

| Version | Scope | Status |
|---|---|:---:|
| **v0.1** | Django, auth, data model, demo data, chat UI, `.env` | ✅ |
| **v0.2** | LangChain + Gemini agent, read tools, SSE streaming, mobile chat | ✅ |
| **v0.3** | `shops` app, shop foreign keys + data migration, settings split, Redis via docker-compose | ✅ |
| **v0.4** | Knowledge base (CAG + RAG), staff dashboard, platform CMS, refund approvals | ✅ |
| **v0.5** | LangGraph: triage (Safety Guard + Supervisor), Refund / Complaint / General agents, action tools | ✅ |
| **v0.6** | Channels WebSockets: critical alerts, live chat takeover, call log, SLA re-alert | ✅ |
| **v1.0** | Celery worker for agent runs, full docker-compose, evaluation, metrics | 📋 |
