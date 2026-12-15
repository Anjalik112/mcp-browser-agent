"""Retrieval eval: how often does search_docs return the passage that answers the question?

    python -m evals.retrieval_eval            real run (MiniLM via ChromaDB, free, on CPU)
    python -m evals.retrieval_eval --fake     quick check with a hashing embedder (no download)

For chunk sizes 300 / 800 / 1500 and search modes vector / bm25 / hybrid it reports
  hit@1     the first result contains the answer
  recall@4  the answer is somewhere in the top 4 (what the agent sees: k=4)
  MRR@10    1 / rank of the first correct result, averaged (0 if not in the top 10)
over the 45 answerable questions in evals/questions.json, and how the minimum similarity
score trades answerable questions for "no results" on the 5 unanswerable ones.
Results are printed and saved to evals/retrieval_results.md.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

from chromadb.api.types import Documents, EmbeddingFunction, Embeddings

from rag.store import SEARCH_MODES, DocStore

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = ROOT / "evals" / "questions.json"
DOCS = ROOT / "sample_docs"
OUT = ROOT / "evals" / "retrieval_results.md"
CHUNKINGS = [(300, 60), (800, 120), (1500, 200)]  # (chunk_size, overlap), overlap ~ 15-20%
THRESHOLDS = [0.0, 0.2, 0.3, 0.4]
TOP_K = 10


class FakeEmbedding(EmbeddingFunction[Documents]):
    """Hashing bag-of-words, only for checking the script without downloading MiniLM."""

    def __init__(self) -> None:
        pass

    def __call__(self, input: Documents) -> Embeddings:
        out = []
        for text in input:
            v = [0.0] * 256
            for w in text.lower().split():
                v[int(hashlib.md5(w.strip(".,?!:;()").encode()).hexdigest(), 16) % 256] += 1.0
            out.append(v)
        return out

    @staticmethod
    def name() -> str:
        return "fake-hash"


def is_relevant(hit: dict, relevant: list[dict]) -> bool:
    text = " ".join(hit["text"].split())
    return any(hit["source"] == r["source"] and r["evidence"] in text for r in relevant)


def first_relevant_rank(hits: list[dict], relevant: list[dict]) -> int | None:
    return next((rank for rank, h in enumerate(hits, 1) if is_relevant(h, relevant)), None)


def score(store: DocStore, questions: list[dict], mode: str) -> dict:
    ranks = [first_relevant_rank(store.search(q["question"], k=TOP_K, mode=mode), q["relevant"])
             for q in questions]
    n = len(ranks)
    return {
        "hit@1": sum(r == 1 for r in ranks) / n,
        "recall@4": sum(r is not None and r <= 4 for r in ranks) / n,
        "mrr": sum(1 / r for r in ranks if r) / n,
        "misses": [q["id"] for q, r in zip(questions, ranks) if r is None or r > 4],
    }


def build_store(tmp: Path, chunk_size: int, overlap: int, embedding) -> DocStore:
    store = DocStore(db_path=str(tmp / f"db_{chunk_size}"), embedding_function=embedding, min_score=0.0)
    store.ingest_folder(str(DOCS), chunk_size=chunk_size, overlap=overlap)
    return store


def threshold_table(store: DocStore, answerable: list[dict], unanswerable: list[dict], mode: str) -> list[dict]:
    rows = []
    for t in THRESHOLDS:
        store.min_score = t
        kept = sum(
            (rank := first_relevant_rank(store.search(q["question"], k=4, mode=mode), q["relevant"])) is not None
            and rank <= 4 for q in answerable
        )
        empty = sum(store.search(q["question"], k=4, mode=mode) == [] for q in unanswerable)
        rows.append({"threshold": t, "recall@4": kept / len(answerable), "empty_unanswerable": empty / len(unanswerable)})
    store.min_score = 0.0
    return rows


def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def main() -> None:
    fake = "--fake" in sys.argv
    embedding = FakeEmbedding() if fake else None  # None = ChromaDB's default all-MiniLM-L6-v2 (ONNX)
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    answerable = [q for q in questions if q["relevant"]]
    unanswerable = [q for q in questions if not q["relevant"]]

    lines = [f"# Retrieval eval{' (FAKE embedder: not real results)' if fake else ''}\n",
             f"{len(answerable)} answerable questions over {len(list(DOCS.iterdir()))} documents "
             f"(4 markdown, 1 PDF); embeddings: {'hashing stand-in' if fake else 'all-MiniLM-L6-v2'}.\n",
             "| Chunk size | Chunks | Search | hit@1 | recall@4 | MRR@10 | Missed (not in top 4) |",
             "|---|---|---|---|---|---|---|"]
    stores = {}
    # ignore_cleanup_errors: on Windows ChromaDB keeps its files open until the process exits
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for size, overlap in CHUNKINGS:
            store = stores[size] = build_store(Path(tmp), size, overlap, embedding)
            n_chunks = sum(store.sources().values())
            for mode in SEARCH_MODES:
                r = score(store, answerable, mode)
                lines.append(f"| {size} | {n_chunks} | {mode} | {pct(r['hit@1'])} | {pct(r['recall@4'])} "
                             f"| {r['mrr']:.3f} | {', '.join(map(str, r['misses'])) or '-'} |")
                print(lines[-1], flush=True)

        lines += ["\n## Minimum similarity score (chunk size 800, hybrid search)\n",
                  "| Min cosine score | Answerable: recall@4 | Unanswerable: no results returned |",
                  "|---|---|---|"]
        for row in threshold_table(stores[800], answerable, unanswerable, "hybrid"):
            lines.append(f"| {row['threshold']} | {pct(row['recall@4'])} | {pct(row['empty_unanswerable'])} |")

    report = "\n".join(lines) + "\n"
    if not fake:
        OUT.write_text(report, encoding="utf-8")
    print("\n" + report)


if __name__ == "__main__":
    main()
