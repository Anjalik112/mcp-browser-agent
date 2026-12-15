---
title: MCP Agent API
emoji: 🧰
colorFrom: green
colorTo: gray
sdk: gradio
sdk_version: 6.33.0
python_version: "3.10"
app_file: app.py
pinned: false
license: mit
short_description: Agent using 7 MCP servers: RAG, web, weather, currency, time
---

Backend for the MCP agent demo on [anjalik112.github.io](https://anjalik112.github.io/#lab-mcp).
Code: [github.com/Anjalik112/mcp-browser-agent](https://github.com/Anjalik112/mcp-browser-agent).

An OpenAI Agents SDK agent (Groq, `openai/gpt-oss-120b`) with seven MCP servers, each run
as its own process over stdio:

- `docs-rag`: `rag_server.py` (FastMCP + ChromaDB + MiniLM, hybrid search). The five documents in `sample_docs/` are ingested at startup.
- `duckduckgo`: `duckduckgo-mcp-server` (web search and page fetch).
- `weather`: `mcp-weather-server` (Open-Meteo, no API key) started through `servers/weather_server.py`, which fixes its place lookup.
- `currency`: `servers/currency_server.py`, written for this demo (ECB reference rates via Frankfurter, no key).
- `holidays`: `servers/holidays_server.py`, written for this demo (India's public holidays, offline).
- `time`: `mcp-server-time`, the official MCP reference server for time zones.
- `wikipedia`: `wikipedia-mcp` (only search and question-focused summaries are exposed).

Only the tools the demo needs are exposed, and tool descriptions are trimmed to one
paragraph, because every tool's schema is sent with every request and Groq's free tier
limits tokens per minute.

`POST /ask` `{"question": "..."}` returns the answer plus every tool call (server, tool,
arguments, result, time). `GET /health` lists the connected servers.

Secret: `GROQ_API_KEY`. Optional variables: `AGENT_MODEL`, `DAILY_LIMIT` (default 40), `ALLOWED_ORIGINS`.
