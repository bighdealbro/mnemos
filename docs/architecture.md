# Mnemos System Architecture

Core Principle: Documents are sources of knowledge. Conversations produce understanding. The graph connects both.

## High-Level Architecture

```mermaid
flowchart LR
    Browser["Browser (Next.js App)"] --> Frontend["Next.js on Vercel"]
    Frontend -->|"REST + SSE + Supabase JWT"| Backend["FastAPI on Render or Railway"]
    Browser -->|"Auth Session"| SupaAuth["Supabase Auth"]
    Backend -->|"JWT Verification"| SupaAuth
    Backend -->|"SQLAlchemy + pgvector + FTS"| Postgres["PostgreSQL (Supabase)"]
    Backend -->|"Raw Documents"| Storage["Supabase Storage"]
    Backend -->|"Generation & Embeddings"| Gemini["Google Gemini API"]
    Backend -->|"Async Ingestion & Graph Extraction"| Workers["FastAPI BackgroundTasks"]
    Backend -.->|"Optional Tracing"| LangSmith["LangSmith"]
    Eval["Offline Evaluation CLI"] --> Backend
```

## Retrieval & Memory Pipeline

```mermaid
flowchart TD
    Q["User Question"] --> QR["Query Rewriting"]
    QR --> BM25["Lexical BM25 / FTS Search"]
    QR --> Vec["Vector Similarity Search (pgvector)"]
    QR --> Mem["Relevant Memory & Graph Node Retrieval"]
    BM25 --> RRF["Reciprocal Rank Fusion (RRF)"]
    Vec --> RRF
    RRF --> Rerank["Optional Reranking"]
    Rerank --> Ctx["Context Assembly"]
    Mem --> Ctx
    Ctx --> Gen["Gemini Grounded Generation (SSE Stream)"]
    Gen --> Answer["Answer with Citations + Proposed Graph Updates"]
    Gen --> BG["Background Memory & Milestone Graph Extraction"]
```

## Four Layers of Memory

1. Short-term memory: Last 5-10 messages of the active conversation.
2. Conversation memory: Rolling summary stored on `conversations.summary`.
3. Long-term user memory: Durable preferences, recurring interests, and saved insights in `memories`.
4. Knowledge memory: Source-grounded concepts, discoveries, personal learnings, open questions, and typed relationships in `graph_nodes`, `graph_edges`, and `node_evidence`.
