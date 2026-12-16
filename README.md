# MCP Browser Agent + RAG MCP Server

Tool-calling LLM agents that use **Model Context Protocol (MCP)** servers as their tools: browser automation, web search, and a **RAG server I built** that searches your own documents.

Two agent versions are included:

| App | Framework | MCP servers it uses | Memory |
| --- | --- | --- | --- |
| `app.py` | mcp-use + LangChain (Groq) | docs-rag, Playwright, DuckDuckGo | Built-in conversation memory |
| `agents_sdk_app.py` | OpenAI Agents SDK (Groq via OpenAI-compatible API) | docs-rag, Playwright | SQLite session |

Both run on **Groq's free tier** (`openai/gpt-oss-120b`), so no paid API key is needed.

## Architecture

```mermaid
flowchart LR
    U[User CLI] --> A1[app.py<br/>mcp-use MCPAgent]
    U --> A2[agents_sdk_app.py<br/>OpenAI Agents SDK]
    A1 --> G[Groq LLM]
    A2 --> G
    A1 -- stdio --> R[docs-rag MCP server<br/>rag_server.py]
    A2 -- stdio --> R
    A1 -- stdio --> P[Playwright MCP]
    A2 -- stdio --> P
    A1 -- stdio --> D[DuckDuckGo MCP]
    R --> C[(ChromaDB vectors<br/>+ BM25 keyword index)]
```

## Live demo API (`mcp-agent-space/`)

The version behind the [portfolio demo](https://anjalik112.github.io/#lab-mcp) runs on a Hugging Face Space: one agent (OpenAI Agents SDK, Groq) with **seven MCP servers**, so a single question can use several of them ("What's the London hotel limit in rupees, and what time is it there now?" uses docs-rag, currency and time).

| Server | Source | Tools exposed |
| --- | --- | --- |
| docs-rag | this repo's `rag_server.py` | `search_docs`, `list_sources` |
| duckduckgo | `duckduckgo-mcp-server` | `search`, `fetch_content` |
| weather | `mcp-weather-server` via `servers/weather_server.py` (fixes "Goa" resolving to Genoa) | current weather, forecast, air quality |
| currency | `servers/currency_server.py`, written for this project (ECB rates, no key) | `convert_currency` |
| holidays | `servers/holidays_server.py`, written for this project (offline) | `public_holidays` |
| time | `mcp-server-time` (official MCP reference server) | `get_current_time`, `convert_time` |
| wikipedia | `wikipedia-mcp` | `search_wikipedia`, `summarize_article_for_query` |

Wikipedia's server alone registers 24 tools, and every tool's schema is sent with every request, so the API exposes only the tools above and trims each description to its first paragraph. Seven servers cost about as many prompt tokens as the original three did.

## The RAG MCP server (`rag_server.py`)

Built with FastMCP (official MCP Python SDK). It exposes three tools:

| Tool | What it does |
| --- | --- |
| `ingest_folder(folder)` | Loads `.txt`, `.md` and `.pdf` files, splits each section into overlapping chunks (800 chars, 120 overlap, sentence-aware), embeds them and stores them in ChromaDB with their section heading |
| `search_docs(query, k)` | Hybrid search; returns the top-k chunks with source file, section and cosine-similarity score, or nothing if no chunk is similar enough |
| `list_sources()` | Lists ingested files and their chunk counts |

How search works:

- **Hybrid retrieval.** Vector search (ChromaDB's local all-MiniLM-L6-v2, free, on CPU) finds passages with the same meaning; a BM25 keyword index (`rag/bm25.py`) finds passages with the same words, which matters for policy codes, product names and numbers. The two top-20 lists are merged with reciprocal rank fusion. `RAG_SEARCH_MODE=vector|bm25|hybrid` switches modes.
- **Section citations.** Markdown headings (and numbered headings in PDFs) are stored with each chunk, and no chunk spans two sections, so answers cite `[company_handbook.md › Leave policy › Sick leave]` instead of just a file.
- **Minimum score.** Chunks below a cosine similarity of `RAG_MIN_SCORE` (default 0.3, chosen from the eval below) are dropped, so a question the documents can't answer returns nothing instead of the least-bad chunk.
- **Re-ingesting replaces a file's chunks.** A file's old chunks are deleted before the new ones are written. Earlier versions upserted by an ID that included the chunk's text, so editing a policy left the outdated chunks searchable next to the new ones (a stale-data bug, now covered by a regression test).

It runs over **stdio** (for agents and Claude Desktop) or **SSE**: `uv run rag_server.py --sse`.

## Setup

Requirements: [uv](https://docs.astral.sh/uv/), Node.js (for the Playwright server), a free [Groq API key](https://console.groq.com/keys).

```bash
uv sync
copy .env.example .env      # Windows (use cp on macOS/Linux), then add your keys
npx playwright install chromium
```

## Run

```bash
# mcp-use agent (all three MCP servers)
uv run app.py

# OpenAI Agents SDK agent (RAG + browser)
uv run agents_sdk_app.py
```

Example session:

```
You: Ingest the folder sample_docs
You: How many days of annual leave do employees get?
Assistant: 24 days of paid annual leave per year; up to 5 unused days carry over [company_handbook.md].
You: Open python.org and tell me the latest Python release
```

## Tracing with LangSmith

Set `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY` and `LANGSMITH_PROJECT` in `.env`. Every LLM call and tool call made by `app.py` then appears as a trace in LangSmith (free developer plan).

## Tests

```bash
uv run pytest
```

Tests cover chunking and section headings, the store (ingest, search modes, minimum score, the stale-chunk regression), BM25 and rank fusion, the eval files, and the currency and holidays servers. They run offline with a stub embedding function.

## Evaluation

The test corpus in `sample_docs/` is five overlapping documents (all made up): the company handbook, an IT security policy, a travel and expense policy, a product FAQ and a benefits guide (PDF). Several facts appear in two of them, so search has to pick the right passage among near-duplicates.

```bash
uv run python -m evals.retrieval_eval   # 45 questions x 3 chunk sizes x 3 search modes (free, local)
uv run python -m evals.agent_eval       # 20 questions through the live agent (uses Groq's free tier)
```

`evals/questions.json` lists, for each question, the file and an evidence phrase that answers it; a retrieved chunk counts as correct when it comes from that file and contains the phrase. It also has 5 questions the documents can't answer.

### Results

Chunk size 800 (the default), 45 answerable questions ([all chunk sizes](evals/retrieval_results.md)):

| Search | hit@1 | recall@4 | MRR@10 |
| --- | --- | --- | --- |
| Vector (MiniLM), the baseline | 84% | 98% | 0.911 |
| BM25 keywords only | 80% | 96% | 0.865 |
| **Hybrid (BM25 + vector, reciprocal rank fusion)** | **87%** | 98% | **0.917** |

What this shows, honestly:

- **Vector search was already strong.** The answer was in the top 4 for 44 of 45 questions, so there was little room for hybrid search to improve recall.
- **Hybrid search put one more correct passage first** (84% → 87% hit@1, higher MRR) and is the default. That is one question out of 45: a small gain, not a big one. At chunk size 300 it lost two questions from the top 4 (recall@4 100% → 96%).
- **Why hybrid, when vector search at chunk size 300 reached 100% recall@4?** Hybrid ranked the right passage *first* more often (hit@1, MRR), which is the passage the model is most likely to rely on. Hybrid also handles exact codes such as `IT-SEC-07` that embeddings blur. On this small corpus the difference is one or two questions either way, so the honest summary is: hybrid is a reasonable default, not a proven win.
- **Keywords alone were worst,** although the questions were written by the same person as the documents.
- **Chunk size hardly mattered.** Chunks never cross a section, and most sections are shorter than 1,500 characters, so 800 and 1,500 produce almost the same chunks.

Choosing the minimum score (chunk size 800, hybrid):

| Min cosine score | Answerable: answer in top 4 | Unanswerable: nothing returned |
| --- | --- | --- |
| 0.2 | 98% | 0% |
| **0.3 (default)** | 96% | 60% |
| 0.4 | 96% | 60% |

At 0.2 the filter never removed anything, so every unanswerable question still got a passage; at 0.3, three of the five came back empty, at the cost of one answerable question.

### Agent smoke test (20 questions)

A smoke test, not a full evaluation: 20 questions through the live agent (7 MCP servers, gpt-oss-120b on Groq); [full table](evals/agent_results.md). With samples this small the 95% intervals are wide: 14/15 is 70–99%, 4/5 is 38–96%.

| | Result |
| --- | --- |
| Answerable questions answered correctly | **14 / 15** |
| ...citing the right file | 15 / 15 |
| Unanswerable questions declined instead of guessed | **4 / 5** |

The two failures are the interesting part. For #31 retrieval missed the pricing passage (hybrid search misses it in the retrieval eval too) and the model **invented a price and a section name**. For #47 it applied an India-only policy to a "London office". The next step is to check citations in code before an answer is shown: the cited section must exist, and the stated figure must appear in a retrieved passage.

### Limitations

- Small corpus: 5 made-up documents, 75 chunks. Real document sets are larger and messier.
- I wrote both the documents and the questions, so the questions share the documents' vocabulary more than real users' questions would.
- 45 questions and only 5 unanswerable ones: one question is about 2 percentage points, so small differences are within noise.
- One embedding model (all-MiniLM-L6-v2) and no reranker were tested.
- **This retrieval test is easy:** about 3,900 words in 75 chunks, with questions written from the documents. The next step is a harder corpus (hundreds of real PDFs with tables), harder questions (multi-step, near-duplicate sections, edited documents) and a reranker.

## Use the RAG server in Claude Desktop

Add this to `claude_desktop_config.json`, then restart Claude Desktop:

```json
{
  "mcpServers": {
    "docs-rag": {
      "command": "uv",
      "args": ["--directory", "C:\\path\\to\\mcp-browser-agent", "run", "rag_server.py"]
    }
  }
}
```

## Project structure

```
app.py               mcp-use agent with memory (LangChain + Groq)
agents_sdk_app.py    OpenAI Agents SDK agent using MCP servers
rag_server.py        RAG MCP server (ingest, search, list sources)
rag/chunking.py      file loading (txt, md, pdf) and chunking
rag/store.py         ChromaDB document store: ingest, hybrid search, minimum score
rag/bm25.py          BM25 keyword index and reciprocal rank fusion
evals/               retrieval eval, agent end-to-end check, questions
tools/               builds the sample PDF (benefits_guide.pdf)
browser_mcp.json     MCP server config for app.py
sample_docs/         five example documents (4 markdown, 1 PDF) used by the evals
tests/               pytest unit tests
```
