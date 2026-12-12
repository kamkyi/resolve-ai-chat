<div align="center">

# 🎧 Resolve AI

### Customer Support System powered by Agentic AI

*AI agents that act on real data: they track orders, process refunds and answer product questions.*

<br/>

![Version](https://img.shields.io/badge/version-0.2.0-blueviolet?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.15-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-6.1-092E20?style=for-the-badge&logo=django&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-3.5-8E75B2?style=for-the-badge&logo=googlegemini&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-Database-4479A1?style=for-the-badge&logo=mysql&logoColor=white)
![LangChain](https://img.shields.io/badge/LangChain-Agent-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white)

[Overview](#-overview) • [Screenshots](#-screenshots) • [Why Agentic](#-why-agentic-ai) • [Architecture](#-architecture) • [Roadmap](#-roadmap) • [Quick Start](#-quick-start) • [Data Model](#-data-model)

</div>

---

> **🦜 v0.2.0: the AI agent is live.** The support chat now runs a **LangChain + Gemini** agent. It calls tools against real order data and streams its reply to the browser. Next: hand-off to a human agent.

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
| 🧑‍💼 | Hand-off to a human agent | 📋 Planned |
| 🤝 | Specialist agents working together | 📋 Planned |
| 📊 | Metrics on resolutions, accuracy and cost | 📋 Planned |

---

## 🏗️ Architecture

```
┌──────────────────────────────────────────────────────────┐
│                 💬  Support Chat Interface               │
└────────────────────────────┬─────────────────────────────┘
                             │
┌────────────────────────────▼─────────────────────────────┐
│                   🌐  Django Backend                     │
│      Auth  •  Conversations  •  Agent Router  •  Admin   │
└──────┬──────────────┬──────────────┬──────────────┬──────┘
       │              │              │              │
 ┌─────▼─────┐  ┌─────▼─────┐  ┌─────▼─────┐  ┌─────▼─────┐
 │ 🦜        │  │ 🕸️        │  │ 🤝        │  │ ➕        │
 │ LangChain │  │ LangGraph │  │  CrewAI   │  │   More    │
 │  (live)   │  │ (planned) │  │ (planned) │  │  to come  │
 └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘
       └──────────────┴───────┬──────┴──────────────┘
                              │  🧰 Shared agent tools
           ┌──────────────────▼──────────────────┐
           │  🔎 lookup_order   💸 request_refund │
           │  🛍️ search_products  📦 track_order  │
           │  🧑‍💼 escalate_to_human               │
           └──────────────────┬──────────────────┘
                              │
                   ┌──────────▼──────────┐
                   │   🗄️  MySQL (ORM)   │
                   └─────────────────────┘
```

### 🔄 How a chat message flows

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
- [x] **v0.2: 🦜 LangChain agent.** Support models, agent tools, Gemini agent loop, `/api/chat/`, SSE streaming
- [ ] **v0.3: 🧑‍💼 Human hand-off.** Escalation queue and conversation history
- [ ] **v0.4: 🕸️ LangGraph.** Stateful, multi-step support workflows
- [ ] **v0.5: 🤝 Multi-agent.** Specialist agents for orders, refunds and products
- [ ] **v1.0: 📊 Production ready.** Agent switcher, evaluation dashboard, deployment

---

## ⚡ Quick Start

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

### 4. Create the database

```sql
CREATE DATABASE ai_agent CHARACTER SET utf8mb4;
```

### 5. Migrate and load the demo data

```bash
cd ai_agent
python manage.py migrate
python manage.py loaddata demo_data
python manage.py createsuperuser
```

### 6. Run 🎉

```bash
python manage.py runserver
```

Open **http://127.0.0.1:8000** and sign in. You land on **My Orders**; click **View** on an order to see its details, history and the support chat.

> ⚠️ Use one address (`localhost` *or* `127.0.0.1`) throughout. If you see *CSRF verification failed*, reload the login page and try again; the token changes on every login and logout.

### 7. Run the tests

```bash
python manage.py test
```

### 8. Try the agent tools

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
👤 Customer ──┬──< 📦 Order >── 🛍️ Product
              │       │
              └──< 💸 RefundRequest
```

| Model | Key fields |
|---|---|
| **🛍️ Product** | `name`, `price`, `category`, `description`, `in_stock` |
| **📦 Order** | `product`, `user`, `amount`, `status` *(pending, dispatched, delivered, cancelled)*, `carrier`, `tracking_number` |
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
│   ├── ai_agent/          # ⚙️ Settings and URLs (reads .env)
│   ├── orders/            # 📦 Orders data + order list/detail views
│   │   └── fixtures/
│   │       └── demo_data.json
│   ├── support/           # 🗨️ Conversations, agent logs and agent tools
│   │   ├── agent.py       # 🦜 LangChain + Gemini agent loop
│   │   ├── tools.py       # 🧰 LangChain tools the agent calls
│   │   └── views.py       # 🌊 /api/chat/ SSE endpoint
│   ├── templates/         # 🎨 Orders, order detail + chat, login
│   └── manage.py
├── docs/screenshots/      # 📸 README images
├── .env.example           # 🔒 Environment template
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
