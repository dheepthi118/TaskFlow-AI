# TaskFlow AI — Autonomous Personal Productivity Agent

A complete, end-to-end AI productivity assistant built with:

- **Frontend**: React 18 + Vite + TypeScript + Tailwind CSS + Recharts + FullCalendar
- **Backend**: Python + FastAPI + SQLAlchemy + LangGraph + LangChain
- **AI**: Configurable LLM provider (Gemini / OpenAI) with full **mock mode** (no API key required)
- **Database**: SQLite (local) · PostgreSQL-compatible architecture

---

## Quick Start

### Prerequisites

| Tool | Minimum version |
|------|----------------|
| Python | 3.11 |
| Node.js | 18 LTS |
| npm | 9 |

---

### 1 — Clone and configure

```bash
git clone <repo-url>
cd TaskFlow-AI
cp .env.example backend/.env
```

The defaults work offline (mock AI mode, SQLite). No API key required.

---

### 2 — Backend

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

The first start:
- Creates `taskflow.db` automatically.
- Seeds a demo user: **demo@taskflow.ai / Demo1234!** with realistic synthetic data.
- Starts the APScheduler reminder delivery job.

API docs: http://localhost:8000/docs

---

### 3 — Frontend

```bash
cd frontend
npm install
npm run dev
```

Open: http://localhost:5173

The dev server proxies `/api/*` to `http://localhost:8000`.

---

### 4 — Run tests

Backend (pytest):
```bash
cd backend
pytest tests/ -v
```

Frontend (vitest):
```bash
cd frontend
npm test
```

---

## Demo credentials

| Field    | Value                 |
|----------|-----------------------|
| Email    | demo@taskflow.ai      |
| Password | Demo1234!             |

The demo account includes pre-seeded tasks, calendar events, notes, reminders and email drafts.

---

## Enable real LLM

Edit `backend/.env`:

```env
# OpenAI
LLM_PROVIDER=openai
LLM_API_KEY=sk-...
LLM_MODEL=gpt-4o-mini

# or Gemini
LLM_PROVIDER=gemini
LLM_API_KEY=AIza...
LLM_MODEL=gemini-1.5-flash
```

If the key is missing or the provider fails, the app falls back to rule-based mock mode automatically.

PDF summaries and document questions use the same configured LLM provider. The
default mock provider does not fabricate document analysis; PDF summarization
returns a clear configuration error until a real provider is enabled. Upload
size is configurable with `MAX_PDF_UPLOAD_BYTES` (default 20 MiB). Text
extraction is supported; scanned PDFs currently require unsupported OCR.

---

## Architecture

```
User ──► React frontend
          │
          ▼ REST (JWT)
        FastAPI backend
          │
   ┌──────┴──────────────┐
   │  LangGraph agent     │
   │  Intent ► Plan       │
   │  ► Execute tools     │
   │  ► Approval gate     │
   │  ► Respond           │
   └──────┬───────────────┘
          │
   ┌──────▼───────────────┐
   │  18 agent tools       │
   │  Tasks · Calendar    │
   │  Emails · Notes      │
   │  Reminders · Prefs   │
   └──────────────────────┘
          │
        SQLite (dev) / PostgreSQL (prod)
```

---

## Project structure

```
TaskFlow-AI/
├── frontend/            React + Vite
│   └── src/
│       ├── pages/       10 full pages
│       ├── components/  Shared UI
│       ├── context/     Auth · Theme · Toast
│       ├── services/    Typed API client
│       └── types/       TypeScript interfaces
├── backend/
│   └── app/
│       ├── api/         REST endpoints
│       ├── agents/      LangGraph workflow + NLU + LLM
│       ├── tools/       18 agent tools
│       ├── memory/      Short-term + long-term memory
│       ├── models/      SQLAlchemy ORM
│       ├── schemas/     Pydantic schemas
│       ├── services/    Business logic
│       └── seed.py      Demo data
├── docs/                Architecture · API docs · Tests · Responsible AI
├── .env.example
└── README.md
```

---

## AI limitations (mock mode)

- Responses are rule-based (regex NLU). They are deterministic and fast but cannot handle deeply ambiguous or compound requests as well as a real LLM.
- Provide a real API key to enable full LLM reasoning with function calling.
- All AI-suggested text is clearly labelled.

See `docs/responsible_ai.md` for the full limitations and responsible-AI statement.
