<div align="center">

# 🎧 Resolve AI

### Customer Support System powered by Agentic AI

*AI agents that act on real data: they track orders, process refunds and answer product questions.*

<br/>

![Version](https://img.shields.io/badge/version-0.1.0-blueviolet?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.15-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-6.1-092E20?style=for-the-badge&logo=django&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-Database-4479A1?style=for-the-badge&logo=mysql&logoColor=white)
![LangChain](https://img.shields.io/badge/LangChain-Next-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white)

[Overview](#-overview) • [Why Agentic](#-why-agentic-ai) • [Architecture](#-architecture) • [Roadmap](#-roadmap) • [Quick Start](#-quick-start) • [Data Model](#-data-model)

</div>

---

> **🚧 Initial version (v0.1.0).** This release is the foundation: the Django backend, authentication, the support data model, demo data and the chat interface. The first AI agent, built with **LangChain**, comes next.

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
| 🔒 | Secrets kept in `.env` | ✅ v0.1 |
| 🦜 | LangChain agent with tool calling | 🚧 Next |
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
 │  (next)   │  │ (planned) │  │ (planned) │  │  to come  │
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

**Design rule:** every agent framework uses **the same tools**, backed by the Django ORM. A new framework needs only a new adapter. Business logic and data access stay in one place.

---

## 🗺️ Roadmap

- [x] **v0.1: Foundation.** Django backend, auth, support data model, demo data, chat UI, `.env` config
- [ ] **v0.2: 🦜 LangChain agent.** Tool calling for order lookup, tracking and refunds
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
```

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

Open **http://127.0.0.1:8000** and sign in.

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

Every model inherits `created_at` and `updated_at` timestamps from a shared abstract base.

---

## 📁 Project Structure

```
resolve-ai-chat/
├── ai_agent/
│   ├── ai_agent/          # ⚙️ Settings and URLs (reads .env)
│   ├── orders/            # 📦 Support data: models, admin, fixtures
│   │   └── fixtures/
│   │       └── demo_data.json
│   ├── templates/         # 🎨 Chat UI and login page
│   └── manage.py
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
