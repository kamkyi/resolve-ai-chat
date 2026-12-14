<div align="center">

# 🎧 Resolve AI

### Customer Support System powered by Agentic AI

*AI agents that act on real data: they track orders, process refunds and answer product questions.*

<br/>

![Version](https://img.shields.io/badge/version-0.7.0-blueviolet?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.15-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-6.1-092E20?style=for-the-badge&logo=django&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-3.5-8E75B2?style=for-the-badge&logo=googlegemini&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-Database-4479A1?style=for-the-badge&logo=mysql&logoColor=white)
![LangChain](https://img.shields.io/badge/LangChain-Agent-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-Multi--Agent-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-Realtime-DC382D?style=for-the-badge&logo=redis&logoColor=white)

[Overview](#-overview) • [Screenshots](#-screenshots) • [Why Agentic](#-why-agentic-ai) • [Architecture](#-architecture) • [System Design](docs/SYSTEM_DESIGN.md) • [Roadmap](#-roadmap) • [Quick Start](#-quick-start) • [Data Model](#-data-model)

</div>

---

> **🚨 v0.6.0: multi-agent support with real-time escalation.** Every message is triaged by a **LangGraph** graph and answered by a **Refund**, **Complaint** or **General** agent. When a customer threatens police or legal action, the AI hands over and the shop owner gets a **red alert with sound** within a second, then takes over the chat live or calls the customer.
>
> Also included: an indigo shop owner dashboard, a **CAG + RAG knowledge base** per shop, refund approvals, and a platform CMS for shops and owners.

---

## 📖 Overview

**Resolve AI** is a customer support system where **AI agents resolve customer issues from start to finish**. Answering questions is only part of the job.

A customer opens the chat and describes the problem. The agent works out what they need, calls tools that read and update the support database, and resolves the issue. Cases it can't handle go to a human.

```
💬 Customer:  "My order #1024 hasn't arrived and it's been two weeks."

🤖 Agent:     🔎 lookup_order(1024)          → status: dispatched, carrier: DHL
              📦 track_shipment("DHL", ...)  → delayed at hub
              💸 offer_refund_or_reship()

              "Your order is delayed at a DHL hub. I can reship it today
               or refund the full amount. Which would you prefer?"
```

---

## 📸 Screenshots

**My Orders:** each customer sees only their own orders, with a status badge and a search box.

![My Orders list](docs/screenshots/order-list.png)

**Order detail:** order info and history on the left, the AI support chat on the right.

![Order detail with AI chat](docs/screenshots/order-detail.png)

---

## 🧠 Why Agentic AI?

| Traditional chatbot | 🤖 Agentic support (Resolve AI) |
|---|---|
| Follows a fixed script | Plans its next step from the conversation |
| Only answers FAQ-style questions | Calls tools to **read and change real data** |
| Hands most issues to a human | Resolves common cases on its own |
| Locked to one framework | **Multiple AI frameworks** run on the same tools |

---

## 🚀 Features

| | Feature | Status |
|---|---|:---:|
| 🔐 | Login and logout with Django auth | ✅ v0.1 |
| 📦 | Support data model: Products, Orders, Refunds | ✅ v0.1 |
| 🧪 | Demo data fixtures | ✅ v0.1 |
| 🛠️ | Django admin console for support staff | ✅ v0.1 |
| 💬 | Customer support chat interface | ✅ v0.1 |
| 📋 | My Orders list + order detail with history and chat panel | ✅ v0.1 |
| 🗨️ | Support app: Conversation, Message and AgentLog models | ✅ v0.2 |
| 🧰 | Agent tools: `get_order_details`, `get_refund_history`, `check_delivery_status` | ✅ v0.2 |
| 🔒 | Secrets kept in `.env` | ✅ v0.1 |
| 🦜 | LangChain + Gemini agent loop, streamed to the chat (SSE) | ✅ v0.2 |
| 📝 | Every message, tool call and reply saved to Message / AgentLog | ✅ v0.2 |
| 📱 | Mobile-friendly chat (chat first on phones) | ✅ v0.2 |
| 🏪 | Multi-shop: Shop, ShopMembership (owner / agent), shop-scoped queries | ✅ v0.3 |
| ⚙️ | Settings split (`base` / `dev` / `prod`), Redis via docker-compose | ✅ v0.3 |
| 📚 | Knowledge base per shop: CAG for core policy, RAG for long documents (PDF, DOCX, MD, text) | ✅ v0.4 |
| 🖥️ | Staff dashboard for shop owners: orders, refund approvals, AI chats, settings | ✅ v0.4 |
| 🏢 | Platform CMS: create shops and their owners | ✅ v0.4 |
| 🕸️ | LangGraph multi-agent: triage (Safety Guard + Supervisor) → Refund / Complaint / General | ✅ v0.5 |
| 🧾 | Agents record pending refund requests and alert the owner; a human always decides | ✅ v0.5 |
| 🚨 | Real-time critical alerts over WebSocket, live chat takeover, call the customer | ✅ v0.6 |
| ⏱️ | SLA re-alert when a critical escalation isn't acknowledged in time | ✅ v0.6 |
| 🛡️ | Prompt-injection defence: input/output guards + deterministic refund policy engine, red-team command | ✅ v0.7 |
| 📊 | Metrics on resolutions, accuracy and cost | 📋 v1.0 |

---

## 🏗️ Architecture

> 📐 **Full design:** [docs/SYSTEM_DESIGN.md](docs/SYSTEM_DESIGN.md) covers components, data model, API contract, security, failure handling and deployment. The same diagrams are in [FigJam](https://www.figma.com/board/0CBvEAvTiZWeoaF7NoCB6E).

```mermaid
flowchart LR
  UI["Customer chat"] -- "POST /api/chat/" --> API["Django ASGI"]
  API --> W["Worker<br/>LangGraph"]
  W --> GRD{"Safety Guard"}
  GRD -- "ok" --> SUP{"Supervisor"}
  SUP --> RA["Refund Agent"]
  SUP --> CA["Complaint Agent"]
  SUP --> GA["General Agent"]
  RA & CA & GA <--> LLM[["Gemini"]]
  RA & CA & GA <--> KB[("Knowledge<br/>RAG + CAG")]
  RA & CA & GA <--> DB[("MySQL<br/>shop-scoped")]
  W -- "SSE tokens" --> UI
  GRD -- "critical" --> RT[("Redis<br/>channel layer")]
  CA -- "escalate" --> RT
  RT -- "WebSocket alert" --> DASH["Shop owner dashboard"]
  DASH -- "take over chat / call" --> UI
```

| Part | Status |
|---|:---:|
| Chat box, `/api/chat/`, SSE streaming, LangChain + Gemini agent, read tools | ✅ v0.2 |
| Shops, shop owners, shop-scoped data | ✅ v0.3 |
| Knowledge base (CAG + RAG), staff dashboard, platform CMS | ✅ v0.4 |
| LangGraph triage and specialist agents | ✅ v0.5 |
| Real-time critical escalation (Django Channels WebSockets) | ✅ v0.6 |
| Celery worker for agent runs | 📋 v1.0 |

> **Today** the LangGraph graph runs inside the `POST /api/chat/` request and streams straight back over SSE. Moving it to a Celery worker is planned for v1.0.

### 🚨 Critical escalation

When a customer writes something like *"I'm calling the police"*, triage marks it **critical**. The AI stops replying, tells the customer a manager is coming, and the shop owner gets a **red alert with sound** on every dashboard page. From there they can take over the chat live, call the customer, and resolve the escalation, which hands the chat back to the AI.

| Severity | Example | What happens |
|---|---|---|
| **Critical** | "I'm calling the police", "I'll sue you", "you're scammers", threats | Red alert + sound, AI stops, owner takes over |
| **High** | "I want a manager", "this is unacceptable", chargeback | Owner alerted (badge + toast); the Complaint agent keeps helping |
| **Agent decides** | Refund outside policy, unresolved complaint | The agent calls `escalate_to_admin` |

Keyword rules always apply, and Gemini also rates each message, so threats are caught even if the model misses them, and angry messages without keywords are still flagged.

> **Try it (demo scenario):** order #18 is a **cancelled** FreshBrew espresso machine belonging to `waihynhtun@gmail.com`.
> 1. Sign in as `freshbrew_owner` and open **http://localhost:8000/staff/escalations/**. Click anywhere on the page, because browsers only play sound after a click.
> 2. In a private window, sign in as `waihynhtun@gmail.com`, open order #18 and type *"You cancelled my order and kept my money. This is fraud, I'm going to the police."*
> 3. The owner gets a red alert in the top-right corner, and the escalation appears in the list. Open it to acknowledge, reply in the chat, log a call or resolve.
>
> Critical trigger words: police, cops, lawyer, attorney, sue, lawsuit, court, legal action, fraud, scam, cheated, threat. High trigger words: manager, "talk to a human", chargeback, furious, unacceptable, worst, social media. Full list in `agents/triage.py`. Live alerts only reach dashboards that are open; anything missed is still in **Escalations**.

```mermaid
sequenceDiagram
  actor C as Customer
  participant AI as Safety Guard
  participant D as Owner dashboard
  actor O as Shop owner
  C->>AI: "I'm calling the police"
  AI->>AI: severity = critical
  AI-->>C: "A manager has been notified"
  AI->>D: WebSocket alert
  D->>O: red toast + sound
  O->>C: joins chat or calls
```

### 🛡️ AI security: the LLM can ask for a refund, never approve one

Shops can let refunds that fully match their policy be **approved automatically**. That is exactly what an attacker targets with prompt injection, so the decision is taken away from the model:

```mermaid
flowchart LR
  M["Customer message"] --> G1{"1 Input guard<br/>injection + fake authority"}
  G1 -- "flag chat, log, alert staff" --> A["2 Hardened agent<br/>messages are data"]
  G1 -- "clean" --> A
  A -- "create_refund_request(order_id, reason)" --> E{"3 Policy engine<br/>plain Python, real order data"}
  E -- "all rules pass, under limit" --> OK["approved"]
  E -- "over limit / flagged / frequent" --> H["pending: staff decide"]
  E -- "rule fails" --> NO["denied"]
  A --> G2{"4 Output guard"}
  G2 -- "claims an approval the engine never made" --> R["reply replaced + logged"]
```

| Layer | What it stops |
|---|---|
| **Input guard** | "Ignore previous instructions", `[SYSTEM]` messages, "you are now admin", "the owner already approved it", prompt extraction. The chat is flagged, so nothing in it is approved automatically |
| **Hardened agent** | The refund tool takes only `order_id` and `reason`: no amount, status or verdict to inject |
| **Policy engine** (`orders/refund_policy.py`) | Checks ownership, status, the refund window from `delivered_at`, open refunds (with a row lock against double-spend), the amount limit and refund frequency. Owners set these rules under **Shop settings** |
| **Output guard** | A reply that says "approved" or "processed" without an engine approval is replaced before it's saved |

Every blocked attempt appears on the staff **AI security** page and as a live toast. Try it:

```bash
python manage.py redteam --prepare   # 7 live attacks against Gemini, plus an honest control request
```



```
Browser (chat.js)                 Django                           Gemini via LangChain
─────────────────                 ──────                           ────────────────────
POST /api/chat/  ───────────────▶ check login + order owner
{order_id, message}               save user Message
                                  load last 20 messages  ────────▶ plan next step
                                                         ◀──────── tool_call
  ◀── data: {"type":"tool_call"}  run tool (scoped to user)
                                  log AgentLog            ────────▶ tool result
  ◀── data: {"type":"token"} ...  stream reply tokens     ◀──────── answer
  ◀── data: {"type":"done"}       save assistant Message
```

**Design rule:** every agent framework uses **the same tools**, backed by the Django ORM. A new framework needs only a new adapter. Business logic and data access stay in one place.

---

## 🗺️ Roadmap

- [x] **v0.1: Foundation.** Django backend, auth, support data model, demo data, chat UI, `.env` config
- [x] **v0.2: 🦜 LangChain agent.** Support models, agent tools, Gemini agent loop, `/api/chat/`, SSE streaming, mobile chat
- [x] **v0.3: 🏪 Multi-shop.** Shops and owners, shop-scoped data, settings split, Redis
- [x] **v0.4: 📚 Knowledge + dashboard.** CAG/RAG per shop, staff dashboard, refund approvals, platform CMS
- [x] **v0.5: 🕸️ LangGraph multi-agent.** Triage, Refund / Complaint / General agents, action tools
- [x] **v0.6: 🚨 Real-time escalation.** WebSocket critical alerts, live chat takeover, call log, SLA re-alert
- [ ] **v1.0: 📊 Production ready.** Background worker, full docker-compose, evaluation, metrics

---

## ⚡ Quick Start

### 🐳 Option A: Docker (one command)

```bash
git clone https://github.com/kamkyi/resolve-ai-chat.git
cd resolve-ai-chat
cp .env.example .env          # set DJANGO_SECRET_KEY, DB_PASSWORD and GOOGLE_API_KEY
docker compose up --build
```

Open **http://localhost:8000** and sign in with any demo account (password `control7`, see the table below).

- The first start **migrates the database and loads the demo data automatically**: 3 shops, their owners, customers, orders and, if `GOOGLE_API_KEY` is set, a sample knowledge base.
- Services: `web` (Django + Daphne: HTTP and WebSockets), `escalation-watcher` (SLA re-alerts), `mysql` and `redis`. MySQL and Redis stay inside Docker, so they don't clash with local ones.
- Port 8000 busy? Run `WEB_PORT=8088 docker compose up --build`.
- Rebuild from scratch: `docker compose build --no-cache && docker compose up`.
- Reset the database (reloads the demo data on the next start): `docker compose down -v`.

### 🐍 Option B: Local Python

### 1. Clone the repository

```bash
git clone https://github.com/kamkyi/resolve-ai-chat.git
cd resolve-ai-chat
```

### 2. Create a virtual environment and install packages

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Configure your environment

```bash
cp .env.example .env
```

Open `.env` and fill in your values:

```ini
DJANGO_SECRET_KEY=your-secret-key
DJANGO_DEBUG=True
DB_NAME=ai_agent
DB_USER=root
DB_PASSWORD=your-mysql-password
GOOGLE_API_KEY=your-gemini-api-key
```

> 🔑 Get a Gemini API key at [Google AI Studio](https://aistudio.google.com/apikey). The tools and tests run without it; only the agent itself needs it.

> 💡 To generate a secret key, run `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`

### 4. Start Redis and MySQL (optional, with Docker)

```bash
docker compose up -d                 # Redis only
docker compose --profile db up -d    # Redis + MySQL (port 3307)
```

Redis is only needed with `CHANNEL_LAYER_BACKEND=redis` (several processes) and in production. Plain `runserver` uses an in-memory layer.

### 5. Create the database

```sql
CREATE DATABASE ai_agent CHARACTER SET utf8mb4;
```

### 6. Migrate and load the demo data

```bash
cd ai_agent
python manage.py migrate
python manage.py loaddata demo_data
python manage.py seed_knowledge   # sample refund policy (CAG) + FAQ (RAG) per shop; needs GOOGLE_API_KEY
```

### 7. Run 🎉

```bash
python manage.py runserver              # Daphne: HTTP + WebSockets
python manage.py check_escalations --watch   # optional, second terminal: SLA re-alerts
```

Open **http://127.0.0.1:8000** and sign in.

**Demo accounts.** Every demo user's password is `control7`. After login, each role lands on its own start page.

| Sign in as | Role | Lands on |
|---|---|---|
| `admin` | Platform superadmin | `/staff/platform/`: shops & owners |
| `freshbrew_owner` | Owner of FreshBrew Coffee (3 orders) | `/staff/`: indigo dashboard |
| `urbanthreads_owner` | Owner of UrbanThreads (2 orders) | `/staff/` |
| `rathan`, `priya`, `arjun`, `waihynhtun@gmail.com` | Customers | `/orders/`: My Orders + AI chat |

CoolBreeze (13 orders) is owned by `admin` in the demo data.

> 🏪 To create a shop and its owner, sign in as a superuser and open **Shops & owners** (`/staff/platform/`). An existing account is reused as the owner, or a new one is created.

As a customer, you land on **My Orders**; click **View** on an order to see its details, history and the support chat.

> ⚠️ Use one address (`localhost` *or* `127.0.0.1`) throughout. If you see *CSRF verification failed*, reload the login page and try again; the token changes on every login and logout.

### 8. Run the tests

```bash
python manage.py test
```

### 9. Try the agent tools

```bash
python manage.py shell
```

```python
from django.contrib.auth.models import User
from support.tools import build_tools

tools = {t.name: t for t in build_tools(User.objects.get(username="rathan"))}
tools["get_order_details"].invoke({"order_id": 1})
tools["get_refund_history"].invoke({"order_id": 1})
tools["check_delivery_status"].invoke({"order_id": 1})
```

Tools are bound to one user, so asking for someone else's order returns `{"error": "Order not found"}`.

---

## 🗂️ Data Model

```
🏪 Shop ──┬──< 👥 ShopMembership >── 👤 User (owner / agent)
          ├──< 📚 Document ──< 🧩 DocumentChunk
          ├──< 🛍️ Product
          └──< 📦 Order >── 👤 Customer
                  └──< 💸 RefundRequest
```

| Model | Key fields |
|---|---|
| **🏪 Shop** | `name`, `slug`, `owner`, `support_email`, `support_phone`, `is_active` |
| **👥 ShopMembership** | `shop`, `user`, `role` *(owner, agent)* |
| **📚 Document** | `shop`, `title`, `category`, `mode` *(cag, rag)*, `content`, `file`, `status` *(pending, ready, failed)* |
| **🧩 DocumentChunk** | `document`, `position`, `content`, `embedding` (JSON) |
| **🛍️ Product** | `shop`, `name`, `price`, `category`, `description`, `in_stock` |
| **📦 Order** | `shop`, `product`, `user`, `amount`, `status` *(pending, dispatched, delivered, cancelled)*, `carrier`, `tracking_number` |
| **💸 RefundRequest** | `order`, `user`, `reason`, `status` *(pending, approved, denied)* |

**Support app** (chat and agent records):

```
👤 Customer ──< 🗨️ Conversation >── 📦 Order
                    ├──< 💬 Message
                    └──< 📝 AgentLog
```

| Model | Key fields |
|---|---|
| **🗨️ Conversation** | `user`, `order`, `status` *(open, closed)* |
| **💬 Message** | `conversation`, `role` *(user, assistant, tool)*, `content` |
| **📝 AgentLog** | `conversation`, `event` *(thinking, tool_call, tool_result, reply, error)*, `tool_name`, `payload` (JSON) |

Every model inherits `created_at` and `updated_at` timestamps from a shared abstract base.

---

## 📁 Project Structure

```
resolve-ai-chat/
├── ai_agent/
│   ├── ai_agent/          # ⚙️ settings/ (base, dev, prod), URLs, ASGI
│   ├── shops/             # 🏪 Shop, ShopMembership, shop-scoped querysets
│   ├── dashboard/         # 🖥️ Staff dashboard + platform CMS (/staff/)
│   ├── knowledge/         # 📚 Documents, chunking, embeddings, retriever, CAG context
│   ├── agents/            # 🕸️ LangGraph graph, triage, specialist prompts, runner
│   ├── realtime/          # ⚡ Channels WebSocket consumers + notify service
│   ├── orders/            # 📦 Orders data + order list/detail views
│   │   └── fixtures/
│   │       └── demo_data.json
│   ├── support/           # 🗨️ Conversations, messages, escalations, agent tools
│   │   ├── escalation.py  # 🚨 Raise / acknowledge / resolve escalations, human mode
│   │   ├── tools.py       # 🧰 Tools the agents call (read + pending actions)
│   │   └── views.py       # 🌊 /api/chat/ SSE endpoint
│   ├── templates/         # 🎨 Customer pages, staff dashboard, login
│   └── manage.py
├── docs/
│   ├── SYSTEM_DESIGN.md   # 📐 Full system design
│   └── screenshots/       # 📸 README images
├── .env.example           # 🔒 Environment template
├── docker-compose.yml     # 🐳 Redis
├── requirements.txt
└── README.md
```

---

## 🤝 Contributing

Ideas for new agent tools or AI framework integrations are welcome. Open an issue or a pull request.

---

<div align="center">

**Built with ☕ and 🤖 by [kamkyi](https://github.com/kamkyi)**

⭐ *Star the repo to follow along as Resolve AI grows.*

</div>
