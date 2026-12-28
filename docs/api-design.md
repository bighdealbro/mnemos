# Mnemos REST & Streaming API Design

All endpoints under `/api/v1` require `Authorization: Bearer <token>`.

## Authentication & Profile
- `GET /api/v1/profile` - Get authenticated user profile and preferences
- `PATCH /api/v1/profile` - Update display name or preferences
- `POST /api/v1/auth/dev-session` - Local development session helper (disabled in production)

## Conversations
- `GET /api/v1/conversations` - List user conversations (supports `?q=` search)
- `POST /api/v1/conversations` - Create a new conversation
- `GET /api/v1/conversations/{id}` - Get conversation details and attached documents
- `PATCH /api/v1/conversations/{id}` - Rename conversation or update summary
- `DELETE /api/v1/conversations/{id}` - Delete conversation
- `GET /api/v1/conversations/{id}/messages` - List messages with citations

## Documents
- `POST /api/v1/documents` - Upload PDF/TXT/MD file or submit a web article URL
- `POST /api/v1/documents/url` - Submit a web article URL as JSON
- `GET /api/v1/documents` - List user documents
- `GET /api/v1/documents/{id}` - Get document metadata and chunks
- `DELETE /api/v1/documents/{id}` - Delete document and chunks
- `GET /api/v1/documents/{id}/status` - Poll ingestion status
- `POST /api/v1/conversations/{id}/documents/{document_id}` - Attach document to conversation

## Chat & Hybrid Retrieval
- `POST /api/v1/conversations/{id}/chat` - Stream SSE response (`citations`, `token`, `proposals`, `done`)
- `POST /api/v1/retrieval/search` - Direct hybrid retrieval search (BM25 + vector + RRF)

## Knowledge Graph
- `GET /api/v1/conversations/{id}/graph` - Conversation-scoped knowledge graph
- `GET /api/v1/graph/global` - Workspace-wide knowledge graph
- `GET /api/v1/graph/timeline` - Chronological feed of documents, discoveries, and memories
- `GET /api/v1/graph/activity` - Daily activity counts for discovery heatmap
- `GET /api/v1/graph/nodes/{id}/evidence` - Supporting and contradicting passages
- `POST /api/v1/graph/nodes` - Create a knowledge node
- `PATCH /api/v1/graph/nodes/{id}` - Update node metadata or position
- `DELETE /api/v1/graph/nodes/{id}` - Delete node
- `POST /api/v1/graph/edges` - Create a typed relationship
- `PATCH /api/v1/graph/edges/{id}` - Update edge relationship or status
- `DELETE /api/v1/graph/edges/{id}` - Delete edge
- `POST /api/v1/graph/proposals/{id}/accept` - Accept proposed node or edge
- `POST /api/v1/graph/proposals/{id}/reject` - Reject proposed node or edge

## Memory
- `GET /api/v1/memories` - List user memories
- `POST /api/v1/memories` - Create a memory
- `PATCH /api/v1/memories/{id}` - Update a memory
- `DELETE /api/v1/memories/{id}` - Delete a memory
