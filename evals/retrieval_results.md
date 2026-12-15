# Retrieval eval

45 answerable questions over 5 documents (4 markdown, 1 PDF); embeddings: all-MiniLM-L6-v2.

| Chunk size | Chunks | Search | hit@1 | recall@4 | MRR@10 | Missed (not in top 4) |
|---|---|---|---|---|---|---|
| 300 | 118 | vector | 84% | 100% | 0.913 | - |
| 300 | 118 | bm25 | 80% | 93% | 0.854 | 8, 19, 31 |
| 300 | 118 | hybrid | 87% | 96% | 0.916 | 19, 31 |
| 800 | 75 | vector | 84% | 98% | 0.911 | 19 |
| 800 | 75 | bm25 | 80% | 96% | 0.865 | 8, 31 |
| 800 | 75 | hybrid | 87% | 98% | 0.917 | 31 |
| 1500 | 74 | vector | 84% | 98% | 0.911 | 19 |
| 1500 | 74 | bm25 | 80% | 96% | 0.865 | 8, 31 |
| 1500 | 74 | hybrid | 87% | 98% | 0.917 | 31 |

## Minimum similarity score (chunk size 800, hybrid search)

| Min cosine score | Answerable: recall@4 | Unanswerable: no results returned |
|---|---|---|
| 0.0 | 98% | 0% |
| 0.2 | 98% | 0% |
| 0.3 | 96% | 60% |
| 0.4 | 96% | 60% |
