# Mnemos RAG Evaluation Strategy

Evaluation runs offline via `backend/evaluations/run_evaluation.py`.

## Metrics
- Retrieval: Hit Rate@K, Precision@K, Recall@K, MRR, nDCG@K
- Generation: Faithfulness, Answer Relevance, Citation Accuracy, Abstention Accuracy
- Graph: Concept duplicate-node rate

## Retrieval Experiments (A-E)

```bash
cd backend
python -m evaluations.run_evaluation --experiments A B C D E
```

- Experiment A: BM25 only
- Experiment B: Vector search only
- Experiment C: Hybrid retrieval (BM25 + Vector via RRF)
- Experiment D: Hybrid + contextualized chunks
- Experiment E: Hybrid + contextualized chunks + reranking
