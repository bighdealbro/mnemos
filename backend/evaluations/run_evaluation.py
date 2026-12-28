"""
Offline RAG Evaluation CLI for Mnemos.

Compares retrieval strategies (Experiments A-E):
  A: bm25
  B: vector
  C: hybrid (BM25 + Vector via RRF)
  D: hybrid_contextual (Hybrid + Contextualized chunks)
  E: hybrid_contextual_rerank (Hybrid + Contextualized chunks + Reranking)

Usage:
  python -m evaluations.run_evaluation --experiments A B C D E
"""

import argparse
import json
import tempfile
from pathlib import Path
from statistics import mean
from typing import Dict, List

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.db import Base
from app.models.entities import Profile
from app.services.document_service import DocumentService
from app.services.embedding_service import EmbeddingService
from app.services.evaluation_service import EvaluationService
from app.services.llm_service import LLMService
from app.services.retrieval_service import RetrievalService

EXPERIMENT_MAP = {
    "A": "bm25",
    "B": "vector",
    "C": "hybrid",
    "D": "hybrid_contextual",
    "E": "hybrid_contextual_rerank",
}


def run_benchmark(experiments: List[str], limit: int | None = None) -> Dict[str, dict]:
    dataset_path = Path(__file__).parent / "dataset.json"
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))

    # Use an isolated in-memory SQLite DB for clean, reproducible benchmarks
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = Session()

    tmp_storage = tempfile.mkdtemp(prefix="mnemos_eval_")
    settings = Settings(SUPABASE_DB_URL="sqlite:///:memory:", LOCAL_STORAGE_DIR=tmp_storage)
    embedding_service = EmbeddingService(settings=settings)
    llm_service = LLMService(settings=settings)
    doc_service = DocumentService(
        db=db,
        settings=settings,
        embedding_service=embedding_service,
        llm_service=llm_service,
    )
    retrieval_service = RetrievalService(
        db=db,
        settings=settings,
        embedding_service=embedding_service,
        llm_service=llm_service,
    )
    eval_service = EvaluationService()

    user = Profile(id="eval-user", email="eval@mnemos.local", display_name="Evaluator")
    db.add(user)
    db.commit()

    doc_key_to_id: Dict[str, str] = {}
    for doc_item in dataset["corpus"]:
        doc, _ = doc_service.create_from_upload(
            user_id=user.id,
            filename=f"{doc_item['doc_key']}.md",
            raw_bytes=doc_item["content"].encode("utf-8"),
            title=doc_item["title"],
            author=doc_item["author"],
        )
        doc = doc_service.process_document(doc.id, user.id)
        doc_key_to_id[doc_item["doc_key"]] = doc.id

    questions = dataset["questions"][:limit] if limit else dataset["questions"]
    summary_results: Dict[str, dict] = {}

    for exp_key in experiments:
        strategy = EXPERIMENT_MAP[exp_key]
        hit_rates, precisions, recalls, mrrs, ndcgs = [], [], [], [], []
        faithfulness_scores, relevance_scores, citation_scores, abstention_scores = [], [], [], []
        latencies = []

        for q in questions:
            res = retrieval_service.search(
                user_id=user.id,
                query=q["question"],
                strategy=strategy,
                top_k=5,
                log_result=False,
            )
            latencies.append(res.latency_ms)

            retrieved_doc_ids = [p.document_id for p in res.passages]
            relevant_doc_ids = [doc_key_to_id[k] for k in q["relevant_doc_keys"]]

            if not q["should_abstain"]:
                r_metrics = eval_service.score_retrieval(
                    retrieved_ids=retrieved_doc_ids,
                    relevant_ids=relevant_doc_ids,
                    k=5,
                )
                hit_rates.append(r_metrics.hit_rate_at_k)
                precisions.append(r_metrics.precision_at_k)
                recalls.append(r_metrics.recall_at_k)
                mrrs.append(r_metrics.mrr)
                ndcgs.append(r_metrics.ndcg_at_k)

            answer = "".join(
                llm_service.stream_grounded_answer(
                    query=q["question"],
                    passages=res.passages,
                    history=[],
                    summary="",
                    memories=[],
                    graph_context=[],
                )
            )
            g_metrics = eval_service.score_generation(
                question=q["question"],
                answer=answer,
                retrieved_contexts=[p.content for p in res.passages],
                expected_key_facts=q["expected_key_facts"],
                should_abstain=q["should_abstain"],
            )
            faithfulness_scores.append(g_metrics.faithfulness)
            relevance_scores.append(g_metrics.answer_relevance)
            citation_scores.append(g_metrics.citation_accuracy)
            abstention_scores.append(g_metrics.abstention_accuracy)

        summary_results[exp_key] = {
            "strategy": strategy,
            "hit_rate@5": round(mean(hit_rates), 4) if hit_rates else 0.0,
            "precision@5": round(mean(precisions), 4) if precisions else 0.0,
            "recall@5": round(mean(recalls), 4) if recalls else 0.0,
            "mrr": round(mean(mrrs), 4) if mrrs else 0.0,
            "ndcg@5": round(mean(ndcgs), 4) if ndcgs else 0.0,
            "faithfulness": round(mean(faithfulness_scores), 4),
            "answer_relevance": round(mean(relevance_scores), 4),
            "citation_accuracy": round(mean(citation_scores), 4),
            "abstention_accuracy": round(mean(abstention_scores), 4),
            "avg_latency_ms": round(mean(latencies), 2),
        }

    db.close()
    return summary_results


def main():
    parser = argparse.ArgumentParser(description="Run Mnemos RAG evaluation experiments.")
    parser.add_argument(
        "--experiments",
        nargs="+",
        choices=list(EXPERIMENT_MAP.keys()),
        default=["A", "B", "C", "D", "E"],
    )
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--output", type=str, default=None)
    args = parser.parse_args()

    results = run_benchmark(experiments=args.experiments, limit=args.limit)

    print("\nMnemos RAG Evaluation Comparison")
    print("=" * 98)
    header = (
        f"{'Exp':<4} {'Strategy':<25} {'Hit@5':<7} {'Rec@5':<7} {'MRR':<7} "
        f"{'nDCG@5':<7} {'Faith':<7} {'Cite':<7} {'Lat(ms)':<8}"
    )
    print(header)
    print("-" * 98)
    for exp_key, m in results.items():
        print(
            f"{exp_key:<4} {m['strategy']:<25} {m['hit_rate@5']:<7.3f} {m['recall@5']:<7.3f} "
            f"{m['mrr']:<7.3f} {m['ndcg@5']:<7.3f} {m['faithfulness']:<7.3f} "
            f"{m['citation_accuracy']:<7.3f} {m['avg_latency_ms']:<8.2f}"
        )

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
