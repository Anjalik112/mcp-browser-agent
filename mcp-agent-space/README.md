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
short_description: Agent using RAG, DuckDuckGo and weather MCP servers
---

Backend for the MCP agent demo on [anjalik112.github.io](https://anjalik112.github.io/#lab-mcp).
Code: [github.com/Anjalik112/mcp-browser-agent](https://github.com/Anjalik112/mcp-browser-agent).

An OpenAI Agents SDK agent (Groq, `openai/gpt-oss-120b`) with three MCP servers, each run
as its own process over stdio:

- `docs-rag`: `rag_server.py` (FastMCP + ChromaDB + MiniLM). `sample_docs/` is ingested at startup.
- `duckduckgo`: `duckduckgo-mcp-server` (web search and page fetch).
- `weather`: `mcp-weather-server` (Open-Meteo, no API key): current weather, forecasts
  for a date range, air quality.

`POST /ask` `{"question": "..."}` returns the answer plus every tool call (server, tool,
arguments, result, time). `GET /health` lists the connected servers.

Secret: `GROQ_API_KEY`. Optional variables: `AGENT_MODEL`, `DAILY_LIMIT` (default 40), `ALLOWED_ORIGINS`.
