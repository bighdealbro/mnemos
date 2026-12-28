# Mnemos - Personal Knowledge Intelligence Platform

Your personal network of knowledge. Documents are sources of knowledge, conversations produce understanding, and the knowledge graph connects both.

## Tech Stack
- Frontend: Next.js, TypeScript, Tailwind CSS, React Flow, D3 Force, Supabase Auth
- Backend: FastAPI, Python, SQLAlchemy, PostgreSQL + pgvector (with SQLite dev fallback), BM25, Google Gemini API
- Evaluation & Testing: pytest, offline retrieval comparison suite (Experiments A-E), optional Ragas

## Repository Structure

```text
mnemos/
├── frontend/          # Next.js App Router + React Flow + D3 Force
├── backend/           # Modular FastAPI + Hybrid RAG + Memory + Graph + Eval
├── supabase/          # PostgreSQL + pgvector migrations and config
├── docs/              # Architecture, API, Graph, and RAG evaluation docs
├── .github/workflows/ # CI pipeline for backend tests and frontend build
├── .env.example
└── README.md
```

## Quick Start

### 1. Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

### 3. Tests and Evaluation

```bash
cd backend
pytest -v
python -m evaluations.run_evaluation --experiments A B C D E
```
