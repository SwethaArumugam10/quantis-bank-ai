import json
import pathlib
from app.rag.embedder import TitanEmbedder
from app.rag.retriever import Retriever
from app.rag.vector_store import OpenSearchVectorStore

def main():
    retriever = Retriever(TitanEmbedder(), OpenSearchVectorStore(), min_score=0.0)
    data = json.loads(pathlib.Path("tests/rag_eval/golden.json").read_text(encoding="utf-8"))

    ranks, top_scores = [], []
    for item in data["in_scope"]:
        hits = retriever.retrieve(item["q"], k=5)
        rank = next((i + 1 for i, h in enumerate(hits)
                     if h.metadata.get("doc_id") == item["expected_doc"]), None)
        ranks.append(rank)
        top_scores.append(hits[0].score if hits else 0.0)
        print(f"rank={rank}  top_score={top_scores[-1]:.3f}  {item['q']}")

    n = len(ranks)
    print(f"\nhit@1 = {sum(r == 1 for r in ranks) / n:.2f}")
    print(f"hit@3 = {sum(r is not None and r <= 3 for r in ranks) / n:.2f}")
    print(f"MRR   = {sum(1 / r for r in ranks if r) / n:.2f}")

    out_scores = []
    for q in data["out_of_scope"]:
        hits = retriever.retrieve(q, k=5)
        out_scores.append(hits[0].score if hits else 0.0)
        print(f"out-of-scope top_score={out_scores[-1]:.3f}  {q}")

    lo, hi = max(out_scores), min(top_scores)
    print(f"\nHighest out-of-scope score: {lo:.3f} | lowest in-scope top score: {hi:.3f}")
    if lo < hi:
        print(f"Suggested RETRIEVAL_MIN_SCORE ≈ {(lo + hi) / 2:.3f}")
    else:
        print("Scores overlap: a threshold alone can't separate them. Improve chunking, add hybrid search or add a reranker.")

if __name__ == "__main__":
    main()