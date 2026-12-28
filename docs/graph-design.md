# Mnemos Knowledge Graph Design

## Node Taxonomy

| Type | Origin | Purpose |
| ---- | ------ | ------- |
| `document` | Source | Uploaded book, paper, article, or note |
| `concept` | Source / AI | Meaningful recurring idea |
| `discovery` | AI / Joint | Synthesis emerging across passages or conversations |
| `personal_learning` | User | Explicit interpretation, objection, or reflection |
| `question` | User / AI | Unresolved contradiction or open thread |

## Typed Relationships

`EXTRACTED_FROM`, `RELATED_TO`, `SUPPORTS`, `CONTRADICTS`, `EXTENDS`, `SYNTHESIZES`, `INSPIRED_BY`, `RAISES_QUESTION`, `MENTIONED_IN`, `DERIVED_FROM`.

## Graph Consolidation Algorithm

1. Extract candidate nodes and edges using Pydantic-validated structured output.
2. Embed candidate label and description.
3. Search existing nodes for semantic matches (`cosine_similarity >= 0.86` or normalized label match).
4. Reuse existing nodes to prevent duplicate concepts.
5. Attach `node_evidence` rows referencing source chunks, page numbers, and excerpts.
6. Apply the update policy: automatic for document/concept extraction, proposed (dashed edges) for cross-document syntheses, contradictions, and low-confidence links.
