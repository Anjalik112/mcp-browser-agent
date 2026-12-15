"""Unit tests for chunking and the ChromaDB document store.

A tiny deterministic embedding function is used so tests run offline,
without downloading an embedding model.
"""

from __future__ import annotations

import hashlib

import pytest
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings

from rag.chunking import chunk_text
from rag.store import DocStore


class HashEmbedding(EmbeddingFunction[Documents]):
    """Bag-of-words hashing into 64 dims: similar words give similar vectors."""

    def __init__(self) -> None:
        pass

    def __call__(self, input: Documents) -> Embeddings:
        vectors = []
        for text in input:
            v = [0.0] * 64
            for word in text.lower().split():
                v[int(hashlib.md5(word.strip(".,?!").encode()).hexdigest(), 16) % 64] += 1.0
            vectors.append(v)
        return vectors

    @staticmethod
    def name() -> str:
        return "hash-test"


def test_chunk_text_respects_size_and_overlap():
    text = "word " * 1000
    chunks = chunk_text(text, chunk_size=200, overlap=50)
    assert len(chunks) > 1
    assert all(len(c) <= 200 for c in chunks)
    # consecutive chunks share text because of the overlap
    assert chunks[0][-30:].strip() in chunks[1]


def test_chunk_text_empty_and_invalid():
    assert chunk_text("   ") == []
    with pytest.raises(ValueError):
        chunk_text("abc", chunk_size=100, overlap=100)


def test_store_ingest_and_search(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "leave.md").write_text("Employees get 24 days of paid annual leave each year.")
    (docs / "laptop.txt").write_text("Laptops are refreshed every three years by IT support.")

    store = DocStore(db_path=str(tmp_path / "db"), embedding_function=HashEmbedding())
    counts = store.ingest_folder(str(docs))
    assert counts == {"laptop.txt": 1, "leave.md": 1}

    hits = store.search("how many days of paid leave", k=1)
    assert hits[0]["source"] == "leave.md"
    assert 0 <= hits[0]["score"] <= 1
    assert store.sources() == {"laptop.txt": 1, "leave.md": 1}


def test_reingest_does_not_duplicate(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "a.txt").write_text("Same content.")
    store = DocStore(db_path=str(tmp_path / "db"), embedding_function=HashEmbedding())
    store.ingest_folder(str(docs))
    store.ingest_folder(str(docs))
    assert store.sources() == {"a.txt": 1}


def test_reingest_after_edit_removes_stale_chunks(tmp_path):
    """Regression test: chunk IDs used to include the chunk's text, so editing a file
    added new chunks next to the old ones and outdated text stayed searchable."""
    docs = tmp_path / "docs"
    docs.mkdir()
    policy = docs / "leave.md"
    policy.write_text("Employees get 20 days of paid annual leave each year.")
    store = DocStore(db_path=str(tmp_path / "db"), embedding_function=HashEmbedding())
    store.ingest_folder(str(docs))

    policy.write_text("Employees get 24 days of paid annual leave each year.")
    store.ingest_folder(str(docs))

    texts = [h["text"] for h in store.search("paid annual leave days", k=10)]
    assert texts == ["Employees get 24 days of paid annual leave each year."]
    assert store.sources() == {"leave.md": 1}


def test_reingest_after_file_shrinks_removes_trailing_chunks(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    doc = docs / "long.txt"
    doc.write_text("Sentence about travel. " * 200)
    store = DocStore(db_path=str(tmp_path / "db"), embedding_function=HashEmbedding())
    first = store.ingest_folder(str(docs), chunk_size=300, overlap=50)["long.txt"]

    doc.write_text("Sentence about travel. " * 10)
    second = store.ingest_folder(str(docs), chunk_size=300, overlap=50)["long.txt"]

    assert first > second
    assert store.sources() == {"long.txt": second}


def test_chunks_carry_their_section_heading(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "handbook.md").write_text(
        "# Handbook\n\nIntro text.\n\n## Leave policy\n\nAnnual leave is 24 days.\n\n"
        "### Sick leave\n\nSick leave is 12 days.\n\n## Equipment\n\nLaptops last 3 years.\n"
    )
    store = DocStore(db_path=str(tmp_path / "db"), embedding_function=HashEmbedding(), min_score=0)
    store.ingest_folder(str(docs))

    sections = {h["text"]: h["section"] for h in store.search("leave laptops intro", k=10)}
    assert sections["Sick leave is 12 days."] == "Leave policy › Sick leave"
    assert sections["Annual leave is 24 days."] == "Leave policy"
    assert sections["Laptops last 3 years."] == "Equipment"
    assert sections["Intro text."] == "Handbook"


def test_numbered_pdf_style_headings():
    from rag.chunking import split_sections

    text = "Guide title\n1. Health insurance\nCovers the family.\n2. Meal card\nINR 2,200 a month."
    assert split_sections(text, numbered_headings=True) == [
        ("", "Guide title"), ("Health insurance", "Covers the family."), ("Meal card", "INR 2,200 a month.")
    ]
    # without the flag, "1. Health insurance" stays ordinary text
    assert len(split_sections(text)) == 1


def test_hybrid_search_finds_exact_policy_codes(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "a.md").write_text("Policy FIN-TRV-03 sets hotel limits for business trips.")
    (docs / "b.md").write_text("Hotel stays for business trips are booked by the travel desk team.")
    store = DocStore(db_path=str(tmp_path / "db"), embedding_function=HashEmbedding(), min_score=0)
    store.ingest_folder(str(docs))

    assert store.search("FIN-TRV-03", k=1, mode="hybrid")[0]["source"] == "a.md"
    assert store.search("FIN-TRV-03", k=1, mode="bm25")[0]["source"] == "a.md"


def test_min_score_returns_nothing_for_unrelated_questions(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "leave.md").write_text("Employees get 24 days of paid annual leave each year.")
    store = DocStore(db_path=str(tmp_path / "db"), embedding_function=HashEmbedding(), min_score=0.3)
    store.ingest_folder(str(docs))

    assert store.search("quantum chromodynamics gluon", k=4) == []
    assert store.search("paid annual leave", k=4)[0]["source"] == "leave.md"


def test_bm25_and_rank_fusion():
    from rag.bm25 import BM25, reciprocal_rank_fusion

    index = BM25(["the laptop policy", "annual leave days", "laptop refresh every 3 years"])
    assert index.rank("laptop refresh", 3)[0] == 2
    assert index.rank("zebra", 3) == []
    assert reciprocal_rank_fusion([["a", "b", "c"], ["b", "c"]])[0] == "b"


def test_invalid_search_mode(tmp_path):
    with pytest.raises(ValueError):
        DocStore(db_path=str(tmp_path / "db"), embedding_function=HashEmbedding(), search_mode="magic")


def test_retrieval_eval_scoring():
    from evals.retrieval_eval import first_relevant_rank

    relevant = [{"source": "a.md", "evidence": "24 days of paid leave"}]
    hits = [{"source": "b.md", "text": "24 days of paid leave"},  # right words, wrong file
            {"source": "a.md", "text": "Staff get 24  days of paid leave a year."}]
    assert first_relevant_rank(hits, relevant) == 2
    assert first_relevant_rank(hits[:1], relevant) is None


def test_questions_file_is_consistent():
    import json
    from pathlib import Path

    from rag.chunking import load_text

    root = Path(__file__).resolve().parents[1]
    docs = {p.name: " ".join(load_text(p).split()) for p in (root / "sample_docs").iterdir()}
    questions = json.loads((root / "evals" / "questions.json").read_text(encoding="utf-8"))
    assert sum(1 for q in questions if q["relevant"]) >= 40
    for q in questions:
        for r in q["relevant"]:
            assert r["evidence"] in docs[r["source"]], q["id"]
