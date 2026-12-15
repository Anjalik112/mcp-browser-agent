"""ChromaDB-backed document store used by the RAG MCP server."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

import chromadb

from rag.bm25 import BM25, reciprocal_rank_fusion
from rag.chunking import SUPPORTED_SUFFIXES, chunk_document, load_text

SEARCH_MODES = ("vector", "bm25", "hybrid")
CANDIDATES = 20  # each ranking contributes its top 20 to the fusion


class DocStore:
    """Ingests files into a persistent ChromaDB collection and searches them."""

    def __init__(
        self,
        db_path: str = "./chroma_db",
        collection: str = "docs",
        embedding_function: Any | None = None,
        search_mode: str | None = None,
        min_score: float | None = None,
    ) -> None:
        self.client = chromadb.PersistentClient(path=db_path)
        kwargs = {"embedding_function": embedding_function} if embedding_function else {}
        # Cosine distance suits sentence embeddings (default MiniLM model).
        self.collection = self.client.get_or_create_collection(
            name=collection, metadata={"hnsw:space": "cosine"}, **kwargs
        )
        self.search_mode = search_mode or os.getenv("RAG_SEARCH_MODE", "hybrid")
        if self.search_mode not in SEARCH_MODES:
            raise ValueError(f"search_mode must be one of {SEARCH_MODES}")
        # Hits whose cosine similarity is below this are dropped, so a question the
        # documents can't answer returns nothing instead of the "least bad" chunk.
        # 0.3 from evals/retrieval_results.md: at 0.2 no unanswerable question came back
        # empty; at 0.3 three of five did, and one of 45 answerable questions was lost.
        self.min_score = float(os.getenv("RAG_MIN_SCORE", "0.3")) if min_score is None else min_score
        self._bm25: tuple[BM25, list[str], list[str], list[dict]] | None = None

    def ingest_file(self, path: Path, chunk_size: int = 800, overlap: int = 120) -> int:
        """Chunk one file and replace its chunks in the store. Returns the number of chunks."""
        source = path.name
        # Delete the file's old chunks first. Upserting alone left stale chunks behind when
        # a file changed (new text, new IDs) or got shorter (old trailing chunks never
        # overwritten), so outdated policy text could still be retrieved.
        self.collection.delete(where={"source": source})
        self._bm25 = None
        chunks = chunk_document(
            load_text(path), chunk_size, overlap, numbered_headings=path.suffix.lower() == ".pdf"
        )
        if not chunks:
            return 0
        ids = [hashlib.sha1(f"{source}:{i}".encode()).hexdigest() for i in range(len(chunks))]
        self.collection.upsert(
            ids=ids,
            documents=[c["text"] for c in chunks],
            metadatas=[{"source": source, "chunk": i, "section": c["section"]} for i, c in enumerate(chunks)],
        )
        return len(chunks)

    def ingest_folder(self, folder: str, chunk_size: int = 800, overlap: int = 120) -> dict[str, int]:
        """Ingest every supported file in a folder (recursively)."""
        root = Path(folder).expanduser().resolve()
        if not root.is_dir():
            raise FileNotFoundError(f"Folder not found: {root}")
        counts: dict[str, int] = {}
        for path in sorted(root.rglob("*")):
            if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES:
                counts[path.name] = self.ingest_file(path, chunk_size, overlap)
        return counts

    # -- search -------------------------------------------------------------------------

    def _keyword_index(self) -> tuple[BM25, list[str], list[str], list[dict]]:
        if self._bm25 is None:
            data = self.collection.get(include=["documents", "metadatas"])
            ids, docs, metas = data["ids"], data["documents"], data["metadatas"]
            # The heading is indexed with the text, so "sick leave" also matches a chunk
            # under "Leave policy › Sick leave" whose body never repeats those words.
            index = BM25([f"{m.get('section', '')} {d}" for d, m in zip(docs, metas)])
            self._bm25 = (index, ids, docs, metas)
        return self._bm25

    def _vector_ranking(self, query: str, n: int) -> tuple[list[str], dict[str, float]]:
        res = self.collection.query(query_texts=[query], n_results=n, include=["distances"])
        ids = res["ids"][0]
        return ids, {i: round(1 - d, 4) for i, d in zip(ids, res["distances"][0])}

    def search(self, query: str, k: int = 4, mode: str | None = None) -> list[dict[str, Any]]:
        """Return up to k chunks with source, section and cosine-similarity score.

        mode: "vector" (MiniLM embeddings), "bm25" (keywords) or "hybrid" (both, merged
        with reciprocal rank fusion). Defaults to the store's search_mode.
        """
        mode = mode or self.search_mode
        total = self.collection.count()
        if total == 0:
            return []
        # The cosine score of every candidate is needed for the min_score filter, so the
        # vector side always looks at enough chunks (all of them in a small corpus).
        vector_ids, cosine = self._vector_ranking(query, min(total, max(CANDIDATES, 200)))
        index, all_ids, docs, metas = self._keyword_index()
        by_id = {i: (d, m) for i, d, m in zip(all_ids, docs, metas)}

        if mode == "vector":
            ranked = vector_ids
        elif mode == "bm25":
            ranked = [all_ids[i] for i in index.rank(query, CANDIDATES)]
        else:
            keyword_ids = [all_ids[i] for i in index.rank(query, CANDIDATES)]
            ranked = reciprocal_rank_fusion([vector_ids[:CANDIDATES], keyword_ids])

        hits = []
        for chunk_id in ranked:
            score = cosine.get(chunk_id, 0.0)
            if score < self.min_score:
                continue
            doc, meta = by_id[chunk_id]
            hits.append({
                "text": doc,
                "source": meta["source"],
                "section": meta.get("section", ""),
                "chunk": meta["chunk"],
                "score": score,  # cosine similarity, higher is closer
            })
            if len(hits) == k:
                break
        return hits

    def sources(self) -> dict[str, int]:
        """Return each ingested file name with its chunk count."""
        metas = self.collection.get(include=["metadatas"])["metadatas"]
        counts: dict[str, int] = {}
        for m in metas:
            counts[m["source"]] = counts.get(m["source"], 0) + 1
        return counts
